"""Native Spawn-Subagent Orchestration Engine for P-Accept v3.0.

Allows any AI agent harness (Antigravity, Claude Code, Codex, Cursor) to run the
full strict-blind, zero-API-key P-Accept protocol (Stage 1 A/B/C + optional Stage 2
Best-Paper / Oral / DP standing + Stage D calibration & PDF/MD/JSON reporting)
via isolated, read-only offline subagents.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import secrets
import sys
from pathlib import Path
from typing import Any

import numpy as np

from p_accept.blind import blind_paper, compute_equalized_cohort_budget, render_blind_page_montages
from p_accept.dossier import (
    DOSSIER_V3_SYSTEM_PROMPT,
    DOSSIER_V3_USER_TEMPLATE,
    TechnicalDossier,
    extract_dossier,
)
from p_accept.evaluators import create_evaluator
from p_accept.evaluators.base import CheckpointStore, extract_json_object
from p_accept.fetchers.datasets import (
    extract_candidate_topic_query,
    fetch_venue_references,
    load_local_pdf_dir,
    suggest_same_field_papers,
)
from p_accept.protocol import (
    STANDARD_MIN_K,
    audit_reference_pool,
    format_protocol_block_error,
    validate_protocol_args,
)
from p_accept.ranking import (
    DIM_RUBRICS,
    DIMENSIONS_V2,
    PAIRWISE_SYSTEM_PROMPT,
    PAIRWISE_USER_TEMPLATE,
    RANKING_FORK_DIM_SUFFIX,
    RANKING_FORK_OVERALL_SUFFIX,
    RANKING_FORK_PREFIX_TEMPLATE,
    RANKING_FORK_SYSTEM_PROMPT,
    RANKING_V3_SYSTEM_PROMPT,
    RANKING_V3_USER_TEMPLATE,
    _head_tail_excerpt,
    run_comparative_ranking,
    run_direct_pairwise_verification,
)

PROMPT_VER = "v3_full_veto"
PW_PROMPT_VER = "v5_pw_mainbody"


def _parse_model_spec(model_spec: str) -> tuple[str, str]:
    if ":" in model_spec:
        prov, mod = model_spec.split(":", 1)
        return ("host-subagent" if prov.lower() in ("host", "subagent") else prov.strip().lower()), mod.strip()
    return "subagent", model_spec.strip()


def _neutralize_header(blind_text: str) -> str:
    if blind_text.startswith("# ["):
        nl = blind_text.find("\n")
        if nl != -1:
            return "# [Manuscript]" + blind_text[nl:]
    return blind_text


def _checkpoint_path(work_dir: Path, custom: str | None = None) -> Path:
    if custom:
        return Path(custom)
    return work_dir / "checkpoint.jsonl"


def _global_dossier_cache_path() -> Path:
    return Path.home() / ".cache" / "p-accept" / "global_dossier_cache.jsonl"


def _write_stage_a_manifest(
    *,
    work_dir: Path,
    stage_name: str,
    cand_raw: Any,
    cand_path: Path,
    refs: list[Any],
    model_spec: str,
    max_chars: int,
    use_vision: bool,
    ckpt: CheckpointStore,
    use_global_cache: bool = True,
) -> dict[str, Any]:
    provider, model = _parse_model_spec(model_spec)
    global_ckpt = CheckpointStore(_global_dossier_cache_path()) if use_global_cache else None
    eff_max_chars, eff_max_montages = compute_equalized_cohort_budget(
        refs, max_body_chars=max_chars, max_montages=3
    )
    if use_vision and cand_path.suffix.lower() != ".pdf":
        use_vision = False

    all_items: list[tuple[bool, Any, Path | None]] = [(True, cand_raw, cand_path)] + [
        (False, r, Path(r.source_path) if r.source_path else None) for r in refs
    ]
    secrets.SystemRandom().shuffle(all_items)

    stage_dir = work_dir / stage_name
    stage_dir.mkdir(parents=True, exist_ok=True)
    montage_root = stage_dir / "montages"
    montage_root.mkdir(parents=True, exist_ok=True)
    out_dir = stage_dir / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    tasks: list[dict[str, Any]] = []
    sealed_tasks: dict[str, Any] = {}
    blind_by_pid: dict[str, str] = {}

    for slot_idx, (_, raw_p, src_p) in enumerate(all_items, start=1):
        slot_id = f"Paper_{slot_idx:02d}"
        bp = blind_paper(raw_p, slot_id, max_body_chars=eff_max_chars, include_title=False, strict=True)
        blind_text = bp.blind_text
        blind_by_pid[raw_p.paper_id] = blind_text
        neutral_text = _neutralize_header(blind_text)

        img_paths: list[str] = []
        if use_vision and src_p is not None and src_p.suffix.lower() == ".pdf" and src_p.exists():
            m_paths = render_blind_page_montages(
                src_p, montage_root / f"doc_{slot_idx:02d}", max_montages=eff_max_montages
            )
            img_paths = [str(mp.resolve()) for mp in m_paths]

        n_imgs = len(img_paths)
        text_sha = hashlib.sha256(neutral_text.encode("utf-8")).hexdigest()[:16]
        cache_key = CheckpointStore.make_key(
            "dossier_v2",
            PROMPT_VER,
            [hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in img_paths] or "txt",
            provider,
            model,
            text_sha,
        )
        is_cached = ckpt.get(cache_key) is not None
        if not is_cached and global_ckpt is not None:
            g_hit = global_ckpt.get(cache_key)
            if g_hit is not None and isinstance(g_hit.get("dossier"), dict):
                copied = dict(g_hit)
                copied["paper_key"] = raw_p.paper_id
                copied.pop("cache_key", None)
                copied.pop("saved_at", None)
                ckpt.put(cache_key, copied)
                is_cached = True

        vision_note = (
            " AND the attached blind-masked interior page images (figures, plots, architecture diagrams, and tables)"
            if n_imgs > 0
            else ""
        )
        user_prompt = DOSSIER_V3_USER_TEMPLATE.format(vision_note=vision_note, blind_text=neutral_text)
        prompt_file = stage_dir / f"doc_{slot_idx:02d}_prompt.txt"
        prompt_file.write_text(
            f"SYSTEM INSTRUCTIONS:\n{DOSSIER_V3_SYSTEM_PROMPT}\n\nUSER TASK:\n{user_prompt}",
            encoding="utf-8",
        )
        exp_out = out_dir / f"{slot_id}.json"

        tasks.append(
            {
                "task_id": slot_id,
                "prompt_file": str(prompt_file.resolve()),
                "image_paths": img_paths,
                "expected_output_path": str(exp_out.resolve()),
                "cached": is_cached,
            }
        )
        sealed_tasks[slot_id] = {
            "paper_key": raw_p.paper_id,
            "cache_key": cache_key,
            "n_imgs": n_imgs, "image_paths": img_paths,
            "expected_output_path": str(exp_out.resolve()),
        }

    manifest = {
        "stage": stage_name,
        "triggered": True,
        "model": model_spec,
        "total_tasks": len(tasks),
        "pending_tasks": sum(1 for t in tasks if not t["cached"]),
        "tasks": tasks,
    }
    (stage_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {
        "eff_max_chars": eff_max_chars,
        "eff_max_montages": eff_max_montages,
        "use_vision": use_vision,
        "blind_by_pid": blind_by_pid,
        "tasks": sealed_tasks,
    }


def _ingest_stage_a_and_prepare_b(
    *,
    work_dir: Path,
    stage_a_name: str,
    stage_b_name: str,
    stage_a_meta: dict[str, Any],
    cand_pid: str,
    ref_pids: list[str],
    model_spec: str,
    permutations: int,
    seed: int,
    ckpt: CheckpointStore,
    joint_dims: bool = False,
    use_global_cache: bool = True,
) -> dict[str, Any]:
    provider, model = _parse_model_spec(model_spec)
    global_ckpt = CheckpointStore(_global_dossier_cache_path()) if use_global_cache else None
    dossiers_by_pid: dict[str, TechnicalDossier] = {}

    missing: list[str] = []
    for task_id, info in stage_a_meta["tasks"].items():
        pid = info["paper_key"]
        ck = info["cache_key"]
        exp_out = Path(info["expected_output_path"])
        if exp_out.exists():
            raw_obj = extract_json_object(exp_out.read_text(encoding="utf-8"))
            from p_accept.dossier import _validate_stage_a_labels
            _validate_stage_a_labels(raw_obj)
            td = TechnicalDossier(paper_key=pid, model=model_spec, dossier=raw_obj)
            td_dict = td.to_dict()
            ckpt.put(ck, td_dict)
            if global_ckpt is not None:
                global_ckpt.put(ck, td_dict)
            dossiers_by_pid[pid] = td
        else:
            cached = ckpt.get(ck)
            if cached is None and global_ckpt is not None:
                g_hit = global_ckpt.get(ck)
                if g_hit is not None and isinstance(g_hit.get("dossier"), dict):
                    copied = dict(g_hit)
                    copied["paper_key"] = pid
                    copied.pop("cache_key", None)
                    copied.pop("saved_at", None)
                    ckpt.put(ck, copied)
                    cached = copied
            if cached is not None and isinstance(cached.get("dossier"), dict):
                dossiers_by_pid[pid] = TechnicalDossier(
                    paper_key=pid,
                    model=cached.get("model", model_spec),
                    dossier=cached["dossier"],
                )
            else:
                missing.append(task_id)

    if missing:
        raise RuntimeError(f"Missing {stage_a_name} outputs for tasks: {', '.join(missing)}")

    cand_dossier = dossiers_by_pid[cand_pid]
    ref_dossiers = [dossiers_by_pid[pid] for pid in ref_pids]
    cohort = [cand_dossier] + ref_dossiers
    n_items = len(cohort)

    stage_b_dir = work_dir / stage_b_name
    stage_b_dir.mkdir(parents=True, exist_ok=True)
    out_dir = stage_b_dir / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    tasks_b: list[dict[str, Any]] = []
    sealed_b: dict[str, Any] = {}

    for perm_idx in range(permutations):
        seed_material = f"{seed}:{cand_dossier.paper_key}:{','.join(ref_pids)}:{perm_idx}"
        perm_seed = int(hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:16], 16)
        rng = random.Random(perm_seed)
        order = list(range(n_items))
        rng.shuffle(order)

        idx_to_anon: dict[int, str] = {}
        anon_ids: list[str] = []
        blocks: list[str] = []
        for pos, item_idx in enumerate(order, start=1):
            aid = f"Paper_{pos:02d}"
            idx_to_anon[item_idx] = aid
            anon_ids.append(aid)
            blocks.append(cohort[item_idx].render_for_comparison(aid))

        dossiers_block = "\n\n".join(blocks)
        block_sha = hashlib.sha256(dossiers_block.encode("utf-8")).hexdigest()[:16]
        shared_prefix = RANKING_FORK_PREFIX_TEMPLATE.format(
            n_papers=n_items,
            id_list_str=", ".join(anon_ids),
            dossiers_block=dossiers_block,
        )

        if joint_dims:
            ck = CheckpointStore.make_key(
                "rank_perm_v2",
                PROMPT_VER,
                provider,
                model,
                block_sha,
                perm_idx,
            )
            is_cached = ckpt.get(ck) is not None
            user_prompt = RANKING_V3_USER_TEMPLATE.format(
                n_papers=n_items,
                id_list_str=", ".join(anon_ids),
                dossiers_block=dossiers_block,
            )
            task_id = f"perm{perm_idx}_joint"
            prompt_file = stage_b_dir / f"{task_id}_prompt.txt"
            prompt_file.write_text(
                f"SYSTEM INSTRUCTIONS:\n{RANKING_V3_SYSTEM_PROMPT}\n\nUSER TASK:\n{user_prompt}",
                encoding="utf-8",
            )
            exp_out = out_dir / f"{task_id}.json"
            tasks_b.append(
                {
                    "task_id": task_id,
                    "dim": "joint",
                    "perm_idx": perm_idx,
                    "anon_ids": anon_ids,
                    "prompt_file": str(prompt_file.resolve()),
                    "image_paths": [],
                    "expected_output_path": str(exp_out.resolve()),
                    "cached": is_cached,
                }
            )
            sealed_b[task_id] = {
                "cache_key": ck,
                "candidate_key": cand_pid,
                "perm_idx": perm_idx,
                "dim": "joint",
                "joint": True,
                "candidate_anon_id": idx_to_anon[0],
                "expected_output_path": str(exp_out.resolve()),
            }
        else:
            for dim in DIMENSIONS_V2:
                ck = CheckpointStore.make_key(
                    "rank_dim_fork_v1",
                    PROMPT_VER,
                    dim,
                    provider,
                    model,
                    block_sha,
                    perm_idx,
                )
                is_cached = ckpt.get(ck) is not None
                if dim == "overall":
                    suffix = RANKING_FORK_OVERALL_SUFFIX.format(
                        n_papers=n_items, rubric=DIM_RUBRICS["overall"]
                    )
                else:
                    suffix = RANKING_FORK_DIM_SUFFIX.format(
                        n_papers=n_items,
                        dim=dim,
                        dim_upper=dim.upper(),
                        rubric=DIM_RUBRICS.get(dim, dim),
                    )
                task_id = f"perm{perm_idx}_{dim}"
                prompt_file = stage_b_dir / f"{task_id}_prompt.txt"
                prompt_file.write_text(
                    f"SYSTEM INSTRUCTIONS:\n{RANKING_FORK_SYSTEM_PROMPT}\n\nUSER TASK:\n{shared_prefix}{suffix}",
                    encoding="utf-8",
                )
                exp_out = out_dir / f"{task_id}.json"
                tasks_b.append(
                    {
                        "task_id": task_id,
                        "dim": dim,
                        "perm_idx": perm_idx,
                        "anon_ids": anon_ids,
                        "prompt_file": str(prompt_file.resolve()),
                        "image_paths": [],
                        "expected_output_path": str(exp_out.resolve()),
                        "cached": is_cached,
                    }
                )
                sealed_b[task_id] = {
                    "cache_key": ck,
                    "candidate_key": cand_pid,
                    "perm_idx": perm_idx,
                    "dim": dim,
                    "candidate_anon_id": idx_to_anon[0],
                    "expected_output_path": str(exp_out.resolve()),
                }

    manifest = {
        "stage": stage_b_name,
        "triggered": True,
        "model": model_spec,
        "total_tasks": len(tasks_b),
        "pending_tasks": sum(1 for t in tasks_b if not t["cached"]),
        "tasks": tasks_b,
    }
    (stage_b_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return sealed_b


def _ingest_stage_b_and_prepare_c(
    *,
    work_dir: Path,
    stage_b_name: str,
    stage_c_name: str,
    stage_a_meta: dict[str, Any],
    stage_b_meta: dict[str, Any],
    cand_pid: str,
    ref_pids: list[str],
    model_spec: str,
    permutations: int,
    seed: int,
    ckpt: CheckpointStore,
    joint_dims: bool = False,
) -> dict[str, Any]:
    from p_accept.cli import _select_pairwise_anchors

    provider, model = _parse_model_spec(model_spec)
    missing: list[str] = []
    for task_id, info in stage_b_meta.items():
        ck = info["cache_key"]
        exp_out = Path(info["expected_output_path"])
        if exp_out.exists():
            parsed = extract_json_object(exp_out.read_text(encoding="utf-8"))
            payload: dict[str, Any] = {
                "candidate_key": info["candidate_key"],
                "perm_idx": info["perm_idx"],
                "candidate_anon_id": info["candidate_anon_id"],
                "model": model_spec,
                "parsed": parsed,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "latency_s": 0.0,
            }
            if not info.get("joint") and info.get("dim") != "joint":
                payload["dim"] = info["dim"]
            ckpt.put(ck, payload)
        elif ckpt.get(ck) is None:
            missing.append(task_id)

    if missing:
        raise RuntimeError(f"Missing {stage_b_name} outputs for tasks: {', '.join(missing)}")

    evaluator = create_evaluator(model_spec)
    blind_by_pid = stage_a_meta["blind_by_pid"]
    images_by_pid = {v["paper_key"]: v["image_paths"] for v in stage_a_meta["tasks"].values()}

    def _stage_images(pid: str):
        return images_by_pid[pid] or None

    cand_dossier = extract_dossier(
        cand_pid, blind_by_pid[cand_pid], evaluator, checkpoint=ckpt, prompt_version=PROMPT_VER, image_paths=_stage_images(cand_pid)
    )
    ref_dossiers = [
        extract_dossier(pid, blind_by_pid[pid], evaluator, checkpoint=ckpt, prompt_version=PROMPT_VER, image_paths=_stage_images(pid))
        for pid in ref_pids
    ]
    rank_res = run_comparative_ranking(
        cand_dossier,
        ref_dossiers,
        evaluator,
        n_permutations=permutations,
        seed=seed,
        checkpoint=ckpt,
        prompt_version=PROMPT_VER,
        workers=1,
        independent_dims=not joint_dims,
    )

    ref_blind_map = {pid: blind_by_pid[pid] for pid in ref_pids}
    anchors = _select_pairwise_anchors(rank_res.ref_ordered_keys, ref_blind_map, n_anchors=3)

    cand_ex = _head_tail_excerpt(blind_by_pid[cand_pid])
    cand_sha = hashlib.sha256(cand_ex.encode("utf-8")).hexdigest()[:16]

    stage_c_dir = work_dir / stage_c_name
    stage_c_dir.mkdir(parents=True, exist_ok=True)
    out_dir = stage_c_dir / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    tasks_c: list[dict[str, Any]] = []
    sealed_c: dict[str, Any] = {}
    duel_num = 0
    for ref_key, ref_text in anchors:
        ref_ex = _head_tail_excerpt(ref_text)
        ref_sha = hashlib.sha256(ref_ex.encode("utf-8")).hexdigest()[:16]
        for cand_is_a in (True, False):
            duel_num += 1
            ck = CheckpointStore.make_key(
                "direct_pw_v2",
                PW_PROMPT_VER,
                provider,
                model,
                cand_sha,
                ref_sha,
                cand_is_a,
            )
            is_cached = ckpt.get(ck) is not None
            text_a, text_b = (cand_ex, ref_ex) if cand_is_a else (ref_ex, cand_ex)
            task_id = f"duel_{duel_num:02d}"
            prompt_file = stage_c_dir / f"{task_id}_prompt.txt"
            user_prompt = PAIRWISE_USER_TEMPLATE.format(text_a=text_a, text_b=text_b)
            prompt_file.write_text(
                f"SYSTEM INSTRUCTIONS:\n{PAIRWISE_SYSTEM_PROMPT}\n\nUSER TASK:\n{user_prompt}",
                encoding="utf-8",
            )
            exp_out = out_dir / f"{task_id}.json"
            tasks_c.append(
                {
                    "task_id": task_id,
                    "prompt_file": str(prompt_file.resolve()),
                    "image_paths": [],
                    "expected_output_path": str(exp_out.resolve()),
                    "cached": is_cached,
                }
            )
            sealed_c[task_id] = {
                "cache_key": ck,
                "candidate_key": cand_pid,
                "ref_key": ref_key,
                "cand_is_a": cand_is_a,
                "expected_output_path": str(exp_out.resolve()),
            }

    manifest = {
        "stage": stage_c_name,
        "triggered": True,
        "model": model_spec,
        "total_tasks": len(tasks_c),
        "pending_tasks": sum(1 for t in tasks_c if not t["cached"]),
        "tasks": tasks_c,
    }
    (stage_c_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return sealed_c


def _ingest_stage_c(
    *,
    stage_c_name: str,
    stage_c_meta: dict[str, Any],
    model_spec: str,
    ckpt: CheckpointStore,
) -> None:
    missing: list[str] = []
    for task_id, info in stage_c_meta.items():
        ck = info["cache_key"]
        exp_out = Path(info["expected_output_path"])
        if exp_out.exists():
            parsed = extract_json_object(exp_out.read_text(encoding="utf-8"))
            ckpt.put(
                ck,
                {
                    "candidate_key": info["candidate_key"],
                    "ref_key": info["ref_key"],
                    "cand_is_a": info["cand_is_a"],
                    "model": model_spec,
                    "parsed": parsed,
                    "latency_s": 0.0,
                },
            )
        elif ckpt.get(ck) is None:
            missing.append(task_id)
    if missing:
        raise RuntimeError(f"Missing {stage_c_name} outputs for tasks: {', '.join(missing)}")


def cmd_subagent_init(args: argparse.Namespace) -> int:
    from p_accept.cli import _load_candidate

    recheck = bool(getattr(args, "recheck", False))
    joint_dims = bool(getattr(args, "joint_dims", False)) or recheck
    no_oral = bool(getattr(args, "no_oral", False)) or (recheck and not bool(getattr(args, "with_oral", False)))
    use_global_cache = not bool(getattr(args, "no_global_cache", False))

    override_reason = (getattr(args, "allow_nonstandard_protocol", None) or "").strip()
    if recheck and not override_reason:
        override_reason = "fast_recheck_mode (joint 6-dim Stage B, Stage 1 only)"
    eval_ns = argparse.Namespace(
        k=args.k,
        permutations=args.permutations,
        ref_selection=args.ref_selection,
        pipeline="v2",
        no_vision=args.no_vision,
        joint_dims=joint_dims,
        no_pairwise=False,
        no_swap_pairwise=False,
        no_noise_scaling=False,
    )
    arg_deviations = validate_protocol_args(eval_ns)
    if arg_deviations and not override_reason:
        print(
            format_protocol_block_error(
                title="Non-standard P-Accept subagent flags detected.",
                violations=arg_deviations,
                next_steps=["Use Standard Protocol defaults (K>=10, M>=3, topic_matched, vision ON)."],
            ),
            file=sys.stderr,
        )
        return 2

    cand_path = Path(args.candidate).resolve()
    cand = _load_candidate(cand_path)
    cand_q = f"{cand.title}\n{cand.abstract or cand.raw_text[:2500]}".strip()
    prior_yr = int(args.ref_year or ((args.year - 1) if args.year else 2025))
    required_k = max(STANDARD_MIN_K, int(args.k)) if not override_reason else max(3, int(args.k))

    if args.refs_dir:
        refs_dir = Path(args.refs_dir).resolve()
    else:
        safe_v = "".join(ch if ch.isalnum() else "_" for ch in args.venue.strip()) or "venue"
        refs_dir = Path(f"./refs_{safe_v}_{prior_yr}").resolve()
        existing = list(refs_dir.glob("*.pdf")) if refs_dir.exists() else []
        if len(existing) < required_k:
            eff_topic = extract_candidate_topic_query(cand, max_terms=5) if args.ref_selection == "topic_matched" else ""
            fetch_venue_references(
                venue=args.venue,
                year=prior_yr,
                out_dir=refs_dir,
                count=required_k,
                topic=eff_topic,
                candidate_text=(cand.abstract or cand.raw_text) if args.ref_selection == "topic_matched" else "",
                candidate_title=cand.title,
                seed=args.seed,
            )

    from p_accept.cli import _load_stage1_pool, enrich_peer_tiers_from_presets
    pool_audit = _load_stage1_pool(cand, refs_dir, venue=args.venue, k=int(args.k),
                                   ref_selection=args.ref_selection, seed=args.seed, auto_fetched=False)
    refs = pool_audit.valid_refs
    enrich_peer_tiers_from_presets(pool_audit.peer_audits, args.venue, ref_year=prior_yr, target_year=args.year)
    tiers = {a.paper_id: a.tier for a in pool_audit.peer_audits}
    if len(refs) < required_k or (pool_audit.low_relevance and not override_reason):
        eff_topic = extract_candidate_topic_query(cand, max_terms=5)
        suggestions = suggest_same_field_papers(
            args.venue, prior_yr, topic=eff_topic, candidate_text=cand.abstract or cand.raw_text, candidate_title=cand.title, limit=10
        )
        print(
            format_protocol_block_error(
                title=f"Reference pool audit failed for {args.venue} {prior_yr}.",
                violations=list(pool_audit.issues) or [f"Only {len(refs)}/{required_k} valid peers."],
                next_steps=[f"Download >= {required_k} same-field accepted PDFs into {refs_dir}."],
            ),
            file=sys.stderr,
        )
        if suggestions:
            refs_dir.mkdir(parents=True, exist_ok=True)
            sug_file = refs_dir / "SUGGESTED_PAPERS_TO_DOWNLOAD.md"
            sug_file.write_text(
                "\n".join(f"{i}. **{s['title']}** — {s['url']}" for i, s in enumerate(suggestions, 1)) + "\n",
                encoding="utf-8",
            )
        return 2

    work_dir = Path(args.work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    ckpt = CheckpointStore(_checkpoint_path(work_dir, args.checkpoint))
    max_chars = int(args.max_chars or 70000)

    stage_a_meta = _write_stage_a_manifest(
        work_dir=work_dir,
        stage_name="stage_a",
        cand_raw=cand,
        cand_path=cand_path,
        refs=refs,
        model_spec=args.model,
        max_chars=max_chars,
        use_vision=not args.no_vision,
        ckpt=ckpt,
        use_global_cache=use_global_cache,
    )

    sealed_dir = work_dir / "sealed"
    sealed_dir.mkdir(parents=True, exist_ok=True)
    state = {
        "candidate_path": str(cand_path),
        "refs_dir": str(refs_dir),
        "oral_refs_dir": str(Path(args.oral_refs_dir).resolve()) if getattr(args, "oral_refs_dir", None) else None,
        "no_oral": no_oral,
        "joint_dims": joint_dims,
        "recheck": recheck,
        "use_global_cache": use_global_cache,
        "no_sos": args.no_sos,
        "venue": args.venue,
        "year": args.year,
        "ref_year": args.ref_year,
        "accept_rate": args.accept_rate,
        "k": int(args.k),
        "permutations": int(args.permutations),
        "model": args.model,
        "lang": args.lang,
        "seed": int(args.seed),
        "max_chars": max_chars,
        "no_vision": bool(args.no_vision),
        "ref_selection": args.ref_selection,
        "allow_nonstandard_protocol": override_reason or None,
        "checkpoint": str(_checkpoint_path(work_dir, args.checkpoint).resolve()),
        "out": str(Path(args.out).resolve()) if args.out else str((work_dir / "p_accept_report.pdf").resolve()),
        "cand_paper_id": cand.paper_id,
        "ref_paper_ids": [r.paper_id for r in refs],
        "peer_tiers": [r.metadata.get("tier") or tiers.get(r.paper_id) or "" for r in refs],
        "stage_a": stage_a_meta,
    }
    (sealed_dir / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    manifest = json.loads((work_dir / "stage_a" / "manifest.json").read_text(encoding="utf-8"))
    cached_n = manifest["total_tasks"] - manifest["pending_tasks"]
    mode_tag = " [FAST RE-CHECK MODE: joint-dims + Stage 1]" if recheck else (" [JOINT-DIMS]" if joint_dims else "")
    print(
        f"Initialized P-Accept subagent run in {work_dir}{mode_tag}\n"
        f"  Stage A manifest: {work_dir / 'stage_a' / 'manifest.json'} "
        f"({manifest['pending_tasks']}/{manifest['total_tasks']} pending, {cached_n} cached)"
    )
    if not state["no_oral"] and not state["oral_refs_dir"]:
        # Check upfront whether bundled presets can auto-fetch Stage 2 award/oral peers
        has_preset_oral = False
        try:
            from p_accept.presets import search_preset_peers
            _pe, _ms = search_preset_peers(
                cand.title or "",
                args.venue,
                target_year=args.year,
                ref_year=args.ref_year,
                top_k=80,
                candidate_title=cand.title or "",
                balanced_tiers=False,
                include_sister_venues=True,
                allowed_tiers=frozenset({"award", "oral", "spotlight"}),
            )
            has_preset_oral = sum(1 for m in _ms if str(m.get("tier") or "").lower() in {"award", "oral", "spotlight"}) >= 10
        except Exception:
            has_preset_oral = False
        if not has_preset_oral:
            print(
                f"  [STAGE 2 HEADS-UP] Bundled presets for {args.venue} do not yet tag Best/Distinguished/Oral papers. "
                f"Stage 2 is REQUIRED by default whenever Stage 1 reaches Accept/Strong Accept — please download 10 recent "
                f"Best/Distinguished/Oral PDFs into a shared folder now and pass --oral-refs-dir <dir> to prepare-stage-oral "
                f"(or re-run init with --oral-refs-dir <dir>)."
            )
    return 0


def cmd_subagent_submit(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    out_path = work_dir / args.stage / "outputs" / f"{args.task_id}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    raw = Path(args.json_file).read_text(encoding="utf-8") if args.json_file else args.json
    parsed = extract_json_object(raw)
    out_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Submitted {args.stage}/{args.task_id} -> {out_path}")
    return 0


def cmd_subagent_prepare_b(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state_path = work_dir / "sealed" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    ckpt = CheckpointStore(state["checkpoint"])

    sealed_b = _ingest_stage_a_and_prepare_b(
        work_dir=work_dir,
        stage_a_name="stage_a",
        stage_b_name="stage_b",
        stage_a_meta=state["stage_a"],
        cand_pid=state["cand_paper_id"],
        ref_pids=state["ref_paper_ids"],
        model_spec=state["model"],
        permutations=state["permutations"],
        seed=state["seed"],
        ckpt=ckpt,
        joint_dims=bool(state.get("joint_dims", False)),
        use_global_cache=bool(state.get("use_global_cache", True)),
    )
    state["stage_b"] = sealed_b
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    manifest = json.loads((work_dir / "stage_b" / "manifest.json").read_text(encoding="utf-8"))
    print(
        f"Prepared Stage B manifest: {work_dir / 'stage_b' / 'manifest.json'} "
        f"({manifest['pending_tasks']}/{manifest['total_tasks']} pending)"
    )
    return 0


def cmd_subagent_prepare_c(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state_path = work_dir / "sealed" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    ckpt = CheckpointStore(state["checkpoint"])

    sealed_c = _ingest_stage_b_and_prepare_c(
        work_dir=work_dir,
        stage_b_name="stage_b",
        stage_c_name="stage_c",
        stage_a_meta=state["stage_a"],
        stage_b_meta=state["stage_b"],
        cand_pid=state["cand_paper_id"],
        ref_pids=state["ref_paper_ids"],
        model_spec=state["model"],
        permutations=state["permutations"],
        seed=state["seed"],
        ckpt=ckpt,
        joint_dims=bool(state.get("joint_dims", False)),
    )
    state["stage_c"] = sealed_c
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    manifest = json.loads((work_dir / "stage_c" / "manifest.json").read_text(encoding="utf-8"))
    print(
        f"Prepared Stage C manifest: {work_dir / 'stage_c' / 'manifest.json'} "
        f"({manifest['pending_tasks']}/{manifest['total_tasks']} pending)"
    )
    return 0


def _check_stage1_triggers_oral(state: dict[str, Any], ckpt: CheckpointStore) -> tuple[bool, str, float]:
    """Deterministically check whether Stage 1 reaches Accept or Strong Accept (0 LLM calls)."""
    try:
        from p_accept.calibration import (
            PriorAdjustedCalibrator,
            compute_year_gap_recency_offset,
        )
        from p_accept.cli import (
            DEFAULT_WEIGHTS_V1_JSON,
            DEFAULT_WEIGHTS_V2_JSON,
            _select_pairwise_anchors,
            lookup_venue_params,
        )

        evaluator = create_evaluator(state["model"])
        sa = state["stage_a"]
        blind_by_pid = sa["blind_by_pid"]
        images_by_pid = {v["paper_key"]: v["image_paths"] for v in sa["tasks"].values()}
        cand_pid = state["cand_paper_id"]
        ref_pids = state["ref_paper_ids"]

        def _dimgs(pid: str):
            return images_by_pid[pid] or None

        c_dos = extract_dossier(cand_pid, blind_by_pid[cand_pid], evaluator, checkpoint=ckpt, prompt_version=PROMPT_VER, image_paths=_dimgs(cand_pid))
        r_dos = [extract_dossier(pid, blind_by_pid[pid], evaluator, checkpoint=ckpt, prompt_version=PROMPT_VER, image_paths=_dimgs(pid)) for pid in ref_pids]
        ranking = run_comparative_ranking(
            c_dos,
            r_dos,
            evaluator,
            n_permutations=state["permutations"],
            seed=state["seed"],
            checkpoint=ckpt,
            prompt_version=PROMPT_VER,
            workers=1,
            independent_dims=not bool(state.get("joint_dims", False)),
        )
        ref_blind_map = {pid: blind_by_pid[pid] for pid in ref_pids}
        anchors = _select_pairwise_anchors(ranking.ref_ordered_keys, ref_blind_map, n_anchors=3)
        pw = run_direct_pairwise_verification(
            cand_pid, blind_by_pid[cand_pid], anchors, evaluator, seed=state["seed"], checkpoint=ckpt, bidirectional=True, workers=1
        )
        weights_path = DEFAULT_WEIGHTS_V2_JSON if DEFAULT_WEIGHTS_V2_JSON.exists() else DEFAULT_WEIGHTS_V1_JSON
        cal = PriorAdjustedCalibrator.load(weights_path)
        yaml_pi, noise_v, n_rev = lookup_venue_params(state["venue"], year=state.get("year"))
        pi_v = float(state["accept_rate"]) if state.get("accept_rate") is not None else yaml_pi
        feat_dict = ranking.feature_dict_v2() if "r_veto_resistance" in cal.feature_names else ranking.feature_dict()
        rec_off, _ = compute_year_gap_recency_offset(
            target_year=state.get("year"), ref_year=state.get("ref_year"), venue=state["venue"]
        )
        from p_accept.cli import _calibrate_stage1
        cal_pred = _calibrate_stage1(
            argparse.Namespace(seed=state["seed"], no_sos=state.get("no_sos", False)), cal, feat_dict,
            [(state["model"], c_dos, ranking)], pw, pi_v, noise_v, n_rev, rec_off,
            ranking.perm_std_overall, state.get("peer_tiers", [""] * len(ref_pids)),
        )
        pos = cal_pred["positioning"]
        label = str(pos.get("label", "Unknown"))
        return label in ("Accept", "Strong Accept"), label, float(cal_pred["p_accept"])
    except Exception as exc:
        print(f"Stage 1 preview unavailable: {exc}", file=sys.stderr)
        # Fail-open toward running Stage 2 if quick check cannot resolve
        return True, "Unknown", 0.0


def _auto_fetch_oral_refs(
    work_dir: Path,
    state: dict[str, Any],
    cand_title: str,
    cand_text: str,
    k: int = 10,
) -> Path | None:
    """Attempt to auto-fetch top-tier (award/oral/spotlight) peers from bundled presets."""
    try:
        from p_accept.presets import download_preset_peers, search_preset_peers

        preset_entry, matches = search_preset_peers(
            cand_text,
            state["venue"],
            target_year=state.get("year"),
            ref_year=state.get("ref_year"),
            top_k=120,
            candidate_title=cand_title,
            balanced_tiers=False,
            include_sister_venues=True,
            allowed_tiers=frozenset({"award", "oral", "spotlight"}),
        )
        if not preset_entry or not matches:
            return None
        top_tiers = {"award", "oral", "spotlight"}
        top_matches = [m for m in matches if str(m.get("tier") or "").lower() in top_tiers]
        if len(top_matches) < k:
            return None
        # Prioritize award > oral > spotlight while preserving similarity order within tier
        tier_rank = {"award": 0, "oral": 1, "spotlight": 2}
        top_matches.sort(key=lambda m: (tier_rank.get(str(m.get("tier") or "").lower(), 9), -float(m.get("similarity", 0.0))))
        oral_cache_dir = work_dir / "oral_refs"
        dl = download_preset_peers(preset_entry, top_matches, k=k, cache_dir=oral_cache_dir, max_attempts=40)
        if len(dl.get("pdf_paths") or []) >= k:
            return oral_cache_dir
        return None
    except Exception:
        return None


def cmd_subagent_prepare_oral(args: argparse.Namespace) -> int:
    from p_accept.cli import _load_candidate

    work_dir = Path(args.work_dir).resolve()
    state_path = work_dir / "sealed" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    ckpt = CheckpointStore(state["checkpoint"])

    # Ingest Stage C first
    _ingest_stage_c(
        stage_c_name="stage_c",
        stage_c_meta=state["stage_c"],
        model_spec=state["model"],
        ckpt=ckpt,
    )

    oral_dir = work_dir / "stage_oral_a"
    oral_dir.mkdir(parents=True, exist_ok=True)
    if getattr(args, "no_oral", False) or state.get("no_oral", False):
        manifest = {"stage": "stage_oral_a", "triggered": False, "reason": "disabled", "tasks": []}
        (oral_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print("Stage 2 Oral/DP skipped (--no-oral explicitly set).")
        return 0

    should_trigger, s1_label, s1_prob = _check_stage1_triggers_oral(state, ckpt)
    if not should_trigger:
        manifest = {
            "stage": "stage_oral_a",
            "triggered": False,
            "reason": "below_threshold",
            "stage1_label": s1_label,
            "stage1_p_accept": round(s1_prob, 4),
            "tasks": [],
        }
        (oral_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"Stage 2 Oral/DP not triggered (Stage 1 verdict: {s1_label}, P(Accept)={s1_prob*100:.1f}%).")
        return 0

    cand_path = Path(state["candidate_path"])
    cand = _load_candidate(cand_path)
    cand_snippet = f"{cand.title}\n{cand.abstract or cand.raw_text[:2500]}"

    raw_oral_dir = args.oral_refs_dir or state.get("oral_refs_dir")
    oral_refs_dir: Path | None = Path(raw_oral_dir).resolve() if raw_oral_dir else None
    if oral_refs_dir is None:
        oral_refs_dir = _auto_fetch_oral_refs(work_dir, state, cand.title or "", cand_snippet, k=10)

    if oral_refs_dir is None:
        manifest = {
            "stage": "stage_oral_a",
            "triggered": False,
            "reason": "missing_oral_refs_dir",
            "stage1_label": s1_label,
            "stage1_p_accept": round(s1_prob, 4),
            "tasks": [],
        }
        (oral_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(
            f"[STAGE 2 ORAL/DP REQUIRED] Stage 1 reached {s1_label} (P(Accept)={s1_prob*100:.1f}%), "
            f"so Stage 2 Best-Paper/Distinguished-Paper/Oral evaluation is REQUIRED by default, "
            f"but no --oral-refs-dir was supplied and bundled presets for {state['venue']} lack award/oral PDFs. "
            f"Assemble 10 Best/Distinguished/Oral PDFs into a folder and re-run with --oral-refs-dir <dir> "
            f"(or pass --no-oral only with explicit user approval)."
        )
        return 2

    from p_accept.cli import _load_stage1_pool
    from p_accept.oral import oral_references
    first = _load_stage1_pool(cand, Path(state["refs_dir"]), venue=state["venue"], k=state["k"],
                              ref_selection=state["ref_selection"], seed=state["seed"], auto_fetched=False)
    pool, cohort_tier = oral_references(
        cand, first.valid_refs, state["venue"], state["ref_year"] or (state["year"] or 2026) - 1,
        directory=Path(oral_refs_dir), fetch=False, k=10)
    oral_refs = pool.valid_refs
    if len(oral_refs) < 10 or pool.low_relevance:
        manifest = {"stage": "stage_oral_a", "triggered": False, "reason": "insufficient_oral_peers", "tasks": []}
        (oral_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"[STAGE 2 ORAL/DP REQUIRED] Only {len(oral_refs)} valid PDFs found in {oral_refs_dir} (need 10 disjoint, relevant top-tier peers).")
        return 2

    stage_oral_a_meta = _write_stage_a_manifest(
        work_dir=work_dir,
        stage_name="stage_oral_a",
        cand_raw=cand,
        cand_path=cand_path,
        refs=oral_refs,
        model_spec=state["model"],
        max_chars=state["max_chars"],
        use_vision=not state["no_vision"],
        ckpt=ckpt,
        use_global_cache=bool(state.get("use_global_cache", True)),
    )
    state["oral_refs_dir"] = str(oral_refs_dir)
    state["oral_ref_paper_ids"] = [r.paper_id for r in oral_refs]
    state["oral_audits"] = [vars(a) for a in pool.peer_audits]
    state["stage_oral_a"] = stage_oral_a_meta
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    manifest = json.loads((oral_dir / "manifest.json").read_text(encoding="utf-8"))
    print(
        f"Prepared Stage 2 Oral/DP Stage A manifest: {oral_dir / 'manifest.json'} "
        f"({manifest['pending_tasks']}/{manifest['total_tasks']} pending; candidate dossier auto-cached)"
    )
    return 0


def cmd_subagent_prepare_oral_b(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state_path = work_dir / "sealed" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    ckpt = CheckpointStore(state["checkpoint"])

    sealed_ob = _ingest_stage_a_and_prepare_b(
        work_dir=work_dir,
        stage_a_name="stage_oral_a",
        stage_b_name="stage_oral_b",
        stage_a_meta=state["stage_oral_a"],
        cand_pid=state["cand_paper_id"],
        ref_pids=state["oral_ref_paper_ids"],
        model_spec=state["model"],
        permutations=state["permutations"],
        seed=state["seed"] + 1000,
        ckpt=ckpt,
        joint_dims=bool(state.get("joint_dims", False)),
        use_global_cache=bool(state.get("use_global_cache", True)),
    )
    state["stage_oral_b"] = sealed_ob
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    manifest = json.loads((work_dir / "stage_oral_b" / "manifest.json").read_text(encoding="utf-8"))
    print(
        f"Prepared Stage 2 Oral/DP Stage B manifest: {work_dir / 'stage_oral_b' / 'manifest.json'} "
        f"({manifest['pending_tasks']}/{manifest['total_tasks']} pending)"
    )
    return 0


def cmd_subagent_prepare_oral_c(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    state_path = work_dir / "sealed" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    ckpt = CheckpointStore(state["checkpoint"])

    sealed_oc = _ingest_stage_b_and_prepare_c(
        work_dir=work_dir,
        stage_b_name="stage_oral_b",
        stage_c_name="stage_oral_c",
        stage_a_meta=state["stage_oral_a"],
        stage_b_meta=state["stage_oral_b"],
        cand_pid=state["cand_paper_id"],
        ref_pids=state["oral_ref_paper_ids"],
        model_spec=state["model"],
        permutations=state["permutations"],
        seed=state["seed"] + 1000,
        ckpt=ckpt,
        joint_dims=bool(state.get("joint_dims", False)),
    )
    state["stage_oral_c"] = sealed_oc
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    manifest = json.loads((work_dir / "stage_oral_c" / "manifest.json").read_text(encoding="utf-8"))
    print(
        f"Prepared Stage 2 Oral/DP Stage C manifest: {work_dir / 'stage_oral_c' / 'manifest.json'} "
        f"({manifest['pending_tasks']}/{manifest['total_tasks']} pending)"
    )
    return 0


def cmd_subagent_finalize(args: argparse.Namespace) -> int:
    from p_accept.cli import cmd_evaluate

    work_dir = Path(args.work_dir).resolve()
    state = json.loads((work_dir / "sealed" / "state.json").read_text(encoding="utf-8"))
    ckpt = CheckpointStore(state["checkpoint"])

    # Ensure Stage C is ingested into checkpoint.jsonl
    _ingest_stage_c(
        stage_c_name="stage_c",
        stage_c_meta=state["stage_c"],
        model_spec=state["model"],
        ckpt=ckpt,
    )

    # Optionally compute Stage 2 Oral/DP standing (does not alter Stage 1 P(Accept), gates Strong Accept > 50%)
    stage2_summary: dict[str, Any] | None = None
    if "stage_oral_c" in state:
        _ingest_stage_c(
            stage_c_name="stage_oral_c",
            stage_c_meta=state["stage_oral_c"],
            model_spec=state["model"],
            ckpt=ckpt,
        )
        evaluator = create_evaluator(state["model"])
        oa = state["stage_oral_a"]
        blind_by_pid = oa["blind_by_pid"]
        images_by_pid = {v["paper_key"]: v["image_paths"] for v in oa["tasks"].values()}
        cand_pid = state["cand_paper_id"]
        oral_pids = state["oral_ref_paper_ids"]

        def _dimgs(pid: str):
            return images_by_pid[pid] or None

        c_dos = extract_dossier(cand_pid, blind_by_pid[cand_pid], evaluator, checkpoint=ckpt, prompt_version=PROMPT_VER, image_paths=_dimgs(cand_pid))
        r_dos = [extract_dossier(pid, blind_by_pid[pid], evaluator, checkpoint=ckpt, prompt_version=PROMPT_VER, image_paths=_dimgs(pid)) for pid in oral_pids]
        oral_rank = run_comparative_ranking(
            c_dos,
            r_dos,
            evaluator,
            n_permutations=state["permutations"],
            seed=state["seed"] + 1000,
            checkpoint=ckpt,
            prompt_version=PROMPT_VER,
            workers=1,
            independent_dims=not bool(state.get("joint_dims", False)),
        )
        from p_accept.cli import _select_pairwise_anchors

        oral_ref_blind_map = {pid: blind_by_pid[pid] for pid in oral_pids}
        oral_anchors = _select_pairwise_anchors(oral_rank.ref_ordered_keys, oral_ref_blind_map, n_anchors=3)
        oral_pw = run_direct_pairwise_verification(
            cand_pid,
            blind_by_pid[cand_pid],
            oral_anchors,
            evaluator,
            seed=state["seed"] + 1000,
            checkpoint=ckpt,
            bidirectional=True,
            workers=1,
        )
        accepted_score_pct = float(oral_rank.dim_percentiles.get("overall", 0.0)) * 100.0
        mean_rank_ov = float(oral_rank.dim_mean_ranks.get("overall", 0.0))
        stage2_summary = {
            "oral_refs_dir": state.get("oral_refs_dir"),
            "n_oral_peers": len(oral_pids),
            "accepted_score_pct": round(accepted_score_pct, 1),
            "mean_rank_overall": round(mean_rank_ov, 2),
            "dim_mean_ranks": {k: round(float(v), 2) for k, v in oral_rank.dim_mean_ranks.items()},
            "dim_percentiles": {k: round(float(v) * 100.0, 1) for k, v in oral_rank.dim_percentiles.items()},
            "pl_margin": round(float(oral_rank.pl_margin), 3),
            "rel_score_z": round(float(oral_rank.rel_score_z), 2),
            "pairwise_win_rate": round(float(oral_pw.pw_win_rate) * 100.0, 1),
            "pairwise_margin_mean": round(float(oral_pw.pw_margin_mean), 2),
            "pairwise_swap_consistency": round(float(oral_pw.swap_consistency_rate) * 100.0, 1),
            "pairwise_anchor_details": oral_pw.anchor_details,
            "passes_strong_accept_gate": accepted_score_pct > 50.0,
        }

    out_path = Path(args.out).resolve() if args.out else Path(state["out"])
    eval_ns = argparse.Namespace(
        candidate=state["candidate_path"],
        refs_dir=state["refs_dir"],
        ref_year=state.get("ref_year"),
        ref_topic="",
        ref_selection=state.get("ref_selection", "topic_matched"),
        venue=state["venue"],
        year=state.get("year"),
        accept_rate=state.get("accept_rate"),
        k=state["k"],
        permutations=state["permutations"],
        model=state["model"],
        ensemble_model=None,
        pipeline="v2",
        no_vision=state.get("no_vision", False),
        joint_dims=bool(state.get("joint_dims", False)),
        no_pairwise=False,
        no_swap_pairwise=False,
        pairwise_alpha=0.35,
        pairwise_weights=None,
        no_noise_scaling=False,
        recency_offset=None,
        weights=None,
        max_chars=state.get("max_chars"),
        workers=1,
        seed=state["seed"],
        checkpoint=state["checkpoint"],
        no_cache=False,
        no_pdf=False,
        no_sos=state.get("no_sos", False),
        no_oral=True,
        staged_oral=({"status": "scored", "accepted_score": accepted_score_pct / 100,
                      "overall_percentile": accepted_score_pct / 100, "k_refs": len(oral_pids),
                      "ranking": oral_rank.to_dict(), "pairwise": oral_pw.to_dict(),
                      "overall_mean_rank": mean_rank_ov, "recency_logit_offset": 0.0,
                      "references": state.get("oral_audits", [])} if stage2_summary else None),
        lang=args.lang or state.get("lang", "en"),
        allow_nonstandard_protocol=state.get("allow_nonstandard_protocol"),
        out=str(out_path),
    )
    rc = cmd_evaluate(eval_ns)
    if rc == 0 and stage2_summary is not None:
        json_path = out_path.with_suffix(".json")
        if json_path.exists():
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            payload["stage2_oral_standing"] = stage2_summary
            # Enforce Stage 2 > 50% gate on Strong Accept label without touching P(Accept)
            pos = payload.get("calibration", {}).get("positioning", {})
            if pos.get("label") == "Strong Accept" and not stage2_summary["passes_strong_accept_gate"]:
                pos["label"] = "Accept"
                pos["tier_index"] = 3
                pos["stage2_capped"] = True
            json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            # Re-render PDF and standalone HTML so Stage 2 DP standing & full forensic details appear in both
            try:
                from p_accept.pdf_report import render_report_pdf
                render_report_pdf(payload, out_path.with_suffix(".pdf"), lang=args.lang or state.get("lang", "en"))
            except Exception as _re:
                print(f"[warn] Stage 2 PDF/HTML re-render failed: {_re}")
        md_path = out_path.with_suffix(".md")
        if md_path.exists():
            s2_lines = [
                "",
                "---",
                "",
                "## Stage 2: Top-Tier / Distinguished Paper (DP) Standing",
                "",
                f"- **Accepted Score (vs. {stage2_summary['n_oral_peers']} Disjoint Distinguished Papers):** **{stage2_summary['accepted_score_pct']:.1f}%** (Mean Overall Rank **#{stage2_summary['mean_rank_overall']:.2f} / {stage2_summary['n_oral_peers'] + 1}**, $\\Delta_{{PL}} = {stage2_summary['pl_margin']:+.3f}$, Z-score `{stage2_summary['rel_score_z']:+.2f}`)",
                f"- **Strong Accept Gate (`Stage 2 > 50%`):** **{'PASS' if stage2_summary['passes_strong_accept_gate'] else 'CAPPED AT ACCEPT'}** *(does not alter Stage 1 $P(\\text{{Accept}})$)*",
                f"- **Stage 2 Pairwise DP Duels (`#2 / #5 / #8`):** Win rate **{stage2_summary['pairwise_win_rate']:.1f}%**, mean margin **`{stage2_summary['pairwise_margin_mean']:+.2f}`**, swap-consistent `{stage2_summary['pairwise_swap_consistency']:.0f}%`",
                "",
                "| Dimension | Stage 2 DP Percentile | Mean Rank (of 11) |",
                "| :--- | :---: | :---: |",
            ]
            for d_name, d_pct in stage2_summary["dim_percentiles"].items():
                s2_lines.append(f"| **{d_name.replace('_', ' ').title()}** | **{d_pct:.1f}%** | {stage2_summary['dim_mean_ranks'][d_name]:.2f} |")
            s2_lines.extend(["", "| DP Anchor Peer | Outcome | Margin | Verdict Summary |", "| :--- | :---: | :---: | :--- |"])
            for ad in stage2_summary["pairwise_anchor_details"]:
                out_lbl = str(ad.get("outcome", "TIE")).upper()
                margin_val = float(ad.get("cand_margin", 0.0))
                s2_lines.append(
                    f"| `{ad.get('ref_key', '')}` | **{out_lbl}** | `{margin_val:+.1f}` | {ad.get('verdict_reason', '')} |"
                )
            md_path.write_text(md_path.read_text(encoding="utf-8") + "\n".join(s2_lines) + "\n", encoding="utf-8")
        print(
            f"\n[Stage 2 Oral/DP Standing] Accepted Score: {stage2_summary['accepted_score_pct']:.1f}% "
            f"(Mean Rank #{stage2_summary['mean_rank_overall']:.2f}/{stage2_summary['n_oral_peers'] + 1}, "
            f"DP Pairwise Win Rate: {stage2_summary['pairwise_win_rate']:.1f}% / Margin {stage2_summary['pairwise_margin_mean']:+.2f}, "
            f"Strong Accept Gate >50%: {'PASS' if stage2_summary['passes_strong_accept_gate'] else 'CAPPED AT ACCEPT'})"
        )
    return rc


def cmd_subagent_status(args: argparse.Namespace) -> int:
    work_dir = Path(args.work_dir).resolve()
    stages = ["stage_a", "stage_b", "stage_c", "stage_oral_a", "stage_oral_b", "stage_oral_c"]
    print(f"P-Accept subagent status ({work_dir}):")
    for st in stages:
        mf = work_dir / st / "manifest.json"
        if not mf.exists():
            continue
        m = json.loads(mf.read_text(encoding="utf-8"))
        if not m.get("triggered", True):
            print(f"  {st:<14}: skipped ({m.get('reason', 'disabled')})")
            continue
        tasks = m.get("tasks", [])
        done = sum(1 for t in tasks if t.get("cached") or Path(t["expected_output_path"]).exists())
        print(f"  {st:<14}: {done}/{len(tasks)} completed")
    return 0


def register_subagent_parser(subparsers: Any) -> None:
    p_sub = subparsers.add_parser(
        "subagent",
        help="Strict-blind zero-API-key staged workflow for AI agent harnesses (init -> prepare-stage-b -> prepare-stage-c -> prepare-stage-oral -> finalize)",
    )
    ss = p_sub.add_subparsers(dest="subagent_cmd", required=True)

    p_init = ss.add_parser("init", help="Initialize blind Stage A manifest and montages")
    p_init.add_argument("--candidate", required=True)
    p_init.add_argument("--refs-dir", default=None)
    p_init.add_argument("--oral-refs-dir", default=None, help="Optional pre-fetched Stage 2 Best/Distinguished/Oral pool directory")
    p_init.add_argument("--no-oral", action="store_true", help="Explicitly disable Stage 2 Oral/DP standing (requires user approval)")
    p_init.add_argument("--venue", required=True)
    p_init.add_argument("--year", type=int, default=None)
    p_init.add_argument("--ref-year", type=int, default=None)
    p_init.add_argument("--accept-rate", type=float, default=None)
    p_init.add_argument("--k", type=int, default=10)
    p_init.add_argument("--permutations", type=int, default=3)
    p_init.add_argument("--model", default="subagent:default")
    p_init.add_argument("--lang", choices=["en", "zh"], default="en")
    p_init.add_argument("--seed", type=int, default=42)
    p_init.add_argument("--max-chars", type=int, default=None)
    p_init.add_argument("--no-vision", action="store_true")
    p_init.add_argument(
        "--joint-dims",
        action="store_true",
        help="Joint 6-dimension Stage B ranking per permutation (3 subagents instead of 18)",
    )
    p_init.add_argument(
        "--recheck",
        action="store_true",
        help="Fast post-revision re-check mode: enables --joint-dims + Stage 1 only (unless --with-oral) while keeping K>=10, M>=3, vision ON, and Stage C pairwise ON",
    )
    p_init.add_argument(
        "--with-oral",
        action="store_true",
        help="Keep Stage 2 Oral/DP enabled even when --recheck is set",
    )
    p_init.add_argument(
        "--no-global-cache",
        action="store_true",
        help="Disable cross-run global Stage A dossier cache (~/.cache/p-accept/global_dossier_cache.jsonl)",
    )
    p_init.add_argument("--ref-selection", choices=["topic_matched", "random"], default="topic_matched")
    p_init.add_argument("--checkpoint", default=None)
    p_init.add_argument("--allow-nonstandard-protocol", default=None)
    p_init.add_argument("--work-dir", required=True)
    p_init.add_argument("--out", default=None)
    p_init.add_argument("--no-sos", action="store_true", help="Disable the pool difficulty adjustment")
    p_init.set_defaults(func=cmd_subagent_init)

    p_submit = ss.add_parser("submit", help="Submit one subagent JSON output")
    p_submit.add_argument("--work-dir", required=True)
    p_submit.add_argument("--stage", required=True)
    p_submit.add_argument("--task-id", required=True)
    p_submit.add_argument("--json", default=None)
    p_submit.add_argument("--json-file", default=None)
    p_submit.set_defaults(func=cmd_subagent_submit)

    p_b = ss.add_parser("prepare-stage-b", help="Ingest Stage A dossiers and emit Stage B ranking manifest")
    p_b.add_argument("--work-dir", required=True)
    p_b.set_defaults(func=cmd_subagent_prepare_b)

    p_c = ss.add_parser("prepare-stage-c", help="Ingest Stage B rankings and emit Stage C bidirectional pairwise manifest")
    p_c.add_argument("--work-dir", required=True)
    p_c.set_defaults(func=cmd_subagent_prepare_c)

    p_oa = ss.add_parser("prepare-stage-oral", help="Ingest Stage C and prepare Stage 2 Oral/DP Stage A manifest (required by default on Accept/Strong Accept)")
    p_oa.add_argument("--work-dir", required=True)
    p_oa.add_argument("--oral-refs-dir", default=None)
    p_oa.add_argument("--no-oral", action="store_true", help="Explicitly skip Stage 2 Oral/DP standing (requires user approval)")
    p_oa.set_defaults(func=cmd_subagent_prepare_oral)

    p_ob = ss.add_parser("prepare-stage-oral-b", help="Ingest Stage 2 Oral A and emit Stage 2 Oral B manifest")
    p_ob.add_argument("--work-dir", required=True)
    p_ob.set_defaults(func=cmd_subagent_prepare_oral_b)

    p_oc = ss.add_parser("prepare-stage-oral-c", help="Ingest Stage 2 Oral B and emit Stage 2 Oral C manifest")
    p_oc.add_argument("--work-dir", required=True)
    p_oc.set_defaults(func=cmd_subagent_prepare_oral_c)

    p_fin = ss.add_parser("finalize", help="Run Stage D calibration and emit final MD/JSON/PDF reports")
    p_fin.add_argument("--work-dir", required=True)
    p_fin.add_argument("--lang", choices=["en", "zh"], default=None)
    p_fin.add_argument("--out", default=None)
    p_fin.set_defaults(func=cmd_subagent_finalize)

    p_st = ss.add_parser("status", help="Show progress of a subagent work directory")
    p_st.add_argument("--work-dir", required=True)
    p_st.set_defaults(func=cmd_subagent_status)
