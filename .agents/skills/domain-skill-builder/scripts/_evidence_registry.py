"""Source registry validation for _evidence."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence_identity as _evid  # noqa: E402
import _evidence_topics_and_locators as _evtop  # noqa: E402


def validate_source_registry_data(
    data: Any,
    project_root: Path | None = None,
    *,
    allow_legacy_v1_compat: bool = True,
    plan_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate source-registry.json structurally and compute eligibility & independent works."""
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError("source-registry.json must be a JSON object with a 'sources' array")

    schema_version = str(data.get("schema_version") or "")
    is_v1 = schema_version == "1.0.0"
    errors: list[str] = []
    if schema_version not in _evid.SUPPORTED_REGISTRY_SCHEMAS:
        errors.append(f"Unsupported source-registry schema_version '{schema_version}' (expected 1.0.0 or 2.0.0)")
    warnings: list[str] = []
    seen_ids: set[str] = set()
    seen_urls: dict[str, str] = {}
    seen_dois: dict[str, str] = {}
    seen_hashes: dict[str, str] = {}
    status_counts: dict[str, int] = {}
    type_counts: dict[str, int] = {}
    role_counts: dict[str, int] = {}
    origin_counts: dict[str, int] = {}
    effective_depth_counts: dict[str, int] = {}
    eligibility_counts: dict[str, int] = {}
    eligibility_by_id: dict[str, dict[str, Any]] = {}
    sources_by_id: dict[str, dict[str, Any]] = {}
    conflict_records: list[dict[str, Any]] = []
    safety_override_source_ids: list[str] = []

    sources: list[Any] = data["sources"]
    all_ids = {s.get("source_id") for s in sources if isinstance(s, dict) and isinstance(s.get("source_id"), str)}
    work_groups = _evid.group_independent_works([s for s in sources if isinstance(s, dict)])

    for idx, raw_src in enumerate(sources):
        if not isinstance(raw_src, dict):
            errors.append(f"sources[{idx}]: entry must be a JSON object")
            continue
        sid = raw_src.get("source_id", f"index:{idx}")
        missing = [f for f in _evid.REQUIRED_SOURCE_FIELDS if f not in raw_src]
        if missing:
            errors.append(f"{sid}: missing required fields: {', '.join(missing)}")
            continue

        if not isinstance(sid, str) or not _evid.SOURCE_ID_RE.match(sid):
            errors.append(f"{sid}: invalid source_id syntax (use uppercase e.g. SRC-01)")
        elif sid in seen_ids:
            errors.append(f"{sid}: duplicate source_id")
        seen_ids.add(str(sid))

        for bfield in ("user_designated_primary", "generated_by_ai", "historical_use_only", "safety_critical"):
            if bfield in raw_src and type(raw_src[bfield]) is not bool:
                errors.append(f"{sid}: {bfield} must be a JSON boolean (got {type(raw_src[bfield]).__name__})")
        if "conflict_details" in raw_src:
            cd_raw = raw_src["conflict_details"]
            if not isinstance(cd_raw, dict):
                errors.append(f"{sid}: conflict_details must be a JSON object")
            else:
                if "safety_critical" in cd_raw and type(cd_raw["safety_critical"]) is not bool:
                    errors.append(
                        f"{sid}: conflict_details.safety_critical must be a JSON boolean (got {type(cd_raw['safety_critical']).__name__})"
                    )
                for cd_sf in ("reason", "summary"):
                    if cd_sf in cd_raw and (not isinstance(cd_raw[cd_sf], str) or not cd_raw[cd_sf].strip()):
                        errors.append(f"{sid}: conflict_details.{cd_sf} must be a non-empty string")
        _evid._validate_raw_source_types(raw_src, str(sid), errors)

        src = _evid.normalize_source_record(raw_src, schema_version)
        sources_by_id[str(sid)] = src
        stype = src["source_type"]
        vstat = src["verification_status"]
        estat = src["extraction_status"]
        mstat = src["machine_extraction_status"]
        sem = src["semantic_review_status"]
        rstage = src.get("reading_stage")
        astat = src.get("access_status")
        srole = src["source_role"]
        sorig = src["source_origin"]
        ascope = src["authority_scope"]
        cstatus = src["conflict_status"]

        if stype not in C.SOURCE_TYPES:
            errors.append(f"{sid}: invalid source_type '{stype}'")
        else:
            type_counts[stype] = type_counts.get(stype, 0) + 1
        if srole not in C.SOURCE_ROLES:
            errors.append(f"{sid}: invalid source_role '{srole}'")
        else:
            role_counts[srole] = role_counts.get(srole, 0) + 1
        if sorig not in C.SOURCE_ORIGINS:
            errors.append(f"{sid}: invalid source_origin '{sorig}'")
        else:
            origin_counts[sorig] = origin_counts.get(sorig, 0) + 1
        if ascope not in C.AUTHORITY_SCOPES:
            errors.append(f"{sid}: invalid authority_scope '{ascope}'")
        if cstatus not in C.CONFLICT_STATUSES:
            errors.append(f"{sid}: invalid conflict_status '{cstatus}'")
        if vstat not in C.VERIFICATION_STATUSES:
            errors.append(f"{sid}: invalid verification_status '{vstat}'")
        else:
            status_counts[vstat] = status_counts.get(vstat, 0) + 1
        if estat not in C.EXTRACTION_STATUSES:
            errors.append(f"{sid}: invalid extraction_status '{estat}'")
        if mstat not in C.EXTRACTION_STATUSES:
            errors.append(f"{sid}: invalid machine_extraction_status '{mstat}'")
        if sem not in C.SEMANTIC_REVIEW_STATUSES:
            errors.append(f"{sid}: invalid semantic_review_status '{sem}'")
        elif sem == "LEGACY_UNSPECIFIED":
            if is_v1:
                warnings.append(f"{sid}: legacy v1 record lacks semantic_review_status (treated as LEGACY_UNSPECIFIED)")
            else:
                errors.append(f"{sid}: schema {schema_version} forbids LEGACY_UNSPECIFIED semantic_review_status")
        if rstage is not None and rstage not in C.READING_STAGES:
            errors.append(f"{sid}: invalid reading_stage '{rstage}'")
        if astat not in C.ACCESS_STATUSES:
            errors.append(f"{sid}: invalid access_status '{astat}'")

        if not isinstance(src["title"], str) or not src["title"].strip():
            errors.append(f"{sid}: empty title")
        if not isinstance(src["relevant_topics"], list) or not src["relevant_topics"]:
            errors.append(f"{sid}: relevant_topics must be a non-empty list")

        url = str(src["url"] or "").strip()
        doi = str(src["doi"] or "").strip()
        local_rel = str(src.get("local_path") or "").strip()
        chash = str(src.get("content_hash") or "").strip().lower()
        ev_loc = str(src["evidence_location"] or "").strip()
        lims = str(src["limitations"] or "").strip()

        if url:
            if not C.is_valid_url(url):
                errors.append(f"{sid}: invalid URL syntax '{url}'")
            else:
                host = (urlparse(url).hostname or "").lower()
                if host in _evid.PLACEHOLDER_HOSTS and vstat in ("ONLINE_VERIFIED", "PARTIALLY_VERIFIED"):
                    errors.append(f"{sid}: placeholder host '{host}' cannot be {vstat}")
                nu = _evid.normalize_url(url)
                if nu in seen_urls:
                    warnings.append(f"{sid}: duplicate URL matches {seen_urls[nu]}")
                else:
                    seen_urls[nu] = str(sid)

        if doi:
            if not C.is_valid_doi(doi):
                errors.append(f"{sid}: invalid DOI syntax '{doi}'")
            else:
                nd = _evid.normalize_doi(doi)
                if nd in seen_dois:
                    warnings.append(f"{sid}: duplicate DOI matches {seen_dois[nd]}")
                else:
                    seen_dois[nd] = str(sid)

        if chash:
            if not _evid._HEX64_RE.match(chash):
                errors.append(f"{sid}: content_hash must be 64-char lowercase hex SHA-256")
            elif chash in seen_hashes:
                warnings.append(f"{sid}: duplicate content_hash matches {seen_hashes[chash]}")
            else:
                seen_hashes[chash] = str(sid)

        pub_d = str(src.get("publication_date") or "").strip()
        acc_d = str(src.get("accessed_date") or "").strip()
        ver_s = str(src.get("version") or "").strip()
        if pub_d.lower() in _evid._PLACEHOLDER_DATES or (pub_d and not _evid._DATE_ISO_RE.match(pub_d)):
            warnings.append(f"{sid}: publication_date '{pub_d}' missing or non-ISO format")
        if acc_d.lower() in _evid._PLACEHOLDER_DATES or (acc_d and not _evid._DATE_ISO_RE.match(acc_d)):
            warnings.append(f"{sid}: accessed_date '{acc_d}' missing or non-ISO format")
        if ver_s.lower() in _evid._PLACEHOLDER_VERSIONS:
            warnings.append(f"{sid}: version '{ver_s}' missing or placeholder")

        if vstat == "ONLINE_VERIFIED":
            if not url and not doi:
                errors.append(f"{sid}: ONLINE_VERIFIED requires url or doi")
            if estat not in ("READ_FULL", "READ_PARTIAL"):
                errors.append(f"{sid}: ONLINE_VERIFIED requires extraction_status READ_FULL or READ_PARTIAL (got {estat})")
            if not ev_loc:
                errors.append(f"{sid}: ONLINE_VERIFIED requires non-empty evidence_location")

        if vstat == "LOCAL_VERIFIED":
            if not local_rel:
                errors.append(f"{sid}: LOCAL_VERIFIED requires local_path")
            elif project_root is not None:
                try:
                    lp = C.safe_resolve_within(project_root, local_rel, allow_missing=False)
                except Exception as exc:
                    errors.append(f"{sid}: LOCAL_VERIFIED local_path invalid/missing ({exc})")
                else:
                    if not lp.is_file():
                        errors.append(f"{sid}: LOCAL_VERIFIED local_path is not a file: {local_rel}")
                    elif chash:
                        actual_hash = C.sha256_file(lp)
                        if actual_hash != chash:
                            errors.append(f"{sid}: content_hash mismatch for {local_rel}")
            if not chash:
                errors.append(f"{sid}: LOCAL_VERIFIED requires 64-hex content_hash")
            if estat not in ("READ_FULL", "READ_PARTIAL"):
                errors.append(f"{sid}: LOCAL_VERIFIED requires extraction_status READ_FULL or READ_PARTIAL (got {estat})")
            if not ev_loc:
                errors.append(f"{sid}: LOCAL_VERIFIED requires non-empty evidence_location")

        if vstat == "PARTIALLY_VERIFIED":
            if not url and not doi and not local_rel:
                errors.append(f"{sid}: PARTIALLY_VERIFIED requires valid provenance (url, doi, or local_path)")
            if local_rel:
                if not chash:
                    errors.append(f"{sid}: PARTIALLY_VERIFIED with local_path requires 64-hex content_hash")
                elif project_root is not None:
                    try:
                        lp = C.safe_resolve_within(project_root, local_rel, allow_missing=False)
                        if not lp.is_file() or C.sha256_file(lp) != chash:
                            errors.append(f"{sid}: PARTIALLY_VERIFIED local file missing or content_hash mismatch")
                    except Exception as exc:
                        errors.append(f"{sid}: PARTIALLY_VERIFIED local_path invalid ({exc})")
            if estat in ("OCR_REQUIRED", "EXTRACTION_FAILED", "EXTRACTION_UNAVAILABLE", "NOT_READ"):
                errors.append(f"{sid}: PARTIALLY_VERIFIED cannot have unreadable extraction_status '{estat}'")
            if not ev_loc:
                errors.append(f"{sid}: PARTIALLY_VERIFIED requires non-empty evidence_location")
            if not lims:
                errors.append(f"{sid}: PARTIALLY_VERIFIED requires limitations explaining unverified scope")

        if vstat == "CONFLICTING":
            cwith = src.get("conflict_with", [])
            if not lims:
                errors.append(f"{sid}: CONFLICTING source must explain conflict in limitations")
            if not isinstance(cwith, list) or not cwith:
                errors.append(f"{sid}: CONFLICTING source must populate non-empty conflict_with IDs")
            else:
                for ref_id in cwith:
                    if not isinstance(ref_id, str):
                        errors.append(f"{sid}: conflict_with element must be a string")
                    elif ref_id == sid:
                        errors.append(f"{sid}: self-conflict not allowed in conflict_with")
                    elif ref_id not in all_ids:
                        errors.append(f"{sid}: conflict_with references unknown source_id '{ref_id}'")
        elif src.get("conflict_with"):
            for ref_id in src["conflict_with"]:
                if not isinstance(ref_id, str):
                    errors.append(f"{sid}: conflict_with element must be a string")
                elif ref_id == sid:
                    errors.append(f"{sid}: self-conflict not allowed in conflict_with")
                elif ref_id not in all_ids:
                    errors.append(f"{sid}: conflict_with references unknown source_id '{ref_id}'")

        if vstat == "OUTDATED":
            warnings.append(f"{sid}: source marked OUTDATED ({src.get('version', '')})")
        if stype == "UNVERIFIED" and vstat in ("LOCAL_VERIFIED", "ONLINE_VERIFIED", "PARTIALLY_VERIFIED"):
            errors.append(f"{sid}: source_type UNVERIFIED cannot carry status {vstat}")
        if stype == "COMMUNITY_REFERENCE":
            warnings.append(f"{sid}: COMMUNITY_REFERENCE should be cross-checked with primary/official source")
        if vstat == "ABSTRACT_ONLY" and estat == "READ_FULL":
            errors.append(f"{sid}: ABSTRACT_ONLY contradicts extraction_status=READ_FULL")
        if estat == "READ_FULL" and mstat in ("NOT_READ", "METADATA_ONLY", "ABSTRACT_READ"):
            errors.append(f"{sid}: READ_FULL contradicts machine_extraction_status={mstat}")
        if not is_v1 and mstat == "NOT_APPLICABLE" and estat in ("READ_FULL", "READ_PARTIAL"):
            errors.append(f"{sid}: schema {schema_version} forbids {estat} with machine_extraction_status=NOT_APPLICABLE")
        if estat == "READ_FULL" and astat in ("UNAVAILABLE", "PAYWALLED", "FULL_TEXT_UNAVAILABLE"):
            errors.append(f"{sid}: READ_FULL contradicts access_status={astat}")
        total_p = src.get("total_pages")
        pages_r = src.get("pages_read") or []
        if total_p is not None and (type(total_p) is not int or total_p <= 0):
            errors.append(f"{sid}: invalid total_pages '{total_p}' (must be positive integer)")
        elif isinstance(total_p, int) and total_p > 0:
            bad_pr = [p for p in pages_r if type(p) is not int or p < 1 or p > total_p]
            if bad_pr:
                errors.append(f"{sid}: pages_read contains out-of-range page(s) for total_pages={total_p}: {bad_pr[:5]}")
            if estat in ("READ_FULL", "READ_PARTIAL") and not pages_r:
                errors.append(f"{sid}: {estat} with total_pages={total_p} requires non-empty pages_read")
        elif _evid.is_paginated_source(src) and total_p is None and estat in ("READ_FULL", "READ_PARTIAL"):
            warnings.append(f"{sid}: paginated source missing total_pages; cannot verify full page coverage")

        if project_root is not None and local_rel and local_rel.lower().endswith(".pdf"):
            try:
                lp_pdf = C.safe_resolve_within(project_root, local_rel, allow_missing=False)
                if lp_pdf.is_file():
                    pdf_meta = C.read_pdf_metadata_optional(lp_pdf)
                    actual_pgs = pdf_meta.get("page_count")
                    if pdf_meta.get("extraction_status") != "EXTRACTION_UNAVAILABLE" and type(actual_pgs) is int and actual_pgs > 0:
                        src["_actual_pdf_pages"] = actual_pgs
                        if type(total_p) is int and total_p > 0 and total_p != actual_pgs:
                            errors.append(
                                f"{sid}: declared total_pages={total_p} does not match actual PDF page_count={actual_pgs} for {local_rel}"
                            )
            except Exception:
                pass

        if (sorig == "AI_GENERATED_ARTIFACT" or src.get("generated_by_ai")) and srole == "PRIMARY_USER_MATERIAL":
            errors.append(f"{sid}: AI_GENERATED_ARTIFACT cannot be promoted to PRIMARY_USER_MATERIAL")
        if sorig == "LOCAL_USER_PROVIDED":
            if str(src.get("downloaded_from_url") or "").strip():
                errors.append(f"{sid}: LOCAL_USER_PROVIDED contradicts non-empty downloaded_from_url")
            if vstat == "ONLINE_VERIFIED":
                errors.append(f"{sid}: LOCAL_USER_PROVIDED cannot have verification_status=ONLINE_VERIFIED")
            if not local_rel:
                errors.append(f"{sid}: LOCAL_USER_PROVIDED requires non-empty local_path")
            elif C.is_external_cache_path(local_rel):
                errors.append(f"{sid}: cached external path '{local_rel}' cannot claim source_origin=LOCAL_USER_PROVIDED")
            elif (
                project_root is not None
                and vstat not in ("LOCAL_VERIFIED", "PARTIALLY_VERIFIED", "REJECTED", "UNAVAILABLE")
            ):
                try:
                    lp = C.safe_resolve_within(project_root, local_rel, allow_missing=False)
                except Exception as exc:
                    errors.append(f"{sid}: LOCAL_USER_PROVIDED local_path invalid/missing ({exc})")
                else:
                    if not lp.is_file():
                        errors.append(f"{sid}: LOCAL_USER_PROVIDED local_path is not a file: {local_rel}")
                    elif chash and C.sha256_file(lp) != chash:
                        errors.append(f"{sid}: content_hash mismatch for {local_rel}")
        if sorig == "USER_DESIGNATED_PRIMARY_EXTERNAL" and src.get("user_designated_primary") is not True:
            errors.append(f"{sid}: USER_DESIGNATED_PRIMARY_EXTERNAL requires user_designated_primary=true")
        if sorig == "EXTERNAL_DOWNLOADED_LOCAL" and srole == "PRIMARY_USER_MATERIAL" and src.get("user_designated_primary") is not True:
            errors.append(f"{sid}: EXTERNAL_DOWNLOADED_LOCAL cannot be PRIMARY_USER_MATERIAL without user_designated_primary=true")
        if local_rel and C.is_external_cache_path(local_rel) and srole == "PRIMARY_USER_MATERIAL" and src.get("user_designated_primary") is not True:
            errors.append(f"{sid}: cached external document '{local_rel}' retains external origin and requires user_designated_primary=true for PRIMARY_USER_MATERIAL")
        if sorig == "EXTERNAL_REMOTE" and srole == "PRIMARY_USER_MATERIAL" and src.get("user_designated_primary") is not True:
            errors.append(f"{sid}: EXTERNAL_REMOTE cannot be PRIMARY_USER_MATERIAL without user_designated_primary=true")

        if _evtop.is_safety_override_source(src):
            safety_override_source_ids.append(str(sid))
            warnings.append(f"{sid}: SAFETY_OVERRIDE_REQUIRED active; verified electrical/safety constraints override unsafe local guidance")
        if cstatus != "NONE" or vstat == "CONFLICTING" or src.get("conflict_with"):
            conflict_records.append(
                {
                    "source_id": str(sid),
                    "source_role": srole,
                    "authority_scope": ascope,
                    "conflict_status": cstatus,
                    "conflict_with": list(src.get("conflict_with") or []),
                    "limitations": C.redact_sensitive_text(lims),
                }
            )

        for p_field, p_kind in C.scan_recursive_privacy(raw_src):
            if p_kind == "personal_path":
                errors.append(f"{sid}: personal filesystem path detected in {p_field}")
            else:
                errors.append(f"{sid}: possible live secret detected in {p_field}")

        elig = _evid.evaluate_source_eligibility(src, schema_version=schema_version, allow_legacy_v1_compat=allow_legacy_v1_compat)
        eligibility_by_id[str(sid)] = elig
        ed = elig["effective_depth"]
        tr = elig["tier"]
        effective_depth_counts[ed] = effective_depth_counts.get(ed, 0) + 1
        eligibility_counts[tr] = eligibility_counts.get(tr, 0) + 1
        for dr in elig["reasons"]:
            if "downgraded" in dr or "capped" in dr:
                warnings.append(dr)

    substantive_ids = sorted(sid for sid, e in eligibility_by_id.items() if e["substantive_eligible"])
    eligible_work_groups = _evid.group_independent_works([sources_by_id[sid] for sid in substantive_ids])
    outdated_ids = sorted(sid for sid, s in sources_by_id.items() if s.get("verification_status") == "OUTDATED")
    conflicting_ids = sorted(sid for sid, s in sources_by_id.items() if s.get("verification_status") == "CONFLICTING")
    rejected_ids = sorted(sid for sid, s in sources_by_id.items() if s.get("verification_status") == "REJECTED")
    unavailable_ids = sorted(sid for sid, s in sources_by_id.items() if s.get("verification_status") == "UNAVAILABLE")
    primary_source_ids = sorted(sid for sid, s in sources_by_id.items() if s.get("source_role") == "PRIMARY_USER_MATERIAL")
    supplementary_source_ids = sorted(sid for sid, s in sources_by_id.items() if str(s.get("source_role") or "").startswith("SUPPLEMENTARY_"))
    # A non-empty safety link list cannot silently lose every target.
    for sid, src in sources_by_id.items():
        if not (_evtop.is_safety_override_source(src) or (
            src["authority_scope"] == "SAFETY_CONSTRAINT" and src["conflict_status"] != "NONE"
        )):
            continue
        for field, role in (("primary_source_ids", "PRIMARY_USER_MATERIAL"), ("supplementary_source_ids", "SUPPLEMENTARY_")):
            links = src[field]
            if links and not any(
                ref != sid and str(sources_by_id.get(ref, {}).get("source_role", "")).startswith(role)
                for ref in links
            ):
                errors.append(f"{sid}: no valid safety target in {field}")
    eff_plan = plan_state if isinstance(plan_state, dict) else _evid._ev_hook("_load_plan_state_optional", _evtop._load_plan_state_optional)((project_root / ".domain-kb") if project_root is not None else None)
    active_gaps_by_id: dict[str, dict[str, Any]] = {}
    plan_topics: set[str] = set()
    if isinstance(eff_plan, dict):
        for g in eff_plan.get("knowledge_gaps") or []:
            if isinstance(g, dict) and str(g.get("gap_id") or "").strip():
                active_gaps_by_id[str(g["gap_id"]).strip()] = g
        lf_plan = eff_plan.get("local_foundation") or {}
        for pt in list(eff_plan.get("required_core_topics") or []) + list(lf_plan.get("required_primary_topics") or []):
            nt = _evtop._norm_topic(str(pt))
            if nt:
                plan_topics.add(nt)

    pri_set = set(primary_source_ids)
    pri_topics = {
        _evtop._norm_topic(str(t))
        for psid in primary_source_ids
        for t in (sources_by_id[psid].get("relevant_topics") or [])
        if _evtop._norm_topic(str(t))
    }
    anchor_topics = pri_topics | plan_topics
    unlinked_supplementary_source_ids: list[str] = []
    resolved_gap_links: dict[str, list[str]] = {}
    invalid_gap_links: dict[str, list[str]] = {}

    for sid in supplementary_source_ids:
        s_rec = sources_by_id[sid]
        sup_topics = {_evtop._norm_topic(str(t)) for t in (s_rec.get("supported_local_topics") or []) if _evtop._norm_topic(str(t))}
        rel_topics = {_evtop._norm_topic(str(t)) for t in (s_rec.get("relevant_topics") or []) if _evtop._norm_topic(str(t))}
        src_topics = sup_topics | rel_topics
        gap_ids = [str(g).strip() for g in (s_rec.get("knowledge_gap_ids") or []) if str(g).strip()]

        valid_gids: list[str] = []
        bad_gids: list[str] = []
        for gid in gap_ids:
            if not isinstance(eff_plan, dict) or gid not in active_gaps_by_id:
                bad_gids.append(f"unknown_gap_id:{gid}")
                warnings.append(
                    f"{sid}: UNRESOLVED_GAP_ID - knowledge_gap_id '{gid}' does not resolve to any gap in active research-state.json"
                )
                continue
            gap_entry = active_gaps_by_id[gid]
            gap_topic = _evtop._norm_topic(str(gap_entry.get("topic") or ""))
            gap_pri_ids = {str(x).strip() for x in (gap_entry.get("primary_source_ids") or []) if str(x).strip()}
            gap_type_s = str(gap_entry.get("gap_type") or "")
            gap_on_scope = bool(
                (not anchor_topics)
                or (gap_topic and _evtop._topic_overlaps(gap_topic, anchor_topics))
                or (gap_type_s == "MISSING_PREREQUISITE" and bool(gap_pri_ids & pri_set))
            )
            src_matches_gap = bool(gap_topic and _evtop._topic_overlaps(gap_topic, src_topics))
            if not gap_on_scope:
                bad_gids.append(f"off_scope_gap:{gid}")
                warnings.append(
                    f"{sid}: OFF_SCOPE_GAP_LINK - gap '{gid}' (topic='{gap_entry.get('topic', '')}') is not anchored to active plan/primary topics"
                )
            elif not src_matches_gap:
                bad_gids.append(f"gap_topic_mismatch:{gid}")
                warnings.append(
                    f"{sid}: GAP_TOPIC_MISMATCH - gap '{gid}' expects topic '{gap_entry.get('topic', '')}' which does not match source topics"
                )
            else:
                valid_gids.append(gid)
        if valid_gids:
            resolved_gap_links[sid] = valid_gids
        if bad_gids:
            invalid_gap_links[sid] = bad_gids

        valid_gap_ok = bool(valid_gids)
        if anchor_topics:
            topic_ok = bool(
                _evtop._topic_overlaps_any(sup_topics, anchor_topics)
                if sup_topics
                else _evtop._topic_overlaps_any(rel_topics, anchor_topics)
            )
        else:
            topic_ok = False
        conf_pris = {x for x in (s_rec.get("conflict_with") or []) if isinstance(x, str)} & pri_set
        has_real_conflict = bool(
            conf_pris
            and (
                str(s_rec.get("conflict_status") or "NONE") != "NONE"
                or str(s_rec.get("verification_status") or "") == "CONFLICTING"
                or _evtop.is_safety_override_source(s_rec)
            )
        )
        conf_pri_topics = {
            _evtop._norm_topic(str(t))
            for psid in conf_pris
            for t in (sources_by_id.get(psid, {}).get("relevant_topics") or [])
            if _evtop._norm_topic(str(t))
        }
        conflict_pri_ok = bool(
            has_real_conflict
            and (
                _evtop.is_safety_override_source(s_rec)
                or _evtop._topic_overlaps_any(sup_topics if sup_topics else rel_topics, conf_pri_topics)
            )
        )

        if primary_source_ids:
            linked_ok = valid_gap_ok or topic_ok or conflict_pri_ok
        elif plan_topics:
            linked_ok = valid_gap_ok or topic_ok
        elif bad_gids and not topic_ok:
            linked_ok = False
        else:
            linked_ok = True

        if not linked_ok:
            unlinked_supplementary_source_ids.append(sid)
            warnings.append(
                f"{sid}: OFF_TOPIC_EXTERNAL_DRIFT - supplementary source introduces unrelated topics without valid topic link or resolved knowledge_gap_ids"
            )

    work_groups_out = {
        **work_groups,
        "eligible_source_to_work": eligible_work_groups["source_to_work"],
        "eligible_work_to_sources": eligible_work_groups["work_to_sources"],
        "eligible_independent_work_count": eligible_work_groups["independent_work_count"],
        "all_declared_independent_work_count": work_groups["independent_work_count"],
    }

    return {
        "valid": len(errors) == 0,
        "schema_version": schema_version,
        "source_count": len(sources),
        "type_counts": type_counts,
        "role_counts": role_counts,
        "origin_counts": origin_counts,
        "status_counts": status_counts,
        "effective_depth_counts": effective_depth_counts,
        "eligibility_counts": eligibility_counts,
        "independent_work_count": eligible_work_groups["independent_work_count"],
        "all_declared_work_count": work_groups["independent_work_count"],
        "work_groups": work_groups_out,
        "substantive_verified_source_ids": substantive_ids,
        "primary_source_ids": primary_source_ids,
        "supplementary_source_ids": supplementary_source_ids,
        "unlinked_supplementary_source_ids": unlinked_supplementary_source_ids,
        "resolved_gap_links": resolved_gap_links,
        "invalid_gap_links": invalid_gap_links,
        "safety_override_source_ids": sorted(set(safety_override_source_ids)),
        "conflict_records": conflict_records,
        "outdated_source_ids": outdated_ids,
        "conflicting_source_ids": conflicting_ids,
        "rejected_source_ids": rejected_ids,
        "unavailable_source_ids": unavailable_ids,
        "sources_by_id": sources_by_id,
        "eligibility_by_id": eligibility_by_id,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }
