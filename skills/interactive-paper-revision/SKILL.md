---
name: interactive-paper-revision
description: "Human-in-the-loop, paragraph-by-paragraph academic paper revision with mandatory English+Chinese display and strict user-gated pacing. Use when the user asks to manually review or polish a paper paragraph by paragraph ('人过一遍', '人工改论文', '老样子改论文', '逐段过', '一段段过', 'interactive paper revision', 'manual paper polish'). Never advance to the next paragraph until the user explicitly confirms."
---

# Interactive Paper Revision (Human-in-the-Loop)

Revise an academic manuscript **strictly one paragraph at a time** with the author in the loop. Preserve the author's intent, factual accuracy, and restrained CS/SE writing style while surfacing logic, clarity, and evidence-boundary issues before or alongside edits.

## 1. Iron Rules of Interaction (MUST FOLLOW)

1. **One paragraph per turn**:
   - Present **only the single current paragraph** (never dump multiple paragraphs or an entire section at once).
   - If a paragraph is a short 1–2 line lead-in to a compact bullet list that forms one logical unit, treat that unit as one step, but never bundle unrelated paragraphs.
2. **Mandatory bilingual presentation (English + Chinese)**:
   - Every time you present a paragraph — both on first display and after every revision — output:
     - **Location header**: Section name, paragraph number, and clickable file link with line range.
     - **English text**: Exact current (or newly revised) manuscript text.
     - **Chinese translation**: Faithful, natural Chinese translation that accurately reflects any ambiguity or awkwardness in the English so the author can spot logic/meaning issues immediately.
     - **Brief diagnosis / suggestions** (only on first display or when a concrete issue remains): 2–4 concise, actionable bullet points on logic, clarity, evidence scope, or style. Skip filler praise.
3. **Hard Stop — NEVER auto-advance**:
   - The author often gives multiple incremental comments on the same paragraph across several turns.
   - After applying an edit requested by the author, **ALWAYS stay on the current paragraph**, show the **complete updated English + Chinese version**, and wait for the author's next comment or confirmation.
   - Advance to the next paragraph **ONLY** when the author explicitly says to move on (e.g., "下一段", "ok 下一段", "没问题，下一段吧", "next paragraph").
4. **Show the complete revised paragraph after every file edit**:
   - Whenever you edit the `.tex` / `.md` file on disk, display the full updated paragraph (English + Chinese) in your reply so the author can verify the exact landed text without opening the file.
5. **Section wrap-up checkpoint**:
   - After finishing the last paragraph of a major section (especially Abstract or Introduction), offer a brief whole-section logic/flow check before moving into the next section.

## 2. Substantive Revision Principles

Resolve **argument, placement, and evidence issues** before polishing wording:

- **Story & section roles**:
  - *Introduction*: Establish the gap, motivation, and story cleanly without overloading low-level implementation details.
  - *Method / Benchmark*: Explain both *what* is done and *why* each design choice is needed — clear enough for a reader to follow without drowning in unnecessary minutiae.
  - *Evaluation / Results*: Follow *reader question → comparison setup → measured result → practical implication ("so what?")*. Do not read table cells aloud or write choppy `A vs. B` fragments. Keep exhaustive statistical boilerplate (e.g., detailed p-values already shown in tables) out of main narrative prose unless needed for the claim.
  - *Discussion & Threats*: Keep practical takeaways bounded by measured variables and tie threats to real design risks.
- **Evidence boundaries & factual fidelity**:
  - Keep all numbers, denominators, citation keys, and official benchmark/metric names intact.
  - Never invent evidence or strengthen a claim beyond what is measured.
  - Distinguish observations, mechanism inferences, and practical recommendations.
  - Keep constructs exact: `recall` is not `coverage`, `token use` is not `total cost`, a proxy is not end-to-end correctness, and `significant` is only for a stated statistical test.
  - When a claim, number, or system detail is unclear or questioned, verify it against the paper's tables, codebase, or experiment files rather than guessing.
- **Terminology & paper-facing tone**:
  - Define new tasks, terms, or metrics at first use; avoid unnatural abbreviations; repeat the exact construct name instead of cycling synonyms.
  - Remove defensive "reviewer-response" phrasing so the manuscript reads naturally to any reader.

## 3. Surface Style & Anti-AI Checklist

Apply these rules whenever rewriting manuscript prose:

- **No em dashes (`—` / `---`)** in manuscript prose. Use commas, parentheses (for minor notes only), colons (for definitions/lists), or separate sentences instead.
- **Direct, restrained, evidence-led voice**: Prefer concrete subjects and simple verbs (`We evaluate...`, `Table 3 shows...`, `The ablation reduces...`). Avoid excessive semicolons and slash-separated shorthand.
- **Affirmative boundaries (no rhetorical negative parallelism)**: Avoid `not only... but also`, `not merely...; it is`, `not just... but`, `less about X and more about Y`, and unnecessary `rather than`. State affirmative claims and factual scope boundaries directly.
- **Cut AI filler and hype**:
  - Remove superficial comma + `-ing` tails (`highlighting the importance of`, `underscoring`, `showcasing`, `ensuring`, `thereby enabling` when unmeasured).
  - Delete stacked additive transitions (`Moreover`, `Furthermore`, `Additionally`, `In addition`) unless the additive relation is essential.
  - Avoid forced adjective triads (`robust, scalable, and intelligent`) and promotional/vague vocabulary (`pivotal`, `crucial`, `remarkable`, `groundbreaking`, `evolving landscape`, `serves as a testament`, unanchored `more effectively`).
- **Paragraph cohesion**: One dominant purpose per paragraph; avoid splitting one claim-evidence-implication unit into tiny fragments.

## 4. Standard Turn Template

### When presenting a new paragraph
```markdown
### 当前段：<Section Name> 第 <N> 段（[filename](file:///abs/path#Lx-Ly)）

**英文原文**：
> <exact English paragraph>

**中文翻译**：
> <faithful Chinese translation>

**主要问题 / 修改建议**（如有）：
- <concise point 1>
- <concise point 2>
```

### After applying an edit (stay on the same paragraph!)
```markdown
已按你的要求更新（[filename](file:///abs/path#Lx-Ly)）：

**修改后英文（完整版）**：
> <complete updated English paragraph>

**修改后中文（完整版）**：
> <complete updated Chinese translation>

你看看这一版还有哪里要调？没问题说“下一段”我们再继续。
```
