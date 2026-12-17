"""Stage A v3 dossiers must carry a valid fatal_flaw_severity and champion_strength."""

import json

import pytest

from p_accept.calibration import classify_positioning
from p_accept.dossier import extract_dossier
from p_accept.evaluators import HostSubagentOfflineEvaluator
from p_accept.evaluators.base import BaseOfflineEvaluator, CheckpointStore, EvalResponse
from p_accept.evaluators.subagent import _validate_subagent_payload

TEXT = "# [Paper_01]\nAbstract. We prove a central theorem."
GOOD = {"research_area": "theory", "fatal_flaw_severity": " Fatal ", "fatal_flaw_reason": "Central theorem is false.",
        "champion_strength": "Strong Champion"}
BAD = {
    "missing_severity": {k: v for k, v in GOOD.items() if k != "fatal_flaw_severity"},
    "free_text_severity": {**GOOD, "fatal_flaw_severity": "minor (not fatal)"},
    "missing_champion": {k: v for k, v in GOOD.items() if k != "champion_strength"},
    "unknown_champion": {**GOOD, "champion_strength": "very strong"},
}


class ScriptedEvaluator(BaseOfflineEvaluator):
    provider, model = "fake", "fake"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def complete_json(self, system_prompt, user_prompt, **kwargs):
        reply = dict(self.replies[min(self.calls, len(self.replies) - 1)])
        self.calls += 1
        return EvalResponse(model="fake", provider="fake", raw_text=json.dumps(reply), parsed=reply)


@pytest.mark.parametrize("bad", sorted(BAD))
def test_invalid_labels_are_retried(bad):
    ev = ScriptedEvaluator([BAD[bad], GOOD])
    d = extract_dossier("C", TEXT, ev, prompt_version="v3_full_veto")

    assert ev.calls == 2
    assert (d.dossier["fatal_flaw_severity"], d.dossier["champion_strength"]) == ("fatal", "strong_champion")
    assert d.veto_score() == 0.0
    pos = classify_positioning(0.80, 0.317, fatal_flaw_severity=d.dossier["fatal_flaw_severity"],
                               champion_strength=d.dossier["champion_strength"])
    assert pos["veto_capped"] and pos["label"] == "Borderline Accept"


def test_invalid_labels_on_every_attempt_raise():
    with pytest.raises(ValueError, match="fatal_flaw_severity"):
        extract_dossier("C", TEXT, ScriptedEvaluator([BAD["missing_severity"]]), prompt_version="v3_full_veto")


def test_older_prompt_version_needs_no_labels():
    ev = ScriptedEvaluator([{"research_area": "theory"}])
    d = extract_dossier("C", TEXT, ev, prompt_version="v2_forensic")
    assert ev.calls == 1
    assert "fatal_flaw_severity" not in d.dossier


def test_cached_dossier_without_severity_is_rerun(tmp_path):
    path = tmp_path / "ckpt.jsonl"
    extract_dossier("C", TEXT, ScriptedEvaluator([GOOD]), checkpoint=CheckpointStore(path),
                    prompt_version="v3_full_veto")
    rec =json.loads(path.read_text())
    rec["dossier"]["fatal_flaw_severity"] = ""
    path.write_text(json.dumps(rec) + "\n")

    ev = ScriptedEvaluator([GOOD])
    d = extract_dossier("C", TEXT, ev, checkpoint=CheckpointStore(path), prompt_version="v3_full_veto")

    assert ev.calls == 1
    assert d.dossier["fatal_flaw_severity"] == "fatal"


def test_host_subagent_stage_a_reply_needs_labels():
    ev = HostSubagentOfflineEvaluator()
    extract_dossier("C", TEXT, ev, prompt_version="v3_full_veto")
    (task,) = ev.consume_pending_tasks()

    with pytest.raises(ValueError, match="fatal_flaw_severity"):
        _validate_subagent_payload(task, dict(BAD["missing_severity"]))
    with pytest.raises(ValueError, match="champion_strength"):
        _validate_subagent_payload(task, dict(BAD["unknown_champion"]))
    reply = dict(GOOD)
    _validate_subagent_payload(task, reply)
    assert (reply["fatal_flaw_severity"], reply["champion_strength"]) == ("fatal", "strong_champion")


def test_free_text_severity_does_not_trigger_the_veto_cap():
    pos = classify_positioning(0.80, 0.317, fatal_flaw_severity="minor (not fatal)",
                               champion_strength="strong_champion")
    assert not pos["veto_capped"]
    assert pos["label"] == "Strong Accept"
