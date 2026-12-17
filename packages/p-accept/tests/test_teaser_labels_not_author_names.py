"""Labels inside a pre-Abstract teaser figure ("Instant NGP", "Ground Truth") are not author names.

The text path used to read them as names and replace "ground truth" with "[AUTHOR]" across the body.
The real author names above the teaser must still be found and scrubbed.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

from p_accept.blind import blind_paper, blind_pdf_file


def _build_pdf(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((130, 90), "Fast Radiance Fields with Sparse Gradient Routing", fontsize=14)
    page.insert_text((245, 120), "Alice Zhang\nBob Smith\nStanford University", fontsize=10)
    page.draw_rect(pymupdf.Rect(54, 170, 558, 310), fill=(0.85, 0.85, 0.85))  # CVPR-style teaser
    for x, label in ((94, "Instant NGP"), (214, "Gaussian Splatting"), (364, "Ours"), (454, "Ground Truth")):
        page.insert_text((x, 300), label, fontsize=8)
    page.insert_text((82, 330), "Figure 1: Our method renders sharper novel views at the same training budget.", fontsize=9)
    page.insert_text((54, 370), "Abstract", fontsize=12)
    page.insert_text((54, 390), "We propose sparse gradient routing, which trains 3x faster than Instant NGP.", fontsize=9)
    page.insert_text((54, 430), "1 Introduction", fontsize=12)
    body = [
        "Recent radiance field methods such as Instant NGP and Gaussian Splatting trade memory for speed.",
        "We measure error against the ground truth images and follow the setup of Alice Zhang.",
    ] + [f"The sparse router reduces training cost by {40 + i} percent in setting {i}." for i in range(20)]
    for i, line in enumerate(body):
        page.insert_text((54, 450 + 12 * i), line, fontsize=9)
    doc.save(path)
    doc.close()


def test_teaser_labels_are_not_scrubbed_as_author_names(tmp_path: Path) -> None:
    _build_pdf(tmp_path / "draft.pdf")
    bp = blind_paper(blind_pdf_file(tmp_path / "draft.pdf"), "Paper_01", max_body_chars=70000, strict=True)
    assert "methods such as Instant NGP and Gaussian Splatting trade memory" in bp.blind_text
    assert "error against the ground truth images" in bp.blind_text
    assert "faster than Instant NGP." in bp.blind_text
    assert "Alice Zhang" not in bp.blind_text
    assert "follow the setup of [AUTHOR]." in bp.blind_text
