"""Preset award tags must match the official award pages of each conference."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

PRESETS = Path(__file__).resolve().parents[1] / "data" / "presets"

# (award_name, orig_tier) per record, from the official award pages:
# ICCV 2025: https://tc.computer.org/tcpami/awards/iccv-paper-awards/
# ECCV 2024: https://eccv.ecva.net/Conferences/2024/Awards
# ACL 2024: https://2024.aclweb.org/program/best_papers/
# EMNLP 2024: https://2024.emnlp.org/program/best_papers/
# ICML 2024: https://icml.cc/virtual/2024/awards_detail
# NeurIPS 2024: https://blog.neurips.cc/2024/12/10/announcing-the-neurips-2024-best-paper-awards/
# CVPR 2024: https://cvpr.thecvf.com/Conferences/2024/News/Awards
AWARDS = {
    "iccv_2025": {
        "ICCV2025_390": ("Best Paper", "poster"),
        "ICCV2025_2675": ("Best Student Paper", "poster"),
        "ICCV2025_973": ("Best Paper Honorable Mention", "poster"),
        "ICCV2025_141": ("Best Paper Honorable Mention", "poster"),
    },
    "eccv_2024": {
        "ECCV2024_146": ("Best Paper", "oral"),
        "ECCV2024_2371": ("Best Paper Honorable Mention", "oral"),
        "ECCV2024_2331": ("Best Paper Honorable Mention", "oral"),
    },
    "acl_2024": {
        **{f"ACL2024_2024.acl-long.{n}": ("Best Paper", "main") for n in (787, 788, 800, 815, 831, 834, 845)},
        **{f"ACL2024_2024.acl-long.{n}": ("Best Social Impact Paper", "main") for n in (773, 777, 862)},
        **{f"ACL2024_2024.acl-long.{n}": ("Best Resource Paper", "main") for n in (799, 840, 850)},
    },
    "emnlp_2024": {
        **{f"EMNLP2024_2024.emnlp-main.{n}": ("Best Paper", "main") for n in (142, 300, 570, 573, 721)},
        **{f"EMNLP2024_2024.emnlp-main.{n}": ("Resource Paper Award", "main") for n in (210, 277)},
        **{f"EMNLP2024_2024.emnlp-main.{n}": ("Social Impact Paper Award", "main") for n in (243, 1002, 1188)},
    },
    "icml_2024": {
        "ICML2024_FPnUhsQJ5B": ("Best Paper", "oral"),
        "ICML2024_iLCZtl7FTa": ("Best Paper", "oral"),
        "ICML2024_LRkJwPIDuE": ("Best Paper", "oral"),
    },
    "neurips_2024": {
        "NEURIPS2024_bg6fVPVs3s": ("Best Paper Runner-Up", "oral"),
    },
    "cvpr_2024": {
        "CVPR2024_31806": ("Best Paper Honorable Mention", "poster"),
        "CVPR2024_30256": ("Best Paper Honorable Mention", "poster"),
        "CVPR2024_29873": ("Best Student Paper", "poster"),
        "CVPR2024_30076": ("Best Student Paper", "poster"),
        **{f"CVPR2024_{n}": ("Best Student Paper Honorable Mention", "poster") for n in (29277, 30684, 31217, 30580)},
    },
}


def test_official_award_papers_are_tagged_award() -> None:
    wrong = []
    for key, expected in AWARDS.items():
        with gzip.open(PRESETS / f"{key}.json.gz", "rt", encoding="utf-8") as stream:
            records = {r["id"]: r for r in json.load(stream)}
        for paper_id, (award_name, orig_tier) in expected.items():
            record = records[paper_id]
            got = (record["tier"], record.get("award_name"), record.get("orig_tier"))
            if got != ("award", award_name, orig_tier):
                wrong.append((paper_id, got))
    assert wrong == []
