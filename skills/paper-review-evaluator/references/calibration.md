# Post-Freeze Factual Calibration

Use this reference ONLY after `freeze_blind.py` has written and SHA-256 stamped `analysis/precalibration_scores.json` and `analysis/blind_consensus.md`. Calibration audits a frozen blind judgment; it never silently replaces it.

## Separation Wall

During the blind phase, reviewers must NEVER see:

- target ownership (or whether a user manuscript is in the batch)
- source filenames, authors, affiliations, URLs, emails, or acknowledgments
- venue, track, acceptance, rejection, withdrawal, or preprint status
- public reviews, decision comments, or external scores
- historical scores, anchor states, past ranks, or pool roles
- web-search results or `paper_db.py` metadata

Before unblinding, verify `analysis/precalibration_scores.json` exists and carries a valid `freeze_sha256`. Never overwrite frozen artifacts during calibration.

## Controlled Reveal Sequence

Open `sealed/blind_map.private.json` and reveal facts step by step so every influence is traceable:

1. **Identity & Target Reveal**: Map aliases to titles and mark the user's target.
2. **Parametric Leakage Audit**: Inspect `recognized_by` flags from `precalibration_scores.json`.
   - If a famous peer was recognized (`recognized_paper: "yes"`), check whether its blind score benefited from reputation/hindsight rather than text-grounded evidence.
   - Weight **unrecognized, contemporaneous `primary-nearest`** peers higher when calibrating the target's true standing.
3. **Temporal Reveal**: Reveal paper dates and classify each peer as `pre-target`, `contemporaneous`, or `post-target`.
4. **Role Reveal**: Assign technical roles: `primary-nearest`, `boundary-control`, or `scale-ruler`.
5. **Venue & Outcome Reveal**: Record venue, track, and decision status (accepted, rejected, withdrawn, arXiv-only, unverified).
6. **Public Reviews Reveal**: Fetch OpenReview or public review evidence only now.
7. **Historical & Anchor Audit**: Query `paper_db.py` history and stability reports for recurring peers.

## Adjustment Standard

Modify a frozen blind score ONLY for a concrete, verifiable reason:

- **Hindsight penalty on older peers (`hindsight_penalty_correction`)**: After revealing dates, audit every `pre-target` peer's blind rationale. If blind reviewers docked an older paper's `Motivation` or `Novelty` specifically by comparing it against a **post-dated** peer in the same batch (e.g., penalizing a 2024–2025 paper for lacking mechanisms or scope introduced in a 2026 peer), **restore that hindsight deduction in its `At-Time Total`** (recording `blind_score -> at_time_score`, `delta`, and exact quote from the blind rationale) while keeping its `Current-Bar Total` separate. Later work must NEVER erase an earlier paper's historical value.
- **Missed prior work** materially alters the novelty claim.
- **Temporal mismatch** credited a recent paper for ideas already standard before its submission date.
- **Extraction or blinding defect** omitted claim-critical tables, proofs, or ablations.
- **Public review conflict** points directly to a verifiable experimental flaw or overlooked strength in the paper text.
- **Parametric leakage** caused a recognized famous paper to receive unverified credit beyond its actual text evidence.
- **Internal inconsistency** between blind scores and order-consistent pairwise judgments remains unresolved.

NEVER adjust a score merely because:

- the paper was accepted, rejected, withdrawn, or remains on arXiv
- "top-venue reviewers must know better"
- a historical mean differs from the current blind score
- a famous paper is expected to rank #1

Acceptance status is noisy observational evidence: it triggers re-reading, never an automatic delta.

## Post-Reveal Ruler-Tier Taxonomy & Target Re-Assessment (Pass 7B)

Once dual-lens scores (`Blind Total`, `At-Time Total`, `Current-Bar Total`) are finalized, assign every peer a **Ruler Tier** to interpret what its score actually means in the publication landscape:

