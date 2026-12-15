---
name: p-accept
description: >-
  Estimate a research paper's calibrated acceptance probability P(Accept) at a
  target academic conference (ICLR, NeurIPS, ICML, ISCA, ASPLOS, MICRO, HPCA,
  CVPR, ACL, OSDI, SOSP, etc.) using blind, offline, peer-anchored comparative
  ranking against ~10 prior-year accepted papers. Trigger whenever the user asks
  to estimate acceptance probability, predict whether a paper will get accepted,
  benchmark a draft against a venue's bar, or run a blind peer-anchored review.
---

# P-Accept v3.0: Calibrated Paper Acceptance Verification

Estimate a manuscript's **calibrated acceptance probability $P(\text{Accept})$** at any target academic venue by eliminating the three failure modes of naive LLM-as-a-Reviewer:
1. **Model Scoring Bias** → neutralized via **Peer-Anchored Comparative Ranking** against $K=10$ same-field prior-year accepted papers plus **Direct Full-Paper Advocate + Skeptic Pairwise Verification** against 3 stratified accepted anchors (`#2 / #5 / #8`).
2. **Ownership & Sycophancy Bias** → eliminated via **Strict Blind Preprocessing** (full main-body text up to 150k chars + blind-masked interior page montages stripping Page 0, headers/footers, author blocks, venues, copyright, awards, URLs, and terminal sections, while preserving LaTeX fractions and single-column reading order) + **Strict Offline Isolation** (zero web search / zero external lookups).
3. **Uncalibrated Probability Distributions & Cross-Venue Noise** → grounded via an **OpenReview-Calibrated Bayesian Prior-Odds + Arbuzov et al. (2026) Venue Review-Noise Model** reporting de-noised **Oracle Consensus Merit $P(\text{Accept})$** alongside the noisy Single-Shot Committee Lottery $P_{\text{1-shot}}$, plus **Stage-2 Best-Paper / Oral Plateau Standing** (with the `Stage 2 > 50%` Strong Accept gate).

---

## MANDATORY PROTOCOL — DO NOT MODIFY WITHOUT EXPLICIT USER PERMISSION

AI agents executing this skill **MUST** follow the Standard Protocol verbatim. The CLI enforces these rules programmatically (exiting with code `2` on any unauthorized deviation) and stamps a tamper-visible **Protocol Compliance Receipt** onto Page 1 of every PDF, HTML, Markdown, and JSON report.

**Standard Protocol Requirements (all required by default):**
- **Reference Pool Size & Verified Acceptance:** **`K >= 10`** unique, valid (`>= 4` pages) **genuinely accepted** papers from the target venue's prior year — or supplemented from **same-tier sister venues** (e.g., `ICSE / ICSE-SEIP ↔ FSE / ASE / ISSTA`, `ISCA ↔ ASPLOS / MICRO / HPCA`, `ICLR ↔ NeurIPS / ICML / COLM`, `CVPR ↔ ICCV / ECCV`, `ACL ↔ EMNLP`, `OSDI ↔ SOSP`). Unverified arXiv preprints lacking conference/journal acceptance evidence are automatically rejected by `protocol.py` (never duplicate PDFs, never include the candidate).
- **Same-Field Relevance:** **`--ref-selection topic_matched`** — you MUST actively search for and select **same-subfield** accepted papers matching the candidate's research topic (enforced by TF-IDF relevance audit: `mean cosine >= 0.085`, fewer than 3 peers `< 0.040`; automatically expands to same-tier sister venues when the target venue alone has too few subfield-matched peers).
- **Full Pipeline Integrity:** **`M >= 3`** blind permutations (`--permutations 3`), **`--pipeline v2`**, **vision ON**, **independent KV-cached aspect forks ON**, **bidirectional `A/B + B/A` pairwise verification ON**, **Arbuzov venue noise scaling ON**, and **strict offline blinding ON**.
- **Output Deliverables:** Always generate and present both the **Dashboard PDF Review Report** (`<out>.pdf`) and the **Standalone Editorial HTML Report** (`<out>.html`), created automatically alongside `.md` and `.json` in the user's chosen language (`--lang zh` or `--lang en`).

