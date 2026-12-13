#!/usr/bin/env python3
"""Validate and freeze blind review outputs before opening sealed metadata.

Reads:
  - `<run_dir>/reviews/blind_r*.json`
  - Optional `<run_dir>/judgments/pairwise_*.jsonl`

Checks:
  1. Every reviewer covers the exact same alias set.
  2. Every alias has the required pre-scoring horizontal evidence matrix fields
     (`motivation_evidence`, `novelty_delta`, `results_rigor_evidence`, `claim_evidence_gap`)
     and `recognized_paper` (`yes`/`no`).
  3. Recomputes the 4-dimension total:
     `Total = 0.20 * motivation + 0.30 * novelty + 0.30 * results_rigor + 0.20 * value`
     (Aesthetics is kept separate and never included in Total.)
  4. Computes inter-reviewer agreement (mean pairwise Kendall's tau) and per-alias spread.
  5. Audits order-swapped pairwise judgments (if present) and flags score-vs-pairwise inversions.
  6. Writes SHA-256 stamped `<run_dir>/analysis/precalibration_scores.json` and
     `<run_dir>/analysis/blind_consensus.md`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median, pstdev
from typing import Any

WEIGHTS = {
    "motivation": 0.20,
    "novelty": 0.30,
    "results_rigor": 0.30,
    "value": 0.20,
}
REQUIRED_SCORES = ("motivation", "novelty", "results_rigor", "value", "aesthetics")
REQUIRED_MATRIX = (
    "motivation_evidence",
    "novelty_delta",
    "results_rigor_evidence",
    "claim_evidence_gap",
)


def compute_total(scores: dict[str, float]) -> float:
    return round(sum(WEIGHTS[k] * float(scores[k]) for k in WEIGHTS), 2)


def kendall_tau(order_a: list[str], order_b: list[str]) -> float | None:
    common = [x for x in order_a if x in set(order_b)]
    n = len(common)
    if n < 2:
        return None
    rank_a = {item: i for i, item in enumerate(common)}
    rank_b = {item: i for i, item in enumerate([x for x in order_b if x in rank_a])}
    concordant = 0
    discordant = 0
    for i in range(n):
        for j in range(i + 1, n):
            u, v = common[i], common[j]
            da = rank_a[u] - rank_a[v]
            db = rank_b[u] - rank_b[v]
            if da * db > 0:
                concordant += 1
            elif da * db < 0:
                discordant += 1
    total_pairs = n * (n - 1) / 2
    return round((concordant - discordant) / total_pairs, 3)


def audit_pairwise(judgments_dir: Path, consensus_totals: dict[str, float]) -> dict[str, Any]:
    files = sorted(judgments_dir.glob("pairwise_*.jsonl")) if judgments_dir.is_dir() else []
    if not files:
        return {"files": [], "pairs_checked": 0, "order_sensitive_ties": [], "inversions": []}

    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for path in files:
        for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                row = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{line_no}: invalid JSON: {exc}") from exc
            a, b = row["paper_a"], row["paper_b"]
            dim = row.get("dimension", "overall")
            key = (dim, min(a, b), max(a, b))
            grouped[key].append(row)

    order_sensitive_ties: list[dict[str, Any]] = []
    inversions: list[dict[str, Any]] = []
    for (dim, p1, p2), rows in sorted(grouped.items()):
        forward = [r["winner"] for r in rows if r["paper_a"] == p1 and r["paper_b"] == p2]
        reverse = [r["winner"] for r in rows if r["paper_a"] == p2 and r["paper_b"] == p1]
        all_winners = [r["winner"] for r in rows]

        if forward and reverse:
            f_set = set(forward)
            r_set = set(reverse)
            if f_set != r_set:
                order_sensitive_ties.append(
                    {
                        "dimension": dim,
                        "pair": [p1, p2],
                        "forward_winners": forward,
                        "reverse_winners": reverse,
                        "resolution": "treated_as_tie_due_to_position_sensitivity",
                    }
                )
                continue

        # Check overall inversions against frozen consensus totals.
        if dim == "overall" and p1 in consensus_totals and p2 in consensus_totals:
            non_ties = [w for w in all_winners if w != "tie"]
            if non_ties and len(set(non_ties)) == 1:
                winner = non_ties[0]
                loser = p2 if winner == p1 else p1
                if consensus_totals[winner] + 0.05 < consensus_totals[loser]:
                    inversions.append(
                        {
                            "pair": [p1, p2],
                            "pairwise_winner": winner,
                            "consensus_totals": {p1: consensus_totals[p1], p2: consensus_totals[p2]},
                        }
                    )

    return {
        "files": [f.name for f in files],
        "pairs_checked": len(grouped),
        "order_sensitive_ties": order_sensitive_ties,
        "inversions": inversions,
    }


def tier_for(total: float) -> str:
    if total >= 9.0:
        return "S 夯爆"
    if total >= 8.3:
        return "A 很夯"
    if total >= 7.6:
        return "B 够硬"
    if total >= 6.8:
        return "C 能打"
    return "D 偏拉"


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and freeze blind review scores before unblinding.")
    parser.add_argument("run_dir", help="Isolated run directory.")
    parser.add_argument("--allow-warnings", action="store_true", help="Proceed even if validation warnings occur.")
    args = parser.parse_args()

    run_dir = Path(args.run_dir).resolve()
    reviews_dir = run_dir / "reviews"
    analysis_dir = run_dir / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)

    review_files = sorted(reviews_dir.glob("blind_r*.json"))
    if not review_files:
        raise SystemExit(f"No blind reviewer JSON files found in {reviews_dir} (expected blind_r*.json).")

    reviewers: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []

    alias_sets: list[set[str]] = []
    per_alias_records: dict[str, list[dict[str, Any]]] = defaultdict(list)
    reviewer_orders: dict[str, list[str]] = {}

    for path in review_files:
        data = json.loads(path.read_text(encoding="utf-8"))
        rid = data.get("reviewer_id") or path.stem
        papers = data.get("papers") or []
        if not papers:
            errors.append(f"{path.name}: missing `papers` list.")
            continue
        seen_aliases: set[str] = set()
        scored_pairs: list[tuple[float, str]] = []

        for entry in papers:
            alias = entry.get("alias")
            if not alias:
                errors.append(f"{path.name}: entry missing `alias`.")
                continue
            seen_aliases.add(alias)

            matrix = entry.get("matrix") or {}
            for field in REQUIRED_MATRIX:
                if not str(matrix.get(field, "")).strip():
                    warnings.append(f"{rid}/{alias}: missing matrix field `{field}`.")

            rec = str(entry.get("recognized_paper", "")).strip().lower()
            if rec not in {"yes", "no"}:
                warnings.append(f"{rid}/{alias}: `recognized_paper` should be 'yes' or 'no' (got {rec!r}).")
                rec = "no"

            scores = entry.get("scores") or {}
            missing_scores = [k for k in REQUIRED_SCORES if k not in scores or scores[k] is None]
            if missing_scores:
                errors.append(f"{rid}/{alias}: missing score(s) {missing_scores}.")
                continue

            recomputed = compute_total(scores)
            reported_total = scores.get("total")
            if reported_total is not None and abs(float(reported_total) - recomputed) > 0.05:
                warnings.append(
                    f"{rid}/{alias}: reported total {reported_total} != recomputed {recomputed}; using recomputed."
                )

            normalized = {
                "reviewer_id": rid,
                "motivation": round(float(scores["motivation"]), 1),
                "novelty": round(float(scores["novelty"]), 1),
                "results_rigor": round(float(scores["results_rigor"]), 1),
                "value": round(float(scores["value"]), 1),
                "aesthetics": round(float(scores["aesthetics"]), 1),
                "total": recomputed,
                "confidence": str(entry.get("confidence", "medium")),
                "recognized_paper": rec == "yes",
                "main_concern": str(entry.get("main_concern", "")).strip(),
                "rationale": str(entry.get("rationale", "")).strip(),
                "matrix": matrix,
            }
            per_alias_records[alias].append(normalized)
            scored_pairs.append((recomputed, alias))

        alias_sets.append(seen_aliases)
        explicit_rank = data.get("global_ranking")
        if explicit_rank and set(explicit_rank) == seen_aliases:
            reviewer_orders[rid] = list(explicit_rank)
        else:
            scored_pairs.sort(key=lambda x: (-x[0], x[1]))
            reviewer_orders[rid] = [a for _, a in scored_pairs]
        reviewers.append({"reviewer_id": rid, "file": path.name, "count": len(seen_aliases)})

    # Ensure every reviewer scored the exact same set of aliases.
    if alias_sets and any(s != alias_sets[0] for s in alias_sets[1:]):
        errors.append("Reviewers did not cover the exact same set of aliases.")

    if errors:
        raise SystemExit("Validation failed:\n  - " + "\n  - ".join(errors))
    if warnings and not args.allow_warnings:
        print("Validation warnings (re-run with --allow-warnings to freeze anyway):")
        for w in warnings:
            print(f"  - {w}")
        raise SystemExit(2)

    # Aggregate consensus per alias.
    consensus: list[dict[str, Any]] = []
    for alias, recs in sorted(per_alias_records.items()):
        dims: dict[str, float] = {}
        dim_stds: dict[str, float] = {}
        for k in REQUIRED_SCORES:
            vals = [r[k] for r in recs]
            dims[k] = round(median(vals), 1)
            dim_stds[k] = round(pstdev(vals), 2) if len(vals) > 1 else 0.0
        total_consensus = compute_total(dims)
        total_vals = [r["total"] for r in recs]
        total_std = round(pstdev(total_vals), 2) if len(total_vals) > 1 else 0.0
        recognized_by = [r["reviewer_id"] for r in recs if r["recognized_paper"]]
        consensus.append(
            {
                "alias": alias,
                "scores": {**dims, "total": total_consensus},
                "mean_total": round(mean(total_vals), 2),
                "total_std": total_std,
                "dimension_stds": dim_stds,
                "tier": tier_for(total_consensus),
                "recognized_by": recognized_by,
                "parametric_leakage_risk": len(recognized_by) > 0,
                "high_disagreement": total_std >= 0.60,
                "reviewer_concerns": {r["reviewer_id"]: r["main_concern"] for r in recs},
                "reviewer_rationales": {r["reviewer_id"]: r["rationale"] for r in recs},
            }
        )

    consensus.sort(key=lambda x: (-x["scores"]["total"], -x["mean_total"], x["alias"]))
    for idx, item in enumerate(consensus, 1):
        item["blind_rank"] = idx

    # Inter-reviewer agreement (Kendall's tau).
    rids = sorted(reviewer_orders)
    tau_pairs: dict[str, float] = {}
    for i in range(len(rids)):
        for j in range(i + 1, len(rids)):
            t = kendall_tau(reviewer_orders[rids[i]], reviewer_orders[rids[j]])
            if t is not None:
                tau_pairs[f"{rids[i]}_vs_{rids[j]}"] = t
    mean_tau = round(mean(tau_pairs.values()), 3) if tau_pairs else None

    consensus_totals = {item["alias"]: item["scores"]["total"] for item in consensus}
    pairwise_audit = audit_pairwise(run_dir / "judgments", consensus_totals)

    canonical_body = {
        "rubric_version": "4d_v2",
        "weights": WEIGHTS,
        "frozen_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "reviewers": reviewers,
        "inter_reviewer_kendall_tau": {"pairs": tau_pairs, "mean": mean_tau},
        "pairwise_audit": pairwise_audit,
        "warnings": warnings,
        "consensus": consensus,
    }
    digest = hashlib.sha256(
        json.dumps(canonical_body, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    frozen_payload = {"freeze_sha256": digest, **canonical_body}

    out_json = analysis_dir / "precalibration_scores.json"
    out_json.write_text(json.dumps(frozen_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Render markdown summary.
    md: list[str] = [
        "# Frozen Blind Consensus (Pre-Calibration)",
        "",
        f"- **Frozen UTC**: `{canonical_body['frozen_utc']}`",
        f"- **Freeze SHA-256**: `{digest}`",
        f"- **Rubric**: `0.20*Motivation + 0.30*Novelty + 0.30*Results&Rigor + 0.20*Value` (Aesthetics separate)",
        f"- **Reviewers**: {len(reviewers)} | **Mean Kendall's tau**: `{mean_tau}`",
        "",
        "| Blind Rank | Alias | Motivation | Novelty | Results & Rigor | Value | Aesthetics (ref) | Total | SD | Tier | Recognized? |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for item in consensus:
        s = item["scores"]
        rec_flag = f"YES ({','.join(item['recognized_by'])})" if item["parametric_leakage_risk"] else "no"
        md.append(
            f"| {item['blind_rank']} | {item['alias']} | {s['motivation']:.1f} | {s['novelty']:.1f} | "
            f"{s['results_rigor']:.1f} | {s['value']:.1f} | {s['aesthetics']:.1f} | "
            f"**{s['total']:.2f}** | {item['total_std']:.2f} | {item['tier']} | {rec_flag} |"
        )

    if pairwise_audit["order_sensitive_ties"]:
        md.extend(["", "## Position-Sensitive Pairwise Ties", ""])
        for item in pairwise_audit["order_sensitive_ties"]:
            md.append(f"- `{item['pair'][0]} vs {item['pair'][1]}` ({item['dimension']}): forward={item['forward_winners']}, reverse={item['reverse_winners']} -> treated as tie.")

    if pairwise_audit["inversions"]:
        md.extend(["", "## Score vs. Pairwise Inversions (Resolve Before Unblinding)", ""])
        for item in pairwise_audit["inversions"]:
            md.append(f"- `{item['pair'][0]} vs {item['pair'][1]}`: pairwise winner `{item['pairwise_winner']}`, consensus totals `{item['consensus_totals']}`.")

    if warnings:
        md.extend(["", "## Validation Warnings", ""])
        for w in warnings:
            md.append(f"- {w}")

    out_md = analysis_dir / "blind_consensus.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Froze blind consensus for {len(consensus)} papers -> {out_json} (sha256={digest[:16]})")


if __name__ == "__main__":
    main()
