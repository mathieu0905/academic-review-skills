"""Preset venues with an official acceptance rate must not fall back to pi = 0.25."""

from __future__ import annotations

from p_accept.cli import lookup_venue_params

BY_YEAR = {
    ("COLM", 2025): 0.320,
    ("ECCV", 2024): 0.278,
    ("EMNLP", 2024): 0.208,
    ("EMNLP", 2025): 0.269,
    ("EMNLP", 2026): 0.190,
    ("ICCV", 2025): 0.240,
}
DEFAULTS = {"COLM": 0.320, "ECCV": 0.278, "EMNLP": 0.190, "ICCV": 0.240}


def test_preset_venues_resolve_official_accept_rates() -> None:
    assert {key: lookup_venue_params(*key)[0] for key in BY_YEAR} == BY_YEAR
    # A later target year uses the venue default, with no noise or reviewer-count overrides.
    assert {venue: lookup_venue_params(venue, year=2027) for venue in DEFAULTS} == {
        venue: (rate, None, None) for venue, rate in DEFAULTS.items()
    }
