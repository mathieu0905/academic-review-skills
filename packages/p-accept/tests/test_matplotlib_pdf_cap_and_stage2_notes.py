"""The Matplotlib PDF fallback explains tier caps and shows Stage 2 like the HTML card and Markdown."""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest

from p_accept.calibration import apply_stage2_strong_accept_gate, classify_positioning
from p_accept.pdf_report import render_report_pdf
from p_accept.report import oral_summary, veto_cap_note


def _payload() -> dict:
    return json.loads(Path("examples/example_report_ICLR2025_Oral.json").read_text(encoding="utf-8"))


def _norm(text: str) -> str:
    return " ".join(text.split()).replace("- ", "-")


def _page1_words(payload: dict, tmp_path) -> list[tuple]:
    out_pdf = tmp_path / "report_mpl.pdf"
    assert render_report_pdf(payload, out_pdf, engine="matplotlib", lang="en") == "matplotlib"
    with pymupdf.open(str(out_pdf)) as doc:
        return doc[0].get_text("words")


def _card_text(payload: dict, tmp_path) -> str:
    return _norm(" ".join(w[4] for w in _page1_words(payload, tmp_path)))


@pytest.mark.parametrize(("severity", "champion", "label"), [("fatal", "solid", "Borderline Accept"), ("major", "weak", "Accept")])
def test_veto_cap_note_is_shown(tmp_path, severity, champion, label) -> None:
    payload = _payload()
    payload.pop("oral_comparison")
    cal = payload["calibration"]
    cal["positioning"] = classify_positioning(
        cal["p_accept"],
        cal["venue_accept_rate"],
        fatal_flaw_severity=severity,
        champion_strength=champion,
        p_single_shot=cal.get("p_single_shot"),
    )
    pos = cal["positioning"]
    assert pos["veto_capped"] is True and pos["label"] == label
    assert _norm(veto_cap_note(pos)) in _card_text(payload, tmp_path)


def test_stage2_cap_note_and_score_are_shown(tmp_path) -> None:
    payload = _payload()
    oral = payload["oral_comparison"]
    oral["accepted_score"] = oral["overall_percentile"] = 0.40
    pos = apply_stage2_strong_accept_gate(payload["calibration"]["positioning"], oral)
    assert pos["stage2_capped"] is True

    words = _page1_words(payload, tmp_path)
    text = _norm(" ".join(w[4] for w in words))
    assert _norm(pos["stage2_gate_note"]) in text
    assert _norm(oral_summary(oral)) in text

    # The longer summary still ends inside the Review Card frame (bottom edge at y = 6.25 in).
    last_word = oral_summary(oral).split()[-1]
    y_last = max(w[3] for w in words if w[4].startswith(last_word))
    assert y_last < (11.0 - 6.25) * 72


def test_scored_stage2_accepted_score_is_shown(tmp_path) -> None:
    payload = _payload()
    assert payload["oral_comparison"]["status"] == "scored"
    text = _card_text(payload, tmp_path)
    assert f"Stage 2 {_norm(oral_summary(payload['oral_comparison']))}" in text
    assert "capped" not in text


@pytest.mark.parametrize(
    "oral",
    [
        {"status": "unavailable", "n_valid": 0, "required_k": 10},
        {"status": "failed", "error_type": "RuntimeError"},
        {"status": "disabled"},
    ],
)
def test_stage2_status_message_is_shown(tmp_path, oral) -> None:
    payload = _payload()
    payload["oral_comparison"] = oral
    assert payload["calibration"]["positioning"]["label"] == "Strong Accept"
    assert _norm(oral_summary(oral)) in _card_text(payload, tmp_path)


def test_no_notes_without_cap_or_stage2(tmp_path) -> None:
    payload = _payload()
    payload["oral_comparison"] = {"status": "below_threshold"}
    text = _card_text(payload, tmp_path)
    assert "capped" not in text and "Stage 2" not in text
