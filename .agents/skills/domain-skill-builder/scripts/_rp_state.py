"""State loading, locking, source fingerprint comparison, and cache-reuse checks for research_planner."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402
from _rp_routing import (  # noqa: E402
    _compute_local_foundation_digest,
    _compute_scope_digest,
    _project_root_digest,
)

def _claim_digest(clm: dict[str, Any]) -> str:
    return C.sha256_bytes(json.dumps(clm, sort_keys=True, ensure_ascii=False).encode("utf-8"))[:16]


def _read_claims_raw_map(kb_dir: Path) -> dict[str, dict[str, Any]]:
    cp = kb_dir / "claims.json"
    if not cp.is_file() or C.is_reparse_point(cp):
        return {}
    try:
        cdata = json.loads(cp.read_text(encoding="utf-8"))
        out: dict[str, dict[str, Any]] = {}
        for c in (cdata.get("claims") or []) if isinstance(cdata, dict) else []:
            if isinstance(c, dict) and c.get("claim_id"):
                out[str(c["claim_id"])] = c
        return out
    except (OSError, json.JSONDecodeError):
        return {}


def _max_bipartite_matching(rqs: list[str], rq_to_cids: dict[str, list[str]]) -> tuple[int, dict[str, str]]:
    """Return maximum distinct claim-to-RQ matching cardinality and assignment."""
    claim_owner: dict[str, int] = {}

    def _dfs(rq_idx: int, seen: set[str]) -> bool:
        for cid in rq_to_cids.get(rqs[rq_idx], []):
            if cid in seen:
                continue
            seen.add(cid)
            if cid not in claim_owner or _dfs(claim_owner[cid], seen):
                claim_owner[cid] = rq_idx
                return True
        return False

    matched = 0
    for idx in range(len(rqs)):
        if _dfs(idx, set()):
            matched += 1
    rq_assign = {rqs[rq_idx]: cid for cid, rq_idx in claim_owner.items()}
    return matched, rq_assign


def _state_lock(kb_dir: Path, project_root: Path):
    return C.kb_file_lock(
        kb_dir,
        project_root,
        ".research-state.lock",
        allow_stale_reclaim=True,
        retries=25,
        delay=0.05,
        err_msg="Concurrent research-state lock held (.domain-kb/.research-state.lock)",
    )


def _current_source_fingerprints(project_root: Path, kb_dir: Path) -> dict[str, dict[str, Any]]:
    reg_path = kb_dir / "source-registry.json"
    fps: dict[str, dict[str, Any]] = {}
    if not reg_path.is_file() or C.is_reparse_point(reg_path):
        return fps
    try:
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        for src in reg.get("sources", []):
            if not isinstance(src, dict) or not src.get("source_id"):
                continue
            sid = str(src["source_id"])
            lpath = str(src.get("local_path") or "").strip()
            reg_hash = str(src.get("content_hash") or "").lower()
            if lpath:
                try:
                    lp = C.safe_resolve_within(project_root, lpath, allow_missing=False)
                    if lp.is_file():
                        live_hash = C.sha256_file(lp)
                        live_exists: bool | None = True
                    else:
                        live_hash = "__MISSING__"
                        live_exists = False
                except Exception:
                    live_hash = "__MISSING__"
                    live_exists = False
            else:
                live_hash = reg_hash
                live_exists = None
            norm_src = E.normalize_source_record(src, str(reg.get("schema_version") or "2.0.0"))
            fps[sid] = {
                "content_hash": reg_hash,
                "live_hash": live_hash,
                "live_file_exists": live_exists,
                "local_path": lpath,
                "version": str(src.get("version") or ""),
                "verification_status": str(src.get("verification_status") or ""),
                "extraction_status": str(src.get("extraction_status") or ""),
                "semantic_review_status": str(src.get("semantic_review_status") or ""),
                "source_role": str(norm_src.get("source_role") or ""),
                "source_origin": str(norm_src.get("source_origin") or ""),
                "relevant_topics": sorted(
                    {
                        C.fold_vietnamese(str(t)).strip()
                        for t in (list(src.get("relevant_topics") or []) + list(src.get("topics") or []))
                        if str(t).strip()
                    }
                ),
            }
    except (OSError, json.JSONDecodeError):
        pass
    return fps


def _source_topics_folded(
    rec: dict[str, Any] | None,
    fp_fallback: dict[str, Any] | None = None,
    *,
    is_supplementary: bool = False,
) -> set[str]:
    topics: set[str] = set()
    if isinstance(rec, dict):
        keys = ("supported_local_topics", "relevant_topics", "topics") if is_supplementary else ("relevant_topics", "topics")
        for k in keys:
            for t in rec.get(k) or []:
                ft = C.fold_vietnamese(str(t)).strip()
                if ft:
                    topics.add(ft)
    if not is_supplementary and isinstance(fp_fallback, dict):
        for t in fp_fallback.get("relevant_topics") or []:
            ft = C.fold_vietnamese(str(t)).strip()
            if ft:
                topics.add(ft)
    return topics


def _is_removed_source_referenced(
    sid: str,
    fp_old: dict[str, Any] | None,
    *,
    core_set: set[str],
    req_pri_set: set[str],
    claims_raw: dict[str, dict[str, Any]],
    src_map_reg: dict[str, dict[str, Any]],
) -> bool:
    if sid in core_set or sid in req_pri_set:
        return True
    for clm in claims_raw.values():
        c_refs = (
            {str(e.get("source_id") or "") for e in (clm.get("evidence") or []) if isinstance(e, dict)}
            | {str(x or "") for x in (clm.get("source_ids") or [])}
            | {str(x or "") for x in (clm.get("primary_source_ids") or [])}
            | {str(x or "") for x in (clm.get("supplementary_source_ids") or [])}
        )
        if sid in c_refs:
            return True
    fp_old_pri = bool(fp_old and fp_old.get("source_role") == "PRIMARY_USER_MATERIAL")
    fp_old_topics = _source_topics_folded(None, fp_old, is_supplementary=False) if fp_old_pri else set()
    for xrec in src_map_reg.values():
        if not str(xrec.get("source_role") or "").startswith("SUPPLEMENTARY_"):
            continue
        if sid in {str(x).strip() for x in (xrec.get("primary_source_ids") or []) if str(x).strip()}:
            return True
        if fp_old_topics and E._topic_overlaps_any(_source_topics_folded(xrec, is_supplementary=True), fp_old_topics):
            return True
    return False


def _claim_reverification_ok(
    cid: str,
    clm: dict[str, Any],
    *,
    clean_sids: set[str],
    inv_sids: set[str],
    stale_ext_sids: set[str],
    live_fps: dict[str, dict[str, Any]],
    claims_res: dict[str, Any] | None,
    clm_summary_map: dict[str, dict[str, Any]],
    prev_digest: str | None,
) -> bool:
    ev_items_c = [e for e in (clm.get("evidence") or []) if isinstance(e, dict)]
    ev_sids = {str(e.get("source_id") or "").strip() for e in ev_items_c}
    if not ev_sids and clm.get("source_ids"):
        ev_sids = {str(s or "").strip() for s in clm["source_ids"]}
    decl_pri = {str(s or "").strip() for s in (clm.get("primary_source_ids") or [])}
    decl_sup = {str(s or "").strip() for s in (clm.get("supplementary_source_ids") or [])}
    all_refs = {s for s in (ev_sids | decl_pri | decl_sup) if s}
    clean_refs = (
        bool(all_refs)
        and not (all_refs & inv_sids)
        and not (all_refs & stale_ext_sids)
        and all(s in clean_sids for s in all_refs)
    )
    if not ev_items_c:
        # Legacy flat source_ids lack source_content_hash, so local files cannot prove re-verification via legacy format alone.
        ev_hashes_ok = not any(
            live_fps.get(s, {}).get("local_path") and live_fps.get(s, {}).get("live_hash")
            for s in all_refs
        )
    else:
        ev_hashes_ok = all(
            str(e.get("source_content_hash") or "").strip().lower()
            == str(live_fps.get(str(e.get("source_id") or ""), {}).get("live_hash") or "").strip().lower()
            for e in ev_items_c
            if live_fps.get(str(e.get("source_id") or ""), {}).get("local_path")
            and live_fps.get(str(e.get("source_id") or ""), {}).get("live_hash")
        )
    new_dig = _claim_digest(clm)
    dig_updated = (prev_digest is None) or (new_dig != prev_digest)
    clm_ok = bool(claims_res is not None and claims_res.get("valid") and clm_summary_map.get(cid, {}).get("eligible", False))
    return bool(clean_refs and ev_hashes_ok and dig_updated and clm_ok)


def _is_quick_hard_ineligible(src: dict[str, Any], elig: dict[str, Any] | None = None) -> bool:
    pub_stage = str(src.get("publication_stage") or "").upper()
    vstat = str(src.get("verification_status") or "")
    stype = str(src.get("source_type") or "")
    srole = str(src.get("source_role") or "")
    edepth = str((elig or {}).get("effective_depth") or "UNKNOWN")
    if pub_stage == "RETRACTED":
        return True
    if vstat in ("REJECTED", "UNAVAILABLE", "OUTDATED", "CONFLICTING"):
        return True
    if stype == "UNVERIFIED" or srole == "UNVERIFIED":
        return True
    if edepth in ("NOT_READ", "METADATA_ONLY", "OCR_REQUIRED", "FAILED_OR_UNAVAILABLE", "EXTRACTED_UNREVIEWED", "INELIGIBLE"):
        return True
    return False


def _eval_budget_exhaustion(usage: dict[str, Any], b_pol: dict[str, Any]) -> list[str]:
    enf = b_pol["enforced_limits"]
    coop = b_pol["cooperative_deadline"]
    est = b_pol["estimated_limits"]
    exhausted_reasons: list[str] = []
    if usage.get("sources_inspected", 0) + usage.get("reserved_sources", 0) > enf["max_sources"]:
        exhausted_reasons.append(f"max_sources({usage.get('sources_inspected', 0)}>{enf['max_sources']})")
    if usage.get("documents_extracted", 0) + usage.get("reserved_documents", 0) > enf["max_documents"]:
        exhausted_reasons.append(f"max_documents({usage.get('documents_extracted', 0)}>{enf['max_documents']})")
    if usage.get("pages_extracted", 0) + usage.get("reserved_pages", 0) > enf["max_pages"]:
        exhausted_reasons.append(f"max_pages({usage.get('pages_extracted', 0)}>{enf['max_pages']})")
    if usage.get("runtime_seconds", 0.0) > coop["max_runtime_seconds"]:
        exhausted_reasons.append(f"max_runtime_seconds({usage.get('runtime_seconds', 0.0)}>{coop['max_runtime_seconds']})")
    if usage.get("estimated_context_tokens_chars4", 0) > est["max_context_tokens"]:
        exhausted_reasons.append(f"max_context_tokens({usage.get('estimated_context_tokens_chars4', 0)}>{est['max_context_tokens']})")
    return exhausted_reasons


def _load_research_state(project_root: Path, kb_rel: str = ".domain-kb") -> tuple[Path, dict[str, Any]]:
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=False, allow_subdirs=False)
    rp = kb_dir / "research-state.json"
    if not rp.is_file() or C.is_reparse_point(rp):
        raise FileNotFoundError("Missing or unsafe .domain-kb/research-state.json")
    data = json.loads(rp.read_text(encoding="utf-8"))
    if data.get("project_identity") != project_root.name:
        raise ValueError("Foreign research-state.json project_identity mismatch")
    exp_dig = data.get("project_root_digest")
    if exp_dig and exp_dig != _project_root_digest(project_root):
        raise ValueError("Foreign research-state.json project_root_digest mismatch")
    exp_scope = _compute_scope_digest(
        list(data.get("required_core_topics") or []),
        list(data.get("research_questions") or []),
        list(data.get("core_source_ids") or []),
        list(data.get("operating_modes") or []),
    )
    if data.get("scope_digest") != exp_scope:
        raise ValueError("Corrupted or tampered research-state.json scope_digest mismatch")
    lf_data = data.get("local_foundation")
    if isinstance(lf_data, dict):
        if "topic_aliases" in lf_data and lf_data["topic_aliases"] is not None:
            E.normalize_topic_aliases(lf_data["topic_aliases"])
        exp_lf = _compute_local_foundation_digest(lf_data)
        if "local_foundation_digest" in data:
            if data.get("local_foundation_digest") != exp_lf:
                raise ValueError("Corrupted or tampered research-state.json local_foundation_digest mismatch")
        elif str(data.get("policy_version") or "") >= "5.0.0-db4":
            raise ValueError("Missing local_foundation_digest on 5.0.0-db4 research-state.json")
    elif str(data.get("policy_version") or "") >= "5.0.0-db4":
        raise ValueError("Missing local_foundation object on 5.0.0-db4 research-state.json")
    return kb_dir, data


def _verify_cache_reuse_entries(
    ledger: list[Any],
    src_map: dict[str, dict[str, Any]],
    live_fps: dict[str, dict[str, Any]],
) -> tuple[int, int, dict[str, set[int]], list[str]]:
    """Verify cache_reuse_ledger entries against live source hashes, pagination, total_pages, and pages_read (Finding 04)."""
    verified_pages_by_sid: dict[str, set[int]] = {}
    errors: list[str] = []
    hex64 = re.compile(r"^[a-f0-9]{64}$")
    for idx, entry in enumerate(ledger):
        if not isinstance(entry, dict):
            errors.append(f"cache_reuse_ledger[{idx}]: entry must be a JSON object")
            continue
        sid = str(entry.get("source_id") or "").strip()
        chash = str(entry.get("content_hash") or "").strip().lower()
        pgs_raw = entry.get("pages")
        if not sid or sid not in src_map:
            errors.append(f"cache_reuse_ledger[{idx}]: unknown or missing source_id '{sid}'")
            continue
        src = src_map[sid]
        if not E.is_paginated_source(src):
            errors.append(f"cache_reuse_ledger[{idx}] ({sid}): cache reuse requires paginated source")
            continue
        reg_hash = str(src.get("content_hash") or "").strip().lower()
        live_info = live_fps.get(sid, {})
        if not hex64.match(chash):
            errors.append(f"cache_reuse_ledger[{idx}] ({sid}): content_hash must be 64-hex SHA-256")
            continue
        if not reg_hash or chash != reg_hash:
            errors.append(f"cache_reuse_ledger[{idx}] ({sid}): content_hash missing or mismatch against source-registry.json")
            continue
        if src.get("local_path") and (live_info.get("live_file_exists") is False or live_info.get("live_hash") != chash):
            errors.append(f"cache_reuse_ledger[{idx}] ({sid}): local file missing or live hash drifted")
            continue
        if not isinstance(pgs_raw, list) or not pgs_raw or any(type(p) is not int or p < 1 for p in pgs_raw):
            errors.append(f"cache_reuse_ledger[{idx}] ({sid}): pages must be a non-empty list of positive integers")
            continue
        tp = src.get("total_pages")
        if type(tp) is not int or tp <= 0 or any(p > tp for p in pgs_raw):
            errors.append(f"cache_reuse_ledger[{idx}] ({sid}): invalid total_pages={tp!r} or cached pages exceed total_pages")
            continue
        pages_r_set = {p for p in (src.get("pages_read") or []) if type(p) is int and 1 <= p <= tp}
        if not pages_r_set or not set(pgs_raw).issubset(pages_r_set):
            errors.append(f"cache_reuse_ledger[{idx}] ({sid}): cached pages not verified in non-empty source pages_read")
            continue
        verified_pages_by_sid.setdefault(sid, set()).update(pgs_raw)
    return sum(len(v) for v in verified_pages_by_sid.values()), len(verified_pages_by_sid), verified_pages_by_sid, errors
