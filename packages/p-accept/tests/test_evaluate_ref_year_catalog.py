"""Auto-fetch must label peers with the preset catalog year actually used.

Regression test for #82: `evaluate --venue CVPR --year 2027` resolved the
missing CVPR 2026 catalog to cvpr_2025 but still labelled the cohort 2026
(refs folder, receipt, JSON payload and Stage 2 label).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from p_accept import cli


def test_auto_fetch_ref_year_uses_older_catalog_year() -> None:
    # Bundled catalogs: CVPR has 2024/2025 only, ICLR has 2025/2026.
    assert cli._auto_fetch_ref_year("CVPR", 2026) == 2025
    assert cli._auto_fetch_ref_year("CVPR", 2025) == 2025
    assert cli._auto_fetch_ref_year("ICLR", 2026) == 2026
    # No preset catalog: online sources still search the requested year.
    assert cli._auto_fetch_ref_year("NoSuchVenue", 2026) == 2026


def test_evaluate_auto_fetch_uses_catalog_year(monkeypatch, tmp_path: Path, capsys) -> None:
    candidate = tmp_path / "draft.md"
    candidate.write_text("# A Candidate Paper\n\nAbstract text about vision models.\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    fetched: dict = {}

    def _fake_fetch(**kwargs):
        fetched.update(kwargs)
        return []

    monkeypatch.setattr(cli, "fetch_venue_references", _fake_fetch)
    monkeypatch.setattr(cli, "suggest_same_field_papers", lambda *a, **k: [])

    args = argparse.Namespace(
        candidate=str(candidate),
        refs_dir=None,
        venue="CVPR",
        year=2027,
        ref_year=None,
        ref_topic="",
        ref_selection="topic_matched",
        k=10,
        permutations=3,
        pipeline="v2",
        model="auto",
        ensemble_model=None,
        max_chars=None,
        no_vision=False,
        workers=1,
        seed=42,
        allow_nonstandard_protocol=None,
        allow_weak_model=None,
    )
    # No peers are downloaded, so the pool audit blocks the run (rc 2) after
    # the auto-fetch step under test.
    assert cli.cmd_evaluate(args) == 2

    assert fetched["year"] == 2025
    assert Path(fetched["out_dir"]).name == "refs_CVPR_2025"
    out = capsys.readouterr().out
    assert "No CVPR 2026 preset catalog; using the 2025 catalog" in out
    assert "accepted CVPR (2025) papers" in out
    assert "refs_CVPR_2026" not in out
