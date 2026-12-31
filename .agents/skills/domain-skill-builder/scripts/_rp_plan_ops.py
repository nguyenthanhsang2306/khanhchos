"""Plan initialization, gap recording, external gate checks, and budget reservation for research_planner."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402
import git_privacy as GP  # noqa: E402
from _rp_routing import (  # noqa: E402
    DEFAULT_BUDGETS,
    _compute_local_foundation_digest,
    _compute_scope_digest,
    _project_root_digest,
)
from _rp_state import (  # noqa: E402
    _current_source_fingerprints,
    _load_research_state,
    _state_lock,
)

def init_plan(
    project_root: Path,
    *,
    depth: str = "STANDARD",
    modes: list[str] | None = None,
    core_topics: list[str] | None = None,
    research_questions: list[str] | None = None,
    core_source_ids: list[str] | None = None,
    primary_source_ids: list[str] | None = None,
    required_primary_source_ids: list[str] | None = None,
    required_primary_topics: list[str] | None = None,
    topic_aliases: dict[str, list[str]] | None = None,
    local_only: bool = False,
    no_primary_materials_disclosed: bool = False,
    rq_claim_map: dict[str, list[str]] | None = None,
    budgets: dict[str, Any] | None = None,
    kb_rel: str = ".domain-kb",
    allow_unexcluded: bool = False,
    force_reset: bool = False,
) -> dict[str, Any]:
    if depth not in C.RESEARCH_DEPTH_MODES:
        raise ValueError(f"Invalid research depth: {depth}")
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=True, allow_subdirs=False)
    kb_dir.mkdir(parents=True, exist_ok=True)

    b_policy = json.loads(json.dumps(DEFAULT_BUDGETS[depth]))
    user_override_limits: list[str] = []
    if budgets:
        for k in ("max_sources", "max_documents", "max_pages"):
            if k in budgets and budgets[k] is not None:
                b_policy["enforced_limits"][k] = int(budgets[k])
                user_override_limits.append(k)
        if "max_runtime_seconds" in budgets and budgets["max_runtime_seconds"] is not None:
            b_policy["cooperative_deadline"]["max_runtime_seconds"] = int(budgets["max_runtime_seconds"])
            user_override_limits.append("max_runtime_seconds")
        if "max_context_tokens" in budgets and budgets["max_context_tokens"] is not None:
            b_policy["estimated_limits"]["max_context_tokens"] = int(budgets["max_context_tokens"])
            user_override_limits.append("max_context_tokens")
        for k in ("max_tool_calls", "max_external_queries"):
            if k in budgets and budgets[k] is not None:
                b_policy["agent_managed_limits"][k] = int(budgets[k])
                user_override_limits.append(k)
    b_policy["user_override_limits"] = sorted(set(user_override_limits))

    topics = [t.strip() for t in (core_topics or []) if t.strip()]
    rqs = [q.strip() for q in (research_questions or []) if q.strip()]
    csids = [s.strip() for s in (core_source_ids or []) if s.strip()]
    pri_sids = [s.strip() for s in (primary_source_ids or []) if s.strip()]
    req_pri_sids = [s.strip() for s in (required_primary_source_ids or []) if s.strip()]
    req_pri_topics = [t.strip() for t in (required_primary_topics or []) if t.strip()]
    norm_aliases = E.normalize_topic_aliases(topic_aliases)
    alias_errs = E.validate_topic_aliases_for_required_topics(req_pri_topics, norm_aliases)
    if alias_errs:
        raise ValueError("; ".join(alias_errs))
    modes_clean = modes or ["A"]
    run_id = C.sha256_bytes(f"{_project_root_digest(project_root)}:{depth}:{C.utc_now_iso()}".encode("utf-8"))[:12]

    with _state_lock(kb_dir, project_root):
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        rp = kb_dir / "research-state.json"
        if os.path.lexists(rp) and not force_reset:
            raise ValueError("RESEARCH_STATE_EXISTS: .domain-kb/research-state.json already exists; pass --force-reset or use record-progress / upgrade-depth")

        lf_dict: dict[str, Any] = {
            "primary_source_ids": pri_sids,
            "required_primary_source_ids": req_pri_sids,
            "required_primary_topics": req_pri_topics,
            "local_only_mode": bool(local_only),
            "no_primary_materials_disclosed": bool(no_primary_materials_disclosed),
        }
        if norm_aliases:
            lf_dict["topic_aliases"] = norm_aliases
        state = {
            "schema_version": C.RESEARCH_STATE_SCHEMA_VERSION,
            "run_id": run_id,
            "requested_depth": depth,
            "operating_modes": modes_clean,
            "project_identity": project_root.name,
            "project_root_digest": _project_root_digest(project_root),
            "scope_digest": _compute_scope_digest(topics, rqs, csids, modes_clean),
            "local_foundation_digest": _compute_local_foundation_digest(lf_dict),
            "policy_version": C.GENERATOR_VERSION,
            "required_core_topics": topics,
            "research_questions": rqs,
            "core_source_ids": csids,
            "local_foundation": lf_dict,
            "knowledge_gaps": [],
            "rq_claim_map": {str(k).strip(): [str(x).strip() for x in v if str(x).strip()] for k, v in (rq_claim_map or {}).items() if str(k).strip()},
            "cache_reuse_ledger": [],
            "stale_external_mappings": {},
            "source_fingerprints": _current_source_fingerprints(project_root, kb_dir),
            "completed_units": [],
            "pending_units": list(rqs) or list(topics),
            "budget_policy": b_policy,
            "cumulative_budget_usage": {
                "sources_inspected": 0,
                "documents_extracted": 0,
                "pages_extracted": 0,
                "cached_sources_reused": 0,
                "cached_pages_reused": 0,
                "pages_read_total": 0,
                "reserved_sources": 0,
                "reserved_documents": 0,
                "reserved_pages": 0,
                "runtime_seconds": 0.0,
                "estimated_context_tokens_chars4": 0,
                "tool_calls": 0,
                "external_queries": 0,
            },
            "budget_exhausted": False,
            "budget_exhausted_reasons": [],
            "blocking_gaps": [],
            "invalidated_sources": {},
            "checkpoint_generation": 1,
            "updated_utc": C.utc_now_iso(),
        }
        C.atomic_write_json(rp, state, project_root=project_root)
        return state


def record_gap(
    project_root: Path,
    *,
    gap_id: str,
    gap_type: str,
    topic: str,
    description: str = "",
    primary_source_ids: list[str] | None = None,
    blocking: bool = True,
    resolved: bool = False,
    kb_rel: str = ".domain-kb",
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    """Record or update a Phase C Knowledge Gap in research-state.json."""
    if gap_type not in C.KNOWLEDGE_GAP_TYPES:
        raise ValueError(f"Invalid gap_type '{gap_type}' (expected one of {C.KNOWLEDGE_GAP_TYPES})")
    gid = str(gap_id or "").strip()
    if not gid:
        raise ValueError("gap_id must be non-empty")
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=False, allow_subdirs=False)
    with _state_lock(kb_dir, project_root):
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        _, state = _load_research_state(project_root, kb_rel)
        gaps = [g for g in (state.get("knowledge_gaps") or []) if isinstance(g, dict)]
        entry = {
            "gap_id": gid,
            "gap_type": gap_type,
            "topic": str(topic or "").strip(),
            "description": str(description or "").strip(),
            "primary_source_ids": [str(x).strip() for x in (primary_source_ids or []) if str(x).strip()],
            "blocking": bool(blocking),
            "resolved": bool(resolved),
            "updated_utc": C.utc_now_iso(),
        }
        replaced = False
        for idx, g in enumerate(gaps):
            if g.get("gap_id") == gid:
                gaps[idx] = entry
                replaced = True
                break
        if not replaced:
            gaps.append(entry)
        state["knowledge_gaps"] = gaps
        state["checkpoint_generation"] = int(state.get("checkpoint_generation", 1)) + 1
        state["updated_utc"] = C.utc_now_iso()
        C.atomic_write_json(kb_dir / "research-state.json", state, project_root=project_root)
        return entry


def evaluate_external_research_gate(
    project_root: Path,
    *,
    has_verification_need: bool = False,
    has_safety_concern: bool = False,
    explicit_external_request: bool = False,
    kb_rel: str = ".domain-kb",
) -> dict[str, Any]:
    """Phase D gate: allow external research ONLY on identifiable gaps, verification, safety, or explicit non-offline request."""
    kb_dir, state = _load_research_state(project_root, kb_rel)
    lf = state.get("local_foundation") or {}
    local_only = bool(lf.get("local_only_mode", False))
    no_pri_disclosed = bool(lf.get("no_primary_materials_disclosed", False))
    open_gaps = [g for g in (state.get("knowledge_gaps") or []) if isinstance(g, dict) and not g.get("resolved", False)]
    if local_only:
        return {
            "external_search_allowed": False,
            "reason": "LOCAL_ONLY_MODE",
            "local_only_mode": True,
            "open_gaps": open_gaps,
        }
    reg_res, _, _ = E.load_registry_and_claims(kb_dir, project_root=project_root)
    has_primary = bool(lf.get("primary_source_ids") or (reg_res and reg_res.get("primary_source_ids")))
    if open_gaps or has_verification_need or has_safety_concern or explicit_external_request or no_pri_disclosed or not has_primary:
        return {
            "external_search_allowed": True,
            "reason": "TARGETED_GAP_OR_VERIFICATION" if (open_gaps or has_verification_need or has_safety_concern or explicit_external_request) else "NO_LOCAL_PRIMARY_FOUNDATION",
            "local_only_mode": False,
            "open_gaps": open_gaps,
        }
    return {
        "external_search_allowed": False,
        "reason": "NO_IDENTIFIABLE_GAP",
        "local_only_mode": False,
        "open_gaps": [],
    }


def reserve_budget(
    project_root: Path,
    *,
    sources: int = 0,
    documents: int = 0,
    pages: int = 0,
    kb_rel: str = ".domain-kb",
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    """Fail-closed pre-extraction budget reservation under state lock (R2-16)."""
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=False, allow_subdirs=False)
    with _state_lock(kb_dir, project_root):
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        _, state = _load_research_state(project_root, kb_rel)
        usage = state["cumulative_budget_usage"]
        enf = state["budget_policy"]["enforced_limits"]
        next_src = usage.get("sources_inspected", 0) + usage.get("reserved_sources", 0) + max(0, int(sources))
        next_doc = usage.get("documents_extracted", 0) + usage.get("reserved_documents", 0) + max(0, int(documents))
        next_pg = usage.get("pages_extracted", 0) + usage.get("reserved_pages", 0) + max(0, int(pages))
        exceeded: list[str] = []
        if next_src > enf["max_sources"]:
            exceeded.append(f"max_sources({next_src}>{enf['max_sources']})")
        if next_doc > enf["max_documents"]:
            exceeded.append(f"max_documents({next_doc}>{enf['max_documents']})")
        if next_pg > enf["max_pages"]:
            exceeded.append(f"max_pages({next_pg}>{enf['max_pages']})")
        if exceeded:
            state["budget_exhausted"] = True
            state["budget_exhausted_reasons"] = sorted(set(state.get("budget_exhausted_reasons", []) + exceeded))
            state["checkpoint_generation"] = int(state.get("checkpoint_generation", 1)) + 1
            state["updated_utc"] = C.utc_now_iso()
            C.atomic_write_json(kb_dir / "research-state.json", state, project_root=project_root)
            raise RuntimeError(f"BUDGET_EXCEEDED: {', '.join(exceeded)}")
        usage["reserved_sources"] = usage.get("reserved_sources", 0) + max(0, int(sources))
        usage["reserved_documents"] = usage.get("reserved_documents", 0) + max(0, int(documents))
        usage["reserved_pages"] = usage.get("reserved_pages", 0) + max(0, int(pages))
        state["checkpoint_generation"] = int(state.get("checkpoint_generation", 1)) + 1
        state["updated_utc"] = C.utc_now_iso()
        C.atomic_write_json(kb_dir / "research-state.json", state, project_root=project_root)
        return state
