"""The Matplotlib PDF fallback draws CJK titles with a CJK font and keeps long titles on the page."""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import matplotlib
import pymupdf
import pytest

from p_accept import pdf_report
from p_accept.pdf_report import render_report_pdf

CJK_TITLE = "基于大语言模型的稀有疾病早期识别：一种盲审同行锚定的评估方法与系统实现研究以及在多中心电子病历数据上的大规模验证"
RULE_RIGHT = 7.82 * 72  # right end of the header rule, in PDF points


def _title_spans(title: str, tmp_path, lang: str = "en") -> tuple[list[dict], list[str]]:
    payload = json.loads(Path("examples/example_report_ICLR2025_Oral.json").read_text(encoding="utf-8"))
    payload["candidate_title"] = title
    out_pdf = tmp_path / "report_mpl.pdf"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert render_report_pdf(payload, out_pdf, engine="matplotlib", lang=lang) == "matplotlib"
    with pymupdf.open(str(out_pdf)) as doc:
        # An invalid font subset can still have a Unicode map but draw nothing.
        title_box = pymupdf.Rect(0.68 * 72, 90, RULE_RIGHT, 140)
        pixels = doc[0].get_pixmap(clip=title_box, colorspace=pymupdf.csGRAY)
        assert min(pixels.samples) < 128, "PDF title area is blank"
        spans = [
            s
            for b in doc[0].get_text("dict")["blocks"]
            for line in b.get("lines", [])
            for s in line["spans"]
            if s["size"] > 15 and s["bbox"][1] < 150  # the 16 pt title sits above the Review Card
        ]
    return spans, [str(w.message) for w in caught if "Glyph" in str(w.message)]


def test_long_title_is_wrapped_inside_the_page_with_ellipsis(tmp_path) -> None:
    title = "KINETIX: INVESTIGATING THE TRAINING OF GENERAL AGENTS THROUGH OPEN-ENDED PHYSICS-BASED CONTROL TASKS"
    with matplotlib.rc_context({"pdf.fonttype": 3}):
        spans, _ = _title_spans(title, tmp_path)
        assert matplotlib.rcParams["pdf.fonttype"] == 3
    assert 1 <= len(spans) <= 2
    assert max(s["bbox"][2] for s in spans) <= RULE_RIGHT + 2
    assert spans[0]["text"].startswith("KINETIX:")
    assert spans[-1]["text"].endswith("…")


def test_short_title_is_unchanged(tmp_path) -> None:
    spans, _ = _title_spans("Context Language Models", tmp_path)
    assert [s["text"] for s in spans] == ["Context Language Models"]


def test_wrap_breaks_cjk_text_and_marks_truncation() -> None:
    fits = lambda s: len(s) <= 4  # noqa: E731
    assert pdf_report._wrap_to_width("一二三四五六七八九十", fits) == ["一二三四", "五六七…"]
    assert pdf_report._wrap_to_width("alpha beta gamma delta", lambda s: len(s) <= 11) == ["alpha beta", "gamma delta"]
    assert pdf_report._wrap_to_width("short", fits=lambda s: True) == ["short"]


def test_cjk_title_without_cjk_font_stays_on_page(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(pdf_report, "_cjk_font_properties", lambda: None)
    spans, glyph_warnings = _title_spans(CJK_TITLE, tmp_path)
    assert glyph_warnings == []
    assert "".join(s["text"] for s in spans) == CJK_TITLE
    assert spans and max(s["bbox"][2] for s in spans) <= RULE_RIGHT + 2


@pytest.mark.parametrize("lang, fonttype", [("en", 3), ("zh", 3), ("zh", 42)])
def test_cjk_title_uses_cjk_font(tmp_path, lang, fonttype) -> None:
    with matplotlib.rc_context({"pdf.fonttype": fonttype}):
        spans, glyph_warnings = _title_spans(CJK_TITLE, tmp_path, lang=lang)
    assert glyph_warnings == []
    assert spans and all("LastResort" not in s["font"] and "DejaVu" not in s["font"] for s in spans)
    assert "".join(s["text"] for s in spans).startswith(CJK_TITLE[:12])
    assert max(s["bbox"][2] for s in spans) <= RULE_RIGHT + 2
