"""write_catalog keeps presets the build has no source for."""

from __future__ import annotations

import gzip
import importlib.util
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "build_preset_catalog", REPO_ROOT / "scripts" / "build_preset_catalog.py"
)
catalog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(catalog)


def _paper(prefix: str) -> dict:
    return {"id": f"{prefix}_p1", "title": f"{prefix} paper", "tier": "poster"}


def test_write_catalog_keeps_presets_it_did_not_rebuild(tmp_path, monkeypatch) -> None:
    output = tmp_path / "presets"
    output.mkdir()
    for name in ("iclr_2025.json.gz", "miccai_2025.json.gz"):
        (output / name).write_bytes(gzip.compress(b"[]", mtime=0))
    manifest = {
        "version": "1.0",
        "generated_at": "2026-01-01T00:00:00+00:00",
        "total_conferences": 2,
        "total_papers": 2,
        "presets": [
            {"key": "iclr_2025", "venue": "ICLR", "slug": "iclr", "year": 2025, "domain": "AI",
             "count": 1, "direct_pdf_count": 0, "tiers": {"poster": 1}, "source": "paperlist",
             "filename": "iclr_2025.json.gz", "size_bytes": 20, "sha256": "0" * 64},
            {"key": "miccai_2025", "venue": "MICCAI", "slug": "miccai", "year": 2025, "domain": "Medical",
             "count": 1, "direct_pdf_count": 0, "tiers": {"poster": 1}, "source": "paperlist",
             "filename": "miccai_2025.json.gz", "size_bytes": 20, "sha256": "1" * 64},
        ],
    }
    (output / "manifest.json").write_text(json.dumps(manifest))

    monkeypatch.setattr(catalog, "OUTPUT", output)
    catalog.write_catalog([("ICLR", "iclr", 2025, "AI", "paperlist", [_paper("iclr")])])

    assert (output / "miccai_2025.json.gz").exists(), "an unrebuilt preset was deleted"
    written = json.loads((output / "manifest.json").read_text())
    assert [p["key"] for p in written["presets"]] == ["iclr_2025", "miccai_2025"]
    assert written["total_conferences"] == 2


def test_repository_presets_have_no_orphans() -> None:
    manifest = json.loads((REPO_ROOT / "data" / "presets" / "manifest.json").read_text())
    files = {p.name for p in (REPO_ROOT / "data" / "presets").glob("*.json.gz")}
    listed = {p["filename"] for p in manifest["presets"]}
    assert files - listed == set()
