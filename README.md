# academic-review-skills

Private, self-contained collection of academic paper review, acceptance estimation, and sequential reading audit skills (including the bundled `p-accept` Python CLI package).

## Included Skills & Packages

| Component | Path | Purpose |
| --- | --- | --- |
| `p-accept` (Skill) | `skills/p-accept/` | Calibrated acceptance probability estimation $P(\text{Accept})$ via blind, offline, peer-anchored comparative ranking. |
| `p-accept` (CLI Package) | `packages/p-accept/` | Required Python CLI (`p-accept`), calibration configs (`configs/`), and 33-venue preset catalog (`data/presets/`). |
| `paper-review-evaluator` | `skills/paper-review-evaluator/` | Blind joint-pool peer review, shuffled reading orders, pairwise checks, SHA-256 frozen consensus, and post-reveal calibration. |
| `sequential-reader-audit` | `skills/sequential-reader-audit/` | Two-agent sequential reader audit for reading-order logic gaps, undefined-before-use terms, terminology drift, and flow clutter. |

## Quick Install (New Machine)

Run the bundled installer from the repo root:

```bash
./install.sh
```

This will:
1. Symlink all 3 skills into `~/.agents/skills/`.
2. Install `packages/p-accept` in editable mode (`uv tool install --force --editable ./packages/p-accept`, or `pip install -e ./packages/p-accept` if `uv` is unavailable) so `p-accept` can locate `configs/` and `data/presets/`.
3. Verify `p-accept presets`.

> **Note:** Make sure `~/.local/bin` is in your `PATH` (e.g., `export PATH="$HOME/.local/bin:$PATH"` in `~/.zshrc` / `~/.bashrc`) so agents and shells can find `p-accept`.
