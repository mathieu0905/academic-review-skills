"""A --venue alias gets its venue's acceptance rate and noise, and an unconfigured venue warns about the 0.25 default."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from p_accept import cli
from p_accept.blind import RawPaper

UNCONFIGURED = "TOYCONF"  # a venue name that configs/venues.yaml will never list


@pytest.mark.parametrize("alias", ["NIPS", "nips", "  NIPS  "])
def test_alias_gets_canonical_venue_params(alias: str) -> None:
    params = cli.lookup_venue_params(alias, year=2026)
    assert params == cli.lookup_venue_params("NeurIPS", year=2026)
    assert params != (0.25, None, None)


class _Stop(Exception):
    pass


def _venue_params(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, extra: list[str]) -> tuple:
    """Run `evaluate` up to the venue lookup and return what it resolved."""
    seen: list[tuple] = []
    real = cli.lookup_venue_params

    def _spy(*args, **kwargs):
        seen.append(real(*args, **kwargs))
        raise _Stop

    refs = [RawPaper(paper_id=f"peer_{i}", title=f"Peer {i}", raw_text="Abstract\nPeer text.") for i in range(10)]
    monkeypatch.setattr(cli, "lookup_venue_params", _spy)
    monkeypatch.setattr(
        cli, "_load_stage1_pool", lambda *a, **k: SimpleNamespace(valid_refs=refs, peer_audits=[], low_relevance=False, issues=[])
    )
    monkeypatch.setattr(cli, "enrich_peer_tiers_from_presets", lambda *a, **k: None)
    cand = tmp_path / "cand.md"
    cand.write_text("# Sparse Attention Kernels\n\nWe study sparse attention kernels.\n", encoding="utf-8")
    with pytest.raises(_Stop):
        cli.main(["evaluate", "--candidate", str(cand), "--refs-dir", str(tmp_path), "--year", "2026",
                  "--model", "codex:gpt-6.2-sol", "--no-cache", "--no-pdf", "--no-oral", "--workers", "1", *extra])
    return seen[0]


def test_evaluate_with_nips_uses_neurips_params(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    neurips = cli.lookup_venue_params("NeurIPS", year=2026)
    assert _venue_params(tmp_path, monkeypatch, ["--venue", "NIPS"]) == neurips


def test_unconfigured_venue_warns_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    assert _venue_params(tmp_path, monkeypatch, ["--venue", UNCONFIGURED]) == (0.25, None, None)
    warnings = [line for line in capsys.readouterr().err.splitlines() if "venues.yaml" in line]
    assert len(warnings) == 1
    assert UNCONFIGURED in warnings[0] and "0.25" in warnings[0] and "--accept-rate" in warnings[0]


@pytest.mark.parametrize("extra", [["--venue", UNCONFIGURED, "--accept-rate", "0.3"], ["--venue", "NIPS"], ["--venue", "ICLR"]])
def test_no_warning_with_accept_rate_or_configured_venue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, extra: list[str]
) -> None:
    _venue_params(tmp_path, monkeypatch, extra)
    assert "venues.yaml" not in capsys.readouterr().err
