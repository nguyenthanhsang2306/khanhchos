"""Research depth planning, external gate, budget reservation, progress tracking, and completion validator."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402
import git_privacy as GP  # noqa: E402
from _rp_routing import (  # noqa: E402
    DEFAULT_BUDGETS,
    _RESTRAINT_CHECKS,
    _NEGATED_BUILDER_RE,
    _USE_EXISTING_SKILL_VI_ACCENT_RE,
    _USE_EXISTING_SKILL_UNACCENT_RE,
    _USE_EXISTING_SKILL_EN_RE,
    _EXPLICIT_BUILD_OR_UPDATE_RE,
    _BUILDER_ACTION_RE,
    _VI_ACCENT_DUNG_CREATE_RE,
    _VI_UNACCENT_DUNG_CREATE_RE,
    _CENTRAL_MAINT_RE,
    _SUBJECT_DEPTH_MASK_RE,
    _MODE_SWITCH_TARGET_RE,
    _NEGATED_EXPLICIT_DEPTH_ACCENT_RE,
    _NEGATED_EXPLICIT_DEPTH_FOLD_RE,
    _NEGATED_EXPLICIT_DEPTH_DUNG_UNACCENT_RE,
    _EXPLICIT_DEPTH_PATTERNS,
    _NEGATED_DEEP_ACCENT_RE,
    _NEGATED_DEEP_FOLD_RE,
    _NEGATED_QUICK_ACCENT_RE,
    _NEGATED_QUICK_FOLD_RE,
    _PURE_QUESTION_RE,
    _ACTION_CREATION_RE,
    _QUICK_TRIGGER_RE,
    _DEEP_TRIGGER_RE,
    _LORA_RF_CTX_RE,
    _LORA_ML_CTX_RE,
    _infer_sibling_skill,
    select_depth_and_route,
    _project_root_digest,
    _compute_scope_digest,
    _compute_local_foundation_digest,
    _parse_topic_aliases_cli,
)
from _rp_state import (  # noqa: E402
    _claim_digest,
    _read_claims_raw_map,
    _max_bipartite_matching,
    _state_lock,
    _current_source_fingerprints,
    _source_topics_folded,
    _is_removed_source_referenced,
    _claim_reverification_ok,
    _is_quick_hard_ineligible,
    _eval_budget_exhaustion,
    _load_research_state,
    _verify_cache_reuse_entries,
)
from _rp_plan_ops import (  # noqa: E402
    init_plan,
    record_gap,
    evaluate_external_research_gate,
    reserve_budget,
)
from _rp_progress import (  # noqa: E402
    record_progress,
)
from _rp_upgrade import (  # noqa: E402
    upgrade_depth,
)
from _rp_validation import (  # noqa: E402
    validate_depth_completion,
)

def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Research depth planner, budget tracker, and completion verifier.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sel = sub.add_parser("select-depth")
    p_sel.add_argument("--prompt", required=True)
    p_sel.add_argument("--explicit-depth", choices=C.RESEARCH_DEPTH_MODES)
    p_sel.add_argument("--format", choices=("json", "compact"), default="json")

    p_ini = sub.add_parser("init-plan")
    p_ini.add_argument("--project-root", required=True)
    p_ini.add_argument("--depth", choices=C.RESEARCH_DEPTH_MODES, default="STANDARD")
    p_ini.add_argument("--modes", default="A")
    p_ini.add_argument("--core-topics", default="")
    p_ini.add_argument("--research-questions", default="")
    p_ini.add_argument("--core-sources", default="")
    p_ini.add_argument("--primary-sources", default="")
    p_ini.add_argument("--required-primary-sources", default="")
    p_ini.add_argument("--required-primary-topics", default="")
    p_ini.add_argument("--topic-aliases", default="")
    p_ini.add_argument("--local-only", action="store_true")
    p_ini.add_argument("--no-primary-disclosed", action="store_true")
    p_ini.add_argument("--max-sources", type=int)
    p_ini.add_argument("--max-documents", type=int)
    p_ini.add_argument("--max-pages", type=int)
    p_ini.add_argument("--max-runtime-seconds", type=int)
    p_ini.add_argument("--kb-dir", default=".domain-kb")
    p_ini.add_argument("--allow-unexcluded-kb", action="store_true")
    p_ini.add_argument("--force-reset", action="store_true")

    p_gap = sub.add_parser("record-gap")
    p_gap.add_argument("--project-root", required=True)
    p_gap.add_argument("--gap-id", required=True)
    p_gap.add_argument("--gap-type", choices=C.KNOWLEDGE_GAP_TYPES, required=True)
    p_gap.add_argument("--topic", required=True)
    p_gap.add_argument("--description", default="")
    p_gap.add_argument("--primary-sources", default="")
    p_gap.add_argument("--non-blocking", action="store_true")
    p_gap.add_argument("--resolved", action="store_true")
    p_gap.add_argument("--kb-dir", default=".domain-kb")

    p_ext = sub.add_parser("check-external-gate")
    p_ext.add_argument("--project-root", required=True)
    p_ext.add_argument("--verification-need", action="store_true")
    p_ext.add_argument("--safety-concern", action="store_true")
    p_ext.add_argument("--explicit-external-request", action="store_true")
    p_ext.add_argument("--kb-dir", default=".domain-kb")

    p_res = sub.add_parser("reserve-budget")
    p_res.add_argument("--project-root", required=True)
    p_res.add_argument("--sources", type=int, default=0)
    p_res.add_argument("--documents", type=int, default=0)
    p_res.add_argument("--pages", type=int, default=0)
    p_res.add_argument("--kb-dir", default=".domain-kb")

    p_rec = sub.add_parser("record-progress")
    p_rec.add_argument("--project-root", required=True)
    p_rec.add_argument("--completed-unit")
    p_rec.add_argument("--resolved-gap")
    p_rec.add_argument("--sources-delta", type=int, default=0)
    p_rec.add_argument("--documents-delta", type=int, default=0)
    p_rec.add_argument("--pages-delta", type=int, default=0)
    p_rec.add_argument("--cached-sources-delta", type=int, default=0)
    p_rec.add_argument("--cached-pages-delta", type=int, default=0)
    p_rec.add_argument("--cached-source-id")
    p_rec.add_argument("--cached-source-hash")
    p_rec.add_argument("--cached-pages", default="")
    p_rec.add_argument("--cached-from-run", default="")
    p_rec.add_argument("--resolve-stale-sources", default="")
    p_rec.add_argument("--resolve-all-stale-external", action="store_true")
    p_rec.add_argument("--runtime-delta-sec", type=float, default=0.0)
    p_rec.add_argument("--context-tokens-delta", type=int, default=0)
    p_rec.add_argument("--blocking-gap")
    p_rec.add_argument("--expected-generation", type=int)
    p_rec.add_argument("--reconcile-registry", action="store_true")
    p_rec.add_argument("--kb-dir", default=".domain-kb")

    p_up = sub.add_parser("upgrade-depth")
    p_up.add_argument("--project-root", required=True)
    p_up.add_argument("--target-depth", choices=C.RESEARCH_DEPTH_MODES, required=True)
    p_up.add_argument("--add-core-sources", default="")
    p_up.add_argument("--add-rqs", default="")
    p_up.add_argument("--add-topics", default="")
    p_up.add_argument("--add-required-primary-topics", default="")
    p_up.add_argument("--add-topic-aliases", default="")
    p_up.add_argument("--kb-dir", default=".domain-kb")

    p_val = sub.add_parser("validate-depth-completion")
    p_val.add_argument("--project-root", required=True)
    p_val.add_argument("--kb-dir", default=".domain-kb")
    p_val.add_argument("--format", choices=("json", "compact"), default="json")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "select-depth":
            res = select_depth_and_route(args.prompt, explicit_depth=args.explicit_depth)
            if args.format == "compact":
                print(
                    f"ROUTE activate={res['should_activate_builder']} blocked={res['restraint_blocked']} "
                    f"depth={res['depth']} modes={','.join(res['modes'])} sibling={res['suggested_sibling_skill']}"
                )
            else:
                print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        root = C.resolve_project_root(args.project_root)
        if args.cmd == "init-plan":
            budgets = {
                "max_sources": args.max_sources,
                "max_documents": args.max_documents,
                "max_pages": args.max_pages,
                "max_runtime_seconds": args.max_runtime_seconds,
            }
            res = init_plan(
                root,
                depth=args.depth,
                modes=[m.strip() for m in args.modes.split(",") if m.strip()],
                core_topics=[t.strip() for t in args.core_topics.split(",") if t.strip()],
                research_questions=[q.strip() for q in args.research_questions.split(";") if q.strip()],
                core_source_ids=[s.strip() for s in args.core_sources.split(",") if s.strip()],
                primary_source_ids=[s.strip() for s in args.primary_sources.split(",") if s.strip()],
                required_primary_source_ids=[s.strip() for s in args.required_primary_sources.split(",") if s.strip()],
                required_primary_topics=[t.strip() for t in args.required_primary_topics.split(",") if t.strip()],
                topic_aliases=_parse_topic_aliases_cli(args.topic_aliases),
                local_only=args.local_only,
                no_primary_materials_disclosed=args.no_primary_disclosed,
                budgets=budgets,
                kb_rel=args.kb_dir,
                allow_unexcluded=args.allow_unexcluded_kb,
                force_reset=args.force_reset,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        if args.cmd == "record-gap":
            res = record_gap(
                root,
                gap_id=args.gap_id,
                gap_type=args.gap_type,
                topic=args.topic,
                description=args.description,
                primary_source_ids=[s.strip() for s in args.primary_sources.split(",") if s.strip()],
                blocking=not args.non_blocking,
                resolved=args.resolved,
                kb_rel=args.kb_dir,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        if args.cmd == "check-external-gate":
            res = evaluate_external_research_gate(
                root,
                has_verification_need=args.verification_need,
                has_safety_concern=args.safety_concern,
                explicit_external_request=args.explicit_external_request,
                kb_rel=args.kb_dir,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        if args.cmd == "reserve-budget":
            res = reserve_budget(
                root,
                sources=args.sources,
                documents=args.documents,
                pages=args.pages,
                kb_rel=args.kb_dir,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        if args.cmd == "record-progress":
            c_entries: list[dict[str, Any]] | None = None
            if args.cached_source_id:
                pgs = [int(p.strip()) for p in args.cached_pages.split(",") if p.strip()]
                c_entries = [
                    {
                        "source_id": args.cached_source_id,
                        "content_hash": args.cached_source_hash or "",
                        "pages": pgs,
                        "from_run": args.cached_from_run,
                    }
                ]
            res = record_progress(
                root,
                completed_unit=args.completed_unit,
                resolved_gap=args.resolved_gap,
                sources_delta=args.sources_delta,
                documents_delta=args.documents_delta,
                pages_delta=args.pages_delta,
                cached_sources_delta=args.cached_sources_delta,
                cached_pages_delta=args.cached_pages_delta,
                cached_reuse_entries=c_entries,
                resolved_stale_sources=[s.strip() for s in args.resolve_stale_sources.split(",") if s.strip()] or None,
                resolve_all_stale_external=args.resolve_all_stale_external,
                runtime_delta_sec=args.runtime_delta_sec,
                context_tokens_delta=args.context_tokens_delta,
                blocking_gap=args.blocking_gap,
                expected_generation=args.expected_generation,
                reconcile_registry=args.reconcile_registry,
                kb_rel=args.kb_dir,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        if args.cmd == "upgrade-depth":
            res = upgrade_depth(
                root,
                target_depth=args.target_depth,
                add_core_sources=[s.strip() for s in args.add_core_sources.split(",") if s.strip()],
                add_rqs=[q.strip() for q in args.add_rqs.split(";") if q.strip()],
                add_topics=[t.strip() for t in args.add_topics.split(",") if t.strip()],
                add_required_primary_topics=[t.strip() for t in args.add_required_primary_topics.split(",") if t.strip()],
                add_topic_aliases=_parse_topic_aliases_cli(args.add_topic_aliases),
                kb_rel=args.kb_dir,
            )
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0 if res.get("status") == "UPGRADED" else 1
        res = validate_depth_completion(root, kb_rel=args.kb_dir)
        if args.format == "compact":
            print(f"DEPTH_COMPLETION depth={res['depth']} status={res['completion_status']} ready={res['ready']} blockers={len(res['blockers'])}")
            for b in res["blockers"]:
                print(f"BLOCKER: {b}")
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["ready"] else 1
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
