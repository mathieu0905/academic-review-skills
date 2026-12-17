"""DAC, DATE, ACL, CHI, CCS and MICRO are ordinary terms unless a year follows, and only a real Keywords line is dropped.

"An 8-bit DAC" and "the ACL table" stay in the blind text and the montages. "DAC '24" and "ACL 2023" are still
redacted, and so is a "Keywords:" line, but a wrapped sentence whose second line starts with "keywords" stays.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pymupdf
import pytest
from PIL import Image

from p_accept.blind import RawPaper, audit_blinding, blind_paper, render_blind_page_montages

PROSE = [
    "Each crossbar column feeds an 8-bit DAC and the DAC settling time dominates latency.",
    "The ACL table caps rule lookups at 4K entries, and process terms follow CCS semantics.",
    "The CHI column and the DATE column are dropped, and we report MICRO F1 on every split.",
    "We filter the corpus by matching",
    "keywords against 1.2M documents, which removes 31% of noisy samples.",
]


def _blind(lines: list[str]) -> str:
    raw = "\n".join(
        ["Sparse Routing for Crossbars", "", "Abstract", "We propose a router.", "", "1 Introduction", *lines]
        + [f"We evaluate the router on benchmark {i}." for i in range(40)]
    )
    bp = blind_paper(RawPaper("p", "Sparse Routing for Crossbars", raw), "Paper_01", max_body_chars=70000, strict=True)
    return bp.blind_text


def test_ambiguous_acronyms_and_keywords_prose_are_kept() -> None:
    text = _blind(PROSE)
    for line in PROSE:
        assert line in text
    passed, findings = audit_blinding("\n".join(PROSE))
    assert passed, findings


@pytest.mark.parametrize(
    ("line", "leak"),
    [
        ("This extends our DAC '24 paper on crossbar routing.", "DAC"),
        ("This extends our ACL 2023 paper on crossbar routing.", "ACL"),
        ("This extends our CHI’25 paper on crossbar routing.", "CHI"),
        ("This extends our MICRO-2024 paper on crossbar routing.", "MICRO"),
        ("Keywords: crossbar arrays, sparse routing, in-memory computing", "crossbar arrays"),
        ("KEYWORDS", "KEYWORDS"),
        ("Keywords—crossbar arrays, sparse routing", "crossbar arrays"),
    ],
)
def test_venue_with_year_and_keywords_line_are_still_removed(line: str, leak: str) -> None:
    assert leak not in _blind([line])
    if "Keywords" not in line and "KEYWORDS" not in line:
        assert not audit_blinding(line)[0]


def test_ambiguous_acronyms_and_keywords_prose_are_not_masked_in_montage(tmp_path: Path) -> None:
    pdf_path = tmp_path / "draft.pdf"
    doc = pymupdf.open()
    doc.new_page(width=612, height=792).insert_text((72, 90), "Sparse Routing for Crossbars", fontsize=16)
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 200), "Each column feeds an 8-bit DAC and the ACL table caps lookups.", fontsize=11)
    page.insert_text((72, 300), "We filter the corpus by matching\nkeywords against 1.2M documents.", fontsize=11)
    page.insert_text((72, 400), "This extends our DAC '24 paper.", fontsize=11)
    doc.save(pdf_path)
    doc.close()

    with pymupdf.open(pdf_path) as d:
        words = {(w[4], round(w[1])): pymupdf.Rect(w[:4]) for w in d[1].get_text("words")}
    montages = render_blind_page_montages(pdf_path, tmp_path / "m", max_montages=1)
    arr = np.asarray(Image.open(montages[0]).convert("L"))  # one tile: page 1
    sx, sy = arr.shape[1] / 612.0, arr.shape[0] / 792.0

    def ink(word: str, near_y: float) -> int:
        r = next(r for (t, y), r in words.items() if t == word and abs(y - near_y) < 20)
        return int((arr[int(r.y0 * sy) : int(r.y1 * sy), int(r.x0 * sx) : int(r.x1 * sx)] < 128).sum())

    assert ink("DAC", 200) > 0
    assert ink("ACL", 200) > 0
    assert ink("keywords", 313) > 0
    assert ink("DAC", 400) == 0
