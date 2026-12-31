"""Depth completion and Local-First readiness validation for research_planner."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _evidence as E  # noqa: E402
import git_privacy as GP  # noqa: E402
from _rp_state import (  # noqa: E402
    _current_source_fingerprints,
    _is_quick_hard_ineligible,
    _load_research_state,
    _max_bipartite_matching,
    _verify_cache_reuse_entries,
)

def validate_depth_completion(project_root: Path, *, kb_rel: str = ".domain-kb") -> dict[str, Any]:
    """Fail-closed completion verification enforcing Local-First authority and Findings 01-04 & LF-01..LF-05."""
    kb_dir, state = _load_research_state(project_root, kb_rel)
    depth = str(state.get("requested_depth") or "STANDARD")
    reg_res, claims_res, load_errs = E.load_registry_and_claims(kb_dir, project_root=project_root, plan_state=state)
    git_priv = GP.inspect_git_privacy(project_root, kb_rel)
    blockers: list[str] = list(load_errs)
    warnings: list[str] = []

    if not git_priv["safe_to_write_kb"] and git_priv["is_git_repo"]:
        blockers.append(f"Git privacy not safe: {git_priv['status']}")
    if state.get("budget_exhausted"):
        blockers.append(f"BUDGET_EXHAUSTED: {', '.join(state.get('budget_exhausted_reasons', []))}")
    if state.get("pending_units"):
        blockers.append(f"Pending units remain: {', '.join(state['pending_units'])}")
    if state.get("blocking_gaps"):
        blockers.append(f"Unresolved blocking gaps remain: {', '.join(state['blocking_gaps'])}")
    for g in state.get("knowledge_gaps") or []:
        if isinstance(g, dict) and not g.get("resolved", False):
            if g.get("gap_type") == "SAFETY_CRITICAL_GAP" or g.get("blocking", False):
                blockers.append(f"Unresolved knowledge gap ({g.get('gap_type')}): {g.get('gap_id')} - {g.get('topic')}")
    if state.get("stale_external_mappings"):
        blockers.append(
            f"Unreassessed stale external mappings remain: {', '.join(sorted(state['stale_external_mappings']))}"
        )
    if reg_res is None:
        blockers.append("Missing source-registry.json")
        return {
            "depth": depth,
            "completion_status": f"{depth}_INCOMPLETE",
            "ready": False,
            "blockers": blockers,
            "warnings": warnings,
            "missing_required_primary_topics": list((state.get("local_foundation") or {}).get("required_primary_topics") or []),
        }

    for rw in reg_res.get("warnings") or []:
        if any(
            tag in rw
            for tag in ("OFF_TOPIC_EXTERNAL_DRIFT", "UNRESOLVED_GAP_ID", "GAP_TOPIC_MISMATCH", "OFF_SCOPE_GAP_LINK", "SAFETY_OVERRIDE_REQUIRED")
        ):
            if rw not in warnings:
                warnings.append(rw)
    if claims_res is not None:
        for cw in claims_res.get("warnings") or []:
            if any(tag in cw for tag in ("UNRESOLVED_GAP_ID", "off-topic", "completion coverage")):
                if cw not in warnings:
                    warnings.append(cw)

    subs = set(reg_res["substantive_verified_source_ids"])
    unlinked_sup_set = set(reg_res.get("unlinked_supplementary_source_ids") or [])
    completion_subs = subs - unlinked_sup_set
    src_map = reg_res["sources_by_id"]
    elig_map = reg_res["eligibility_by_id"]
    core_ids = state.get("core_source_ids") or []
    rqs = state.get("research_questions") or []
    core_topics = state.get("required_core_topics") or []
    usage = state.get("cumulative_budget_usage", {})
    live_fps = _current_source_fingerprints(project_root, kb_dir)

    # Finding 04: Reconcile budget & cache reuse strictly against verified source identities, hashes, and page ranges
    verified_cached_pages, verified_cached_sources, verified_pages_by_sid, cache_errs = _verify_cache_reuse_entries(
        state.get("cache_reuse_ledger") or [], src_map, live_fps
    )
    blockers.extend(cache_errs)
    raw_cached_pages = int(usage.get("cached_pages_reused", 0))
    raw_cached_sources = int(usage.get("cached_sources_reused", 0))
    if raw_cached_pages > verified_cached_pages:
        blockers.append(
            f"Unverifiable cache accounting: cached_pages_reused ({raw_cached_pages}) > verified cache_reuse_ledger pages ({verified_cached_pages})"
        )
    if raw_cached_sources > verified_cached_sources:
        blockers.append(
            f"Unverifiable cache accounting: cached_sources_reused ({raw_cached_sources}) > verified cache_reuse_ledger sources ({verified_cached_sources})"
        )

    reviewed_pages_sum = sum(
        len(s.get("pages_read") or [])
        for s in src_map.values()
        if s.get("semantic_review_status") in ("REVIEWED", "PARTIALLY_REVIEWED", "CROSS_VERIFIED")
    )
    accounted_pages = int(usage.get("pages_extracted", 0)) + verified_cached_pages
    if reviewed_pages_sum > 0 and accounted_pages < reviewed_pages_sum:
        blockers.append(
            f"Budget telemetry unreconciled: accounted_pages ({accounted_pages}) < reviewed_pages_sum ({reviewed_pages_sum})"
        )
    uncached_reviewed_pages = sum(
        len({p for p in (s.get("pages_read") or []) if type(p) is int} - verified_pages_by_sid.get(sid, set()))
        for sid, s in src_map.items()
        if s.get("semantic_review_status") in ("REVIEWED", "PARTIALLY_REVIEWED", "CROSS_VERIFIED")
    )
    if uncached_reviewed_pages > int(usage.get("pages_extracted", 0)):
        blockers.append(
            f"Budget telemetry unreconciled: pages_extracted ({int(usage.get('pages_extracted', 0))}) < uncached_reviewed_pages ({uncached_reviewed_pages})"
        )
    reviewed_paginated_sources = sum(
        1
        for s in src_map.values()
        if E.is_paginated_source(s)
        and (s.get("pages_read") or [])
        and s.get("semantic_review_status") in ("REVIEWED", "PARTIALLY_REVIEWED", "CROSS_VERIFIED")
    )
    accounted_sources = int(usage.get("sources_inspected", 0)) + verified_cached_sources
    if reviewed_paginated_sources > 0 and accounted_sources < reviewed_paginated_sources:
        blockers.append(
            f"Budget source telemetry unreconciled: accounted_sources ({accounted_sources}) < reviewed_paginated_sources ({reviewed_paginated_sources})"
        )
    uncached_reviewed_paginated_sources = sum(
        1
        for sid, s in src_map.items()
        if E.is_paginated_source(s)
        and ({p for p in (s.get("pages_read") or []) if type(p) is int} - verified_pages_by_sid.get(sid, set()))
        and s.get("semantic_review_status") in ("REVIEWED", "PARTIALLY_REVIEWED", "CROSS_VERIFIED")
    )
    if uncached_reviewed_paginated_sources > int(usage.get("sources_inspected", 0)):
        blockers.append(
            f"Budget source telemetry unreconciled: sources_inspected ({int(usage.get('sources_inspected', 0))}) < uncached_reviewed_paginated_sources ({uncached_reviewed_paginated_sources})"
        )

    if state.get("invalidated_sources"):
        blockers.append(
            f"Unresolved invalidated sources remain: {', '.join(sorted(state['invalidated_sources']))}"
        )
    if state.get("invalidated_claims"):
        blockers.append(
            f"Unresolved invalidated claims require re-verification or removal: {', '.join(sorted(str(c) for c in state['invalidated_claims']))}"
        )

    # Verify local source files actually exist and match hash on disk, and catch unreconciled checkpoint drift (R2-10)
    for sid, s in src_map.items():
        if s.get("local_path"):
            fp = live_fps.get(sid, {})
            if fp.get("live_file_exists") is False:
                blockers.append(f"Missing live local file for source {sid}: {s.get('local_path')}")
    for sid, fp_old in sorted((state.get("source_fingerprints") or {}).items()):
        if not isinstance(fp_old, dict):
            continue
        fp_live = live_fps.get(sid)
        if fp_live is None:
            blockers.append(
                f"Unreconciled source drift detected since checkpoint: '{sid}' removed from source-registry.json (run record-progress or upgrade-depth)"
            )
            continue
        if fp_live.get("live_file_exists") is False:
            blockers.append(
                f"Unreconciled source drift detected since checkpoint: '{sid}' local file is missing (run record-progress or upgrade-depth)"
            )
            continue
        hash_changed = bool(fp_live.get("content_hash") and fp_live.get("live_hash") != fp_live.get("content_hash"))
        identity_drift = any(
            bool(fp_old.get(k)) and fp_old.get(k) != fp_live.get(k)
            for k in ("content_hash", "live_hash", "version", "local_path", "source_role", "source_origin")
        )
        if hash_changed or identity_drift:
            blockers.append(
                f"Unreconciled source drift detected since checkpoint for '{sid}' (run record-progress or upgrade-depth)"
            )

    # Local-First Primary Material Gate (external sources never compensate for missing/unread required primary material)
    lf = state.get("local_foundation") or {}
    req_pri_ids = [str(x).strip() for x in (lf.get("required_primary_source_ids") or []) if str(x).strip()]
    pri_found_ids = reg_res.get("primary_source_ids") or []
    if not pri_found_ids and not lf.get("no_primary_materials_disclosed", False) and (lf.get("primary_source_ids") or req_pri_ids):
        blockers.append("Missing required PRIMARY_USER_MATERIAL sources; disclose absence explicitly if no local foundation exists")
    for psid in req_pri_ids:
        if psid not in src_map:
            blockers.append(f"Required primary source missing from registry: {psid}")
            continue
        psrc = src_map[psid]
        if psrc.get("source_role") != "PRIMARY_USER_MATERIAL":
            blockers.append(f"Required primary source {psid} does not have source_role=PRIMARY_USER_MATERIAL")
            continue
        ped = elig_map.get(psid, {}).get("effective_depth", "UNKNOWN")
        pvstat = str(psrc.get("verification_status") or "")
        if depth == "QUICK":
            if _is_quick_hard_ineligible(psrc, elig_map.get(psid)):
                blockers.append(
                    f"Required primary source {psid} is ineligible/retracted/rejected/unreviewed "
                    f"(stage={psrc.get('publication_stage')}, status={pvstat}, effective_depth={ped})"
                )
        elif depth == "STANDARD":
            if psid not in subs:
                blockers.append(f"Required primary source {psid} not substantively reviewed (effective_depth={ped})")
        else:
            p_sem = str(psrc.get("semantic_review_status") or "")
            if psid not in subs:
                blockers.append(f"Required primary source {psid} not substantively reviewed for DEEP (effective_depth={ped})")
            elif ped != "FULL_REVIEWED" or p_sem not in ("REVIEWED", "CROSS_VERIFIED"):
                blockers.append(
                    f"Required primary source {psid} requires FULL_REVIEWED + REVIEWED/CROSS_VERIFIED for DEEP (got depth={ped}, sem={p_sem})"
                )
            elif E.is_paginated_source(psrc):
                ptp = psrc.get("total_pages")
                pcov = {p for p in (psrc.get("pages_read") or []) if type(p) is int and type(ptp) is int and 1 <= p <= ptp}
                if type(ptp) is not int or ptp <= 0 or len(pcov) < ptp:
                    blockers.append(f"Required paginated primary source {psid} requires all {ptp} pages read for DEEP ({len(pcov)}/{ptp})")

    pri_reviewed_cnt = sum(1 for psid in pri_found_ids if psid in subs)
    req_pri_topics = [str(t).strip() for t in (lf.get("required_primary_topics") or []) if str(t).strip()]
    valid_pri_ids = [psid for psid in pri_found_ids if psid in src_map and E.is_valid_primary_source(src_map[psid])]
    if depth == "QUICK":
        eligible_pri_ids = [
            psid
            for psid in valid_pri_ids
            if not _is_quick_hard_ineligible(src_map[psid], elig_map.get(psid))
        ]
    elif depth == "STANDARD":
        eligible_pri_ids = [psid for psid in valid_pri_ids if psid in subs]
    else:
        eligible_pri_ids = []
        for psid in valid_pri_ids:
            if psid not in subs:
                continue
            psrc = src_map[psid]
            ped = elig_map.get(psid, {}).get("effective_depth", "UNKNOWN")
            if ped != "FULL_REVIEWED" or str(psrc.get("semantic_review_status") or "") not in ("REVIEWED", "CROSS_VERIFIED"):
                continue
            if E.is_paginated_source(psrc):
                ptp = psrc.get("total_pages")
                pcov = {p for p in (psrc.get("pages_read") or []) if type(p) is int and type(ptp) is int and 1 <= p <= ptp}
                if type(ptp) is not int or ptp <= 0 or len(pcov) < ptp:
                    continue
            eligible_pri_ids.append(psid)

    eligible_pri_set = set(eligible_pri_ids)

    eligible_pri_claims: list[dict[str, Any]] = []
    if claims_res is not None and claims_res.get("valid", False):
        for clm in claims_res.get("claims_summary", []):
            if (
                clm.get("eligible")
                and clm.get("completion_eligible", False)
                and not clm.get("is_duplicate_evidence")
                and clm.get("claim_category") in E.SUBSTANTIVE_CLAIM_CATEGORIES
                and clm.get("claim_type") in ("VERIFIED_FACT", "DOCUMENTED_REQUIREMENT", "INFERENCE")
                and (set(clm.get("supporting_source_ids") or []) & eligible_pri_set)
            ):
                eligible_pri_claims.append(clm)

    topic_aliases: dict[str, list[str]] = {}
    try:
        topic_aliases = E.normalize_topic_aliases(lf.get("topic_aliases"))
    except ValueError as exc:
        blockers.append(str(exc))
    else:
        alias_errs = E.validate_topic_aliases_for_required_topics(req_pri_topics, topic_aliases)
        if alias_errs:
            blockers.extend(alias_errs)
            topic_aliases = {}

    covered_req_topics: list[str] = []
    missing_req_topics: list[str] = []
    req_topic_coverage: dict[str, dict[str, Any]] = {}
    for topic in req_pri_topics:
        matched_sources: list[str] = []
        for psid in eligible_pri_ids:
            rel_ts = [str(st).strip() for st in (src_map[psid].get("relevant_topics") or []) if str(st).strip()]
            if E.explicit_topic_list_matches(topic, rel_ts, topic_aliases):
                matched_sources.append(psid)
        matched_source_set = set(matched_sources)
        matched_claims: list[str] = []
        for clm in eligible_pri_claims:
            if not (set(clm.get("supporting_source_ids") or []) & matched_source_set):
                continue
            cid_c = str(clm.get("claim_id") or "")
            explicit_topics = [
                str(x).strip()
                for x in (clm.get("supported_local_topics") or [])
                if str(x).strip()
            ]
            if explicit_topics:
                is_topic_match = E.explicit_topic_list_matches(topic, explicit_topics, topic_aliases)
            else:
                claim_text = str(clm.get("claim_text") or "").strip()
                is_topic_match = E.claim_text_matches_topic_one_way(topic, claim_text, topic_aliases)
            if is_topic_match:
                matched_claims.append(cid_c)
        if depth == "QUICK":
            is_cov = bool(matched_sources)
        else:
            is_cov = bool(matched_sources) and bool(matched_claims)
        req_topic_coverage[topic] = {
            "covered": is_cov,
            "primary_source_ids": matched_sources,
            "primary_claim_ids": matched_claims,
        }
        if is_cov:
            covered_req_topics.append(topic)
        else:
            missing_req_topics.append(topic)

    if missing_req_topics:
        blockers.append(f"Missing eligible primary evidence for required primary topic(s): {', '.join(missing_req_topics)}")

    primary_coverage = {
        "primary_source_count": len(pri_found_ids),
        "primary_substantive_reviewed_count": pri_reviewed_cnt,
        "required_primary_source_ids": req_pri_ids,
        "required_primary_topics": req_pri_topics,
        "covered_required_primary_topics": covered_req_topics,
        "missing_required_primary_topics": missing_req_topics,
        "required_primary_topic_coverage": req_topic_coverage,
        "local_only_mode": bool(lf.get("local_only_mode", False)),
    }
    if topic_aliases:
        primary_coverage["topic_aliases"] = topic_aliases

    full_text_unavail = any(
        s.get("access_status") == "FULL_TEXT_UNAVAILABLE" or s.get("verification_status") == "UNAVAILABLE"
        for sid, s in src_map.items()
        if (not core_ids or sid in core_ids)
    )

    if depth == "QUICK":
        if not core_topics:
            blockers.append("QUICK requires non-empty required_core_topics")
        linked_non_rejected = [
            sid
            for sid, s in src_map.items()
            if sid not in unlinked_sup_set and not _is_quick_hard_ineligible(s, elig_map.get(sid))
        ]
        if reg_res["source_count"] == 0 or not linked_non_rejected:
            blockers.append("QUICK requires at least 1 linked non-rejected source")
        if not reg_res["valid"]:
            blockers.extend(reg_res["errors"])
        if claims_res is not None:
            if not claims_res["valid"]:
                blockers.extend(claims_res["errors"])
            elif (
                claims_res.get("distinct_supported_substantive_claim_count", 0) > 0
                and claims_res.get("distinct_completion_eligible_substantive_claim_count", 0) == 0
            ):
                blockers.append("QUICK claims rely solely on unlinked/off-topic supplementary sources")
        st = "QUICK_COMPLETE" if not blockers else "QUICK_INCOMPLETE"
        return {
            "depth": depth,
            "completion_status": st,
            "ready": not blockers,
            "blockers": blockers,
            "warnings": warnings,
            "primary_coverage": primary_coverage,
            "missing_required_primary_topics": missing_req_topics,
            "verified_cached_pages": verified_cached_pages,
            "verified_cached_sources": verified_cached_sources,
        }

    if depth == "STANDARD":
        if not core_topics:
            blockers.append("STANDARD requires non-empty required_core_topics")
        if not completion_subs:
            blockers.append("STANDARD requires >= 1 on-topic/linked substantive verified source (READ_PARTIAL/READ_FULL + reviewed)")
        if not reg_res["valid"]:
            blockers.extend(reg_res["errors"])
        comp_distinct_cnt = int(claims_res.get("distinct_completion_eligible_substantive_claim_count", 0)) if claims_res else 0
        if claims_res is None or claims_res["claim_count"] == 0 or not claims_res["valid"] or comp_distinct_cnt == 0:
            if claims_res is not None and claims_res.get("distinct_supported_substantive_claim_count", 0) > 0 and comp_distinct_cnt == 0:
                blockers.append("STANDARD claims rely solely on unlinked/off-topic supplementary sources; missing completion-eligible claim(s)")
            else:
                blockers.append("STANDARD requires validated claims.json with >= 1 distinct completion-eligible supported substantive claim")
        st = "STANDARD_COMPLETE" if not blockers else "STANDARD_INCOMPLETE"
        return {
            "depth": depth,
            "completion_status": st,
            "ready": not blockers,
            "blockers": blockers,
            "warnings": warnings,
            "primary_coverage": primary_coverage,
            "missing_required_primary_topics": missing_req_topics,
            "verified_cached_pages": verified_cached_pages,
            "verified_cached_sources": verified_cached_sources,
        }

    # DEEP strict completion gate (Findings 01, 03, 04 + LF-01..LF-05 + R1-13, R2-15, R3-01..R3-03)
    if not rqs:
        blockers.append("DEEP requires non-empty research_questions")
    if not core_topics:
        blockers.append("DEEP requires non-empty required_core_topics")
    if not core_ids:
        blockers.append("DEEP requires explicit non-empty core_source_ids (prevents vacuous DEEP_COMPLETE)")
    if full_text_unavail:
        blockers.append("FULL_TEXT_UNAVAILABLE on core/required source")
    for csid in core_ids:
        if csid not in src_map:
            blockers.append(f"Core source missing from registry: {csid}")
            continue
        if csid in unlinked_sup_set:
            blockers.append(f"Core source {csid} is unlinked/off-topic supplementary material and cannot satisfy DEEP_COMPLETE")
            continue
        if csid not in completion_subs:
            ed = elig_map.get(csid, {}).get("effective_depth", "UNKNOWN")
            blockers.append(f"Core source {csid} not substantively verified/reviewed (effective_depth={ed})")
            continue
        src_rec = src_map[csid]
        ed = elig_map.get(csid, {}).get("effective_depth", "UNKNOWN")
        if ed != "FULL_REVIEWED":
            blockers.append(f"Core source {csid} requires effective_depth=FULL_REVIEWED for DEEP_COMPLETE (got {ed})")
            continue
        if str(src_rec.get("reading_stage") or "") in (
            "SOURCE_DISCOVERED",
            "SOURCE_REACHABLE",
            "METADATA_VERIFIED",
            "ABSTRACT_READ",
            "RELEVANT_SECTIONS_READ",
        ):
            blockers.append(f"Core source {csid} reading_stage={src_rec.get('reading_stage')} insufficient for DEEP_COMPLETE")
            continue
        if E.is_paginated_source(src_rec):
            tp = src_rec.get("total_pages")
            if type(tp) is not int or tp <= 0:
                blockers.append(f"Core paginated source {csid} requires positive total_pages and FULL_REVIEWED for DEEP_COMPLETE (got total_pages={tp!r})")
                continue
            cov_pgs = {p for p in (src_rec.get("pages_read") or []) if type(p) is int and 1 <= p <= tp}
            if len(cov_pgs) < tp:
                blockers.append(f"Core paginated source {csid} requires FULL_REVIEWED with all {tp} pages read for DEEP_COMPLETE (got {ed}, {len(cov_pgs)}/{tp})")
                continue
        sem_st = str(src_rec.get("semantic_review_status") or "")
        if sem_st not in ("REVIEWED", "CROSS_VERIFIED"):
            blockers.append(f"Core source {csid} requires semantic_review_status REVIEWED or CROSS_VERIFIED for DEEP_COMPLETE (got {sem_st})")
    if len(core_ids) >= 2:
        s2w = reg_res.get("work_groups", {}).get("source_to_work", {})
        core_eligible_works = {s2w.get(csid, csid) for csid in core_ids if csid in completion_subs}
        if len(core_eligible_works) < 2:
            blockers.append("DEEP requires >= 2 independent eligible core works when multiple core sources declared")
    if not reg_res["valid"]:
        blockers.extend(reg_res["errors"])

    distinct_cnt = int(claims_res.get("distinct_completion_eligible_substantive_claim_count", 0)) if claims_res else 0
    rq_coverage: dict[str, list[str]] = {}
    if claims_res is None or claims_res["claim_count"] == 0 or not claims_res["valid"] or distinct_cnt == 0:
        if claims_res is not None and claims_res.get("distinct_supported_substantive_claim_count", 0) > 0 and distinct_cnt == 0:
            blockers.append("DEEP claims rely solely on unlinked/off-topic supplementary sources; missing completion-eligible claim(s)")
        else:
            blockers.append("DEEP requires validated claims.json with distinct completion-eligible supported substantive claims")
    else:
        if claims_res.get("duplicate_claim_ids"):
            warnings.append(f"Duplicate evidence claims excluded from coverage: {', '.join(claims_res['duplicate_claim_ids'])}")
        # Merge claim-level research_question_ids + state rq_claim_map without inventing missing links
        valid_distinct_cids = {
            c["claim_id"]
            for c in claims_res.get("claims_summary", [])
            if c.get("eligible")
            and c.get("completion_eligible", False)
            and not c.get("is_duplicate_evidence")
            and c.get("claim_type") in ("VERIFIED_FACT", "DOCUMENTED_REQUIREMENT", "INFERENCE")
        }
        rq_to_cids: dict[str, list[str]] = {
            k: list(v) for k, v in (claims_res.get("completion_eligible_rq_to_distinct_claims") or {}).items()
        }
        for rk_raw, cids_raw in (state.get("rq_claim_map") or {}).items():
            if not isinstance(cids_raw, list):
                continue
            for rk in E._normalize_rq_keys(str(rk_raw)):
                for cid_raw in cids_raw:
                    cid_s = str(cid_raw).strip()
                    if cid_s in valid_distinct_cids:
                        rq_to_cids.setdefault(rk, [])
                        if cid_s not in rq_to_cids[rk]:
                            rq_to_cids[rk].append(cid_s)

        if rqs:
            if not rq_to_cids:
                blockers.append(
                    "DEEP missing explicit question-to-claim links (research_question_ids / rq_claim_map); cannot verify per-RQ coverage without inventing evidence"
                )
            else:
                uncovered_rqs: list[str] = []
                for rq in rqs:
                    matched_cids: list[str] = []
                    for rk in E._normalize_rq_keys(rq):
                        for cid_s in rq_to_cids.get(rk, []):
                            if cid_s not in matched_cids:
                                matched_cids.append(cid_s)
                    rq_coverage[rq] = matched_cids
                    if not matched_cids:
                        uncovered_rqs.append(rq)
                if uncovered_rqs:
                    blockers.append(
                        f"DEEP uncovered research question(s) lacking linked distinct substantive claim(s): {'; '.join(uncovered_rqs)}"
                    )
                else:
                    matched_rq_cnt, _ = _max_bipartite_matching(rqs, rq_coverage)
                    if matched_rq_cnt < len(rqs):
                        blockers.append(
                            f"DEEP insufficient distinct claim-to-RQ assignment: max_matching={matched_rq_cnt} < research_questions={len(rqs)}"
                        )
            if distinct_cnt < len(rqs):
                blockers.append(
                    f"DEEP insufficient claim coverage (distinct substantive): distinct_supported_substantive_claims={distinct_cnt} < research_questions={len(rqs)}"
                )
    if reg_res["conflicting_source_ids"] and not (kb_dir / "conflicts.md").is_file():
        blockers.append("Conflicting sources require .domain-kb/conflicts.md analysis")

    if blockers:
        status = "DEEP_PARTIAL_FULL_TEXT_UNAVAILABLE" if full_text_unavail else "DEEP_INCOMPLETE"
        return {
            "depth": depth,
            "completion_status": status,
            "ready": False,
            "blockers": blockers,
            "warnings": warnings,
            "primary_coverage": primary_coverage,
            "missing_required_primary_topics": missing_req_topics,
            "verified_cached_pages": verified_cached_pages,
            "verified_cached_sources": verified_cached_sources,
            "rq_coverage": rq_coverage,
        }
    return {
        "depth": depth,
        "completion_status": "DEEP_COMPLETE",
        "ready": True,
        "blockers": [],
        "warnings": warnings,
        "primary_coverage": primary_coverage,
        "missing_required_primary_topics": missing_req_topics,
        "verified_cached_pages": verified_cached_pages,
        "verified_cached_sources": verified_cached_sources,
        "rq_coverage": rq_coverage,
    }
