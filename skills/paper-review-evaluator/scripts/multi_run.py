#!/usr/bin/env python3
"""Orchestration helper for multi-paper evaluation runs.

Supports initializing isolated `per_target/<target_id>/` workspaces for
concurrent multi-target reviews and aggregating completed sub-runs into a
cross-target coordinator dashboard with automated pool-overlap auditing.

Subcommands:
  init       Create isolated per-target directory trees and targets_manifest.json.
  aggregate  Validate frozen sub-runs, run pool-overlap audit, and emit SUMMARY_REPORT.md.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def slugify(name: str) -> str:
    stem = Path(name).stem
    slug = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_").lower()
    return slug[:48] or "target"


def cmd_init(args: argparse.Namespace) -> None:
    run_dir = Path(args.run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    per_target_root = run_dir / "per_target"
    per_target_root.mkdir(parents=True, exist_ok=True)

    raw_targets: list[str] = []
    for item in args.targets:
        for part in item.split(","):
            part = part.strip()
            if part:
                raw_targets.append(part)

    if not raw_targets:
        raise SystemExit("Provide at least one target PDF/text path or identifier via --targets.")

    manifest_entries: list[dict[str, Any]] = []
    used_ids: set[str] = set()

    for idx, raw in enumerate(raw_targets, 1):
        src_path = Path(raw).expanduser()
        base_id = slugify(raw)
        target_id = base_id
        suffix = 2
        while target_id in used_ids:
            target_id = f"{base_id}_{suffix}"
            suffix += 1
        used_ids.add(target_id)

        t_dir = per_target_root / target_id
        for sub in ("sources", "blind/texts", "blind/orders", "sealed", "reviews", "analysis", "judgments"):
            (t_dir / sub).mkdir(parents=True, exist_ok=True)

        linked_source = ""
        source_stem = ""
        if src_path.exists() and src_path.is_file():
            resolved = src_path.resolve()
            if resolved.suffix.lower() == ".pdf":
                dest = t_dir / "sources" / resolved.name
                if not dest.exists():
                    dest.symlink_to(resolved)
                linked_source = str(dest)
                source_stem = resolved.stem.replace(".", "_").replace(" ", "_")
            else:
                txt_dir = t_dir / "analysis" / "text"
                txt_dir.mkdir(parents=True, exist_ok=True)
                dest = txt_dir / resolved.name
                if not dest.exists():
                    dest.symlink_to(resolved)
                linked_source = str(dest)
                source_stem = resolved.stem

        entry = {
            "index": idx,
            "target_id": target_id,
            "input": raw,
            "resolved_source": str(src_path.resolve()) if src_path.exists() else "",
            "linked_source": linked_source,
            "source_stem": source_stem or target_id,
            "sub_run_dir": str(t_dir),
        }
        manifest_entries.append(entry)

        run_md = t_dir / "run.md"
        if not run_md.exists():
            run_md.write_text(
                f"# Target Sub-Run: {target_id}\n\n"
                f"- Created UTC: `{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}`\n"
                f"- Input: `{raw}`\n"
                f"- Linked Source: `{linked_source or 'pending'}`\n"
                f"- Pool: *(assembled independently for this target)*\n",
                encoding="utf-8",
            )

    manifest = {
        "mode": "multi_target_local_review",
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "run_dir": str(run_dir),
        "target_count": len(manifest_entries),
        "targets": manifest_entries,
    }
    out_path = run_dir / "targets_manifest.json"
    out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Initialized {len(manifest_entries)} isolated target workspaces under {per_target_root}")


def load_json_if_exists(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_aggregate(args: argparse.Namespace) -> None:
    run_dir = Path(args.run_dir).resolve()
    per_target_root = run_dir / "per_target"
    if not per_target_root.is_dir():
        raise SystemExit(f"per_target/ directory not found in {run_dir}")

    target_dirs = sorted(p for p in per_target_root.iterdir() if p.is_dir())
    if not target_dirs:
        raise SystemExit(f"No target subdirectories found under {per_target_root}")

    rows: list[dict[str, Any]] = []
    peer_appearances: dict[str, list[str]] = defaultdict(list)

    for t_dir in target_dirs:
        target_id = t_dir.name
        frozen = load_json_if_exists(t_dir / "analysis" / "precalibration_scores.json")
        sealed = load_json_if_exists(t_dir / "sealed" / "blind_map.private.json")
        calibrated = load_json_if_exists(t_dir / "analysis" / "calibrated_scores.json")

        if not frozen or not sealed:
            rows.append(
                {
                    "target_id": target_id,
                    "status": "incomplete",
                    "freeze_sha256": frozen.get("freeze_sha256", "")[:12] if frozen else "",
                    "blind_rank": "-",
                    "pool_size": 0,
                    "blind_total": None,
                    "calibrated_total": None,
                    "delta": None,
                    "tier": "-",
                    "kendall_tau": None,
                    "leakage_peers": 0,
                    "top_concern": "Missing precalibration_scores.json or sealed map",
                }
            )
            continue

        entries = sealed.get("entries", [])
        target_aliases = {e["alias"] for e in entries if e.get("is_target")}
        for e in entries:
            if not e.get("is_target"):
                peer_appearances[e.get("source_stem", e["alias"])].append(target_id)

        consensus = frozen.get("consensus", [])
        pool_size = len(consensus)
        leakage_peers = sum(1 for c in consensus if c.get("parametric_leakage_risk"))
        mean_tau = (frozen.get("inter_reviewer_kendall_tau") or {}).get("mean")

        target_cons = next((c for c in consensus if c["alias"] in target_aliases), None)
        if not target_cons:
            rows.append(
                {
                    "target_id": target_id,
                    "status": "target_unmarked",
                    "freeze_sha256": frozen.get("freeze_sha256", "")[:12],
                    "blind_rank": "-",
                    "pool_size": pool_size,
                    "blind_total": None,
                    "calibrated_total": None,
                    "delta": None,
                    "tier": "-",
                    "kendall_tau": mean_tau,
                    "leakage_peers": leakage_peers,
                    "top_concern": "No entry marked is_target=true in sealed map",
                }
            )
            continue

        blind_total = target_cons["scores"]["total"]
        cal_total = blind_total
        cal_note = ""
        if calibrated:
            for item in calibrated.get("papers", []):
                if item.get("alias") == target_cons["alias"] or item.get("is_target"):
                    if item.get("post_total") is not None:
                        cal_total = round(float(item["post_total"]), 2)
                    cal_note = str(item.get("calibration_reason", "")).strip()
                    break

        concerns = [v for v in (target_cons.get("reviewer_concerns") or {}).values() if v]
        top_concern = concerns[0] if concerns else cal_note or "-"

        rows.append(
            {
                "target_id": target_id,
                "status": "ok",
                "freeze_sha256": frozen.get("freeze_sha256", "")[:12],
                "blind_rank": f"{target_cons['blind_rank']}/{pool_size}",
                "pool_size": pool_size,
                "blind_total": blind_total,
                "calibrated_total": cal_total,
                "delta": round(cal_total - blind_total, 2),
                "tier": target_cons.get("tier", "-"),
                "kendall_tau": mean_tau,
                "leakage_peers": leakage_peers,
                "top_concern": top_concern,
            }
        )

    # Pool-overlap audit: flag any peer appearing in > 2 target pools.
    overlap_flags: list[dict[str, Any]] = []
    for peer_stem, targets in sorted(peer_appearances.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        unique_targets = sorted(set(targets))
        if len(unique_targets) >= 2:
            overlap_flags.append(
                {
                    "peer": peer_stem,
                    "count": len(unique_targets),
                    "targets": unique_targets,
                    "action": "demote_to_scale_ruler_unless_same_topic" if len(unique_targets) > 2 else "monitor_overlap",
                }
            )

    summary_json = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_count": len(rows),
        "targets": rows,
        "pool_overlap_audit": overlap_flags,
    }
    (run_dir / "analysis").mkdir(parents=True, exist_ok=True)
    (run_dir / "analysis" / "multi_target_summary.json").write_text(
        json.dumps(summary_json, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    md: list[str] = [
        "# Multi-Target Coordinator Summary",
        "",
        "> **Fairness Note**: Each target was evaluated inside its own isolated blind joint pool.",
        "> This table is a coordinator calibration overview, **not** a head-to-head global reranking across unrelated topics.",
        "",
        "| Target | Status | Local Blind Rank | Blind Total | Calibrated Total | Delta | Tier | Kendall's tau | Leakage Peers | Freeze SHA | Top Blind Concern |",
        "|---|---|---:|---:|---:|---:|---|---:|---:|---|---|",
    ]
    for r in rows:
        bt = f"{r['blind_total']:.2f}" if r["blind_total"] is not None else "-"
        ct = f"{r['calibrated_total']:.2f}" if r["calibrated_total"] is not None else "-"
        dl = f"{r['delta']:+.2f}" if r["delta"] is not None else "-"
        kt = f"{r['kendall_tau']:.3f}" if r["kendall_tau"] is not None else "-"
        md.append(
            f"| `{r['target_id']}` | {r['status']} | {r['blind_rank']} | {bt} | {ct} | {dl} | "
            f"{r['tier']} | {kt} | {r['leakage_peers']} | `{r['freeze_sha256']}` | {r['top_concern']} |"
        )

    md.extend(["", "## Pool-Overlap Audit", ""])
    if not overlap_flags:
        md.append("No comparison peer appeared across multiple target pools.")
    else:
        md.append("| Peer Stem | Appears In (# Pools) | Target Pools | Audit Recommendation |")
        md.append("|---|---:|---|---|")
        for item in overlap_flags:
            md.append(
                f"| `{item['peer']}` | {item['count']} | {', '.join(item['targets'])} | `{item['action']}` |"
            )

    out_md = run_dir / "SUMMARY_REPORT.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Aggregated {len(rows)} targets -> {out_md} ({len(overlap_flags)} overlap notice(s))")


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-paper evaluation workspace initializer and aggregator.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize isolated per_target/<id>/ workspaces.")
    p_init.add_argument("run_dir", help="Parent run directory.")
    p_init.add_argument("--targets", nargs="+", required=True, help="Target PDF/text paths or names (space- or comma-separated).")

    p_agg = sub.add_parser("aggregate", help="Aggregate frozen target sub-runs and run pool-overlap audit.")
    p_agg.add_argument("run_dir", help="Parent run directory containing per_target/.")

    args = parser.parse_args()
    if args.cmd == "init":
        cmd_init(args)
    else:
        cmd_aggregate(args)


if __name__ == "__main__":
    main()