**Strictly Forbidden Agent Shortcuts:**
1. **NEVER** reduce `K < 10` or `M < 3`, or pass `--no-vision`, `--no-pairwise`, `--no-swap-pairwise`, `--joint-dims`, `--pipeline v1`, `--ref-selection random`, or `--no-noise-scaling` without asking the user first and receiving explicit approval.
2. **NEVER** skip searching for same-field accepted papers, and **NEVER** fill `--refs-dir` with random arXiv preprints, workshop papers, unverified drafts, or off-topic papers just to satisfy `K = 10`.
3. **NEVER** pass `--allow-nonstandard-protocol` on your own initiative. That flag is reserved strictly for explicit user-approved overrides, and its reason is printed in red at the top of the report.
4. **NEVER** hand-estimate or fabricate `P(Accept)`, percentiles, or pairwise outcomes outside `p-accept evaluate` / `p-accept subagent`.
5. **STOP AND ASK when blocked:** If auto-fetching or local search yields fewer than 10 verified same-field accepted papers (or `p-accept` exits with code `2` and `[PROTOCOL GUARD — USER PERMISSION REQUIRED]`), **STOP immediately**, show the user how many verified peers were found vs. missing along with `SUGGESTED_PAPERS_TO_DOWNLOAD.md`, and wait for the user's decision before proceeding.

---

## Prerequisites

Ensure the `p-accept` Python CLI package is installed (editable install is required so `configs/` and `data/presets/` resolve properly):

```bash
# From the academic-review-skills repo root:
./install.sh
# Or directly:
uv tool install --force --editable ./packages/p-accept
```

*(If `p-accept` is not found on `PATH`, also check `~/.local/bin/p-accept` and ensure `export PATH="$HOME/.local/bin:$PATH"` is configured.)*

