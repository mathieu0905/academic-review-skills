"""Copyright and footer heuristics drop real notices but keep body text that merely shares a word with them.

A page-1 paragraph low on the page with "pass@1", "IEEE 754", "doing" or "copyrighted" is body text, and so is
a line about copyright or Creative Commons licenses anywhere in the paper.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from p_accept.blind import RawPaper, blind_paper, extract_pdf_text_geometry_clean


def _build_pdf(path: Path, paragraph: str) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 72), "Sparse Routing for Mixtures", fontsize=16)
    page.insert_text((72, 140), "Abstract\nWe propose a router for mixture of experts models.", fontsize=10)
    page.insert_text((72, 200), "1 Introduction", fontsize=12)
    for i, y in enumerate(range(225, 500, 12)):
        page.insert_text((72, y), f"The router keeps memory traffic low on line {i}.", fontsize=10)
    page.insert_text((72, 560), paragraph, fontsize=10)  # y0 > 0.65 h
    page.insert_text(
        (72, 640),
        "Permission to make digital or hard copies of all or part of this work is granted.\n"
        "© 2025 Copyright held by the owner/author(s). ACM ISBN 979-8-4007-0000-0/25/06",
        fontsize=8,
    )
    page.insert_text((72, 700), "∗Corresponding author: alice@stanford.edu", fontsize=8)
    doc.save(path)
    doc.close()


@pytest.mark.parametrize(
    "paragraph",
    [
        "On HumanEval our routed coder reaches 71.3 pass@1, which is 9.8 points\nabove the dense baseline.",
        "Master weights stay in IEEE 754 single precision and activations\nare cast to bfloat16.",
        "By doing so the router avoids load imbalance on every benchmark\nwe tried.",
        "Copyright takedown methods such as unlearning reduce regurgitation\nof copyrighted text by 61 percent.",
    ],
    ids=["pass@1", "IEEE 754", "doing", "copyright"],
)
def test_page1_paragraph_low_on_page_is_kept(tmp_path: Path, paragraph: str) -> None:
    _build_pdf(tmp_path / "draft.pdf", paragraph)
    text, _, _ = extract_pdf_text_geometry_clean(tmp_path / "draft.pdf")
    assert paragraph.split("\n")[0] in text
    assert "Permission to make digital" not in text
    assert "Copyright held by" not in text
    assert "alice@stanford.edu" not in text


def test_prose_about_copyright_is_kept_and_notices_are_dropped() -> None:
    prose = [
        "Large language models can reproduce long passages of copyrighted books verbatim.",
        "Copyright takedown methods such as unlearning reduce regurgitation by 61 percent.",
        "We keep only the 40K images released under Creative Commons licenses.",
    ]
    notices = [
        "© 2025 Copyright held by the owner/author(s). Publication rights licensed to ACM.",
        "Copyrights for components of this work owned by others than ACM must be honored.",
        "Copyright held by the owner/author(s).",
        "This work is licensed under a Creative Commons Attribution 4.0 International License.",
        "Distributed under a Creative Commons Attribution 4.0 License.",
    ]
    raw = "\n".join(
        ["Measuring Verbatim Regurgitation of Books", "", "Abstract", *prose[:2], "", "1 Introduction", prose[2], *notices]
        + [f"We measure regurgitation on book {i} across nine models." for i in range(40)]
    )
    bp = blind_paper(RawPaper("p", "Measuring Verbatim Regurgitation of Books", raw), "Paper_01", strict=True)
    for line in prose:
        assert line in bp.blind_text
    assert "owner/author" not in bp.blind_text
    assert "Copyrights for components" not in bp.blind_text
    assert "Creative Commons Attribution" not in bp.blind_text