- `Top-Venue Oral/Spotlight`: Oral, Spotlight, Best Paper, or Distinguished Paper at a premier venue (represents the **top 1–5% bar**).
- `Top-Venue Main Accept`: Accepted main/research-track paper at a premier venue (represents the **acceptance bar**).
- `High-Impact Foundational`: Influential earlier paper / industrial milestone (anchor primarily via its restored **`At-Time Total`**).
- `Fresh Frontier Preprint`: Recent arXiv/preprint (typically <= 12 months old, not yet through a venue cycle). **Never treat unreviewed arXiv as lower quality by default**—judge it strictly on its blind technical strength; high-scoring fresh preprints define **current-bar frontier competition & scoop risk**.
- `Boundary / Secondary / Rejected`: Workshop, short/poster, secondary track, withdrawn, or rejected paper (boundary control).

Now write the **Post-Reveal Ruler-Anchored Target Assessment**:
1. **Vs. Accepted Top-Venue Rulers**: Compare the target's frozen/calibrated total against `Top-Venue Main Accept` and `Top-Venue Oral/Spotlight` rulers (noting both their `Current-Bar` and restored `At-Time` totals so older accepted papers are not understated).
2. **Vs. Fresh Frontier Preprints**: Compare the target against contemporaneous arXiv peers to measure real-time frontier competitiveness and novelty overlap/scoop risk.
3. **Calibrated Venue Verdict**: Synthesize the target's likely acceptance odds (e.g., Clear Accept / Spotlight vs. Main–Findings Borderline) and rank the top 3 revision actions by ROI.

Record every adjustment explicitly:

```json
{
  "paper_id": "P04",
  "dimension": "results_rigor",
  "before": 8.2,
  "after": 7.6,
  "delta": -0.6,
  "trigger": "review_conflict",
  "evidence": "Public review notes baseline X used default un-tuned config; confirmed in Appendix B.2.",
  "reason": "Blind reviewers missed the asymmetric tuning budget."
}
```

If revealed facts expose no concrete error, record `delta: 0.0` and explicitly retain the frozen blind judgment.

## Public Review Audit

Fetch OpenReview evidence only after freeze:

```bash
python3 ~/.agents/skills/paper-review-evaluator/scripts/openreview_reviews.py \
  --paper-id <paper_id> --forum <openreview_forum_id>
python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py reviews <paper_id> --verbose
```

Use public reviews strictly as pointers back to paper evidence. Never map venue-specific scales (e.g., ICLR 1–10 or NeurIPS 1–6) mechanically onto the 4D rubric.

## Temporal Audit

For each paper, record after reveal:

- `paper_date`: submission, publication, or arXiv date
- `prior_window`: work reasonably available before that date
- `current_eval_date`: today's evaluation date
- `post_target_context`: later work used strictly for hindsight or current-bar comparison

Rules:
- Later work cannot erase earlier originality (`at-time contribution`).
- Recent work gets no novelty credit for ideas already standard before its date (`current-bar risk`).
- Report both lenses explicitly when they diverge.

## Historical & Anchor Audit

After reveal, inspect recurring peers:

```bash
python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py drift-check <paper_id> \
  --motivation <m> --novelty <n> --results-rigor <r> --value <v> \
  --aesthetics <a> --total <t>

python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py stability-report \
  --ids <id1,id2,id3>
```

Note: When comparing a new `4d_v2` run against legacy `3d_v1` history, compare `total` directly (both are 10-point totals) and note the rubric-version transition rather than forcing dimension-by-dimension matching across different schemas. See `stability.md` for drift thresholds.

## Recording Final Evidence

After finalizing `$RUN_DIR/REPORT.md`, record run metadata, final 4D scores, and justified calibration events:

```bash
python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py record-run ...
python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py record-score \
  --id <paper_id> --run-id <run_id> --role <role> \
  --motivation <m> --novelty <n> --results-rigor <r> --value <v> \
  --aesthetics <a> --total <t> --confidence <high|medium|low>
python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py record-calibration ...
```