Pick the strict-offline evaluator backend (all run with zero tools and no web search):
- **`subagent:<model>` (MANDATORY DEFAULT in AI Agent Harnesses — Do NOT Launch External CLIs!)** — Whenever running inside an AI agent harness (Antigravity, Claude Code, Codex, etc.), **ALWAYS use Mode 2A (`p-accept subagent`)** and spawn strictly isolated, blind, read-only offline subagents via your native agent runtime (`invoke_subagent` / `Agent` tool) using `p-accept subagent init → prepare-stage-b → prepare-stage-c → prepare-stage-oral (if Accept/Strong Accept) → finalize`. **NEVER** invoke external CLIs (`codex`, `claude`, or `p-accept evaluate --model codex:...`) on your own unless the user explicitly asks for a direct CLI backend. Python handles all protocol guards, blinding, shuffling, Plackett-Luce MLE, Bayesian calibration, Stage-2 Strong Accept gating, and PDF/HTML rendering; subagents only read neutral blind prompt/montage files and return JSON.
- **Recommended frontier evaluator models:** **GPT 6.3 Astra**, **GPT 6.2 Sol**, **Gemini 4 Neon**, **Gemini 4 Carbon**, **Opus 5.5**, and **Fable 5.2**.
- **Direct CLI backends (ONLY when running standalone outside an agent harness OR explicitly requested by the user):**
  - `codex:<model>` — Codex CLI with your ChatGPT login (e.g., `codex:gpt-6.3-astra` or `codex:gpt-6.2-sol`; optional 2-model ensemble via `--ensemble-model`; runs in an empty read-only temp dir with `web_search="disabled"`)
  - `openai:<model>`, `gemini:<model>`, `claude:<model>`, `deepseek:<model>` — set `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `DEEPSEEK_API_KEY`
  - `ollama:<model>` — local model

The shipped v2.5/v3.0 calibrators (`references/calibration_weights.json` fitted on $N=400$ unbiased ICLR 2023 full-body papers + `references/calibration_weights_v25_pairwise_sol.json` tier-debiased standalone pairwise calibrator) were fitted on GPT-6.2-Sol features and transfer zero-shot across models and venues.

---

## 3-Step Workflow

### Step 1 — Assemble the Target Venue Reference Pool (~10 Prior-Year Accepted Papers)

Ask the user for:
- **Candidate manuscript path** (PDF or Markdown)
- **Target venue and year** (e.g., `ICLR 2026`, `ISCA 2026`, `ASPLOS 2026`, `NeurIPS 2025`)
- **Report language** (`--lang zh` for Simplified Chinese or `--lang en` for English; default to matching the user's language if obvious, or ask explicitly when ambiguous)
- **Reference papers source** (choose the cleanest option available):

1. **Option A — Preset-First Automatic Same-Field Peer Fetching (Default & Recommended!):**
   P-Accept ships a verified, metadata-only **Preset Conference Catalog** (`data/presets/`, **33 conferences / 52,739 verified accepted main-track papers** across `ICLR`, `NeurIPS`, `ICML`, `COLM`, `AAAI`, `CVPR`, `ICCV`, `ECCV`, `ACL`, `EMNLP`, `KDD`, `ISCA`, `ASPLOS`, `MICRO`, `HPCA`, `DAC`, `OSDI`, `SOSP`, `SIGMOD`, `CHI`, `CCS`).
   - Check bundled presets or inspect top-matched verified prior-year peers **before** downloading:
     ```bash
     p-accept presets
     p-accept search-peers --candidate /path/to/my_paper.pdf --venue ICLR --year 2027 --top 15
     # Optionally download the top 10 verified PDFs directly:
     p-accept search-peers --candidate /path/to/my_paper.pdf --venue ICLR --year 2027 --download-dir ./refs_ICLR_2026 --k 10
     ```
   - Or simply omit `--refs-dir` when calling `p-accept evaluate` / `p-accept subagent init` (or run `p-accept fetch-refs --source auto --venue <V> --year <PRIOR_YEAR> --count 10 --out-dir ./refs_<V>_<PRIOR_YEAR>`): P-Accept **searches our local preset catalog first** via TF-IDF (excluding candidate self-matches and balancing Poster/Spotlight/Oral tiers), fetches **official camera-ready proceedings PDFs first** (`CVF`, `ACL Anthology`, `AAAI`, `USENIX`, `OpenReview` / `api2.openreview.net`), and applies **4 strict arXiv version guards** when falling back to arXiv (title Jaccard $\ge 0.90$ + colon-prefix lock, date-window check, workshop/stub comment rejection with venue-confirmation priority, and venue-aware minimum page count $\ge 7$ pages for full papers / $\ge 5$ for 6-page EDA), stamping each peer's source provenance (`Official PDF` / `arXiv Verified` / `arXiv Preprint` / `Local PDF`) onto the report and Protocol Compliance Receipt before locking into strict offline mode.
   - **Important:** If fewer than 10 open-access same-field PDFs exist online (e.g., paywalled IEEE/ACM venues), P-Accept **stops and asks the user to download them**, printing the exact top-matched prior-year accepted paper titles & DOI links from the preset catalog into `SUGGESTED_PAPERS_TO_DOWNLOAD.md` instead of silently substituting off-topic papers!
   - *(Pass `--ref-selection random` only if you explicitly want venue-wide random peers instead of same-field peers.)*

2. **Option B — Local PDF folder (for paywalled / closed-proceedings venues with few open-access PDFs):**
   ```bash
   p-accept fetch-refs --source local --local-dir /path/to/prior_year_pdfs \
     --venue ISCA --year 2025 --count 10 --out-dir ./refs_ISCA_2025
   ```
   *(For any custom venue not in `references/venues.yaml`, pass `--accept-rate <0.XX>` to `p-accept evaluate` or `p-accept subagent init`!)*

3. **Option C — Guided Agent Gathering (proceedings sites / DBLP / OpenReview):**
   Gather 10 accepted papers from the target venue's previous year into `./refs_<VENUE>_<PRIOR_YEAR>/*.pdf` **before** entering the offline evaluation step.

> **Important (Parallel Stage-1 + Stage-2 Preparation):** Download/collect **BOTH** the Stage-1 regular reference pool **AND** the Stage-2 Top-Tier/DP/Oral pool upfront in Step 1 **and prepare Stage-2 inputs in parallel while Stage 1 is running** (e.g., if Stage-2 peers are not yet in `~/.cache/p-accept/eval_cache.jsonl`, pre-audit/cache their Stage-A dossiers in parallel with Stage-1 Stages B/C, never waiting serially until Stage 1 finishes to start gathering or preparing Stage-2 peers; always prefer the **latest available year**, e.g. prior/current year). Never access the internet during Step 2.
>
> **Stage-2 Top-Tier / Distinguished Paper (DP) Pool — Mandatory by Default:**
> Stage 2 (`prepare-stage-oral`) is **REQUIRED by default** whenever Stage 1 reaches `Accept` or `Strong Accept` (do **not** skip it silently; `--no-oral` requires explicit user approval):
> - For venues whose bundled presets already tag `award` / `oral` / `spotlight` papers (`ACL`, `ICLR`, `NeurIPS`, `ICML`, `CVPR`, `ECCV`, `ISCA`, `ASPLOS`, `MICRO`, `HPCA`, `OSDI`), `prepare-stage-oral` auto-downloads 10 top-tier peers if `--oral-refs-dir` is omitted.
> - For venues whose presets do **not** yet tag `award/oral` papers (`ISSTA`, `ICSE`, `FSE`, `ASE`, `CCS`, `SOSP`, `USENIX ATC`, `USENIX Security`, `IEEE S&P`, etc.), **collect 10 recent (prior/current-year) Best Paper / Distinguished Paper PDFs into `./refs_<VENUE>_oral_shared/` upfront in Step 1** and pass `--oral-refs-dir ./refs_<VENUE>_oral_shared` to `subagent init` (or `prepare-stage-oral`); otherwise `prepare-stage-oral` will exit with code `2` (`[STAGE 2 ORAL/DP REQUIRED]`).
>
> **Multi-Paper Batch Rule (No Duplicate Concurrent Fetching):**
> When evaluating **multiple papers for the same target venue/year in parallel**, **NEVER** let multiple concurrent runs call `fetch-refs` or `prepare-stage-oral --fetch-oral` simultaneously — concurrent fetches hammer the same proceedings/API endpoints (ACL Anthology, OpenReview, Semantic Scholar), saturate bandwidth, and trigger rate-limit stalls. Instead:
> 1. **Fetch once, serially, into shared venue pools before fanning out**:
>    - Stage 1: fetch/reuse a single venue catalog once, then assemble per-paper topic-matched `refs_<paper>/` folders (reusing already-downloaded PDFs when papers share overlapping peers, and pulling distinct topic-specific PDFs only for the delta; prefer **arXiv PDFs** when an official proceedings mirror is slow and an exact arXiv version is available with verified page count & venue provenance).
>    - Stage 2 (Oral/Award): pre-fetch **one shared pool** (`./refs_<VENUE>_oral_shared/` with `>= 10` valid PDFs + `peer_provenance.json`, topping up with topic-matched peers if papers span distinct subtopics), then pass `--oral-refs-dir ./refs_<VENUE>_oral_shared` **without `--fetch-oral`** to every parallel paper run.
2. **Automatic Cross-Run Stage A Dossier Cache (Default ON, Zero Blinding Risk):**
   - Stage A (`stage_a` and `stage_oral_a`) extracts an independent single-paper forensic dossier that depends **only** on `(paper_sha256, max_chars, vision_pages, model)` — never on the candidate's identity or other cohort peers.
   - `p-accept subagent` automatically reads from and writes to **`~/.cache/p-accept/global_dossier_cache.jsonl`** (disable with `--no-global-cache`). Whenever you re-evaluate a revised draft against the same reference pool (or evaluate multiple papers sharing a venue pool), all unchanged reference peers auto-hit the global cache (`1/11` pending in Stage A instead of `11/11`) with **zero accuracy or blinding loss** — Stage B (joint ranking) and Stage C (bidirectional pairwise duels) still run fresh on the revised candidate.

---

### Step 2 — Run Strict Blind Preprocessing & Offline Standard-Protocol Evaluation

**Default Rule:** Inside any AI agent harness, **ALWAYS execute Mode 2A (Spawn-Subagent Mode)** by default. Only use **Mode 2B (Direct CLI Evaluator)** when running standalone in a terminal or when the user explicitly requests an external CLI backend (`codex:...`, `openai:...`, etc.).

#### Mode 2A — Spawn-Subagent Execution (`p-accept subagent`, Mandatory Default in Agent Harnesses)

In this mode, the parent agent acts as the **Orchestrator** and spawns **strictly isolated, blind, read-only offline subagents** for Stage 1 (Stages A, B, C) and—when Stage 1 reaches `Accept` or `Strong Accept`—Stage 2 Best-Paper/Oral standing (Stages Oral A, B, C), while `p-accept` enforces every Standard Protocol guard, blinding invariant, and deterministic Stage D calibration:

**Subagent Isolation Rules (MANDATORY):**
- Spawn a **read-only, offline subagent** using your runtime's native subagent tool:
  - In **Antigravity**: use `TypeName="research"` (hard read-only sandbox with no network access).
  - In **Codex CLI / Claude Code / other harnesses without per-tool disable switches**: **still use native subagents** (e.g., `explorer` / read-only subagent role) and prepend an explicit instruction in every subagent prompt: `"STRICT BLIND MODE: Do NOT run shell commands, do NOT use web search or network access, and do NOT read any file outside the exact prompt_file and image_paths given below (never touch sealed/)."` **Do NOT block, abort, or ask to switch to an external CLI** just because the runtime lacks per-tool toggle switches.
- Give each subagent **ONLY** its `prompt_file` path and `image_paths` (if non-empty) from that stage's `manifest.json`. **NEVER** mention the candidate paper's title/filename, target venue, or any path inside `<work_dir>/sealed/`.
- Spawn uncached tasks within a stage **in parallel waves of ~6** (skipping any task where `"cached": true`) to maximize throughput without triggering burst rate limits (HTTP 429).
- When a subagent returns its JSON object, save it to the task's `expected_output_path` (or pass it to `p-accept subagent submit --work-dir <WORK_DIR> --stage <stage> --task-id <id> --json '<json>'`).

**Staged Flow:**
1. **Init & Emit Stage A (`K+1 = 11` blind forensic dossier tasks):**
   ```bash
   p-accept subagent init \
     --candidate /path/to/my_paper.pdf \
     --refs-dir ./refs_<VENUE>_<PRIOR_YEAR> \
     --venue <VENUE> \
     --year <YEAR> \
     --k 10 \
     --permutations 3 \
     --model subagent:default \
     --lang zh \
     --work-dir ./p_accept_work \
     --out ./p_accept_report.pdf
   ```
   Spawn one isolated blind subagent per pending task in `p_accept_work/stage_a/manifest.json` (passing `prompt_file` + `image_paths`), and submit each returned JSON.
2. **Ingest Stage A & Emit Stage B (`M × 6 = 18` independent aspect-fork ranking tasks):**
   ```bash
   p-accept subagent prepare-stage-b --work-dir ./p_accept_work
   ```
   Spawn one isolated blind subagent per pending task in `p_accept_work/stage_b/manifest.json` (passing ONLY `prompt_file`).
3. **Ingest Stage B (Plackett-Luce MLE) & Emit Stage C (`3 × 2 = 6` bidirectional A/B + B/A pairwise duels):**
   ```bash
   p-accept subagent prepare-stage-c --work-dir ./p_accept_work
   ```
   Spawn one isolated blind subagent per pending task in `p_accept_work/stage_c/manifest.json` (passing ONLY `prompt_file`).
4. **Stage 2 Best-Paper / Oral Plateau Check (v3.0 — only triggers if Stage 1 reaches `Accept` or `Strong Accept`):**
   ```bash
   p-accept subagent prepare-stage-oral --work-dir ./p_accept_work \
     --oral-refs-dir ./refs_<VENUE>_oral_shared   # omit --fetch-oral when using a pre-fetched shared pool
   ```
   - Inspect `p_accept_work/stage_oral_a/manifest.json`: if `"triggered": true`, run the same blind subagent loop for `stage_oral_a` → `prepare-stage-oral-b` → `stage_oral_b` → `prepare-stage-oral-c` → `stage_oral_c` (unlocking Stage-2 Accepted Score & the `Stage 2 > 50%` Strong Accept gate).
   - If `"triggered": false` (e.g., `below_threshold`, `disabled`, or `unavailable`), proceed directly to `finalize`.
5. **Finalize Stage D (Bayesian Prior-Odds + Arbuzov Noise + Stage-2 Gate + Dashboard PDF/HTML/MD/JSON):**
   ```bash
   p-accept subagent finalize --work-dir ./p_accept_work --lang en   # or --lang zh
   ```
   *(Check progress anytime with `p-accept subagent status --work-dir ./p_accept_work`.)*

**Fast Post-Revision Re-Check Mode (`--recheck`, ~10 Subagents / ~2–3 min):**
- When re-evaluating a freshly revised draft mid-iteration (after a full baseline run has already populated `~/.cache/p-accept/global_dossier_cache.jsonl`), pass **`--recheck`** to `p-accept subagent init` (add `--with-oral` if you also want Stage 2 Oral/DP):
  ```bash
  p-accept subagent init --recheck \
    --candidate /path/to/revised_paper.pdf \
    --refs-dir ./refs_<VENUE>_<PRIOR_YEAR> \
    --venue <VENUE> --year <YEAR> \
    --model subagent:default --lang zh \
    --work-dir ./p_accept_work_recheck --out ./p_accept_recheck.pdf
  ```
- `--recheck` keeps **`K >= 10`, `M = 3`, Vision ON, and Stage C bidirectional pairwise duels ON**, while reusing cached peer dossiers from `~/.cache/p-accept/global_dossier_cache.jsonl` (**1** Stage A subagent for the revised draft), switching Stage B to `--joint-dims` (**3** joint 6-dim ranking subagents instead of 18), and skipping Stage 2 Oral/DP by default (**6** Stage C duels) → **10 subagents total (~2–3 min)**.
- Reserve full Standard Protocol (without `--recheck`: independent 6-dim Stage B + Stage 2 Oral/DP) for initial baseline runs and final pre-submission sign-off. Only enable `--recheck` when the user asks for a fast post-revision check or explicitly approves it.

---

#### Mode 2B — Direct CLI Evaluator (`p-accept evaluate`)

Run the end-to-end P-Accept v3.0 pipeline directly against an external offline backend (this automatically generates `.pdf`, `.html`, `.md`, and `.json`):

```bash
p-accept evaluate \
  --candidate /path/to/my_paper.pdf \
  --refs-dir ./refs_<VENUE>_<PRIOR_YEAR> \
  --venue <VENUE> \
  --year <YEAR> \
  --k 10 \
  --permutations 3 \
  --model codex:gpt-6.2-sol \
  --lang en \
  --out ./p_accept_report.pdf
```

*(Passing `--out ./p_accept_report.pdf` or `--out ./p_accept_report.md` writes all four files: `.pdf`, `.html`, `.md`, and `.json`. Pass `--lang zh` whenever the user prefers a Chinese report. For high-stakes submissions, you may add `--ensemble-model codex:gpt-6.2-astra` for 2-model ensembling. Do **not** pass shortcut/downgrade flags or `--allow-nonstandard-protocol` unless the user explicitly approves.)*

**What P-Accept v3.0 enforces automatically:**
- **Hard Protocol Guard & Reference Pool Audit (`protocol.py`):** Refuses to run with `< 10` unique valid peers, `< 3` permutations, random/off-topic reference pools, or disabled vision/pairwise/aspect-fork checks unless the user explicitly approves `--allow-nonstandard-protocol "<reason>"`. Rejects duplicate PDFs, `< 4`-page non-papers, and candidate self-inclusion, and embeds a tamper-visible **Protocol Compliance Receipt** into every `.pdf`, `.html`, `.md`, and `.json` output.
- **Zero-Leakage Shuffled Blinding & Full Main-Body Preservation (`blind.py`):** Cryptographically shuffles candidate + references into identical opaque `Paper_01..Paper_N` IDs and `doc_01..doc_N/page_m*.jpg` montage paths, preserves complete main bodies up to 150k chars (with 65%/35% head+tail preservation if exceeded, LaTeX fraction protection, single-column reading order, and lowercase line-wrap `references` protection), equalizes visual page-montage budgets to the target venue's reference format, enforces PDF/Markdown modality symmetry, and runs an **automated leakage audit** plus Stage A runtime guards.
- **Strict Offline Isolation & Content-Hashed Cache:** Zero tools, web search disabled, `:online` rejected; unchanged peer dossiers are cached by SHA-256 content hash (`~/.cache/p-accept/eval_cache.jsonl`) while revised drafts auto-invalidate.
- **Four-Stage Comparative Architecture + Stage-2 Top-Tier Standing:**
  - *Stage A (Parallel Forensic Audit):* Full-paper + blind-masked 2×2 interior visual audit capturing `fatal_flaw_severity` and `champion_strength` with explicit anti-clarity-tax guidance.
  - *Stage B (KV-Cached Read-Then-Fork Independent Aspect Ranking):* $M=3$ shuffled cohorts; each permutation warms the server-side KV cache with the shared dossier prefix (`overall` fork) then fans out 5 isolated aspect forks (`novelty`, `methodology`, `experiments`, `clarity`, `veto_resistance`) in parallel—preventing cross-aspect LLM balancing without 6× prefill cost—aggregated via Plackett-Luce MLE.
  - *Stage C (Parallel Bidirectional `A/B + B/A` Pairwise Verification):* Direct full-paper head+tail (25k char) Advocate + Skeptic matchups against 3 stratified accepted anchors (`#2 / #5 / #8`) run in **both** orientations concurrently (exact zero position bias; order-flips scored as `0.5` ties), fused via $\alpha_{\text{pw}} = 0.35$.
  - *Stage D (Prior-Odds + Arbuzov Noise + Pool Strength-of-Schedule (SoS) + Oracle De-Attenuation & Veto Guard):* Adjusts LLRs by $\gamma_v = \sqrt{(\sigma_{\text{AI}}^2 + v_{\text{tr}}/m_{\text{tr}})/(\sigma_{\text{AI}}^2 + v_v/m_v)}$ across 18 built-in venues (`references/venues.yaml`) or any custom `--accept-rate`, applies sublinear domain-aware year-gap recency-drift correction ($\log_2(1 + \min(|\Delta y|, 3))$; `-0.25/yr` cap `-0.50` for ML/NLP/CV, `-0.15/yr` cap `-0.30` for Systems/Arch/SE/Security; `0.0` for same-year pools) plus **Strength-of-Schedule (SoS) reference-pool difficulty calibration** (`compute_pool_sos_offset`, anchored on $N=207$ accepted Stage A dossiers $\mu_q = 0.30$ and Stage B cohort score mean $5.45$, bounded to `[-0.85, +0.85]` logits; `0.0` on balanced pools, positive on Hard/Oral-heavy pools, negative on Soft pools; opt-out via `--no-sos`), propagates finite-$K$/permutation/bootstrap uncertainty into a 90% CI, de-attenuates committee lottery noise $v_v/m_v$ so the headline reported $P(\text{Accept})$ reflects **Oracle Consensus Merit** ($P(s^* > \tau^* \mid \hat{s})$, preserving $\mathbb{E}[P(\text{Accept})] = \pi_v$) while showing the noisy single-shot lottery probability $P_{\text{1-shot}}$ alongside, and maps to tightened veto-guarded Positioning tiers (`Strong Accept` `min_llr = 1.40`).
  - *Stage 2 (Automatic Parallel Best-Paper + Oral / Nominees Standing — Only for `Accept` / `Strong Accept`):* Whenever Stage 1 ends at **Accept** or **Strong Accept**, tell the user clearly: *"Your paper has a strong chance of acceptance, so we are taking a little extra time in parallel to assess its standing among 10 top-tier papers from `<Venue> <PriorYear>`."* P-Accept automatically reuses the exact same parallel blind Stage A+B+C protocol against `K = 10` disjoint top-tier peers—reserving up to `--oral-awards 3` slots for verified official Best / Outstanding / Honorable Mention papers + `7` same-field Orals/Spotlights on AI venues, or expanding across target + nearest sister-venue Best Papers & Nominees on award-only architecture/systems venues (`ISCA`, `MICRO`, `ASPLOS`, `HPCA`, `OSDI`, `SOSP`)—reporting the draft's **Accepted Score** and blind standing vs. the Best Papers **without recalibrating or changing Stage 1's $P(\text{Accept})$**. Retaining the **Strong Accept** positioning label also requires **Stage 2 Accepted Score > 50%** (papers clearing the Stage 1 Strong Accept probability bar with Stage 2 score $\le 50\%$ are capped at **Accept**, with $P(\text{Accept})$ untouched). Use `--oral-refs-dir` for a local folder (local PDFs are auto-matched against bundled preset awards/nominees) or `--no-oral` to skip.

---

### Step 3 — Deliver the Two-Part PDF & HTML Reports + Actionable Diagnostics

Read the generated `p_accept_report.md` (and `.json`), verify that both `p_accept_report.pdf` and `p_accept_report.html` were generated automatically (you can re-render anytime with `p-accept render-pdf p_accept_report.json --lang en|zh --out p_accept_report.pdf` which emits both `.pdf` and `.html`, or HTML-only via `p-accept render-html p_accept_report.json --lang en|zh --out p_accept_report.html`).
- **Full Chinese Mode (`--lang zh`):** When the user chooses Chinese, pass `--lang zh` to `finalize` / `evaluate` / `render-pdf` / `render-html` so all headings, verdict bands, S-curve + hex SVG labels, and compliance receipts render in Simplified Chinese. For a fully cohesive Chinese report, also translate the Part II dossier & pairwise prose fields (`key_strengths`, `key_weaknesses_and_gaps`, `champion_reason`, `fatal_flaw_reason`, pairwise `verdict_rationale`) in a localized JSON copy and re-run `p-accept render-pdf <localized.json> --lang zh --out <out>.pdf` (which updates both `.pdf` and `.html`).

Present to the user:
1. **Dashboard PDF & Standalone HTML Review Reports:** Link prominently to both `p_accept_report.pdf` and `p_accept_report.html` (plus `.md` and `.json`) and confirm the **Protocol Compliance Receipt** (`STANDARD PROTOCOL VERIFIED`, exact `K`, `M`, and mean same-field similarity).
2. **Positioning Verdict & Calibrated Acceptance Probability:** Present the 5-tier venue-calibrated positioning band (**Reject → Borderline Reject → Borderline Accept → Accept → Strong Accept**), headline Oracle Consensus Merit $P(\text{Accept})$ with 90% CI and base-rate lift ratio (plotted on the Page-1 S-curve + hex editorial card), alongside the Single-Shot Committee Lottery $P_{\text{1-shot}}$, listwise/pairwise breakdown, and Arbuzov noise multiplier $\gamma_v$. When Stage 2 ran, also report the draft's **Accepted Score** (percentile, mean rank `#X.X/11`, exact basket mix e.g. `3 Best/Award + 7 Oral`, blind standing vs. the Best Papers, and `#2/#5/#8` top-tier anchor duels) while keeping Stage 1's $P(\text{Accept})$ untouched.
3. **Peer-Anchored Dimension Profile:** Mean rank and peer percentile vs. prior-year accepted papers across **Novelty, Methodology, Experiments, Clarity, Veto Resistance, and Overall Merit**.
4. **Direct Head-to-Head Pairwise Verdicts:** Win/tie/loss outcomes and Advocate/Skeptic verdict summaries against the `#2`, `#5`, and `#8` accepted anchors.
5. **Actionable Revision Priorities:** Concrete strengths where the draft beats accepted peers, the specific technical/empirical gaps hurting its standing, and the **top 3 highest-leverage revisions** before submission.

---

## Honest Limits (tell the user)

- Peer review itself has substantial irreducible noise near the decision cutoff (Arbuzov et al., 2026: even top-10% ICLR papers face ~15–25% single-shot rejection). A strong paper realistically lands in the **45%–75%** range rather than 95%+.
- On held-out unfiltered ICLR 2025 ($N=184$), v2.5/v3.0 achieves strict 6-tier monotonicity (`Desk-Rej 21.5% < Withdrawn 33.9% < Reject 37.4% < Poster 43.1% < Spotlight 47.6% < Oral 58.6%`), Spearman $\rho = 0.493$ ($p = 1.1 \times 10^{-12}$), and `ECE 0.106`.
- On zero-shot Computer Architecture (`ISCA/ASPLOS/MICRO/HPCA`, $N=45$), v2.5/v3.0 separates Best Papers from regular accepted papers at **`AUROC 0.804`** ($p = 0.00051$; `0.773` on 2026 post-cutoff only) with zero architecture retraining, though 15 award papers still carry CI width `[0.64, 0.94]`.
- Treat the output as a calibrated, peer-anchored second opinion with a 90% confidence interval—not an oracle verdict.
