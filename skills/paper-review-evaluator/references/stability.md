# Blind-First Stability Audit

Use this reference when a run contains recurring comparison papers, historical scores, or concerns about rank drift.

## Principle

Historical anchors are useful measuring instruments, but showing them before scoring contaminates the measurement. Score, matrix-audit, and jointly rank the anonymized batch first; lock the result with `freeze_blind.py`; reveal anchor identities, bands, and past ranks ONLY after freeze.

Stability has two outputs:

- **Frozen blind joint result**: the independent current-run reading, untouched by history.
- **Post-reveal drift audit**: an explanation or evidence-backed correction when that reading conflicts with reliable historical evidence.

## Anchor States After Reveal

Classify recurring papers only after `sealed/blind_map.private.json` is opened:

- `locked anchor`: at least 2 prior scores, total standard deviation <= 0.35, range <= 0.8, and no unresolved calibration event.
- `provisional anchor`: 1 prior score or standard deviation in `(0.35, 0.60]`.
- `unstable anchor`: standard deviation > 0.60, range > 1.0, contradictory evidence, or pool mismatch.
- `fresh paper`: no prior score.

For a locked anchor, compute its reference band as:

`historical mean +/- max(0.20, historical std)`

The band is an audit trigger, never a forced score.

## Rubric-Version Compatibility (`3d_v1` vs `4d_v2`)

The evidence library stores both legacy `3d_v1` rows (`innovation`, `value`, `rigor`) and upgraded `4d_v2` rows (`motivation`, `novelty`, `results_rigor`, `value`).

- Compare `total` across both versions (same 10-point anchor scale and tier boundaries).
- Compare per-dimension drift (`motivation`, `novelty`, `results_rigor`, `value`) only within `4d_v2` runs. If a recurring paper only has `3d_v1` history, note `rubric_transition` in the drift audit rather than treating the schema change as an error.

## Drift Audit Protocol

1. Preserve the frozen alias-based pre-calibration score and rank (`precalibration_scores.json`).
2. Reveal identity and query `paper_db.py history` / `stability-report`.
3. Compare the blind total against the historical band and recurring-paper relative order.
4. Re-read the specific paper evidence explaining any mismatch.
5. Choose one action:
   - `retain`: current blind result is better supported; document why history differs.
   - `increase uncertainty`: paper evidence genuinely supports multiple readings.
   - `adjust`: a concrete reading error is identified; record `before`, `after`, `delta`, and evidence.

## Drift Thresholds (Audit Triggers)

- Total movement <= 0.25: ordinary noise; retain unless evidence says otherwise.
- Movement > 0.25 and <= 0.50: add a brief note.
- Movement > 0.50: require concrete evidence or retain with elevated uncertainty.
- Movement >= 0.80: perform a full evidence reread and historical-run audit.
- Rank swap among locked anchors > 1 position: verify order-swapped close-pair consistency.

## Pool & Role Audit

After reveal, classify pool composition:

- `strong pool`: multiple field-shaping or top-tier papers.
- `ordinary top-venue pool`: typical high-quality top-venue comparison set.
- `boundary-heavy pool`: many rejected, arXiv-only, or secondary-track papers.
- `mixed-topic pool`: broad `scale-ruler` papers coexist with `primary-nearest` peers.

Never apply a mechanical score offset. Annotate broad peers as `scale-ruler` and ground target-specific conclusions primarily in unrecognized, contemporaneous `primary-nearest` neighbors.

## Commands

```bash
python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py stability-report \
  --ids <id1,id2,id3>

python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py stability-report \
  --ids <id1,id2,id3> --dimension results_rigor

python3 ~/.agents/skills/paper-review-evaluator/scripts/paper_db.py record-calibration \
  --run-id <run_id> \
  --paper-id <paper_id> \
  --trigger-type historical_drift \
  --dimension total \
  --before-score <blind_score> \
  --after-score <calibrated_score> \
  --severity high \
  --explanation "Re-read confirmed a missing baseline ablation overlooked in the blind pass."
```
