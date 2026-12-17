"""openalex_works reads every OpenAlex result page, not only the first 400 works."""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "build_preset_catalog", REPO_ROOT / "scripts" / "build_preset_catalog.py"
)
catalog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(catalog)


def test_openalex_works_reads_all_pages(monkeypatch) -> None:
    sizes = [200, 200, 200, 37]
    pages = []

    def fake_get_json(url, *, params=None):
        pages.append(params["page"])
        size = sizes[params["page"] - 1]
        return {"meta": {"count": sum(sizes)}, "results": [{"id": f"W{params['page']}-{i}"} for i in range(size)]}

    monkeypatch.setattr(catalog, "get_json", fake_get_json)
    works = list(catalog.openalex_works("S1", 2025))
    assert len(works) == 637
    assert pages == [1, 2, 3, 4]
