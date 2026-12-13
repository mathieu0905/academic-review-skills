#!/usr/bin/env python3
"""Automate paper anonymization, alias assignment, and per-reviewer order shuffling.

Reads extracted paper texts from `<run_dir>/analysis/text/*.txt`, scrubs obvious
identity/venue/outcome leakage (authors/affiliations header, arXiv stamps,
venue headers/footers, URLs, emails, acknowledgments), assigns randomized
aliases (P01..PNN), and emits:

  - `<run_dir>/blind/texts/Pxx.txt`         (reviewer-visible scrubbed texts)
  - `<run_dir>/blind/manifest.md`           (alias-only manifest, no titles/roles)
  - `<run_dir>/blind/orders/reviewer_k.json`(shuffled reading order per reviewer)
  - `<run_dir>/sealed/blind_map.private.json` (coordinator-only mapping)
  - `<run_dir>/analysis/blinding_limitations.md` (alias-only scrubbing summary)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Patterns scrubbed line-by-line across the document.
LINE_SCRUB_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("arxiv_stamp", re.compile(r"arXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?(?:\s*\[[^\]]+\])?.*", re.IGNORECASE)),
    ("venue_status", re.compile(
        r"^(?:Published as a conference paper at|Accepted (?:to|at|for|in)|"
        r"Appearing in|Proceedings of|To appear in|Under review (?:as|at|for)|"
        r"Preprint\.?\s*Under review|Copyright\s*©|©\s*\d{4}\s*(?:IEEE|ACM|Association)|"
        r"Permission to make digital or hard copies).*",
        re.IGNORECASE,
    )),
    ("venue_header", re.compile(
        r"^(?:ICSE|FSE|ESEC/FSE|ASE|ISSTA|TSE|TOSEM|NeurIPS|ICML|ICLR|ACL|EMNLP|NAACL|CVPR|ICCV|ECCV|AAAI|S&P|CCS|USENIX|OSDI|SOSP|PLDI|POPL|OOPSLA)\s*['’]?\d{2,4}.*$",
        re.IGNORECASE,
    )),
]

URL_RE = re.compile(r"https?://[^\s\)\]>\"']+|www\.[^\s\)\]>\"']+", re.IGNORECASE)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
REPO_HOST_RE = re.compile(r"\b(?:github\.com|gitlab\.com|huggingface\.co|osf\.io|zenodo\.org)/[^\s\)\]>\"']+", re.IGNORECASE)

# Trailing sections that frequently leak identity/funding/institutions.
TRAILING_SECTION_RE = re.compile(
    r"(?im)^(?:\d+(?:\.\d+)?\s+)?(?:Acknowledg?ments?|Funding|Author Contributions?|"
    r"Competing Interests?|Declaration of Competing Interest|Broader Impact and Ethics Statement)\s*$"
)
NEXT_SECTION_RE = re.compile(
    r"(?im)^(?:References|Bibliography|Appendix(?:\s+[A-Z0-9])?|\d+\s+[A-Z][A-Za-z ]{2,40}|[A-Z]\s+[A-Z][A-Za-z ]{2,40})\s*$"
)
ABSTRACT_RE = re.compile(r"(?im)^\s*(?:Abstract|ABSTRACT)\b")
PAGE1_RE = re.compile(r"--- PAGE 1 ---\s*")


def scrub_text(text: str) -> tuple[str, dict[str, Any]]:
    """Best-effort deterministic anonymization preserving all technical content."""
    stats: dict[str, Any] = {
        "header_lines_redacted": 0,
        "pattern_hits": {},
        "urls_redacted": 0,
        "emails_redacted": 0,
        "trailing_sections_redacted": 0,
        "notes": [],
    }

    # 1. Redact author/affiliation block between start (after title line) and Abstract.
    abs_match = ABSTRACT_RE.search(text)
    if abs_match and abs_match.start() < 6000:
        pre = text[: abs_match.start()]
        post = text[abs_match.start() :]
        pre_lines = pre.splitlines()
        cleaned_pre: list[str] = []
        redacted_header = 0
        for line in pre_lines:
            stripped = line.strip()
            if not stripped or PAGE1_RE.fullmatch(stripped):
                cleaned_pre.append(line)
            else:
                redacted_header += 1
        stats["header_lines_redacted"] = redacted_header
        header_stub = "--- PAGE 1 ---\n[TITLE / AUTHOR / AFFILIATION BLOCK REDACTED FOR BLIND REVIEW]\n\n"
        text = header_stub + post
    else:
        stats["notes"].append("Abstract marker not found in first 6000 chars; title/author header may remain.")

    # 2. Strip trailing identity-bearing sections (Acknowledgments, Funding, etc.) up to References/Appendix.
    while True:
        m = TRAILING_SECTION_RE.search(text)
        if not m:
            break
        after_heading = text[m.end() :]
        nxt = NEXT_SECTION_RE.search(after_heading)
        end_pos = m.end() + nxt.start() if nxt else len(text)
        text = text[: m.start()] + "\n[IDENTITY-BEARING SECTION REDACTED FOR BLIND REVIEW]\n\n" + text[end_pos:]
        stats["trailing_sections_redacted"] += 1

    # 3. Line-level venue/arXiv/status scrubbing.
    out_lines: list[str] = []
    for line in text.splitlines():
        replaced = False
        for name, pat in LINE_SCRUB_PATTERNS:
            if pat.search(line.strip()):
                stats["pattern_hits"][name] = stats["pattern_hits"].get(name, 0) + 1
                replaced = True
                break
        if replaced:
            out_lines.append("[VENUE/STATUS LINE REDACTED]")
        else:
            out_lines.append(line)
    text = "\n".join(out_lines)

    # 4. Inline URLs, repo links, and email addresses.
    text, n_url = URL_RE.subn("[URL_REDACTED]", text)
    text, n_repo = REPO_HOST_RE.subn("[REPO_URL_REDACTED]", text)
    text, n_email = EMAIL_RE.subn("[EMAIL_REDACTED]", text)
    stats["urls_redacted"] = n_url + n_repo
    stats["emails_redacted"] = n_email

    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    return text, stats


def build_reviewer_orders(aliases: list[str], num_reviewers: int, rng: random.Random) -> list[list[str]]:
    """Generate distinct balanced reading orders to neutralize position bias."""
    n = len(aliases)
    if n <= 1:
        return [list(aliases) for _ in range(num_reviewers)]

    orders: list[list[str]] = []
    base = list(aliases)
    rng.shuffle(base)
    orders.append(base)
    if num_reviewers >= 2:
        orders.append(list(reversed(base)))

    seen = {tuple(o) for o in orders}
    while len(orders) < num_reviewers:
        # Rotate + local shuffle to diversify first/last positions.
        shift = (len(orders) * max(1, n // max(2, num_reviewers))) % n
        cand = base[shift:] + base[:shift]
        if tuple(cand) in seen:
            cand = list(aliases)
            for _ in range(20):
                rng.shuffle(cand)
                if tuple(cand) not in seen:
                    break
        seen.add(tuple(cand))
        orders.append(cand)
    return orders


def main() -> None:
    parser = argparse.ArgumentParser(description="Anonymize extracted papers and create shuffled reviewer orders.")
    parser.add_argument("run_dir", help="Isolated run directory containing analysis/text/*.txt.")
    parser.add_argument("--input-dir", default="", help="Override extracted text directory (default: <run_dir>/analysis/text).")
    parser.add_argument("--targets", default="", help="Comma-separated target stems or filenames (stored ONLY in sealed map).")
    parser.add_argument("--reviewers", type=int, default=3, help="Number of independent blind reviewers (default: 3).")
    parser.add_argument("--min-peers", type=int, default=3, help="Minimum non-target comparison peer papers required (default: 3; recommended 5-8).")
    parser.add_argument("--allow-small-pool", action="store_true", help="Override minimum peer check (only for tests or explicit user-supplied small sets).")
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed for reproducible alias/order generation.")
    args = parser.parse_args()

    run_dir = Path(args.run_dir).resolve()
    input_dir = Path(args.input_dir).resolve() if args.input_dir else run_dir / "analysis" / "text"
    if not input_dir.is_dir():
        raise SystemExit(f"Input text directory not found: {input_dir}")

    txt_files = sorted(p for p in input_dir.glob("*.txt") if p.is_file())
    if not txt_files:
        raise SystemExit(f"No .txt files found in {input_dir}")

    target_tokens = {
        tok.strip().removesuffix(".pdf").removesuffix(".txt")
        for tok in args.targets.split(",")
        if tok.strip()
    }
    non_target_count = sum(
        1 for p in txt_files if p.stem not in target_tokens and p.name not in target_tokens
    )
    if not args.allow_small_pool:
        if len(txt_files) < args.min_peers + (1 if target_tokens else 0):
            raise SystemExit(
                f"Comparison pool too small ({len(txt_files)} paper(s), {non_target_count} peer(s)). "
                f"Assemble at least {args.min_peers} same-topic top-venue peer papers in sources/ before blinding "
                "(or pass --allow-small-pool only if the user explicitly supplied a small closed set)."
            )
        if target_tokens and non_target_count < args.min_peers:
            raise SystemExit(
                f"Only {non_target_count} non-target peer paper(s) found; need at least {args.min_peers} "
                "same-topic comparison peers before blinding (or pass --allow-small-pool)."
            )

    rng = random.Random(args.seed)
    shuffled_files = list(txt_files)
    rng.shuffle(shuffled_files)

    blind_texts_dir = run_dir / "blind" / "texts"
    orders_dir = run_dir / "blind" / "orders"
    sealed_dir = run_dir / "sealed"
    analysis_dir = run_dir / "analysis"
    for d in (blind_texts_dir, orders_dir, sealed_dir, analysis_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Clean stale blind texts from any earlier aborted attempt in the same dir.
    for old in blind_texts_dir.glob("P*.txt"):
        old.unlink()

    width = max(2, len(str(len(shuffled_files))))
    private_map: list[dict[str, Any]] = []
    manifest_rows: list[dict[str, Any]] = []
    limitations_lines: list[str] = [
        "# Blinding Audit & Limitations (Alias-Only)",
        "",
        "Automated scrubbing removed title/author blocks, arXiv stamps, venue headers, URLs, emails, and acknowledgments.",
        "Technical terminology, method names, and benchmark names are preserved so evaluation remains faithful.",
        "",
        "| Alias | Chars | Header Lines Redacted | URLs/Emails Redacted | Trailing Sections Redacted | Notes |",
        "|---|---:|---:|---:|---:|---|",
    ]

    aliases: list[str] = []
    for idx, src in enumerate(shuffled_files, 1):
        alias = f"P{idx:0{width}d}"
        aliases.append(alias)
        raw = src.read_text(encoding="utf-8", errors="replace")
        scrubbed, stats = scrub_text(raw)
        out_path = blind_texts_dir / f"{alias}.txt"
        out_path.write_text(scrubbed, encoding="utf-8")

        sha256 = hashlib.sha256(scrubbed.encode("utf-8")).hexdigest()[:16]
        stem = src.stem
        is_target = stem in target_tokens or src.name in target_tokens
        private_map.append(
            {
                "alias": alias,
                "source_stem": stem,
                "source_text_path": str(src),
                "is_target": is_target,
                "blind_sha256_prefix": sha256,
                "scrub_stats": stats,
            }
        )
        page_count = scrubbed.count("--- PAGE ")
        manifest_rows.append(
            {
                "alias": alias,
                "file": f"texts/{alias}.txt",
                "pages": page_count,
                "chars": len(scrubbed),
                "sha256_prefix": sha256,
            }
        )
        notes = "; ".join(stats["notes"]) if stats["notes"] else "clean"
        limitations_lines.append(
            f"| {alias} | {len(scrubbed)} | {stats['header_lines_redacted']} | "
            f"{stats['urls_redacted'] + stats['emails_redacted']} | "
            f"{stats['trailing_sections_redacted']} | {notes} |"
        )

    # Write alias-only manifest.
    manifest_lines = [
        "# Blind Review Manifest",
        "",
        f"Batch size: {len(aliases)} anonymized manuscripts.",
        "Evaluate every alias independently using the rubric. Do not attempt to deanonymize.",
        "If you suspect you recognize a manuscript from prior knowledge, record `recognized_paper: \"yes\"`.",
        "",
        "| Alias | File | Pages | Chars | Hash |",
        "|---|---|---:|---:|---|",
    ]
    for row in manifest_rows:
        manifest_lines.append(
            f"| {row['alias']} | `{row['file']}` | {row['pages']} | {row['chars']} | `{row['sha256_prefix']}` |"
        )
    (run_dir / "blind" / "manifest.md").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")

    # Write per-reviewer shuffled reading orders.
    orders = build_reviewer_orders(aliases, max(1, args.reviewers), rng)
    for r_idx, order in enumerate(orders, 1):
        payload = {
            "reviewer_id": f"R{r_idx}",
            "reading_order": order,
            "instruction": "Read and score aliases in this exact sequence to counter position bias.",
        }
        (orders_dir / f"reviewer_{r_idx}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    # Write coordinator-only sealed map.
    sealed_payload = {
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "batch_size": len(aliases),
        "reviewers": max(1, args.reviewers),
        "entries": private_map,
    }
    (sealed_dir / "blind_map.private.json").write_text(
        json.dumps(sealed_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    (analysis_dir / "blinding_limitations.md").write_text(
        "\n".join(limitations_lines) + "\n",
        encoding="utf-8",
    )

    print(
        f"Blinded {len(aliases)} papers into {blind_texts_dir} "
        f"with {len(orders)} shuffled reviewer orders. Sealed map written to {sealed_dir / 'blind_map.private.json'}."
    )


if __name__ == "__main__":
    main()
