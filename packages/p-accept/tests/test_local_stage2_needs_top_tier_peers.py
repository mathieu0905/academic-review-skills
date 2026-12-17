"""A local Stage 2 folder whose sidecar lists only poster/main peers is not scored as a top-tier basket."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from p_accept import cli
from p_accept import oral as oral_mod
from p_accept import presets
from p_accept.blind import RawPaper
from p_accept.presets import _PEER_SIDECAR

CAND = RawPaper(
    paper_id="cand",
    title="A Study of Reasoning in Language Models",
    abstract="We study large language models, attention, training dynamics and reasoning benchmarks.",
    raw_text="A Study of Reasoning in Language Models. " * 20,
)


def _catalog(venue: str, year: int, tier: str, n: int) -> list[dict]:
    preset = presets.resolve_preset(venue, ref_year=year)
    return [p for p in presets.load_preset_papers(preset) if p.get("tier") == tier][:n]


@pytest.fixture(autouse=True)
def fakes(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_blind(path: Path, venue: str = "", label: str = "oral", **kwargs):
        meta = json.loads((path.parent / _PEER_SIDECAR).read_text(encoding="utf-8"))[path.name]
        body = f"{meta['title']}. Large language models, attention and reasoning benchmarks. " * 20
        return RawPaper(paper_id=path.stem, title=meta["title"], abstract=body[:600], raw_text=body, source_path=str(path), label=label)

    def _no_download(*args, **kwargs):
        raise AssertionError("local Stage 2 must not download")

    monkeypatch.setattr(oral_mod, "blind_pdf_file", _fake_blind)
    monkeypatch.setattr(oral_mod, "download_preset_peers", _no_download)
    monkeypatch.setattr(oral_mod, "is_valid_pdf", lambda b, min_pages=1: True)


def _local_folder(directory: Path, venue: str, year: int, records: list[dict]) -> Path:
    directory.mkdir(parents=True)
    prov = {}
    for rec in records:
        name = f"{str(rec['id']).replace('/', '_')}.pdf"
        (directory / name).write_bytes(f"%PDF-1.4\n%{rec['id']}\n".encode())
        prov[name] = {"paper_id": rec["id"], "title": rec["title"], "tier": rec["tier"], "venue": venue, "year": year}
    (directory / _PEER_SIDECAR).write_text(json.dumps(prov), encoding="utf-8")
    return directory


@pytest.mark.parametrize("venue,year,tier", [("ICLR", 2025, "poster"), ("AAAI", 2025, "main")])
def test_poster_or_main_only_folder_gives_empty_pool(tmp_path: Path, venue: str, year: int, tier: str) -> None:
    folder = _local_folder(tmp_path / "oral", venue, year, _catalog(venue, year, tier, 12))
    pool, _ = oral_mod.oral_references(CAND, [], venue, year, directory=folder, fetch=False, k=10, award_quota=3)
    assert pool.valid_refs == []


def test_award_peers_still_topped_up_with_posters(tmp_path: Path) -> None:
    records = _catalog("ICLR", 2025, "award", 3) + _catalog("ICLR", 2025, "poster", 12)
    folder = _local_folder(tmp_path / "oral", "ICLR", 2025, records)
    pool, _ = oral_mod.oral_references(CAND, [], "ICLR", 2025, directory=folder, fetch=False, k=10, award_quota=3)
    assert Counter(r.label for r in pool.valid_refs) == {"award": 3, "poster": 7}


def test_cli_reports_stage2_unavailable_for_poster_only_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_ranking(**kwargs):
        raise AssertionError("Stage 2 ranked a basket without top-tier peers")

    monkeypatch.setattr(cli, "_run_blind_cohort_pipeline", _no_ranking)
    folder = _local_folder(tmp_path / "oral", "ICLR", 2025, _catalog("ICLR", 2025, "poster", 12))
    args = SimpleNamespace(
        venue="ICLR", oral_k=10, oral_awards=3, oral_refs_dir=str(folder), refs_dir=None, no_oral=False, permutations=1, seed=0
    )
    result = cli._run_stage2_oral_cohort(
        args=args,
        cand=CAND,
        cand_path=tmp_path / "cand.pdf",
        stage1_refs=[],
        refs_dir=tmp_path / "refs",
        prior_yr=2025,
        cal_pred={"positioning": {"tier_key": "accept", "label": "Accept"}, "p_accept": 0.8},
        models_to_run=["claude"],
        use_v2=True,
        prompt_ver="v2",
        max_chars=1000,
        use_vision=False,
        use_indep=False,
        use_pairwise=False,
        use_bidir=False,
        workers=1,
        ckpt=None,
    )
    assert result["status"] == "unavailable"
    assert result["n_valid"] == 0
