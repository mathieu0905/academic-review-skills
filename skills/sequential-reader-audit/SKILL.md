---
name: sequential-reader-audit
description: "Audit a paper or long technical document for reading-order logic gaps, undefined-before-use terms, terminology drift, number jumps, and flow clutter using a two-agent sequential reader protocol (Agent A semantically chunks and feeds; Agent B reads strictly in order with zero lookahead)."
---

# Sequential Reader Audit

Single-agent document audits suffer from **hindsight bias** (the curse of knowledge): once an agent reads the whole paper into context, it unconsciously backfills missing definitions from later sections. This skill enforces **strict causal reading order** using two roles:

- **Agent A (Coordinator, Semantic Chunker, Feeder & Reconciler — you):** reads the full manuscript, partitions it semantically into natural reading units, feeds chunks strictly one-by-one to Agent B with zero lookahead, and reconciles Agent B's real-time friction log against the full document (including appendices).
- **Agent B (Blind Sequential Reader — one persistent subagent):** has no file paths and uses no tools; reads only the chunks fed in order, logging exact points of confusion, undefined terms, drift, jumps, and unfulfilled promises as a sharp first-time reviewer would experience them.

Consult [reader_rubric.md](references/reader_rubric.md) for Agent B's system prompt, friction tags, and compact response format.

---

## Workflow

### Step 1: Load and Semantically Chunk the Manuscript (Agent A)

1. Read the full target document in true reading order:
   - For LaTeX projects, start from `main.tex` and follow `\input{}` / `\include{}` in order. Keep `\appendix` aside for Step 4 reconciliation unless the user explicitly asks to audit the appendix sequentially too.
   - For Markdown or plain text, read in document order.
2. **Semantically chunk** the main body yourself (do not use brittle line-count or regex splitting):
   - Aim for **10–22 natural reading units** for a typical 8–12 page paper (roughly 1–3 coherent paragraphs or a self-contained subsection per chunk).
   - **Chunking rules:**
     - Keep Title + Abstract as Chunk 1.
     - Never split mid-argument (keep a claim together with its immediate justification).
     - Keep each Figure/Table (caption + compact table rows) together with the chunk where it is first referenced or visually anchors the text.
     - Strip LaTeX comments (`% ...`) and noisy layout macros (`\setlength`, `\vspace`, etc.) before sending to Agent B, while preserving all technical notation, numbers, equations, and prose verbatim.
   - Keep a private internal map `Chunk k -> file:line_start-line_end` (never send file paths to Agent B).

### Step 2: Spawn One Persistent Blind Reader (Agent B)

1. Call `define_subagent` to create `blind-sequential-reader` with:
   - `EnableWriteTools: false`
   - `EnableMCPTools: false`
   - `EnableSubagentTools: false`
   - `SystemPrompt`: use the exact Blind Sequential Reader prompt from [reader_rubric.md](references/reader_rubric.md).
2. Call `invoke_subagent` once with `TypeName: "blind-sequential-reader"` (and `Model: "inherit"`, or `"flash"` if the user prioritizes speed on a very long draft) passing **only Chunk 1** (clean text, no file paths, no preview of later sections).
3. Save the returned `conversationId` — all subsequent chunks MUST go to this same subagent so its context grows strictly in causal order (`Chunk 1`, `Chunk 1..2`, ..., `Chunk 1..N`).

### Step 3: Sequential Causal Feeding Loop

For each `k = 2 .. N`:
1. Wait for Agent B's reply to Chunk `k - 1` before sending Chunk `k`.
2. Send Chunk `k` via `send_message` using the header:
   ```text
   [CHUNK k — Section: <Section/Subsection Title>]
   <clean chunk text>
   ```
   - Never answer Agent B's questions, never explain terms from later sections, and never reveal what comes next.
3. After receiving Agent B's reply to the final Chunk `N`, send:
   ```text
   [END_OF_MANUSCRIPT]
   No more chunks. Report: (1) any still-unresolved Open Promises, and (2) top 2-3 macro-flow or pacing observations across the whole reading experience.
   ```

### Step 4: Global Reconciliation & Actionable Report (Agent A)

Once Agent B finishes:
1. Review every friction item logged across Chunks `1..N` and `END_OF_MANUSCRIPT` against the **full manuscript and appendices**.
2. Filter out genuine misreadings or false alarms, and classify every valid finding into:
   - **Premature Use (`PREMATURE_USE`):** term, dataset, symbol, or acronym appeared in Chunk `k` before being defined in Chunk `m > k`. Cite both locations.
   - **Unresolved Gap / Appendix-Only (`OMISSION`):** never defined in the main text (or explanation was cut into the appendix, leaving the main text confusing).
   - **Terminology / Notation / Numeric Drift (`DRIFT`):** renamed concept (e.g., `blind solver` vs. `blind student`), notation shift (`\mathcal{C}^+` vs. `C^+`), rounding mismatch (`18.8%` vs. `18.75%`), or unexplained sample-size jump.
   - **Logic / Transition Leap (`LOGIC_LEAP`):** missing reasoning bridge or abrupt topic shift.
   - **Reviewer Red Flag (`SUSPICIOUS_ARTIFACT`):** table/text anomaly a sharp reviewer will immediately question.
   - **Unfulfilled Promise (`UNFULFILLED_PROMISE`):** claim or forward pointer promised earlier and never delivered.
   - **Main-Text Clutter (`FLOW_CLUTTER`):** tangential details that interrupt the core narrative and belong in an appendix.
3. Present a concise, prioritized report to the user (grouped by severity: Must-Fix Logic/Clarity → Reviewer Red Flags → Polish/Clutter), with clickable `file://` links to exact source lines and concrete, drop-in repair suggestions.
4. Offer to apply the approved fixes directly and re-verify (do not edit the manuscript unless the user asked for direct edits).
