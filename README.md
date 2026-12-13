# academic-review-skills

Private collection of academic paper review, acceptance estimation, and sequential reading audit skills.

## Included Skills

| Skill | Path | Purpose |
| --- | --- | --- |
| `p-accept` | `skills/p-accept/` | Calibrated acceptance probability estimation $P(\text{Accept})$ via blind, offline, peer-anchored comparative ranking. |
| `paper-review-evaluator` | `skills/paper-review-evaluator/` | Blind joint-pool peer review, shuffled reading orders, pairwise checks, SHA-256 frozen consensus, and post-reveal calibration. |
| `sequential-reader-audit` | `skills/sequential-reader-audit/` | Two-agent sequential reader audit for reading-order logic gaps, undefined-before-use terms, terminology drift, and flow clutter. |

## Local Installation (Symlink)

```bash
mkdir -p ~/.agents/skills
for skill in p-accept paper-review-evaluator sequential-reader-audit; do
  ln -sfn "$(pwd)/skills/$skill" "$HOME/.agents/skills/$skill"
done
```
