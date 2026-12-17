"""Page-1 author footnotes ("*Work done during an internship at ...", "†Now at ...") are dropped from blind text.

Body text low on page 1 that starts with the same words but carries no footnote marker must stay.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from p_accept.blind import blind_paper, blind_pdf_file

BODY_LINE = "Work done by the router grows with the number of experts, so we cap it at eight."


def _build_pdf(path: Path, footnote: str) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 72), "Sparse Routing for Mixtures", fontsize=16)
    page.insert_text((72, 100), "Alice Zhang*\nBob Smith†\nStanford University", fontsize=10)
    page.insert_text((72, 160), "Abstract\nWe propose a router for mixture of experts models.", fontsize=10)
    page.insert_text((72, 210), "1 Introduction", fontsize=12)
    for i, y in enumerate(range(235, 560, 12)):
        page.insert_text((72, y), f"The router keeps memory traffic low on line {i}.", fontsize=10)
    page.insert_text((72, 600), BODY_LINE, fontsize=10)  # y0 > 0.65 h, no footnote marker
    writer = pymupdf.TextWriter(page.rect)  # embeds a font so "∗" and "†" survive extraction
    for i, line in enumerate(footnote.split("\n")):
        writer.append((72, 700 + 10 * i), line, font=pymupdf.Font("helv"), fontsize=8)
    writer.write_text(page)
    doc.save(path)
    doc.close()


@pytest.mark.parametrize(
    ("footnote", "leaks"),
    [
        (  # ICLR 2026 / NeurIPS 2025 \thanks
            "∗Now at Anthropic. Work done while at Stanford University.\n†Work done during an internship at Meta FAIR.",
            ["Anthropic", "Meta FAIR", "Stanford University"],
        ),
        ("* Work done during an internship at Microsoft Research\nAsia.", ["Microsoft Research", "Asia."]),  # ACL
        ("†This work was done while the author was at the University of\nWashington.", ["Washington"]),
    ],
    ids=["now-at", "internship-wrapped", "this-work-was-done"],
)
def test_page1_affiliation_footnotes_are_dropped(tmp_path: Path, footnote: str, leaks: list[str]) -> None:
    _build_pdf(tmp_path / "draft.pdf", footnote)
    bp = blind_paper(blind_pdf_file(tmp_path / "draft.pdf"), "Paper_01", max_body_chars=70000, strict=True)
    assert BODY_LINE in bp.blind_text
    assert "The router keeps memory traffic low on line 0." in bp.blind_text
    for leak in leaks:
        assert leak not in bp.blind_text
