# Paper Review Evaluation Rubric (4D Top-Venue Protocol)

## Scoring Formula

Use a 10-point scale (one decimal place per dimension; two decimal places for Total):

`Total = 0.20 * Motivation + 0.30 * Novelty + 0.30 * Results & Rigor + 0.20 * Transferable Value`

Keep **Aesthetics** as a separate reference score (0–10); never include it in `Total` unless the user explicitly overrides the formula.

## Blind Joint-Pool Reviewer Protocol

1. Give every independent reviewer the same alias-only batch (`blind/texts/Pxx.txt`), `blind/manifest.md`, its **unique shuffled reading order** (`blind/orders/reviewer_k.json`), and this rubric.
2. Hide target ownership, filenames, authors, affiliations, venue/track, acceptance/rejection outcome, public reviews, historical scores, anchor states, and pool roles. Never disclose whether a user paper is in the batch.
3. Ask every reviewer to act as a complete top-venue reviewer. Do not assign artificial personas (no "strict rigor" vs "generous innovation").
4. **Anti-Hindsight Blind Discipline**: Manuscripts in the batch may come from different years. Judge each manuscript on its intrinsic problem depth, mechanistic insight, empirical rigor, and transferable value—do **not** assume all papers are contemporaneous, and do **not** penalize a focused or foundational paper merely because another manuscript in the batch adds later layers or broader multi-ecosystem scope.
5. **Two-step comparative scoring discipline (anti-fluency bias & mandatory peer comparison)**:
   - **Step A (Horizontal Peer-Comparison Matrix)**: Never judge a paper in isolation. Before writing any numerical score, read the whole batch and extract for every alias **explicitly referencing its closest peer alias(es) `Pxx` in the batch**:
     - `motivation_evidence`: Is the problem/bottleneck real, concrete, and non-trivial compared to peers `Pxx` tackling the same problem, or manufactured to fit the method?
     - `novelty_delta`: What is the exact mechanistic/conceptual delta over the closest peer alias(es) `Pxx` in the batch (stripping away scaling, branding, and engineering packaging)?
     - `results_rigor_evidence`: How do the baselines, ablations, variance/significance, compute/latency cost, and failure analysis compare head-to-head against peers `Pxx` in the batch?
     - `claim_evidence_gap`: Which claims in the Abstract/Introduction are NOT adequately supported by the experiments?
   - **Step B (Parametric Leakage Self-Declaration & Scoring)**: For every alias, explicitly record `recognized_paper` (`"yes"` if you suspect you recognize the specific paper from prior knowledge; `"no"` otherwise), then assign 4D scores, Aesthetics, confidence, main concern, and a global ranking over all aliases.
5. Keep reviewers completely blind to one another until all `reviews/blind_r*.json` files are saved.
6. Run **position-swapped pairwise checks** (`A vs B` AND `B vs A`) only for adjacent ties or high-disagreement pairs, still using aliases only.
7. Run `freeze_blind.py` to validate, compute Kendall's $\tau$, check pairwise consistency, and SHA-256 lock `analysis/precalibration_scores.json` before opening `sealed/blind_map.private.json`.

## Required Reviewer JSON Schema (`reviews/blind_r<k>.json`)

Every blind reviewer MUST emit valid JSON matching this schema so `freeze_blind.py` can validate and aggregate it deterministically:

```json
{
  "reviewer_id": "R1",
  "reading_order_used": ["P04", "P01", "P06"],
  "global_ranking": ["P01", "P04", "P06"],
  "papers": [
    {
      "alias": "P01",
      "recognized_paper": "no",
      "matrix": {
        "motivation_evidence": "Concrete bottleneck quantified in Sec 2 (38% wasted tokens on redundant branches); non-trivial.",
        "novelty_delta": "Introduces bidirectional state pruning instead of greedy beam pruning used in closest peer P04.",
        "results_rigor_evidence": "Beats 4 recent baselines on 3 benchmarks with 3-seed variance and latency breakdown; ablation isolates pruning gate.",
        "claim_evidence_gap": "Claims general cross-language transfer, but only evaluates Python and Java."
      },
      "scores": {
        "motivation": 8.4,
        "novelty": 8.2,
        "results_rigor": 8.5,
        "value": 8.0,
        "aesthetics": 8.6,
        "total": 8.29
      },
      "confidence": "high",
      "main_concern": "Cross-language generalization claim exceeds evaluated languages.",
      "rationale": "Strongest end-to-end evidence in batch with a clear mechanistic delta over P04."
    }
  ]
}
```

## Dimensions

### 1. Motivation & Problem Significance (20%)

Score whether the paper identifies a **real, important, and well-evidenced bottleneck** rather than a contrived gap or incremental twist.

- Reward: empirical/theoretical diagnosis showing *why* existing approaches fail, clear problem formulation, and tight alignment between the diagnosed bottleneck and the proposed method.
- Penalize: circular motivation ("prior work didn't combine X and Y"), toy assumptions, or problems that vanish under a simple strong baseline.

### 2. Novelty & Method Insight (30%)

Score genuinely new mechanisms, formulations, algorithms, architectures, training paradigms, data/evaluation methodologies, or scientific insights.

- Reward: clear mechanistic delta over the closest peer or cited prior work, principled design choices, and conceptual elegance.
- Penalize: pure scaling, benchmark chasing, prompt/hyperparameter tuning disguised as a framework, or assembling known modules without new insight.
- High scores (>= 8.5) require naming the exact mechanism and explaining why it cannot be reduced to engineering packaging.

### 3. Results & Empirical Rigor (30%)

Score whether the experimental (or theoretical) evidence **convincingly proves the paper's claims**.

