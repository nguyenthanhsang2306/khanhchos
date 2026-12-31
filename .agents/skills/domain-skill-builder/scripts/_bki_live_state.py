"""Live source-registry state checks, drift detection, and strict scope verification for build_knowledge_index."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _bki_authority as _ba  # noqa: E402
import _common as C  # noqa: E402
import _evidence as E  # noqa: E402


def _verify_chunk_live_authority(chunk: dict[str, Any], reg_res: dict[str, Any] | None, scope: str) -> str | None:
    """Recompute chunk authority against chunk body + live source-registry.json; return error string or None (R2-03)."""
    cid = chunk.get("chunk_id")
    stored_role = str(chunk.get("source_role") or "UNVERIFIED")
    rel_path = str(chunk.get("rel_path") or "")
    body_text = str(chunk.get("_body") or chunk.get("body") or "")

    if chunk.get("is_metadata_only", False):
        if rel_path != "source-registry.json":
            return f"SCOPE_VIOLATION: metadata-only chunk {cid} has unexpected rel_path={rel_path!r}"
        if reg_res is None:
            return f"SCOPE_VIOLATION: metadata-only chunk {cid} missing live source-registry.json"
        sids = [str(s) for s in (chunk.get("source_ids") or []) if str(s)]
        if len(sids) != 1 or sids[0] not in reg_res["sources_by_id"]:
            return f"SCOPE_VIOLATION: metadata-only chunk {cid} missing valid single source_id in live registry"
        sid = sids[0]
        valid_sids = set(reg_res["sources_by_id"].keys())
        body_sids = _ba._extract_source_ids(body_text, valid_sids)
        unk_actual = _ba._extract_unknown_citation_ids(body_text, valid_sids)
        if unk_actual or set(body_sids) - {sid}:
            return f"SCOPE_VIOLATION: metadata-only chunk {cid} contains foreign source IDs"
        ns = reg_res["sources_by_id"][sid]
        if E.is_valid_primary_source(ns):
            live_role = "PRIMARY_USER_MATERIAL"
            pri_ids = [sid]
            sup_ids = []
        elif str(ns.get("source_role") or "").startswith("SUPPLEMENTARY_"):
            live_role = str(ns.get("source_role") or "UNVERIFIED")
            pri_ids = []
            sup_ids = [sid]
        else:
            live_role = "UNVERIFIED"
            pri_ids = []
            sup_ids = []
        if _ba._ROLE_PRIVILEGE.get(stored_role, 0) > _ba._ROLE_PRIVILEGE.get(live_role, 0):
            return f"SCOPE_VIOLATION: metadata-only chunk {cid} stored source_role={stored_role} exceeds live role={live_role}"
        recomputed_view = {
            **chunk,
            "source_role": live_role,
            "primary_source_ids": pri_ids,
            "supplementary_source_ids": sup_ids,
        }
        if not _is_chunk_in_scope(recomputed_view, scope):
            return f"SCOPE_VIOLATION: metadata-only chunk {cid} live role={live_role} excluded under scope '{scope}'"
        return None

    valid_sids = set(reg_res["sources_by_id"].keys()) if reg_res is not None else None
    sids_actual = _ba._extract_source_ids(body_text, valid_sids)
    unk_actual = _ba._extract_unknown_citation_ids(body_text, valid_sids)
    auth_actual = _ba._resolve_chunk_authority(
        rel_path,
        body_text,
        sids_actual,
        str(chunk.get("evidence_posture") or ""),
        reg_res,
        unknown_cites=unk_actual,
    )
    if _ba._ROLE_PRIVILEGE.get(stored_role, 0) > _ba._ROLE_PRIVILEGE.get(auth_actual["source_role"], 0):
        return (
            f"SCOPE_VIOLATION: chunk {cid} metadata source_role={stored_role} "
            f"exceeds body citation authority={auth_actual['source_role']}"
        )
    recomputed_view = {
        **chunk,
        "source_role": auth_actual["source_role"],
        "primary_source_ids": auth_actual["primary_source_ids"],
        "supplementary_source_ids": auth_actual["supplementary_source_ids"],
    }
    if not _is_chunk_in_scope(recomputed_view, scope):
        return (
            f"SCOPE_VIOLATION: chunk {cid} body provenance ({auth_actual['source_role']}) "
            f"is excluded under scope '{scope}'"
        )
    return None


def _is_chunk_in_scope(chunk: dict[str, Any], scope: str, *, reg_res: dict[str, Any] | None = None, check_live: bool = False) -> bool:
    srole = str(chunk.get("source_role") or "UNVERIFIED")
    prov_st = chunk.get("provenance_status")
    body_text = str(chunk.get("_body") or chunk.get("body") or "")
    sids = chunk.get("source_ids") or []
    pri_sids = chunk.get("primary_source_ids") or []
    sup_sids = chunk.get("supplementary_source_ids") or []
    is_meta = bool(chunk.get("is_metadata_only", False))
    if scope == "local_only":
        if srole != "PRIMARY_USER_MATERIAL":
            return False
        if prov_st not in ("PURE", "SEPARATED_PRIMARY"):
            return False
        if sup_sids or "[SUPPLEMENTARY]" in _ba._strip_non_citation_markdown(body_text):
            return False
        if not is_meta and sids and not pri_sids:
            return False
        if check_live and _verify_chunk_live_authority(chunk, reg_res, scope) is not None:
            return False
        return True
    if scope == "supplementary_only":
        if not srole.startswith("SUPPLEMENTARY_"):
            return False
        if prov_st not in ("PURE", "SEPARATED_SUPPLEMENTARY"):
            return False
        if pri_sids:
            return False
        if check_live and _verify_chunk_live_authority(chunk, reg_res, scope) is not None:
            return False
        return True
    return True


def _load_live_registry_snapshot(kb_dir: Path) -> tuple[dict[str, Any] | None, list[str], str]:
    """Read, hash, parse, and validate live source-registry.json in a single atomic read."""
    reg_path = kb_dir / "source-registry.json"
    if not os.path.lexists(reg_path):
        return None, [], "MISSING"
    if C.is_reparse_point(reg_path) or not reg_path.is_file():
        return None, ["Unsafe source-registry.json (symlink/reparse or non-file)"], "UNREADABLE"
    raw_bytes = b""
    for attempt in range(5):
        try:
            raw_bytes = reg_path.read_bytes()
            break
        except PermissionError as exc:
            if attempt == 4:
                return None, [f"Corrupt or unreadable source-registry.json: {exc}"], "UNREADABLE"
            time.sleep(0.015 * (attempt + 1))
        except OSError as exc:
            return None, [f"Corrupt or unreadable source-registry.json: {exc}"], "UNREADABLE"
    reg_sha = C.sha256_bytes(raw_bytes)
    try:
        raw_text = raw_bytes.decode("utf-8")
        reg_data = json.loads(raw_text)
        reg_res = E.validate_source_registry_data(reg_data, project_root=None, plan_state=None)
        return reg_res, [], reg_sha
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        return None, [f"Corrupt or unreadable source-registry.json: {exc}"], "UNREADABLE"


def _load_live_registry_only(kb_dir: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """Load and structurally validate live source-registry.json without hashing unrelated files."""
    reg_res, errs, _ = _load_live_registry_snapshot(kb_dir)
    return reg_res, errs


def _chunk_relation_sids(chunk: dict[str, Any]) -> list[str]:
    """Return deduplicated source IDs referenced or linked by chunk."""
    out: list[str] = []
    seen: set[str] = set()
    for field in ("source_ids", "primary_source_ids", "linked_primary_source_ids"):
        for raw in chunk.get(field) or ():
            s = str(raw or "").strip()
            if s and s not in seen:
                seen.add(s)
                out.append(s)
    return out


def _assess_registry_safety_status(
    reg_res: dict[str, Any] | None,
    reg_load_errs: list[str],
    indexed_source_hashes: dict[str, Any] | None,
) -> dict[str, Any]:
    """Determine whether live safety registry state can be verified reliably."""
    if reg_load_errs:
        return {
            "verified": False,
            "can_read_sources": False,
            "status": "UNVERIFIED_REGISTRY_CORRUPT",
            "detail": reg_load_errs[0],
        }
    if reg_res is None:
        if indexed_source_hashes:
            return {
                "verified": False,
                "can_read_sources": False,
                "status": "UNVERIFIED_REGISTRY_MISSING",
                "detail": "source-registry.json missing after index build; safety state cannot be verified",
            }
        return {
            "verified": True,
            "can_read_sources": False,
            "status": "NO_REGISTRY_LOCAL_NOTES",
            "detail": "",
        }
    if not reg_res.get("valid", False):
        errs = [str(e) for e in (reg_res.get("errors") or [])[:2] if e]
        return {
            "verified": False,
            "can_read_sources": False,
            "status": "UNVERIFIED_REGISTRY_INVALID",
            "detail": "; ".join(errs) or "source-registry.json validation failed",
        }
    return {
        "verified": True,
        "can_read_sources": True,
        "status": "VERIFIED",
        "detail": "",
    }


def _format_live_source_safety_warning(sid: str, src: dict[str, Any]) -> str:
    """Format a concise live safety warning from source registry metadata."""
    cd = src.get("conflict_details") if isinstance(src.get("conflict_details"), dict) else {}
    reason = str(
        cd.get("reason")
        or cd.get("summary")
        or src.get("limitations")
        or src.get("title")
        or "safety constraint override"
    ).strip()
    return f"SAFETY_OVERRIDE_REQUIRED ({sid}): {reason}"[:240]


def _reconcile_chunk_live_safety(
    chunk: dict[str, Any],
    reg_res: dict[str, Any] | None,
    *,
    include_related_safety: bool = False,
) -> dict[str, Any]:
    """Recompute chunk conflict_status, has_safety_warning, and linked_primary_source_ids from live registry."""
    if reg_res is None:
        return chunk
    src_map = reg_res.get("sources_by_id", {})
    rel_path = str(chunk.get("rel_path") or "")
    body_text = str(chunk.get("_body") or chunk.get("body") or "")
    is_meta = bool(chunk.get("is_metadata_only", False))
    direct_sids = _direct_chunk_source_ids(chunk, reg_res)

    if is_meta:
        live_conflict = "NONE"
        live_safety = False
    else:
        live_conflict = "UNRESOLVED_DISPUTE" if (rel_path.lower() == "conflicts.md" or "[CONFLICT]" in body_text) else "NONE"
        m_cs = _ba._CONFLICT_STATUS_DIRECTIVE_RE.search(body_text)
        if m_cs:
            cand_cs = m_cs.group(1).upper()
            if cand_cs in C.CONFLICT_STATUSES and _ba._CONFLICT_SEVERITY.get(cand_cs, 0) > _ba._CONFLICT_SEVERITY.get(live_conflict, 0):
                live_conflict = cand_cs
        live_safety = "[SAFETY WARNING]" in body_text

    for sid in direct_sids:
        src = src_map.get(sid)
        if not src:
            continue
        cs = str(src.get("conflict_status") or "NONE")
        if _ba._CONFLICT_SEVERITY.get(cs, 0) > _ba._CONFLICT_SEVERITY.get(live_conflict, 0):
            live_conflict = cs
        if _ba._is_source_safety_active(src):
            live_safety = True

    if include_related_safety and direct_sids:
        for rsid in _ba._expand_related_safety_source_ids(set(direct_sids), src_map):
            rsrc = src_map.get(rsid)
            if not rsrc:
                continue
            if _ba._is_source_safety_active(rsrc):
                live_safety = True
                if _ba._CONFLICT_SEVERITY.get("SAFETY_OVERRIDE_REQUIRED", 0) > _ba._CONFLICT_SEVERITY.get(live_conflict, 0):
                    live_conflict = "SAFETY_OVERRIDE_REQUIRED"

    valid_ids = set(src_map.keys())
    live_linked = list(chunk.get("linked_primary_source_ids") or [])
    if str(chunk.get("source_role") or "").startswith("SUPPLEMENTARY_") or any(
        str((src_map.get(sid) or {}).get("source_role") or "").startswith("SUPPLEMENTARY_") for sid in direct_sids
    ):
        recomputed_linked: list[str] = []
        for sid in direct_sids:
            src = src_map.get(sid)
            if not src or not str(src.get("source_role") or "").startswith("SUPPLEMENTARY_"):
                continue
            explicit_pri = set(_ba._extract_source_link_ids(src, fields=("primary_source_ids",), valid_ids=valid_ids))
            for psid in _ba._extract_source_link_ids(src, fields=("primary_source_ids", "conflict_with"), valid_ids=valid_ids):
                target = src_map.get(psid)
                if (psid in explicit_pri or (target and E.is_valid_primary_source(target))) and psid not in recomputed_linked:
                    recomputed_linked.append(psid)
        live_linked = recomputed_linked

    live_lim: str | None = None
    if is_meta and len(direct_sids) == 1 and direct_sids[0] in src_map:
        live_lim = C.redact_sensitive_text(str(src_map[direct_sids[0]].get("limitations") or "")).strip()

    def _apply_meta_text(text: str) -> str:
        res_t = re.sub(r"(Conflict:\s*)[A-Z0-9_]+", lambda m: m.group(1) + live_conflict, text)
        if live_lim is not None and "\nLimitations:" in res_t:
            res_t = re.sub(
                r"\nLimitations:.*\Z",
                lambda _m: f"\nLimitations: {live_lim}" if live_lim else "\nLimitations:",
                res_t,
                flags=re.S,
            )
        return res_t

    cur_body = str(chunk.get("body") or chunk.get("_body") or "")
    meta_body_changed = bool(live_lim is not None and cur_body and _apply_meta_text(cur_body) != cur_body)
    changed = (
        live_conflict != str(chunk.get("conflict_status") or "NONE")
        or live_safety != bool(chunk.get("has_safety_warning", False))
        or live_linked != list(chunk.get("linked_primary_source_ids") or [])
        or meta_body_changed
    )
    if not changed:
        return chunk
    out = dict(chunk)
    out["conflict_status"] = live_conflict
    out["has_safety_warning"] = live_safety
    out["linked_primary_source_ids"] = live_linked
    out["live_safety_reconciled"] = True
    if is_meta:
        for bf in ("body", "_body", "snippet"):
            if isinstance(out.get(bf), str):
                out[bf] = _apply_meta_text(out[bf])
    return out


def _check_live_source_state(
    sid: str,
    *,
    reg_res: dict[str, Any] | None,
    reg_load_errs: list[str],
    project_root: Path,
    indexed_source_hashes: dict[str, Any] | None,
    source_cache: dict[str, dict[str, Any]],
    file_cache: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Check whether a cited source's live file, registry, or eligibility drifted since index build, memoized per query."""
    cached = source_cache.get(sid)
    if cached is not None:
        return cached

    def _finish(
        *,
        present: bool,
        stale: bool,
        reason: str = "",
        detail: str = "",
        verification_status: str = "",
        publication_stage: str = "",
        semantic_review_status: str = "",
        substantive_eligible: bool = False,
        eligibility_tier: str = "",
        effective_depth: str = "",
        historical_transition: bool = False,
        reg_valid: bool = False,
    ) -> dict[str, Any]:
        res = {
            "present": present,
            "stale": stale,
            "reason": reason,
            "detail": detail,
            "verification_status": verification_status,
            "publication_stage": publication_stage,
            "semantic_review_status": semantic_review_status,
            "substantive_eligible": substantive_eligible,
            "eligibility_tier": eligibility_tier,
            "effective_depth": effective_depth,
            "historical_transition": historical_transition,
            "reg_valid": reg_valid,
        }
        source_cache[sid] = res
        return res

    if reg_load_errs:
        return _finish(present=False, stale=True, reason="registry_corrupt_or_unreadable", detail=reg_load_errs[0])

    idx_map = indexed_source_hashes if isinstance(indexed_source_hashes, dict) else {}
    if reg_res is None:
        stale = bool(idx_map)
        return _finish(
            present=False,
            stale=stale,
            reason="registry_missing" if stale else "",
            detail="source-registry.json missing after index build" if stale else "",
        )

    reg_valid = bool(reg_res.get("valid", False))
    src_map = reg_res.get("sources_by_id", {})
    elig_map = reg_res.get("eligibility_by_id", {})
    if sid not in src_map:
        in_idx = sid in idx_map
        return _finish(
            present=False,
            stale=in_idx,
            reason="source_removed_from_registry" if in_idx else "",
            detail=f"{sid} removed from source-registry.json" if in_idx else "",
            reg_valid=reg_valid,
        )

    src = src_map[sid]
    live_elig = elig_map.get(sid) or {}
    reg_hash = str(src.get("content_hash") or "").strip().lower()
    reg_lpath = str(src.get("local_path") or "").strip()
    vstat = str(src.get("verification_status") or "")
    pub_stage = str(src.get("publication_stage") or "PUBLISHED").upper()
    sem_stat = str(src.get("semantic_review_status") or "")
    live_sub = bool(live_elig.get("substantive_eligible", False))
    live_tier = str(live_elig.get("tier") or "")
    live_depth = str(live_elig.get("effective_depth") or "")
    idx_meta = idx_map.get(sid)
    historical_transition = False

    def _finish_src(*, stale: bool, reason: str = "", detail: str = "", hist_tx: bool = False) -> dict[str, Any]:
        return _finish(
            present=True,
            stale=stale,
            reason=reason,
            detail=detail,
            verification_status=vstat,
            publication_stage=pub_stage,
            semantic_review_status=sem_stat,
            substantive_eligible=live_sub,
            eligibility_tier=live_tier,
            effective_depth=live_depth,
            historical_transition=hist_tx,
            reg_valid=reg_valid,
        )

    if isinstance(idx_meta, dict):
        idx_hash = str(idx_meta.get("content_hash") or "").strip().lower()
        idx_lpath = str(idx_meta.get("local_path") or "").strip()
        idx_vstat = str(idx_meta.get("verification_status") or "")
        if idx_hash and reg_hash != idx_hash:
            return _finish_src(
                stale=True,
                reason="registry_hash_changed_since_index",
                detail=f"{sid} registry content_hash changed ({idx_hash[:12]} -> {reg_hash[:12]})",
            )
        if idx_lpath and reg_lpath != idx_lpath:
            return _finish_src(
                stale=True,
                reason="registry_local_path_changed_since_index",
                detail=f"{sid} registry local_path changed ({idx_lpath!r} -> {reg_lpath!r})",
            )
        idx_has_elig = ("substantive_eligible" in idx_meta) or ("eligibility_tier" in idx_meta)
        if idx_has_elig:
            idx_sub = bool(idx_meta.get("substantive_eligible", False))
            idx_tier = str(idx_meta.get("eligibility_tier") or "")
            if (idx_sub and not live_sub) or (idx_tier and live_tier != idx_tier and not live_sub):
                if live_tier == "HISTORICAL_ONLY" and reg_valid:
                    historical_transition = True
                else:
                    return _finish_src(
                        stale=True,
                        reason="registry_eligibility_changed_since_index",
                        detail=(
                            f"{sid} eligibility changed ({idx_tier or idx_sub} -> {live_tier}, "
                            f"stage={pub_stage}, status={vstat}, semantic_review={sem_stat})"
                        ),
                    )
        elif idx_vstat and vstat != idx_vstat and vstat in ("OUTDATED", "REJECTED", "UNAVAILABLE", "UNVERIFIED", "CONFLICTING"):
            if live_tier == "HISTORICAL_ONLY" and reg_valid:
                historical_transition = True
            else:
                return _finish_src(
                    stale=True,
                    reason="registry_status_changed_since_index",
                    detail=f"{sid} verification_status changed ({idx_vstat} -> {vstat})",
                )

    if reg_lpath:
        fkey = reg_lpath.replace("\\", "/")
        finfo = file_cache.get(fkey)
        if finfo is None:
            try:
                lp = C.safe_resolve_within(project_root, reg_lpath, allow_missing=False)
                if not lp.is_file():
                    finfo = {"exists": False, "sha256": "", "error": f"not a file: {reg_lpath}"}
                else:
                    finfo = {"exists": True, "sha256": C.sha256_file(lp).lower(), "error": ""}
            except Exception as exc:
                finfo = {"exists": False, "sha256": "", "error": str(exc)}
            file_cache[fkey] = finfo

        if not finfo["exists"]:
            return _finish_src(
                stale=True,
                reason="local_file_missing",
                detail=f"{sid} local file missing ({reg_lpath}: {finfo['error']})",
            )
        expected_hash = reg_hash or (str(idx_meta.get("content_hash") or "").strip().lower() if isinstance(idx_meta, dict) else "")
        if expected_hash and finfo["sha256"] != expected_hash:
            return _finish_src(
                stale=True,
                reason="local_file_hash_mismatch",
                detail=f"{sid} local file hash mismatch for {reg_lpath} ({finfo['sha256'][:12]} != {expected_hash[:12]})",
            )

    return _finish_src(stale=False, hist_tx=historical_transition)


