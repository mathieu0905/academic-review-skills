"""Stage B replies that ask for relative scores must give every paper a finite 1-10 score."""

import json
import re
from types import SimpleNamespace

import pytest

from p_accept import ranking
from p_accept.dossier import TechnicalDossier
from p_accept.evaluators.base import CheckpointStore
from p_accept.evaluators.subagent import _validate_subagent_payload

TRUE_SCORE = {"TAG_CAND": 3.0, **{f"TAG_REF{i:02d}": 5.0 + 0.4 * i for i in range(6)}}

BAD_SCORES = {
    "missing": lambda scores, cand: {k: v for k, v in scores.items() if k != cand},
    "slash": lambda scores, cand: {**scores, cand: "3.0/10"},
    "nan": lambda scores, cand: {**scores, cand: float("nan")},
    "out_of_range": lambda scores, cand: {**scores, cand: 30.0},
}


def _dossiers():
    cand = TechnicalDossier("CAND", "m", {"research_area": "TAG_CAND", "fatal_flaw_severity": "minor"})
    refs = [
        TechnicalDossier(f"REF{i}", "m", {"research_area": f"TAG_REF{i:02d}", "fatal_flaw_severity": "minor"})
        for i in range(6)
    ]
    return cand, refs


def _evaluator(n_bad=0, corrupt=None):
    """Rank by TRUE_SCORE. The first `n_bad` replies to prompts that ask for relative scores are corrupted."""
    calls = {"scored": 0}

    def complete_json(system_prompt, user_prompt, **kwargs):
        blocks = re.findall(r"### \[(Paper_\d+)\]\n- \*\*Area:\*\* (TAG_\w+)", user_prompt)
        order = [aid for aid, _ in sorted(blocks, key=lambda b: -TRUE_SCORE[b[1]])]
        scores = {aid: TRUE_SCORE[tag] for aid, tag in blocks}
        if "relative_scores" in user_prompt:
            calls["scored"] += 1
            if calls["scored"] <= n_bad:
                cand = next(aid for aid, tag in blocks if tag == "TAG_CAND")
                scores = corrupt(scores, cand)
        parsed = {
            "ranking": order,
            "rankings": {dim: order for dim in ranking.DIMENSIONS_V2},
            "relative_scores": scores,
        }
        return SimpleNamespace(parsed=parsed, prompt_tokens=0, completion_tokens=0, latency_s=0.0)

    return SimpleNamespace(provider="test", model="test", complete_json=complete_json), calls


def _run(evaluator, independent_dims, checkpoint=None):
    cand, refs = _dossiers()
    return ranking.run_comparative_ranking(
        cand,
        refs,
        evaluator,
        n_permutations=3,
        prompt_version="v3_full_veto",
        independent_dims=independent_dims,
        checkpoint=checkpoint,
    )


@pytest.mark.parametrize("independent_dims", [True, False])
@pytest.mark.parametrize("bad", sorted(BAD_SCORES))
def test_bad_relative_scores_are_retried(bad, independent_dims):
    ev, calls = _evaluator(n_bad=1, corrupt=BAD_SCORES[bad])
    res = _run(ev, independent_dims)

    assert res.rel_score_candidate == pytest.approx(3.0)
    assert calls["scored"] == 4  # 3 permutations plus one retry


@pytest.mark.parametrize("independent_dims", [True, False])
def test_bad_relative_scores_on_every_attempt_raise(independent_dims):
    ev, _ = _evaluator(n_bad=2, corrupt=BAD_SCORES["missing"])
    with pytest.raises(ValueError, match="relative score"):
        _run(ev, independent_dims)


@pytest.mark.parametrize("independent_dims", [True, False])
def test_cached_reply_without_relative_scores_is_rerun(tmp_path, independent_dims):
    path = tmp_path / "ckpt.jsonl"
    _run(_evaluator()[0], independent_dims, CheckpointStore(path))
    records = [json.loads(line) for line in path.read_text().splitlines()]
    for rec in records:
        rec["parsed"].pop("relative_scores", None)
    path.write_text("".join(json.dumps(rec) + "\n" for rec in records))

    ev, calls = _evaluator()
    res = _run(ev, independent_dims, CheckpointStore(path))

    assert calls["scored"] == 3
    assert res.rel_score_candidate == pytest.approx(3.0)


def test_host_subagent_overall_reply_needs_every_relative_score():
    ids = ["Paper_01", "Paper_02", "Paper_03"]
    overall = {"stage": "stage_b", "record_template": {"dim": "overall", "expected_ids": ids}}
    novelty = {"stage": "stage_b", "record_template": {"dim": "novelty", "expected_ids": ids}}

    good_scores = {"Paper_01": 7, "Paper_02": "6.0", "[Paper_03]": 4.5}
    _validate_subagent_payload(overall, {"ranking": ids, "relative_scores": good_scores})
    _validate_subagent_payload(novelty, {"ranking": ids})
    with pytest.raises(ValueError, match="relative score"):
        _validate_subagent_payload(overall, {"ranking": ids, "relative_scores": {"Paper_01": 7.0, "Paper_02": 6.0}})