- Reward: strong and up-to-date baselines under fair budgets, causal ablations that isolate each claimed component, statistical reliability (multi-seed/significance), efficiency/cost transparency, sensitivity/stress tests, failure analysis, and reproducibility details.
- Penalize: cherry-picked datasets, outdated/weak baselines, missing ablations, opaque internal-only claims, unverified overclaiming, or hidden compute/data advantages.
- High scores (>= 8.5) require **zero major Claim–Evidence Gaps** and transparent limitations proportional to claims.

### 4. Transferable Value & Impact (20%)

Score reusable lessons beyond "our system gets +1.5% on Benchmark Z."

- Reward: generalizable design principles, negative findings, diagnostic benchmarks, clean recipes, or artifacts that other researchers and practitioners can adopt.
- Penalize: brittle single-benchmark tricks, closed proprietary claims with low disclosure, or hype/deployment popularity unsupported by transferable insight.

### Aesthetics (Reference Only — Excluded from Total)

Score writing clarity, structure, figure/table readability, notation discipline, and narrative flow. Never let strong Aesthetics inflate Motivation, Novelty, or Results & Rigor.

## Score Anchors

- **9.0–10.0 (`S 夯爆`)**: Paradigm-shifting or field-defining work with airtight evidence and lasting impact.
- **8.3–8.99 (`A 很夯`)**: Clear top-venue accept (oral/spotlight caliber); strong motivation, genuine novelty, and convincing rigor.
- **7.6–8.29 (`B 够硬`)**: Solid top-venue accept / strong borderline-accept; meaningful contribution with minor or fixable gaps.
- **6.8–7.59 (`C 能打`)**: Borderline / weak reject at top venues; credible work but incremental novelty, uneven baselines, or noticeable claim–evidence gaps.
- **< 6.8 (`D 偏拉`)**: Clear reject at top venues; weak motivation, thin novelty, unconvincing experiments, or mostly packaging/marketing.

## Optional SE/ML Four-Point PC Recommendations

Use four-point PC recommendations ONLY when explicitly requested. Keep the 10-point table primary.

- `4 = Accept`: clear accept; remaining flaws do not threaten core claims.
- `3 = Weak Accept`: above bar with material discussion risks.
- `2 = Weak Reject`: credible effort but below bar or too risky.
- `1 = Reject`: core motivation, novelty, or rigor is insufficient.

Warn that coarse 4-point scales compress meaningful quality differences.

## Temporal Lens (Post-Freeze Only)

Identify dates ONLY after freezing blind scores:

- **At-time contribution**: judge novelty and motivation against work reasonably available near the paper's date. Later work cannot erase earlier originality.
- **Current-bar risk**: judge whether the same evidence clears today's venue bar and field saturation.

Report both whenever they diverge.

## Required Output Tables (`$RUN_DIR/REPORT.md`)

### Table 1: Frozen Blind Joint Ranking (titles mapped only in final report)

| Blind Rank | Paper | Motivation (20%) | Novelty (30%) | Results & Rigor (30%) | Value (20%) | Aesthetics (ref) | Frozen Total | SD | Tier | Recognized? |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---|---|

### Table 2: Horizontal Evidence Comparison Matrix

| Paper | Motivation / Bottleneck | Novelty Delta vs Closest Peer | Results & Rigor Highlights | Claim–Evidence Gap |
|---|---|---|---|---|

### Table 3: Fact Reveal, Ruler-Tier & Anti-Hindsight Audit

| Paper | Role | Ruler Tier | Date / Time Lens | Venue / Award / Outcome | Hindsight / Leakage / Review Audit | Effect on Score (`At-Time` / `Current-Bar`) |
|---|---|---|---|---|---|---|

### Table 4: Final Calibrated Joint Ranking (Dual-Lens)

| Final Rank (Current-Bar) | Paper | Role | Ruler Tier | Blind Total | At-Time Total | Current-Bar Total | Confidence | Calibration Reason |
|---:|---|---|---|---:|---:|---:|---|---|

Mark the user's target paper ONLY in Tables 3–4 and the Post-Reveal Ruler-Anchored Target Assessment section. Separate or annotate `scale-ruler` rows clearly, and explicitly contrast the target against (a) `Top-Venue Oral/Spotlight` & `Main Accept` rulers (using their restored `At-Time` standing where relevant) and (b) `Fresh Frontier Preprint` peers (never dismissing recent arXiv work as weak simply for being unreviewed).

## A4 Infographic Prompt Template

```text
生成一张竖版 A4 比例中文信息图，主题是“顶会论文联合盲评：由夯到拉五档排序”。整体风格：高端学术科技评审海报，白底，黑灰主色，少量深蓝和红色强调，排版干净。不要卡通，不要营销风，不要复杂背景。

顶部标题：顶会论文联合盲评五档排序
副标题：评分口径 = 20% 动机痛点 + 30% 方法创新 + 30% 实验扎实度 + 20% 迁移价值；排版美观单独列项不计入总分

中间用 5 个横向档位区块，从上到下排列：
S 档（≥9.0）：夯爆，范式级论文
A 档（8.3–8.99）：很夯，顶会强录用/亮点水准
B 档（7.6–8.29）：够硬，扎实顶会录用水准
C 档（6.8–7.59）：能打，边缘或增量明显
D 档（<6.8）：偏拉，证据薄弱或偏包装拼装

每篇论文用紧凑卡片展示：排名、论文名、盲评冻结分、校准后分数、核心创新关键词。

[insert tiered paper list]

底部小字：多审稿人乱序匿名盲评 + 先填证据矩阵后打分 + SHA-256 冻结后再揭盲校准。
A4 portrait, high-resolution, clean Chinese typography, precise table layout, readable text.
```
