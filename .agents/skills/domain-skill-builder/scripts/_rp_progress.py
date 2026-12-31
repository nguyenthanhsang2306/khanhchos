"""Research progress recording and incremental claim invalidation for research_planner."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402
import git_privacy as GP  # noqa: E402
from _rp_state import (  # noqa: E402
    _claim_digest,
    _claim_reverification_ok,
    _current_source_fingerprints,
    _eval_budget_exhaustion,
    _is_removed_source_referenced,
    _load_research_state,
    _read_claims_raw_map,
    _source_topics_folded,
    _state_lock,
    _verify_cache_reuse_entries,
)

def record_progress(
    project_root: Path,
    *,
    completed_unit: str | None = None,
    resolved_gap: str | None = None,
    sources_delta: int = 0,
    documents_delta: int = 0,
    pages_delta: int = 0,
    cached_sources_delta: int = 0,
    cached_pages_delta: int = 0,
    cached_reuse_entries: list[dict[str, Any]] | None = None,
    resolved_stale_sources: list[str] | None = None,
    resolve_all_stale_external: bool = False,
    release_reserved: bool = True,
    runtime_delta_sec: float = 0.0,
    context_tokens_delta: int = 0,
    tool_calls_delta: int = 0,
    external_queries_delta: int = 0,
    blocking_gap: str | None = None,
    expected_generation: int | None = None,
    reconcile_registry: bool = False,
    kb_rel: str = ".domain-kb",
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=False, allow_subdirs=False)
    with _state_lock(kb_dir, project_root):
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        _, state = _load_research_state(project_root, kb_rel)
        if expected_generation is not None and int(state.get("checkpoint_generation", 1)) != int(expected_generation):
            raise ValueError(
                f"CHECKPOINT_GENERATION_CONFLICT: expected {expected_generation} != actual {state.get('checkpoint_generation')}"
            )
        live_fps = _current_source_fingerprints(project_root, kb_dir)
        reg_res, claims_res, load_errs = E.load_registry_and_claims(kb_dir, project_root=project_root)

        ledger = [dict(x) for x in (state.get("cache_reuse_ledger") or []) if isinstance(x, dict)]
        new_pages = 0
        new_srcs = 0
        if cached_reuse_entries:
            if reg_res is None or load_errs:
                raise ValueError(f"Cannot verify cached_reuse_entries without valid source-registry.json: {load_errs}")
            src_map_reg = reg_res["sources_by_id"]
            _, _, _, check_errs_old = _verify_cache_reuse_entries(ledger, src_map_reg, live_fps)
            if check_errs_old:
                ledger = [e for e in ledger if e.get("source_id") in src_map_reg]
            _, _, _, new_errs = _verify_cache_reuse_entries(cached_reuse_entries, src_map_reg, live_fps)
            if new_errs:
                raise ValueError("Invalid cached_reuse_entries: " + "; ".join(new_errs))
            for new_e in cached_reuse_entries:
                sid = str(new_e["source_id"]).strip()
                chash = str(new_e["content_hash"]).strip().lower()
                pgs = sorted(set(new_e["pages"]))
                merged = False
                for ex in ledger:
                    if ex.get("source_id") == sid and str(ex.get("content_hash") or "").lower() == chash:
                        ex["pages"] = sorted(set(ex.get("pages") or []) | set(pgs))
                        if new_e.get("from_run"):
                            ex["from_run"] = str(new_e["from_run"])
                        merged = True
                        break
                if not merged:
                    ledger.append(
                        {
                            "source_id": sid,
                            "content_hash": chash,
                            "pages": pgs,
                            "from_run": str(new_e.get("from_run") or state.get("run_id") or ""),
                        }
                    )
            new_pages, new_srcs, _, _ = _verify_cache_reuse_entries(ledger, src_map_reg, live_fps)
            state["cache_reuse_ledger"] = ledger

        usage = state["cumulative_budget_usage"]
        usage["sources_inspected"] += max(0, int(sources_delta))
        usage["documents_extracted"] += max(0, int(documents_delta))
        usage["pages_extracted"] += max(0, int(pages_delta))
        if cached_reuse_entries:
            usage["cached_sources_reused"] = int(new_srcs)
            usage["cached_pages_reused"] = int(new_pages)
        else:
            usage["cached_sources_reused"] = usage.get("cached_sources_reused", 0) + max(0, int(cached_sources_delta))
            usage["cached_pages_reused"] = usage.get("cached_pages_reused", 0) + max(0, int(cached_pages_delta))
        if release_reserved:
            usage["reserved_sources"] = max(0, usage.get("reserved_sources", 0) - max(0, int(sources_delta)))
            usage["reserved_documents"] = max(0, usage.get("reserved_documents", 0) - max(0, int(documents_delta)))
            usage["reserved_pages"] = max(0, usage.get("reserved_pages", 0) - max(0, int(pages_delta)))
        usage["runtime_seconds"] = round(float(usage["runtime_seconds"]) + max(0.0, float(runtime_delta_sec)), 2)
        usage["estimated_context_tokens_chars4"] += max(0, int(context_tokens_delta))
        usage["tool_calls"] += max(0, int(tool_calls_delta))
        usage["external_queries"] += max(0, int(external_queries_delta))

        if reconcile_registry and reg_res is not None:
            src_map_r = reg_res["sources_by_id"]
            if (not cached_reuse_entries) and reg_res.get("valid") and (state.get("cache_reuse_ledger") or []):
                claims_raw_pre = _read_claims_raw_map(kb_dir)
                req_pri_pre = {
                    str(x).strip()
                    for x in ((state.get("local_foundation") or {}).get("required_primary_source_ids") or [])
                    if str(x).strip()
                }
                core_pre = {str(x).strip() for x in (state.get("core_source_ids") or []) if str(x).strip()}
                inv_pre = dict(state.get("invalidated_sources") or {})
                old_fps_pre = dict(state.get("source_fingerprints") or {})
                inv_fp_pre = dict(state.get("invalidated_source_fingerprints") or {})
                cleaned_ledger: list[dict[str, Any]] = []
                pruned_ledger = False
                for ce in state.get("cache_reuse_ledger") or []:
                    if not isinstance(ce, dict):
                        cleaned_ledger.append(ce)
                        continue
                    csid = str(ce.get("source_id") or "").strip()
                    chash_e = str(ce.get("content_hash") or "").strip().lower()
                    csrc = src_map_r.get(csid)
                    clive = live_fps.get(csid, {})
                    reg_h = str(csrc.get("content_hash") or "").strip().lower() if csrc else ""
                    if (
                        csrc is not None
                        and reg_h
                        and chash_e != reg_h
                        and clive.get("live_file_exists") is not False
                        and ((not csrc.get("local_path")) or clive.get("live_hash") == reg_h)
                    ):
                        pruned_ledger = True
                        continue
                    if csrc is None:
                        still_ref_c = _is_removed_source_referenced(
                            csid,
                            old_fps_pre.get(csid) or inv_fp_pre.get(csid),
                            core_set=core_pre,
                            req_pri_set=req_pri_pre,
                            claims_raw=claims_raw_pre,
                            src_map_reg=src_map_r,
                        )
                        if not still_ref_c:
                            pruned_ledger = True
                            continue
                    cleaned_ledger.append(ce)
                if pruned_ledger:
                    state["cache_reuse_ledger"] = cleaned_ledger
            srcs = list(src_map_r.values())
            total_reg_pages = sum(len(s.get("pages_read") or []) for s in srcs)
            ver_c_pages, ver_c_srcs, _, _ = _verify_cache_reuse_entries(state.get("cache_reuse_ledger") or [], src_map_r, live_fps)
            if (not cached_reuse_entries) and reg_res.get("valid"):
                usage["cached_pages_reused"] = int(ver_c_pages)
                usage["cached_sources_reused"] = int(ver_c_srcs)
            covered_pages = usage["pages_extracted"] + ver_c_pages
            if total_reg_pages > covered_pages:
                usage["pages_extracted"] += total_reg_pages - covered_pages
            covered_srcs = usage["sources_inspected"] + ver_c_srcs
            if len(srcs) > covered_srcs:
                usage["sources_inspected"] += len(srcs) - covered_srcs

        usage["pages_read_total"] = int(usage.get("pages_extracted", 0)) + int(usage.get("cached_pages_reused", 0))

        if completed_unit:
            if completed_unit not in state["completed_units"]:
                state["completed_units"].append(completed_unit)
            if completed_unit in state["pending_units"]:
                state["pending_units"].remove(completed_unit)
        if blocking_gap and blocking_gap not in state["blocking_gaps"]:
            state["blocking_gaps"].append(blocking_gap)
        if resolved_gap:
            if resolved_gap in state["blocking_gaps"]:
                state["blocking_gaps"].remove(resolved_gap)
            for g in state.get("knowledge_gaps") or []:
                if isinstance(g, dict) and g.get("gap_id") == resolved_gap:
                    g["resolved"] = True
                    g["updated_utc"] = C.utc_now_iso()

        stale_ext_map = dict(state.get("stale_external_mappings") or {})
        exhausted_reasons = _eval_budget_exhaustion(usage, state["budget_policy"])
        state["budget_exhausted"] = bool(exhausted_reasons)
        state["budget_exhausted_reasons"] = exhausted_reasons

        # Detect source drift, maintain invalidated_sources/invalidated_claims, and only clear verified clean items (R1-24, R1-25)
        old_fps = dict(state.get("source_fingerprints") or {})
        inv_map = dict(state.get("invalidated_sources") or {})
        inv_drift_fp = dict(state.get("invalidated_source_fingerprints") or {})
        inv_claims_set = {str(x).strip() for x in (state.get("invalidated_claims") or []) if str(x).strip()}
        inv_claim_digests = {str(k): str(v) for k, v in (state.get("invalidated_claim_digests") or {}).items()}
        if reg_res is not None and not load_errs:
            elig_map = reg_res.get("eligibility_by_id", {})
            src_map_reg = reg_res.get("sources_by_id", {})
            claims_raw = _read_claims_raw_map(kb_dir)
            clm_summary_map = (
                {c["claim_id"]: c for c in claims_res.get("claims_summary", [])}
                if claims_res is not None
                else {}
            )
            unlinked_sup_set = set(reg_res.get("unlinked_supplementary_source_ids") or [])
            req_pri_set = {
                str(x).strip()
                for x in ((state.get("local_foundation") or {}).get("required_primary_source_ids") or [])
                if str(x).strip()
            }
            core_set = {str(x).strip() for x in (state.get("core_source_ids") or []) if str(x).strip()}

            newly_drifted: set[str] = set()
            all_tracked = sorted(set(old_fps.keys()) | set(live_fps.keys()))
            for sid in all_tracked:
                fp_old = old_fps.get(sid)
                fp_live = live_fps.get(sid)
                if fp_old is not None and fp_live is None:
                    still_ref = _is_removed_source_referenced(
                        sid,
                        fp_old,
                        core_set=core_set,
                        req_pri_set=req_pri_set,
                        claims_raw=claims_raw,
                        src_map_reg=src_map_reg,
                    )
                    is_unreferenced_supp = (not still_ref) and (fp_old.get("source_role") != "PRIMARY_USER_MATERIAL")
                    if (reconcile_registry and not still_ref) or (sources_delta > 0 and is_unreferenced_supp):
                        old_fps.pop(sid, None)
                        inv_map.pop(sid, None)
                        inv_drift_fp.pop(sid, None)
                    else:
                        inv_map[sid] = "removed_from_registry"
                        inv_drift_fp[sid] = fp_old
                        old_fps.pop(sid, None)
                        newly_drifted.add(sid)
                    continue

                if fp_old is not None and fp_live is not None:
                    hash_changed = bool(fp_live.get("content_hash") and fp_live.get("live_hash") != fp_live.get("content_hash"))
                    missing_live = fp_live.get("live_file_exists") is False
                    identity_drift = any(
                        bool(fp_old.get(k)) and fp_old.get(k) != fp_live.get(k)
                        for k in ("content_hash", "live_hash", "version", "local_path", "source_role", "source_origin")
                    )
                    was_sub_ok = (
                        fp_old.get("verification_status") in ("LOCAL_VERIFIED", "ONLINE_VERIFIED", "PARTIALLY_VERIFIED")
                        and fp_old.get("semantic_review_status") in ("PARTIALLY_REVIEWED", "REVIEWED", "CROSS_VERIFIED", "LEGACY_UNSPECIFIED")
                    )
                    now_sub_ok = bool(elig_map.get(sid, {}).get("substantive_eligible", False))
                    status_regressed = was_sub_ok and not now_sub_ok
                    if missing_live or hash_changed or identity_drift or status_regressed:
                        reason = (
                            "missing_local_file"
                            if missing_live
                            else ("content_hash_mismatch" if hash_changed else "source_metadata_or_status_drift")
                        )
                        if reconcile_registry and (not missing_live) and (not hash_changed) and now_sub_ok:
                            old_fps[sid] = fp_live
                            inv_map.pop(sid, None)
                            inv_drift_fp.pop(sid, None)
                        else:
                            inv_map[sid] = reason
                            inv_drift_fp[sid] = fp_live
                            old_fps.pop(sid, None)
                        newly_drifted.add(sid)

            if newly_drifted:
                for cid, clm in claims_raw.items():
                    ev_sids = {str(e.get("source_id") or "") for e in (clm.get("evidence") or []) if isinstance(e, dict)}
                    if not ev_sids and clm.get("source_ids"):
                        ev_sids = {str(s or "") for s in clm["source_ids"]}
                    decl_pri = {str(s or "") for s in (clm.get("primary_source_ids") or [])}
                    decl_sup = {str(s or "") for s in (clm.get("supplementary_source_ids") or [])}
                    if (ev_sids | decl_pri | decl_sup) & newly_drifted:
                        inv_claims_set.add(cid)
                        inv_claim_digests[cid] = _claim_digest(clm)
                aff_pri_topics: set[str] = set()
                aff_pri_ids: set[str] = set()
                for dsid in newly_drifted:
                    d_old = (state.get("source_fingerprints") or {}).get(dsid) or inv_drift_fp.get(dsid) or {}
                    d_live = src_map_reg.get(dsid, {})
                    if d_old.get("source_role") == "PRIMARY_USER_MATERIAL" or d_live.get("source_role") == "PRIMARY_USER_MATERIAL":
                        aff_pri_ids.add(dsid)
                        aff_pri_topics.update(_source_topics_folded(d_live, d_old, is_supplementary=False))
                if aff_pri_ids or aff_pri_topics:
                    for xsid, xrec in src_map_reg.items():
                        if not str(xrec.get("source_role") or "").startswith("SUPPLEMENTARY_"):
                            continue
                        x_pri = {str(x).strip() for x in (xrec.get("primary_source_ids") or []) if str(x).strip()}
                        x_topics = _source_topics_folded(xrec, is_supplementary=True)
                        if (x_pri & aff_pri_ids) or E._topic_overlaps_any(x_topics, aff_pri_topics):
                            stale_ext_map[xsid] = "affected_by_primary_material_change"

            for sid, fp_live in live_fps.items():
                hash_ok = (not fp_live.get("content_hash")) or (fp_live.get("live_hash") == fp_live.get("content_hash"))
                clean_ok = (
                    fp_live.get("live_file_exists") is not False
                    and hash_ok
                    and elig_map.get(sid, {}).get("substantive_eligible", False)
                )
                if sid in inv_map:
                    prev_inv_fp = inv_drift_fp.get(sid)
                    fp_changed_since_inv = (prev_inv_fp is None) or (fp_live != prev_inv_fp)
                    explicit_reverify = reconcile_registry or (sources_delta > 0) or fp_changed_since_inv
                    if clean_ok and explicit_reverify and sid not in newly_drifted:
                        inv_map.pop(sid, None)
                        inv_drift_fp.pop(sid, None)
                        old_fps[sid] = fp_live
                    else:
                        old_fps.pop(sid, None)
                elif clean_ok:
                    old_fps[sid] = fp_live
                else:
                    old_fps.pop(sid, None)

            for sid in list(old_fps.keys()):
                if sid not in live_fps:
                    old_fps.pop(sid, None)

            for sid in list(inv_map.keys()):
                if sid not in live_fps and inv_map.get(sid) == "removed_from_registry":
                    still_ref = _is_removed_source_referenced(
                        sid,
                        inv_drift_fp.get(sid),
                        core_set=core_set,
                        req_pri_set=req_pri_set,
                        claims_raw=claims_raw,
                        src_map_reg=src_map_reg,
                    )
                    if reconcile_registry and not still_ref:
                        inv_map.pop(sid, None)
                        inv_drift_fp.pop(sid, None)

            inv_pri_topics: set[str] = set()
            for isid in inv_map:
                irec = src_map_reg.get(isid, {})
                idrift = inv_drift_fp.get(isid) or {}
                if irec.get("source_role") == "PRIMARY_USER_MATERIAL" or idrift.get("source_role") == "PRIMARY_USER_MATERIAL":
                    inv_pri_topics.update(_source_topics_folded(irec, idrift, is_supplementary=False))

            def _can_clear_stale_ext(rsid_chk: str) -> bool:
                if not (reg_res.get("valid") and (claims_res is None or claims_res.get("valid"))):
                    return False
                if rsid_chk not in src_map_reg:
                    return True
                if rsid_chk in unlinked_sup_set:
                    return False
                srec_chk = src_map_reg[rsid_chk]
                fp_chk = live_fps.get(rsid_chk, {})
                if fp_chk.get("live_file_exists") is False:
                    return False
                if fp_chk.get("content_hash") and fp_chk.get("live_hash") != fp_chk.get("content_hash"):
                    return False
                linked_pris = {str(x).strip() for x in (srec_chk.get("primary_source_ids") or []) if str(x).strip()}
                if linked_pris & set(inv_map.keys()):
                    return False
                s_topics_chk = _source_topics_folded(srec_chk, is_supplementary=True)
                if E._topic_overlaps_any(s_topics_chk, inv_pri_topics):
                    return False
                return True

            if resolve_all_stale_external:
                for xsid in list(stale_ext_map.keys()):
                    if _can_clear_stale_ext(xsid):
                        stale_ext_map.pop(xsid, None)
            elif resolved_stale_sources:
                for rsid in resolved_stale_sources:
                    rsid_s = str(rsid).strip()
                    if rsid_s and _can_clear_stale_ext(rsid_s):
                        stale_ext_map.pop(rsid_s, None)

            for cid in sorted(list(inv_claims_set)):
                clm = claims_raw.get(cid)
                if clm is None:
                    inv_claims_set.discard(cid)
                    inv_claim_digests.pop(cid, None)
                    continue
                if _claim_reverification_ok(
                    cid,
                    clm,
                    clean_sids=set(old_fps.keys()),
                    inv_sids=set(inv_map.keys()),
                    stale_ext_sids=set(stale_ext_map.keys()),
                    live_fps=live_fps,
                    claims_res=claims_res,
                    clm_summary_map=clm_summary_map,
                    prev_digest=inv_claim_digests.get(cid),
                ):
                    inv_claims_set.discard(cid)
                    inv_claim_digests.pop(cid, None)

            state["source_fingerprints"] = old_fps
            state["invalidated_sources"] = inv_map
            state["invalidated_source_fingerprints"] = inv_drift_fp
            state["invalidated_claims"] = sorted(inv_claims_set)
            state["invalidated_claim_digests"] = inv_claim_digests
        state["stale_external_mappings"] = stale_ext_map
        state["checkpoint_generation"] = int(state.get("checkpoint_generation", 1)) + 1
        state["updated_utc"] = C.utc_now_iso()
        C.atomic_write_json(kb_dir / "research-state.json", state, project_root=project_root)
        return state
