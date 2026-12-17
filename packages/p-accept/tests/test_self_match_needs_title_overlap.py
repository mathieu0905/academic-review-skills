"""Stage 2 drops a catalog peer as "the candidate" only when its title covers most of the candidate's heading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from p_accept import oral as oral_mod
from p_accept.blind import RawPaper
from p_accept.presets import _PEER_SIDECAR

NWM_ABSTRACT = (
    "Navigation world models predict future egocentric observations conditioned on actions. We scale navigation "
    "world models with a conditional diffusion transformer trained on city-scale robot trajectories and use them for planning."
)
DIFF_ABSTRACT = (
    "Differential attention subtracts two softmax attention maps to cancel attention noise, which reduces "
    "hallucination and attention sinks in long-context retrieval with large language models."
)


def _cand(title: str, heading: str, abstract: str) -> RawPaper:
    text = f"{heading}\nAnonymous Authors\nAbstract\n{abstract}\n1 Introduction\n" + "Body text. " * 200
    return RawPaper(paper_id="cand", title=title, abstract=abstract, raw_text=text)


def _peer_titles(candidate: RawPaper, venue: str, tiers: frozenset[str]) -> list[str]:
    _, matches, _ = oral_mod.search_oral_peers(
        candidate, venue, ref_year=2025, top_k=10, allow_spotlight_fallback=False, min_required=1, allowed_tiers=tiers
    )
    return [p["title"] for p in matches]


@pytest.mark.parametrize(
    "venue,tiers,peer,candidate",
    [
        (
            "CVPR",
            oral_mod.AWARD_TIERS,
            "Navigation World Models",
            _cand(
                "Scaling Navigation World Models to City-Scale Embodied Planning",
                "Scaling Navigation World Models to City-Scale Embodied Planning",
                NWM_ABSTRACT,
            ),
        ),
        (
            "ICLR",
            oral_mod.ORAL_ONLY_TIERS,
            "Differential Transformer",
            _cand(
                "Differential Transformer Attention for Long-Context Retrieval",
                "Differential Transformer Attention for Long-Context Retrieval",
                DIFF_ABSTRACT,
            ),
        ),
    ],
)
def test_short_peer_title_inside_longer_candidate_title_is_kept(
    venue: str, tiers: frozenset[str], peer: str, candidate: RawPaper
) -> None:
    assert peer in _peer_titles(candidate, venue, tiers)


@pytest.mark.parametrize(
    "venue,tiers,peer,candidate",
    [
        # The candidate is the catalog paper; its extracted title broke on the hyphenated heading.
        (
            "ICLR",
            oral_mod.ORAL_ONLY_TIERS,
            "Differential Transformer",
            _cand("Differential Trans- former", "Differential Trans-\nformer", DIFF_ABSTRACT),
        ),
        # No usable title at all.
        ("ICLR", oral_mod.ORAL_ONLY_TIERS, "Differential Transformer", _cand("", "Differential Trans-\nformer", DIFF_ABSTRACT)),
        # The same paper with a short subtitle.
        (
            "CVPR",
            oral_mod.AWARD_TIERS,
            "Navigation World Models",
            _cand(
                "Navigation World Models (Extended Version)",
                "Navigation World Models\n(Extended Version)",
                NWM_ABSTRACT,
            ),
        ),
    ],
)
def test_candidate_own_catalog_entry_is_still_dropped(
    venue: str, tiers: frozenset[str], peer: str, candidate: RawPaper
) -> None:
    assert peer not in _peer_titles(candidate, venue, tiers)


@pytest.fixture
def fake_downloads(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_download(preset, matches, k, cache_dir, **kwargs):
        cache_dir = Path(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        sidecar = cache_dir / _PEER_SIDECAR
        prov = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
        paths = []
        for m in sorted(matches, key=lambda p: p.get("similarity", 0), reverse=True)[:k]:
            path = cache_dir / f"{str(m['id']).replace('/', '_')}.pdf"
            path.write_bytes(f"%PDF-1.4\n%{m['id']}\n".encode())
            paths.append(path)
            prov[path.name] = {
                "paper_id": m["id"],
                "title": m["title"],
                "tier": m["tier"],
                "venue": preset["venue"],
                "year": preset["year"],
            }
        sidecar.write_text(json.dumps(prov), encoding="utf-8")
        return {"pdf_paths": paths}

    def _fake_blind(path: Path, venue: str = "", label: str = "oral", **kwargs):
        meta = json.loads((path.parent / _PEER_SIDECAR).read_text(encoding="utf-8"))[path.name]
        body = f"{meta['title']}\nAbstract\n" + f"{NWM_ABSTRACT} " * 10
        return RawPaper(paper_id=path.stem, title=meta["title"], abstract=body[:600], raw_text=body, source_path=str(path), label=label)

    monkeypatch.setattr(oral_mod, "download_preset_peers", _fake_download)
    monkeypatch.setattr(oral_mod, "blind_pdf_file", _fake_blind)
    monkeypatch.setattr(oral_mod, "is_valid_pdf", lambda b, min_pages=1: True)


def test_basket_keeps_award_peer_named_inside_candidate_title(fake_downloads: None, tmp_path: Path) -> None:
    candidate = _cand(
        "Scaling Navigation World Models to City-Scale Embodied Planning",
        "Scaling Navigation World Models to City-Scale Embodied Planning",
        NWM_ABSTRACT,
    )
    pool, _ = oral_mod.oral_references(candidate, [], "CVPR", 2025, directory=tmp_path / "oral", fetch=True, k=10, award_quota=3)
    assert "Navigation World Models" in [r.title for r in pool.valid_refs if r.label == "award"]
