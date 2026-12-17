"""URLs that wrap after "/" or "-", schemeless github.io pages and {a,b}@domain emails are redacted.

They must be removed from the blind text, flagged by the leakage audit and masked in page montages.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pymupdf
import pytest
from PIL import Image

from p_accept.blind import RawPaper, audit_blinding, blind_paper, render_blind_page_montages


def _blind_body(sentence: str) -> str:
    raw = "\n".join(
        ["Sparse Gradient Routing", "", "Abstract", "We propose a router.", "", "1 Introduction", sentence]
        + [f"We evaluate the router on benchmark {i}." for i in range(40)]
    )
    bp = blind_paper(RawPaper("p", "Sparse Gradient Routing", raw), "Paper_01", max_body_chars=70000, strict=True)
    return bp.blind_text


@pytest.mark.parametrize(
    "sentence",
    [
        "Code is available at https://github.com/\nalicezhang-stanford/sparse-routing for reproduction.",
        "Code is available at https://github.com/alicezhang-stanford/\nsparse-routing for reproduction.",
        "Code is available at https://github.com/alicezhang-\nstanford/sparse-routing for reproduction.",
        "Code is available at https://\nalicezhang-stanford.github.io/sparse-routing for reproduction.",
    ],
    ids=["after-host", "after-user", "after-hyphen", "after-scheme"],
)
def test_wrapped_url_path_is_redacted(sentence: str) -> None:
    text = _blind_body(sentence)
    assert "alicezhang" not in text
    assert "sparse-routing" not in text
    assert "for reproduction." in text


@pytest.mark.parametrize(
    ("sentence", "leak"),
    [
        ("Videos are on our project page alicezhang.github.io/sgr and in the supplement.", "alicezhang.github.io"),
        ("Data requests go to {alice,bob}@cs.stanford.edu within a week.", "{alice,bob}"),
    ],
    ids=["github-io", "brace-email"],
)
def test_github_io_page_and_brace_email_are_redacted_and_audited(sentence: str, leak: str) -> None:
    text = _blind_body(sentence)
    assert leak not in text
    assert "cs.stanford.edu" not in text
    assert sentence.split(" ")[0] in text
    assert sentence.rsplit(" ", 2)[-1] in text
    passed, findings = audit_blinding(f"# [Paper_01]\n## Main Body\n{sentence}")
    assert not passed and findings


def test_wrapped_url_github_io_and_brace_email_are_masked_in_montage(tmp_path: Path) -> None:
    pdf_path = tmp_path / "draft.pdf"
    doc = pymupdf.open()
    doc.new_page(width=612, height=792).insert_text((72, 90), "Sparse Gradient Routing", fontsize=16)
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 200), "Code is available at https://github.com/\nalicezhang-stanford/sparse-routing today.", fontsize=11)
    page.insert_text((72, 300), "Our project page alicezhang.github.io/sgr has videos.", fontsize=11)
    page.insert_text((72, 400), "Write to {alice,bob}@cs.stanford.edu for data.", fontsize=11)
    doc.save(pdf_path)
    doc.close()

    with pymupdf.open(pdf_path) as d:
        words = {w[4]: pymupdf.Rect(w[:4]) for w in d[1].get_text("words")}
    montages = render_blind_page_montages(pdf_path, tmp_path / "m", max_montages=1)
    arr = np.asarray(Image.open(montages[0]).convert("L"))  # one tile: page 1
    sx, sy = arr.shape[1] / 612.0, arr.shape[0] / 792.0

    def ink(r: pymupdf.Rect) -> int:
        return int((arr[int(r.y0 * sy) : int(r.y1 * sy), int(r.x0 * sx) : int(r.x1 * sx)] < 128).sum())

    for leak in ("alicezhang-stanford/sparse-routing", "alicezhang.github.io/sgr", "{alice,bob}@cs.stanford.edu"):
        assert ink(words[leak]) == 0, leak
    for kept in ("today.", "videos.", "data."):
        assert ink(words[kept]) > 0, kept
