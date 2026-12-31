"""Depth upgrade transitions (QUICK -> STANDARD -> DEEP) for research_planner."""
from __future__ import annotations

import json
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
)
from _rp_state import (  # noqa: E402
    _claim_digest,
    _claim_reverification_ok,
    _current_source_fingerprints,
    _eval_budget_exhaustion,
    _load_research_state,
    _read_claims_raw_map,
    _source_topics_folded,
    _state_lock,
    _verify_cache_reuse_entries,
)

def upgrade_depth(
    project_root: Path,
    *,
    target_depth: str,
    add_core_sources: list[str] | None = None,
    add_rqs: list[str] | None = None,
    add_topics: list[str] | None = None,
    add_required_primary_topics: list[str] | None = None,
    add_topic_aliases: dict[str, list[str]] | None = None,
    kb_rel: str = ".domain-kb",
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    """Incrementally upgrade depth while preserving primary authority & invalidating drifted/stale mappings (R2-14, R2-16)."""
    if target_depth not in C.RESEARCH_DEPTH_MODES:
        raise ValueError(f"Invalid target depth: {target_depth}")
    parsed_add_aliases = E.normalize_topic_aliases(add_topic_aliases)
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=False, allow_subdirs=False)

    with _state_lock(kb_dir, project_root):
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        _, state = _load_research_state(project_root, kb_rel)
        reg_res, claims_res, load_errs = E.load_registry_and_claims(kb_dir, project_root=project_root, plan_state=state)
        old_fps = state.get("source_fingerprints", {})
        live_fps = _current_source_fingerprints(project_root, kb_dir)

        reused_sources: list[str] = []
        invalidated_sources: list[str] = []
        invalidated_reasons: dict[str, str] = {}
        elig_map = reg_res["eligibility_by_id"] if reg_res is not None else {}
        src_map = reg_res["sources_by_id"] if reg_res is not None else {}
        prev_inv_fps = state.get("invalidated_source_fingerprints") or {}

        all_sids = sorted(set(old_fps.keys()) | set(live_fps.keys()) | set((state.get("invalidated_sources") or {}).keys()))
        for sid in all_sids:
            fp_old = old_fps.get(sid)
            fp_live = live_fps.get(sid)
            if fp_live is None:
                invalidated_sources.append(sid)
                invalidated_reasons[sid] = "removed_from_registry"
                continue
            if fp_live.get("live_file_exists") is False:
                invalidated_sources.append(sid)
                invalidated_reasons[sid] = "missing_local_file"
                continue
            if fp_old is None:
                invalidated_sources.append(sid)
                invalidated_reasons[sid] = "uncheckpointed_new_source"
                continue
            hash_changed = bool(fp_live.get("content_hash") and fp_live.get("live_hash") != fp_live.get("content_hash"))
            meta_drift = any(
                fp_old.get(k) != fp_live.get(k)
                for k in ("content_hash", "live_hash", "version", "verification_status", "extraction_status", "semantic_review_status")
            ) or any(
                (k in fp_old) and fp_old.get(k) != fp_live.get(k)
                for k in ("source_role", "source_origin")
            )
            elig = elig_map.get(sid)
            if hash_changed:
                invalidated_sources.append(sid)
                invalidated_reasons[sid] = "content_hash_mismatch"
            elif meta_drift:
                invalidated_sources.append(sid)
                invalidated_reasons[sid] = "source_metadata_or_status_drift"
            elif not elig or not elig.get("substantive_eligible"):
                invalidated_sources.append(sid)
                invalidated_reasons[sid] = f"ineligible_depth:{elig.get('effective_depth', 'NONE') if elig else 'MISSING'}"
            else:
                reused_sources.append(sid)

        # Invalidate external supplementary mappings when PRIMARY_USER_MATERIAL sources change or new local primary sources appear
        affected_pri_ids: set[str] = set()
        affected_pri_topics: set[str] = set()
        for sid in invalidated_sources:
            fp_ref = old_fps.get(sid) or prev_inv_fps.get(sid) or {}
            old_role = fp_ref.get("source_role")
            live_role = (live_fps.get(sid) or {}).get("source_role") or src_map.get(sid, {}).get("source_role")
            if old_role == "PRIMARY_USER_MATERIAL" or live_role == "PRIMARY_USER_MATERIAL":
                affected_pri_ids.add(sid)
                affected_pri_topics.update(_source_topics_folded(src_map.get(sid), fp_ref, is_supplementary=False))
        stale_ext_mappings = dict(state.get("stale_external_mappings") or {})
        if affected_pri_ids or affected_pri_topics:
            for sid, srec in src_map.items():
                if not str(srec.get("source_role") or "").startswith("SUPPLEMENTARY_"):
                    continue
                s_pri_ids = {str(x).strip() for x in (srec.get("primary_source_ids") or []) if str(x).strip()}
                s_topics = _source_topics_folded(srec, is_supplementary=True)
                if (s_pri_ids & affected_pri_ids) or E._topic_overlaps_any(s_topics, affected_pri_topics):
                    stale_ext_mappings[sid] = "affected_by_primary_material_change"
        stale_ext_set = set(stale_ext_mappings.keys())

        invalidated_claims: list[str] = []
        reused_claims: list[str] = []
        prev_inv_claims = {str(x).strip() for x in (state.get("invalidated_claims") or []) if str(x).strip()}
        prev_inv_digs = {str(k): str(v) for k, v in (state.get("invalidated_claim_digests") or {}).items()}
        claims_path = kb_dir / "claims.json"
        if claims_path.is_file() and not C.is_reparse_point(claims_path):
            try:
                cdata = json.loads(claims_path.read_text(encoding="utf-8"))
                invalid_set = set(invalidated_sources)
                reused_set_pre = set(reused_sources)
                clm_summary_map = (
                    {c["claim_id"]: c for c in claims_res.get("claims_summary", [])}
                    if claims_res is not None
                    else {}
                )
                for clm in cdata.get("claims", []):
                    if not isinstance(clm, dict):
                        continue
                    cid = str(clm.get("claim_id") or "")
                    ev_list = list(clm.get("evidence") or [])
                    ev_sids = {str(e.get("source_id") or "") for e in ev_list if isinstance(e, dict)}
                    if not ev_sids and clm.get("source_ids"):
                        ev_sids = {str(s or "") for s in clm["source_ids"]}
                    decl_pri = {str(s or "") for s in (clm.get("primary_source_ids") or [])}
                    decl_sup = {str(s or "") for s in (clm.get("supplementary_source_ids") or [])}
                    all_c_refs = {s for s in (ev_sids | decl_pri | decl_sup) if s}
                    bad_hash = False
                    for e in ev_list:
                        if isinstance(e, dict):
                            sid = str(e.get("source_id") or "")
                            eh = str(e.get("source_content_hash") or "").lower()
                            lh = live_fps.get(sid, {}).get("live_hash", "")
                            if (eh and lh and eh != lh) or lh == "__MISSING__":
                                bad_hash = True
                    not_eligible_clm = cid in clm_summary_map and not clm_summary_map[cid].get("eligible", False)
                    affected_by_stale_ext = bool(
                        (all_c_refs & stale_ext_set) or (decl_pri & affected_pri_ids)
                    )
                    was_previously_invalidated = cid in prev_inv_claims
                    reverified_ok = (
                        _claim_reverification_ok(
                            cid,
                            clm,
                            clean_sids=reused_set_pre,
                            inv_sids=invalid_set,
                            stale_ext_sids=stale_ext_set,
                            live_fps=live_fps,
                            claims_res=claims_res,
                            clm_summary_map=clm_summary_map,
                            prev_digest=prev_inv_digs.get(cid),
                        )
                        if was_previously_invalidated
                        else True
                    )
                    if (
                        bad_hash
                        or (all_c_refs & invalid_set)
                        or not ev_sids
                        or not_eligible_clm
                        or affected_by_stale_ext
                        or (was_previously_invalidated and not reverified_ok)
                        or (claims_res is not None and not claims_res.get("valid"))
                    ):
                        invalidated_claims.append(cid)
                    else:
                        reused_claims.append(cid)
            except (OSError, json.JSONDecodeError):
                load_errs.append("Corrupt claims.json during upgrade")

        # Abort atomically BEFORE mutating checkpoint state if registry/claims failed to load (R3-04)
        if load_errs:
            return {
                "status": "UPGRADE_BLOCKED",
                "target_depth": state.get("requested_depth", target_depth),
                "reused_sources": sorted(reused_sources),
                "invalidated_sources": sorted(invalidated_sources),
                "invalidated_reasons": invalidated_reasons,
                "stale_external_mappings": stale_ext_mappings,
                "reused_claims": sorted(reused_claims),
                "invalidated_claims": sorted(invalidated_claims),
                "load_errors": load_errs,
            }

        # Merge scope additions cleanly and re-open invalidated units
        topics = list(state.get("required_core_topics") or [])
        for t in add_topics or []:
            ts = t.strip()
            if ts and ts not in topics:
                topics.append(ts)
                if ts not in state["pending_units"]:
                    state["pending_units"].append(ts)
        rqs = list(state.get("research_questions") or [])
        for q in add_rqs or []:
            qs = q.strip()
            if qs and qs not in rqs:
                rqs.append(qs)
                if qs not in state["pending_units"]:
                    state["pending_units"].append(qs)
        csids = list(state.get("core_source_ids") or [])
        for s in add_core_sources or []:
            ss = s.strip()
            if ss and ss not in csids:
                csids.append(ss)
        lf_blk = state.setdefault("local_foundation", {})
        cur_req_pri = list(lf_blk.get("required_primary_topics") or [])
        if add_required_primary_topics:
            for pt in add_required_primary_topics:
                pts = pt.strip()
                if pts and pts not in cur_req_pri:
                    cur_req_pri.append(pts)
            lf_blk["required_primary_topics"] = cur_req_pri
        merged_aliases = E.normalize_topic_aliases(lf_blk.get("topic_aliases"))
        if parsed_add_aliases:
            for k, vals in parsed_add_aliases.items():
                existing_k = next((ek for ek in merged_aliases if E._norm_topic(ek) == E._norm_topic(k)), k)
                merged_aliases.setdefault(existing_k, [])
                seen_a = {E._norm_topic(x) for x in merged_aliases[existing_k]}
                for a in vals:
                    an = E._norm_topic(a)
                    if an and an not in seen_a:
                        seen_a.add(an)
                        merged_aliases[existing_k].append(a)
            merged_aliases = E.normalize_topic_aliases(merged_aliases)
        alias_errs = E.validate_topic_aliases_for_required_topics(cur_req_pri, merged_aliases)
        if alias_errs:
            raise ValueError("; ".join(alias_errs))
        if merged_aliases:
            lf_blk["topic_aliases"] = merged_aliases

        # Preserve explicit user budget overrides across depth upgrades and re-evaluate cumulative usage! (R2-16)
        old_bpol = state["budget_policy"]
        overrides = set(old_bpol.get("user_override_limits") or [])
        new_bpol = json.loads(json.dumps(DEFAULT_BUDGETS[target_depth]))
        for grp in ("enforced_limits", "cooperative_deadline", "estimated_limits", "agent_managed_limits"):
            for k, old_v in old_bpol.get(grp, {}).items():
                if k in overrides:
                    new_bpol[grp][k] = old_v
        new_bpol["user_override_limits"] = sorted(overrides)

        # Preserve verified cache ledger entries ONLY for cleanly reused sources (never auto-promote supplementary sources)
        reused_set = set(reused_sources)
        pruned_ledger = [
            e for e in (state.get("cache_reuse_ledger") or [])
            if isinstance(e, dict) and e.get("source_id") in reused_set
        ]
        state["cache_reuse_ledger"] = pruned_ledger
        up_c_pages, up_c_srcs, _, _ = _verify_cache_reuse_entries(pruned_ledger, src_map, live_fps)
        state["cumulative_budget_usage"]["cached_pages_reused"] = int(up_c_pages)
        state["cumulative_budget_usage"]["cached_sources_reused"] = int(up_c_srcs)
        state["cumulative_budget_usage"]["pages_read_total"] = int(state["cumulative_budget_usage"].get("pages_extracted", 0)) + int(up_c_pages)
        state["stale_external_mappings"] = stale_ext_mappings
        state["requested_depth"] = target_depth
        state["required_core_topics"] = topics
        state["research_questions"] = rqs
        state["core_source_ids"] = csids
        state["scope_digest"] = _compute_scope_digest(topics, rqs, csids, list(state.get("operating_modes") or []))
        state["local_foundation_digest"] = _compute_local_foundation_digest(state.get("local_foundation") or {})
        state["budget_policy"] = new_bpol
        exhausted_reasons = _eval_budget_exhaustion(state["cumulative_budget_usage"], new_bpol)
        state["budget_exhausted"] = bool(exhausted_reasons)
        state["budget_exhausted_reasons"] = exhausted_reasons
        state["invalidated_sources"] = invalidated_reasons
        state["invalidated_source_fingerprints"] = {
            sid: (live_fps[sid] if sid in live_fps else old_fps[sid])
            for sid in invalidated_sources
            if (sid in live_fps or sid in old_fps)
        }
        prev_inv_digs = dict(state.get("invalidated_claim_digests") or {})
        claims_raw_up = _read_claims_raw_map(kb_dir)
        state["invalidated_claims"] = sorted(invalidated_claims)
        state["invalidated_claim_digests"] = {
            cid: (prev_inv_digs[cid] if cid in prev_inv_digs else _claim_digest(claims_raw_up[cid]))
            for cid in invalidated_claims
            if (cid in prev_inv_digs or cid in claims_raw_up)
        }
        # Retain fingerprints ONLY for cleanly reused sources (R3-04)
        state["source_fingerprints"] = {sid: live_fps[sid] for sid in reused_sources if sid in live_fps}
        state["checkpoint_generation"] = int(state.get("checkpoint_generation", 1)) + 1
        state["updated_utc"] = C.utc_now_iso()
        C.atomic_write_json(kb_dir / "research-state.json", state, project_root=project_root)

        return {
            "status": "UPGRADED",
            "target_depth": target_depth,
            "reused_sources": sorted(reused_sources),
            "invalidated_sources": sorted(invalidated_sources),
            "invalidated_reasons": invalidated_reasons,
            "stale_external_mappings": stale_ext_mappings,
            "reused_claims": sorted(reused_claims),
            "invalidated_claims": sorted(invalidated_claims),
            "load_errors": load_errs,
        }
