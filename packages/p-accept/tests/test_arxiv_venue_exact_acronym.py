"""The arXiv venue check does not verify a sibling venue (ASP-DAC, AISTATS, IJCAI, PAKDD) or a Findings paper."""

from __future__ import annotations

import io
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

import pytest

from p_accept import presets
from p_accept.fetchers import datasets


@pytest.mark.parametrize(
    "venue,comment",
    [
        ("DAC", "Accepted at DAC 2025"),
        ("DAC", "Accepted to the 62nd ACM/IEEE Design Automation Conference (DAC 2025)"),
        ("ACL", "ACL 2025 main conference"),
        ("ACL", "Accepted to ACL-IJCNLP 2021"),
        ("AAAI", "AAAI-25"),
        ("AAAI", "Proceedings of the AAAI Conference on Artificial Intelligence"),
        ("KDD", "Accepted by KDD 2025"),
        ("KDD", "To appear in the ACM SIGKDD Conference on Knowledge Discovery and Data Mining"),
        ("NeurIPS", "NeurIPS 2024 camera-ready"),
        ("NeurIPS", "Accepted at NIPS 2017"),
    ],
)
def test_own_venue_still_verified(venue: str, comment: str) -> None:
    assert presets._arxiv_venue_confirmation(comment, "", venue) is True


@pytest.mark.parametrize(
    "venue,comment",
    [
        ("DAC", "Accepted by ASP-DAC 2025"),
        ("DAC", "Accepted to the 30th Asia and South Pacific Design Automation Conference (ASP-DAC 2025)"),
        ("AAAI", "Accepted at AISTATS 2025 (International Conference on Artificial Intelligence and Statistics)"),
        ("AAAI", "International Joint Conference on Artificial Intelligence (IJCAI 2024)"),
        ("KDD", "Pacific-Asia Conference on Knowledge Discovery and Data Mining (PAKDD 2025)"),
    ],
)
def test_sibling_venue_is_not_verified(venue: str, comment: str) -> None:
    assert presets._arxiv_venue_confirmation(comment, "", venue) is False


@pytest.mark.parametrize(
    "comment",
    [
        "Findings of ACL 2025",
        "ACL 2025 Findings",
        "Accepted to Findings of the Association for Computational Linguistics: ACL 2025",
    ],
)
def test_findings_paper_is_excluded(comment: str) -> None:
    assert presets._arxiv_venue_confirmation(comment, "", "ACL") is None


def _feed(entries: list[tuple[str, str, str]]) -> bytes:
    xml = ['<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">']
    for arxiv_id, title, comment in entries:
        xml.append(
            f"<entry><id>http://arxiv.org/abs/{arxiv_id}v1</id><title>{escape(title)}</title>"
            "<published>2025-01-10T00:00:00Z</published><updated>2025-01-10T00:00:00Z</updated>"
            f"<arxiv:comment>{escape(comment)}</arxiv:comment></entry>"
        )
    return ("".join(xml) + "</feed>").encode()


@pytest.mark.parametrize(
    "venue,entries,expected",
    [
        (
            "DAC",
            [("2501.00001", "A Placement Engine for Chiplets", "Accepted by ASP-DAC 2025"),
             ("2501.00002", "An RTL Bug Localizer", "Accepted at DAC 2025")],
            {"An RTL Bug Localizer": "arxiv_venue_verified", "A Placement Engine for Chiplets": "arxiv_preprint"},
        ),
        (
            "ACL",
            [("2501.00003", "Probing Multilingual Factual Recall", "Findings of ACL 2025"),
             ("2501.00004", "Long-Form QA Evaluation", "ACL 2025 main conference")],
            {"Long-Form QA Evaluation": "arxiv_venue_verified"},
        ),
    ],
)
def test_arxiv_fallback_provenance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, venue: str, entries: list, expected: dict[str, str]
) -> None:
    saved: dict[str, str] = {}

    def _fake_save(dest, source, provenance, timeout=30):
        saved[source["title"]] = source["provenance"]
        return True

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=25: io.BytesIO(_feed(entries)))
    monkeypatch.setattr(datasets, "_save_sourced_pdf", _fake_save)
    datasets.fetch_arxiv_references(venue, 2025, tmp_path, count=10)
    assert saved == expected