def _direct_chunk_source_ids(chunk: dict[str, Any], reg_res: dict[str, Any] | None) -> list[str]:
    """Return sorted source IDs directly cited by chunk (never supplementary linked_primary_source_ids)."""
    if chunk.get("is_metadata_only", False):
        return sorted({str(s) for s in (chunk.get("source_ids") or []) if str(s)})
    body_text = str(chunk.get("_body") or chunk.get("body") or "")
    valid_sids = set(reg_res["sources_by_id"].keys()) if reg_res is not None else None
    body_sids = _ba._extract_source_ids(body_text, valid_sids)
    stored_sids = [str(s) for s in (chunk.get("source_ids") or []) if str(s)]
    return sorted(set(body_sids) | set(stored_sids))


def _reconcile_historical_chunk_posture(
    chunk: dict[str, Any],
    direct_sids: list[str],
    source_cache: dict[str, dict[str, Any]],
) -> str | None:
    """Reconcile a content chunk's posture to HISTORICAL_ONLY or PARTIALLY_ELIGIBLE when live sources become historical."""
    if chunk.get("is_metadata_only", False) or not direct_sids:
        return None
    posture = str(chunk.get("evidence_posture") or "")
    states = [source_cache[sid] for sid in direct_sids if sid in source_cache and source_cache[sid].get("present")]
    if not states:
        return None
    if posture != "VERIFIED_ELIGIBLE" and not any(st.get("historical_transition") for st in states):
        return None
    if any(st.get("eligibility_tier") == "HISTORICAL_ONLY" for st in states):
        if any(st.get("substantive_eligible") for st in states):
            return "PARTIALLY_ELIGIBLE"
        return "HISTORICAL_ONLY"
    return None


