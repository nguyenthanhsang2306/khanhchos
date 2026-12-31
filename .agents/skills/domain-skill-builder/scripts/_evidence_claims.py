"""Claim provenance and RQ coverage validation for _evidence."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence_identity as _evid  # noqa: E402
import _evidence_topics_and_locators as _evtop  # noqa: E402


def validate_claims_data(
    claims_data: Any,
    sources_by_id: dict[str, dict[str, Any]],
    eligibility_by_id: dict[str, dict[str, Any]],
    work_groups: dict[str, Any],
    *,
    kb_dir: Path | None = None,
    plan_state: dict[str, Any] | None = None,
    unlinked_supplementary_source_ids: list[str] | set[str] | None = None,
) -> dict[str, Any]:
    """Mechanically validate claims.json provenance, evidence eligibility, deduplication, RQ coverage, and safety gates."""
    if not isinstance(claims_data, dict) or not isinstance(claims_data.get("claims"), list):
        return {
            "valid": False,
            "claim_count": 0,
            "supported_claim_count": 0,
            "supported_substantive_claim_count": 0,
            "distinct_supported_substantive_claim_count": 0,
            "distinct_completion_eligible_substantive_claim_count": 0,
            "duplicate_claim_ids": [],
            "off_topic_claim_ids": [],
            "misattributed_to_local_count": 0,
            "rq_to_distinct_claims": {},
            "completion_eligible_rq_to_distinct_claims": {},
            "ungrounded_claim_ids": [],
            "status_counts": {},
            "error_count": 1,
            "warning_count": 0,
            "errors": ["claims.json must be a JSON object with a 'claims' array"],
            "warnings": [],
            "claims_summary": [],
            "mechanical_checks_scope": _evid.MECHANICAL_CHECKS_SCOPE,
            "semantic_entailment_note": _evid.SEMANTIC_ENTAILMENT_NOTE,
        }

    errors: list[str] = []
    warnings: list[str] = []
    seen_claim_ids: set[str] = set()
    status_counts: dict[str, int] = {}
    claims_summary: list[dict[str, Any]] = []
    ungrounded_claim_ids: list[str] = []
    duplicate_claim_ids: list[str] = []
    off_topic_claim_ids: list[str] = []
    rq_to_distinct_claims: dict[str, list[str]] = {}
    completion_eligible_rq_to_distinct_claims: dict[str, list[str]] = {}
    seen_ev_sigs: dict[tuple[Any, ...], str] = {}
    seen_work_sigs: dict[tuple[Any, ...], str] = {}
    supported_claim_count = 0
    supported_substantive_claim_count = 0
    distinct_supported_substantive_claim_count = 0
    distinct_completion_eligible_substantive_claim_count = 0
    misattributed_to_local_count = 0
    conflicts_md_exists = bool(kb_dir and (kb_dir / "conflicts.md").is_file())
    eff_plan = plan_state if isinstance(plan_state, dict) else _evtop._load_plan_state_optional(kb_dir)
    active_gaps_by_id = {
        str(g.get("gap_id") or "").strip(): g
        for g in (eff_plan.get("knowledge_gaps") or [])
        if isinstance(g, dict) and str(g.get("gap_id") or "").strip()
    } if isinstance(eff_plan, dict) else {}
    active_gap_ids = set(active_gaps_by_id.keys())
    plan_anchor_topics: set[str] = set()
    if isinstance(eff_plan, dict):
        lf_plan = eff_plan.get("local_foundation") or {}
        for pt in list(eff_plan.get("required_core_topics") or []) + list(lf_plan.get("required_primary_topics") or []):
            nt = _evtop._norm_topic(str(pt))
            if nt:
                plan_anchor_topics.add(nt)
    for src_item in sources_by_id.values():
        if src_item.get("source_role") == "PRIMARY_USER_MATERIAL":
            for rt in src_item.get("relevant_topics") or []:
                nt = _evtop._norm_topic(str(rt))
                if nt:
                    plan_anchor_topics.add(nt)
    pri_sid_set = {sid for sid, src_item in sources_by_id.items() if src_item.get("source_role") == "PRIMARY_USER_MATERIAL"}
    unlinked_set = {str(s).strip() for s in (unlinked_supplementary_source_ids or ()) if str(s).strip()}

    for idx, clm in enumerate(claims_data["claims"]):
        if not isinstance(clm, dict):
            errors.append(f"claims[{idx}]: entry must be a JSON object")
            continue
        cid = str(clm.get("claim_id") or f"index:{idx}")
        if not _evid.CLAIM_ID_RE.match(cid):
            errors.append(f"{cid}: invalid claim_id syntax")
        elif cid in seen_claim_ids:
            errors.append(f"{cid}: duplicate claim_id")
        seen_claim_ids.add(cid)

        ccat = str(clm.get("claim_category") or "GENERAL_CONCEPT")
        if ccat not in _evid.CLAIM_CATEGORIES:
            errors.append(f"{cid}: invalid claim_category '{ccat}'")
        ctype = str(clm.get("claim_type") or "").strip().upper()
        if not ctype:
            ctype = "VERIFIED_FACT"
        elif ctype not in _evid.CLAIM_TYPES:
            errors.append(f"{cid}: unknown claim_type '{ctype}'")
        ctext = str(clm.get("claim_text") or clm.get("claim") or "").strip()
        if not ctext:
            errors.append(f"{cid}: empty claim_text")

        rq_ids = [str(r).strip() for r in (clm.get("research_question_ids") or clm.get("research_questions") or []) if str(r).strip()]
        sup_local_topics = [str(t).strip() for t in (clm.get("supported_local_topics") or []) if str(t).strip()]
        gap_ids = [str(g).strip() for g in (clm.get("knowledge_gap_ids") or []) if str(g).strip()]
        decl_pri_ids = [str(s).strip() for s in (clm.get("primary_source_ids") or []) if str(s).strip()]
        decl_sup_ids = [str(s).strip() for s in (clm.get("supplementary_source_ids") or []) if str(s).strip()]
        raw_dist_tag = clm.get("distinction_tag")
        dist_tag = raw_dist_tag.strip() if isinstance(raw_dist_tag, str) else ""

        ev_items: list[dict[str, Any]] = []
        if "evidence" in clm:
            if not isinstance(clm["evidence"], list):
                errors.append(f"{cid}: evidence must be an array")
            else:
                for e in clm["evidence"]:
                    if isinstance(e, dict):
                        ev_items.append(e)
                    else:
                        errors.append(f"{cid}: evidence entry must be an object")
        if not ev_items and ("source_ids" in clm):
            sids = clm.get("source_ids") or []
            locs = clm.get("evidence_locations") or []
            s_lvl = str(clm.get("support_level") or clm.get("verification_status") or "UNVERIFIED")
            for i_s, sid in enumerate(sids):
                loc = locs[i_s] if i_s < len(locs) else None
                ev_items.append({"source_id": sid, "location": loc, "support_level": s_lvl})

        clm_errors: list[str] = []
        for p_field, p_kind in C.scan_recursive_privacy(clm):
            if p_kind == "personal_path":
                clm_errors.append(f"{cid}: personal filesystem path detected in {p_field}")
            else:
                clm_errors.append(f"{cid}: possible live secret detected in {p_field}")
        eligible_supporting_works: set[str] = set()
        supporting_source_ids: list[str] = []
        cited_sids: list[str] = []

        has_unresolved_gap = False
        if gap_ids:
            for gid in gap_ids:
                if eff_plan is None or gid not in active_gap_ids:
                    has_unresolved_gap = True
                    warnings.append(f"{cid}: UNRESOLVED_GAP_ID - claim references unknown knowledge_gap_id '{gid}'")
                else:
                    gap_entry = active_gaps_by_id[gid]
                    gap_topic = _evtop._norm_topic(str(gap_entry.get("topic") or ""))
                    gap_pri_ids = {str(x).strip() for x in (gap_entry.get("primary_source_ids") or []) if str(x).strip()}
                    gap_type_s = str(gap_entry.get("gap_type") or "")
                    gap_on_scope = bool(
                        (not plan_anchor_topics)
                        or (gap_topic and _evtop._topic_overlaps(gap_topic, plan_anchor_topics))
                        or (gap_type_s == "MISSING_PREREQUISITE" and bool(gap_pri_ids & pri_sid_set))
                    )
                    if not gap_on_scope:
                        has_unresolved_gap = True
                        warnings.append(f"{cid}: OFF_SCOPE_GAP_LINK - claim references off-scope gap '{gid}'")

        if "distinction_tag" in clm and raw_dist_tag is not None:
            if type(raw_dist_tag) is not str:
                clm_errors.append(
                    f"{cid}: distinction_tag must be a string (got {type(raw_dist_tag).__name__})"
                )
            elif not dist_tag or dist_tag not in C.LOCAL_FIRST_DISTINCTION_TAGS:
                clm_errors.append(
                    f"{cid}: invalid distinction_tag '{dist_tag}' (expected one of {C.LOCAL_FIRST_DISTINCTION_TAGS})"
                )

        if ctype not in _evid.CLAIM_TYPES:
            clm_errors.append(f"{cid}: invalid claim_type '{ctype}'")
        if not ev_items and ctype in ("VERIFIED_FACT", "DOCUMENTED_REQUIREMENT"):
            clm_errors.append(f"{cid}: {ctype} has zero evidence entries")

        for psid in decl_pri_ids:
            if psid not in sources_by_id:
                clm_errors.append(f"{cid}: primary_source_ids references unknown source_id '{psid}'")
            elif not _evtop.is_valid_primary_source(sources_by_id[psid]):
                clm_errors.append(f"{cid}: primary_source_ids contains non-primary source '{psid}' (role={sources_by_id[psid].get('source_role')})")
                misattributed_to_local_count += 1
        for ssid in decl_sup_ids:
            if ssid not in sources_by_id:
                clm_errors.append(f"{cid}: supplementary_source_ids references unknown source_id '{ssid}'")
            elif not str(sources_by_id[ssid].get("source_role") or "").startswith("SUPPLEMENTARY_"):
                clm_errors.append(
                    f"{cid}: supplementary_source_ids contains non-supplementary source '{ssid}' (role={sources_by_id[ssid].get('source_role')})"
                )

        all_primary_ev = bool(ev_items)
        for ev in ev_items:
            sid = str(ev.get("source_id") or "")
            cited_sids.append(sid)
            loc = ev.get("location")
            s_lvl = str(ev.get("support_level") or "UNVERIFIED").upper()
            ev_hash = str(ev.get("source_content_hash") or "").strip().lower()

            if s_lvl not in _evid.SUPPORT_LEVELS:
                clm_errors.append(f"{cid}: invalid support_level '{s_lvl}'")
            if sid not in sources_by_id:
                clm_errors.append(f"{cid}: unknown source_id '{sid}'")
                all_primary_ev = False
                continue

            src = sources_by_id[sid]
            elig = eligibility_by_id[sid]
            if not _evtop.is_valid_primary_source(src):
                all_primary_ev = False

            for le in _evtop._validate_evidence_location(loc, src):
                clm_errors.append(f"{cid}/{sid}: {le}")

            live_hash = str(src.get("content_hash") or "").strip().lower()
            if ev_hash and live_hash and ev_hash != live_hash:
                clm_errors.append(f"{cid}/{sid}: stale source_content_hash ({ev_hash[:12]} != {live_hash[:12]})")

            if s_lvl in ("UNSUPPORTED", "CONTRADICTED", "UNVERIFIED") and ctype in ("VERIFIED_FACT", "DOCUMENTED_REQUIREMENT"):
                clm_errors.append(f"{cid}/{sid}: support_level '{s_lvl}' cannot back {ctype}")

            if (
                ccat in _evid.SUBSTANTIVE_CLAIM_CATEGORIES
                and ctype in ("VERIFIED_FACT", "DOCUMENTED_REQUIREMENT")
                and _evtop.is_safety_override_source(src)
                and str(src.get("authority_scope") or "") != "SAFETY_CONSTRAINT"
            ):
                clm_errors.append(
                    f"{cid}/{sid}: unsafe overridden instruction cannot be marked {ctype} when safety override is active"
                )

            allowed_cats = elig["allowed_claim_categories"]
            if ccat not in allowed_cats:
                clm_errors.append(
                    f"{cid}/{sid}: source tier '{elig['tier']}' ({src.get('source_type')}, {elig['effective_depth']}) "
                    f"not eligible for claim_category '{ccat}'"
                )
            elif ccat == "HISTORICAL_BACKGROUND" and src.get("verification_status") == "OUTDATED" and not src.get("historical_use_only"):
                clm_errors.append(f"{cid}/{sid}: OUTDATED source requires historical_use_only=true")
            elif ccat == "DISPUTED_CONFLICT":
                if ctype == "VERIFIED_FACT":
                    clm_errors.append(f"{cid}/{sid}: DISPUTED_CONFLICT claim cannot be labeled VERIFIED_FACT")
                if kb_dir is not None and not conflicts_md_exists:
                    warnings.append(f"{cid}/{sid}: DISPUTED_CONFLICT present while .domain-kb/conflicts.md is missing")
            else:
                if s_lvl in ("DIRECTLY_SUPPORTED", "PARTIALLY_SUPPORTED", "DERIVED"):
                    work_id = work_groups.get("source_to_work", {}).get(sid, sid)
                    eligible_supporting_works.add(work_id)
                    if sid not in supporting_source_ids:
                        supporting_source_ids.append(sid)

        if dist_tag == "[PRIMARY MATERIAL]" and ev_items and not all_primary_ev:
            clm_errors.append(f"{cid}: distinction_tag [PRIMARY MATERIAL] requires all cited evidence to have valid primary authority")
            misattributed_to_local_count += 1

        if ccat in _evid.SUBSTANTIVE_CLAIM_CATEGORIES and ctype in ("VERIFIED_FACT", "DOCUMENTED_REQUIREMENT") and not eligible_supporting_works:
            clm_errors.append(f"{cid}: no eligible supporting source work for {ccat}")

        if ccat in _evid.HIGH_RIGOR_CATEGORIES and len(eligible_supporting_works) == 1 and len(set(cited_sids)) > 1:
            warnings.append(f"{cid}: multiple cited IDs collapse to 1 independent work ({next(iter(eligible_supporting_works))})")

        has_adverse_support = any(
            str(e.get("support_level") or "").upper() in ("CONTRADICTED", "UNSUPPORTED", "UNVERIFIED")
            for e in ev_items
        )
        redacted_clm_errors = [C.redact_sensitive_text(e) for e in clm_errors]
        is_valid_claim = len(redacted_clm_errors) == 0
        errors.extend(redacted_clm_errors)
        is_dup = False
        dup_of: str | None = None
        completion_eligible = False

        if not is_valid_claim:
            st_label = "REJECTED_OR_INSUFFICIENT"
            is_supported = False
        elif ctype in ("UNVERIFIED", "HYPOTHESIS") or (
            ctype == "ASSUMPTION" and (not ev_items or has_adverse_support or not eligible_supporting_works)
        ) or (
            not ev_items and ctype != "PROJECT_POLICY"
        ) or (
            not eligible_supporting_works and ctype not in ("PROJECT_POLICY", "ASSUMPTION", "DISPUTED_CONFLICT")
        ):
            st_label = "UNGROUNDED_NONFACT"
            ungrounded_claim_ids.append(cid)
            is_supported = False
        elif ctype == "PROJECT_POLICY" and (not ev_items or not eligible_supporting_works):
            st_label = "POLICY_RECORDED"
            is_supported = False
        elif ctype == "DISPUTED_CONFLICT":
            st_label = "DISPUTED"
            ungrounded_claim_ids.append(cid)
            is_supported = False
        else:
            st_label = "SUPPORTED"
            supported_claim_count += 1
            is_supported = True
            if eligible_supporting_works and ccat in _evid.SUBSTANTIVE_CLAIM_CATEGORIES and ctype in ("VERIFIED_FACT", "DOCUMENTED_REQUIREMENT", "INFERENCE"):
                norm_text = re.sub(r"\s+", " ", C.fold_vietnamese(ctext)).strip()
                ev_sig = (
                    norm_text,
                    tuple(
                        sorted(
                            (
                                str(e.get("source_id") or ""),
                                _evtop._canonical_location_key(e.get("location")),
                                str(e.get("support_level") or "").upper(),
                            )
                            for e in ev_items
                        )
                    ),
                )
                work_sig = (norm_text, tuple(sorted(eligible_supporting_works)))
                if ev_sig in seen_ev_sigs:
                    is_dup = True
                    dup_of = seen_ev_sigs[ev_sig]
                elif work_sig in seen_work_sigs:
                    is_dup = True
                    dup_of = seen_work_sigs[work_sig]
                else:
                    seen_ev_sigs[ev_sig] = cid
                    seen_work_sigs[work_sig] = cid

                if is_dup:
                    duplicate_claim_ids.append(cid)
                    warnings.append(f"{cid}: duplicate evidence/claim copy of {dup_of}; excluded from distinct coverage counts")
                else:
                    supported_substantive_claim_count += 1
                    distinct_supported_substantive_claim_count += 1
                    on_topic_supporting = [sid for sid in supporting_source_ids if sid not in unlinked_set]
                    completion_eligible = bool(on_topic_supporting) and not has_unresolved_gap
                    if not completion_eligible:
                        off_topic_claim_ids.append(cid)
                        warnings.append(
                            f"{cid}: relies solely on unlinked/off-topic supplementary source(s) or unresolved gap_id; excluded from completion coverage"
                        )
                    else:
                        distinct_completion_eligible_substantive_claim_count += 1
                    for rq_raw in rq_ids:
                        for rq_k in _evtop._normalize_rq_keys(rq_raw):
                            rq_to_distinct_claims.setdefault(rq_k, [])
                            if cid not in rq_to_distinct_claims[rq_k]:
                                rq_to_distinct_claims[rq_k].append(cid)
                            if completion_eligible:
                                completion_eligible_rq_to_distinct_claims.setdefault(rq_k, [])
                                if cid not in completion_eligible_rq_to_distinct_claims[rq_k]:
                                    completion_eligible_rq_to_distinct_claims[rq_k].append(cid)

        status_counts[st_label] = status_counts.get(st_label, 0) + 1
        claims_summary.append(
            {
                "claim_id": cid,
                "claim_category": ccat,
                "claim_type": ctype,
                "claim_text": C.redact_sensitive_text(ctext),
                "eligible": is_supported,
                "completion_eligible": completion_eligible,
                "claim_status": st_label,
                "is_duplicate_evidence": is_dup,
                "duplicate_of": dup_of,
                "research_question_ids": rq_ids,
                "supported_local_topics": sup_local_topics,
                "knowledge_gap_ids": gap_ids,
                "primary_source_ids": decl_pri_ids,
                "supplementary_source_ids": decl_sup_ids,
                "supporting_source_ids": list(supporting_source_ids),
                "distinction_tag": dist_tag,
                "independent_work_count": len(eligible_supporting_works),
                "cited_source_ids": cited_sids,
                "errors": redacted_clm_errors,
            }
        )

    return {
        "valid": len(errors) == 0,
        "claim_count": len(claims_data["claims"]),
        "supported_claim_count": supported_claim_count,
        "supported_substantive_claim_count": supported_substantive_claim_count,
        "distinct_supported_substantive_claim_count": distinct_supported_substantive_claim_count,
        "distinct_completion_eligible_substantive_claim_count": distinct_completion_eligible_substantive_claim_count,
        "duplicate_claim_ids": duplicate_claim_ids,
        "off_topic_claim_ids": off_topic_claim_ids,
        "misattributed_to_local_count": misattributed_to_local_count,
        "rq_to_distinct_claims": rq_to_distinct_claims,
        "completion_eligible_rq_to_distinct_claims": completion_eligible_rq_to_distinct_claims,
        "ungrounded_claim_ids": ungrounded_claim_ids,
        "status_counts": status_counts,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "claims_summary": claims_summary,
        "mechanical_checks_scope": _evid.MECHANICAL_CHECKS_SCOPE,
        "semantic_entailment_note": _evid.SEMANTIC_ENTAILMENT_NOTE,
    }