def _detect_chunk_live_source_drift(
    chunk: dict[str, Any],
    *,
    reg_res: dict[str, Any] | None,
    reg_load_errs: list[str],
    project_root: Path,
    indexed_source_hashes: dict[str, Any] | None,
    source_cache: dict[str, dict[str, Any]],
    file_cache: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    """Return live source drift entries for sources directly cited by this chunk (never linked_primary_source_ids)."""
    direct_sids = _direct_chunk_source_ids(chunk, reg_res)
    posture = str(chunk.get("evidence_posture") or "")
    idx_map = indexed_source_hashes if isinstance(indexed_source_hashes, dict) else {}
    if reg_load_errs:
        return [{"source_id": direct_sids[0] if direct_sids else "*", "reason": "registry_corrupt_or_unreadable", "detail": reg_load_errs[0]}]
    if reg_res is None and bool(idx_map):
        return [{"source_id": direct_sids[0] if direct_sids else "*", "reason": "registry_missing", "detail": "source-registry.json missing after index build"}]
    if reg_res is not None and not reg_res.get("valid", False):
        errs = [str(e) for e in (reg_res.get("errors") or [])[:2] if e]
        return [{"source_id": direct_sids[0] if direct_sids else "*", "reason": "registry_invalid", "detail": "; ".join(errs) or "source-registry.json validation failed"}]

    if not direct_sids:
        return []

    stored_set = {str(s) for s in (chunk.get("source_ids") or []) if str(s)}
    drifts: list[dict[str, str]] = []
    for sid in direct_sids:
        st = _check_live_source_state(
            sid,
            reg_res=reg_res,
            reg_load_errs=reg_load_errs,
            project_root=project_root,
            indexed_source_hashes=idx_map,
            source_cache=source_cache,
            file_cache=file_cache,
        )
        if st["stale"]:
            drifts.append({"source_id": sid, "reason": st["reason"], "detail": st["detail"]})
        elif not st["present"] and reg_res is not None and sid in stored_set:
            drifts.append({"source_id": sid, "reason": "source_removed_from_registry", "detail": f"{sid} missing from live source-registry.json"})
        elif not st["present"] and reg_res is None and posture == "VERIFIED_ELIGIBLE":
            drifts.append({"source_id": sid, "reason": "registry_missing", "detail": f"source-registry.json missing for verified citation {sid}"})
        elif st["present"]:
            if posture == "VERIFIED_ELIGIBLE":
                if not st.get("reg_valid", True):
                    drifts.append(
                        {
                            "source_id": sid,
                            "reason": "registry_invalid",
                            "detail": f"{sid} cannot remain VERIFIED_ELIGIBLE while source-registry.json is invalid",
                        }
                    )
                elif not st.get("substantive_eligible", False):
                    if st.get("eligibility_tier") == "HISTORICAL_ONLY" and not chunk.get("is_metadata_only", False):
                        continue
                    drifts.append(
                        {
                            "source_id": sid,
                            "reason": "source_eligibility_ineligible",
                            "detail": (
                                f"{sid} is not substantively eligible (tier={st.get('eligibility_tier')}, "
                                f"stage={st.get('publication_stage')}, status={st.get('verification_status')}, "
                                f"semantic_review={st.get('semantic_review_status')})"
                            ),
                        }
                    )
            elif chunk.get("is_metadata_only", False) and st.get("historical_transition", False):
                drifts.append(
                    {
                        "source_id": sid,
                        "reason": "registry_eligibility_changed_since_index",
                        "detail": f"{sid} metadata changed to HISTORICAL_ONLY; rebuild index",
                    }
                )
    return drifts


def _filter_fresh_candidates(
    candidates: list[dict[str, Any]],
    *,
    reg_res: dict[str, Any] | None,
    reg_load_errs: list[str],
    project_root: Path,
    indexed_source_hashes: dict[str, Any] | None,
    source_cache: dict[str, dict[str, Any]],
    file_cache: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, str]]]:
    fresh: list[dict[str, Any]] = []
    stale: list[dict[str, Any]] = []
    stale_sources: list[dict[str, str]] = []
    seen_stale_pairs: set[tuple[str, str]] = set()
    for c in candidates:
        drifts = _detect_chunk_live_source_drift(
            c,
            reg_res=reg_res,
            reg_load_errs=reg_load_errs,
            project_root=project_root,
            indexed_source_hashes=indexed_source_hashes,
            source_cache=source_cache,
            file_cache=file_cache,
        )
        if drifts:
            stale.append(c)
            for d in drifts:
                key = (d["source_id"], d["reason"])
                if key not in seen_stale_pairs:
                    seen_stale_pairs.add(key)
                    stale_sources.append(d)
        else:
            direct_sids = _direct_chunk_source_ids(c, reg_res)
            new_posture = _reconcile_historical_chunk_posture(c, direct_sids, source_cache)
            if new_posture is not None:
                c = dict(c)
                c["evidence_posture"] = new_posture
                c["live_eligibility_reconciled"] = True
            fresh.append(c)
    return fresh, stale, stale_sources


def _filter_candidates_by_scope(
    candidates: list[dict[str, Any]],
    scope: str,
    *,
    reg_res: dict[str, Any] | None = None,
    check_live: bool = False,
) -> list[dict[str, Any]]:
    if scope in ("local_only", "supplementary_only"):
        return [c for c in candidates if _is_chunk_in_scope(c, scope, reg_res=reg_res, check_live=check_live)]
    return candidates
