"""Verified chunk fetching and tamper/staleness validation for build_knowledge_index."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _bki_authority as _ba  # noqa: E402
import _bki_live_state as _bls  # noqa: E402
import _bki_query_expand as _bqe  # noqa: E402
import _bki_ranking as _brk  # noqa: E402
import _bki_search as _bs  # noqa: E402
import _common as C  # noqa: E402


def _sqlite_row_to_chunk(row: sqlite3.Row) -> dict[str, Any]:
    keys = row.keys()
    return {
        "chunk_id": row["chunk_id"],
        "rel_path": row["rel_path"],
        "section_title": row["section_title"],
        "chunk_type": row["chunk_type"],
        "is_metadata_only": bool(row["is_metadata_only"]),
        "evidence_posture": row["evidence_posture"],
        "provenance_status": row["provenance_status"] if "provenance_status" in keys else "",
        "source_role": row["source_role"] if "source_role" in keys else "UNVERIFIED",
        "source_origin": row["source_origin"] if "source_origin" in keys else "UNKNOWN",
        "primary_source_ids": _brk._json_or_list(row["primary_source_ids"]) if "primary_source_ids" in keys else [],
        "linked_primary_source_ids": _brk._json_or_list(row["linked_primary_source_ids"]) if "linked_primary_source_ids" in keys else [],
        "supplementary_source_ids": _brk._json_or_list(row["supplementary_source_ids"]) if "supplementary_source_ids" in keys else [],
        "conflict_status": row["conflict_status"] if "conflict_status" in keys else "NONE",
        "has_safety_warning": bool(row["has_safety_warning"]) if "has_safety_warning" in keys else False,
        "canonical_work_ids": _brk._json_or_list(row["canonical_work_ids"]) if "canonical_work_ids" in keys else [],
        "role_directive_warning": row["role_directive_warning"] if "role_directive_warning" in keys else "",
        "body": row["body"],
        "body_ascii": row["body_ascii"],
        "identifiers": row["identifiers"],
        "epistemic_tags": _brk._json_or_list(row["epistemic_tags"]),
        "source_ids": _brk._json_or_list(row["source_ids"]),
        "content_sha256": row["content_sha256"],
    }


def _verify_chunk_metadata_against_body(
    chunk: dict[str, Any],
    kb_dir: Path,
    project_root: Path,
    scope: str,
    *,
    reg_res: dict[str, Any] | None = None,
    reg_loaded: bool = False,
) -> None:
    if not reg_loaded:
        reg_res, _ = _bls._load_live_registry_only(kb_dir)
    err = _bls._verify_chunk_live_authority(chunk, reg_res, scope)
    if err is not None:
        raise ValueError(err)


def fetch_chunk(
    project_root: Path,
    chunk_id: str,
    kb_rel: str = ".domain-kb",
    *,
    expected_generation: str | None = None,
    expected_sha256: str | None = None,
    scope: str | None = None,
) -> dict[str, Any]:
    if scope is not None and scope not in _ba.SEARCH_SCOPES:
        raise ValueError(f"Invalid fetch scope '{scope}' (expected one of {_ba.SEARCH_SCOPES})")
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=False, allow_subdirs=False)
    strict_scope = scope in ("local_only", "supplementary_only")
    idx_path = kb_dir / "index.json"
    db_path = kb_dir / "kb.sqlite"
    has_idx = idx_path.is_file() and not C.is_reparse_point(idx_path)
    has_db = db_path.is_file() and not C.is_reparse_point(db_path)

    if not has_idx and not has_db:
        raise FileNotFoundError("Missing index.json; run 'build' first")

    actual_gen = ""
    target_chunk: dict[str, Any] | None = None
    db_row_check: sqlite3.Row | None = None
    json_ver: str | None = None
    json_gen: str | None = None
    idx_hash_matched_sqlite = False
    indexed_source_hashes: dict[str, Any] = {}
    indexed_kb_artifacts: dict[str, Any] | None = None

    if has_db:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            r_ver = conn.execute("SELECT value FROM kb_meta WHERE key='index_schema_version'").fetchone()
            r_gen = conn.execute("SELECT value FROM kb_meta WHERE key='index_generation_id'").fetchone()
            r_idx_sha = conn.execute("SELECT value FROM kb_meta WHERE key='index_json_sha256'").fetchone()
            r_src_hashes = conn.execute("SELECT value FROM kb_meta WHERE key='indexed_source_hashes'").fetchone()
            if r_src_hashes and r_src_hashes[0]:
                try:
                    loaded_sh = json.loads(str(r_src_hashes[0]))
                    if isinstance(loaded_sh, dict):
                        indexed_source_hashes = loaded_sh
                except json.JSONDecodeError:
                    indexed_source_hashes = {}
            r_art = conn.execute("SELECT value FROM kb_meta WHERE key='indexed_kb_artifacts'").fetchone()
            if r_art and r_art[0]:
                try:
                    loaded_art = json.loads(str(r_art[0]))
                    if isinstance(loaded_art, dict):
                        indexed_kb_artifacts = loaded_art
                except json.JSONDecodeError:
                    indexed_kb_artifacts = None
            db_ver = str(r_ver[0]) if r_ver else ""
            db_gen = str(r_gen[0]) if r_gen else ""
            if strict_scope and _ba._parse_semver(db_ver) < (2, 2, 0):
                raise ValueError("INDEX_REBUILD_REQUIRED: strict scope requires SQLite index schema >= 2.2.0")
            if has_idx and _ba._parse_semver(db_ver) >= (2, 2, 0) and r_idx_sha and r_idx_sha[0]:
                idx_hash_matched_sqlite = (C.sha256_file(idx_path) == str(r_idx_sha[0]))
            if has_idx and not idx_hash_matched_sqlite:
                json_ver, json_gen, _ = _bs._read_index_json_header_meta(idx_path)
                if strict_scope and _ba._parse_semver(json_ver or "") < (2, 2, 0):
                    raise ValueError("INDEX_REBUILD_REQUIRED: strict scope requires index schema >= 2.2.0")
                if json_gen is not None and db_gen != json_gen:
                    raise ValueError(f"INDEX_GENERATION_MISMATCH: sqlite={db_gen} != json={json_gen}")
            actual_gen = db_gen or str(json_gen or "")
            if expected_generation and actual_gen != expected_generation:
                raise ValueError(f"INDEX_GENERATION_MISMATCH: expected {expected_generation} != actual {actual_gen}")
            if _ba._parse_semver(db_ver) >= (2, 2, 0):
                row = conn.execute("SELECT * FROM chunks WHERE chunk_id = ?", (chunk_id,)).fetchone()
                if (not has_idx) or idx_hash_matched_sqlite:
                    if row is None:
                        pre_drifts = _bqe.detect_kb_artifact_drift(kb_dir, indexed_kb_artifacts)
                        if pre_drifts:
                            raise ValueError(f"INDEX_REBUILD_REQUIRED: KB markdown/claims changed or snapshot missing ({', '.join(pre_drifts[:4])}); run 'build'")
                        return {"status": "NOT_FOUND", "index_generation_id": actual_gen, "chunk_id": chunk_id}
                    target_chunk = _sqlite_row_to_chunk(row)
                else:
                    db_row_check = row
        finally:
            conn.close()
    elif has_idx:
        json_ver, json_gen, _ = _bs._read_index_json_header_meta(idx_path)
        if strict_scope and _ba._parse_semver(json_ver or "") < (2, 2, 0):
            raise ValueError("INDEX_REBUILD_REQUIRED: strict scope requires index schema >= 2.2.0")
        actual_gen = str(json_gen or "")
        if expected_generation and actual_gen != expected_generation:
            raise ValueError(f"INDEX_GENERATION_MISMATCH: expected {expected_generation} != actual {actual_gen}")

    if target_chunk is None:
        if not has_idx:
            raise FileNotFoundError("Missing index.json; run 'build' first")
        data = json.loads(idx_path.read_text(encoding="utf-8"))
        if isinstance(data.get("indexed_source_hashes"), dict):
            indexed_source_hashes = data["indexed_source_hashes"]
        if indexed_kb_artifacts is None and isinstance(data.get("indexed_kb_artifacts"), dict):
            indexed_kb_artifacts = data["indexed_kb_artifacts"]
        actual_gen = str(data.get("index_generation_id") or "")
        if strict_scope and _ba._parse_semver(str(data.get("schema_version") or "")) < (2, 2, 0):
            raise ValueError("INDEX_REBUILD_REQUIRED: strict scope requires index schema >= 2.2.0")
        if expected_generation and actual_gen != expected_generation:
            raise ValueError(f"INDEX_GENERATION_MISMATCH: expected {expected_generation} != actual {actual_gen}")
        for c in data.get("chunks", []):
            if c.get("chunk_id") == chunk_id:
                target_chunk = c
                break
        if target_chunk is None:
            pre_drifts = _bqe.detect_kb_artifact_drift(kb_dir, indexed_kb_artifacts)
            if pre_drifts:
                raise ValueError(f"INDEX_REBUILD_REQUIRED: KB markdown/claims changed or snapshot missing ({', '.join(pre_drifts[:4])}); run 'build'")
            return {"status": "NOT_FOUND", "index_generation_id": actual_gen, "chunk_id": chunk_id}

    if db_row_check is not None and target_chunk.get("content_sha256") and db_row_check["content_sha256"]:
        if (
            str(db_row_check["body"] or "") != str(target_chunk.get("body") or "")
            or str(db_row_check["content_sha256"] or "") != str(target_chunk.get("content_sha256") or "")
        ):
            raise ValueError(f"CHUNK_SHA256_TAMPERED: {chunk_id} sqlite row diverges from index.json")

    reg_res, reg_load_errs = _bls._load_live_registry_only(kb_dir)
    safety_status = _bls._assess_registry_safety_status(reg_res, reg_load_errs, indexed_source_hashes)
    if reg_res is None:
        if scope is not None:
            if not _bls._is_chunk_in_scope(target_chunk, scope):
                raise ValueError(
                    f"SCOPE_VIOLATION: chunk {chunk_id} (source_role={target_chunk.get('source_role', 'UNVERIFIED')}, "
                    f"provenance_status={target_chunk.get('provenance_status', '')}) is excluded under scope '{scope}'"
                )
            body_raw = str(target_chunk.get("body") or "")
            body_clean = _ba._strip_non_citation_markdown(body_raw)
            if scope == "local_only" and (
                "[SUPPLEMENTARY]" in body_clean
                or "[UNVERIFIED]" in body_clean
                or (
                    not target_chunk.get("is_metadata_only")
                    and (
                        set(_ba._extract_source_ids(body_raw, None)) | set(_ba._extract_unknown_citation_ids(body_raw, None))
                    )
                    - set(str(x) for x in (target_chunk.get("primary_source_ids") or ()))
                )
            ):
                raise ValueError(f"SCOPE_VIOLATION: chunk {chunk_id} exceeds body citation authority without valid registry")
    elif scope is not None:
        if not _bls._is_chunk_in_scope(target_chunk, scope):
            raise ValueError(
                f"SCOPE_VIOLATION: chunk {chunk_id} (source_role={target_chunk.get('source_role', 'UNVERIFIED')}, "
                f"provenance_status={target_chunk.get('provenance_status', '')}) is excluded under scope '{scope}'"
            )
        _verify_chunk_metadata_against_body(target_chunk, kb_dir, project_root, scope, reg_res=reg_res, reg_loaded=True)

    indexed_body = str(target_chunk.get("body") or "")
    indexed_body_sha = C.sha256_bytes(indexed_body.encode("utf-8"))
    stored_sha = str(target_chunk.get("content_sha256") or "")
    if stored_sha and indexed_body_sha != stored_sha:
        raise ValueError(f"CHUNK_SHA256_TAMPERED: {chunk_id} recomputed hash != stored hash")
    if expected_sha256 and indexed_body_sha != expected_sha256:
        raise ValueError(f"CHUNK_SHA256_MISMATCH: {chunk_id} content changed")
    indexed_sha_verified = bool(stored_sha or expected_sha256)

    if not safety_status["verified"]:
        raise ValueError(f"SAFETY_STATE_UNVERIFIED / STALE_SOURCE_DRIFT: {safety_status['detail']}")

    kb_drifts = _bqe.detect_kb_artifact_drift(kb_dir, indexed_kb_artifacts)
    if kb_drifts:
        raise ValueError(f"INDEX_REBUILD_REQUIRED: KB markdown/claims changed since index build ({', '.join(kb_drifts[:4])}); run 'build'")

    fetch_source_cache: dict[str, dict[str, Any]] = {}
    fetch_file_cache: dict[str, dict[str, Any]] = {}
    drifts = _bls._detect_chunk_live_source_drift(
        target_chunk,
        reg_res=reg_res,
        reg_load_errs=reg_load_errs,
        project_root=project_root,
        indexed_source_hashes=indexed_source_hashes,
        source_cache=fetch_source_cache,
        file_cache=fetch_file_cache,
    )
    if drifts:
        summary = "; ".join(f"{d['source_id']}: {d['reason']}" for d in drifts)
        raise ValueError(
            f"STALE_SOURCE_DRIFT: chunk {chunk_id} cites changed, missing, or ineligible source(s) ({summary}); "
            f"update evidence and rebuild index"
        )

    direct_sids = _bls._direct_chunk_source_ids(target_chunk, reg_res)
    reconciled_posture = _bls._reconcile_historical_chunk_posture(target_chunk, direct_sids, fetch_source_cache)
    live_reconciled = reconciled_posture is not None
    if reconciled_posture is not None:
        target_chunk = dict(target_chunk)
        target_chunk["evidence_posture"] = reconciled_posture
        target_chunk["live_eligibility_reconciled"] = True

    target_chunk = _bls._reconcile_chunk_live_safety(target_chunk, reg_res, include_related_safety=True)
    live_safety_reconciled = bool(target_chunk.get("live_safety_reconciled", False))

    related_chunks: list[dict[str, Any]] = []
    if reg_res is not None and safety_status["can_read_sources"] and direct_sids:
        src_map = reg_res.get("sources_by_id", {})
        related_sids = _ba._expand_related_safety_source_ids(set(direct_sids), src_map)
        if any(rsid in src_map and _ba._is_source_safety_or_conflict(src_map[rsid]) for rsid in related_sids):
            cand_sids = sorted(related_sids)
            if has_db and db_path.is_file():
                conn_r = sqlite3.connect(str(db_path))
                conn_r.row_factory = sqlite3.Row
                seen_rcids: set[str] = set()
                try:
                    for i in range(0, len(cand_sids), 200):
                        batch = cand_sids[i : i + 200]
                        like_clauses = " OR ".join("source_ids LIKE ? ESCAPE '\\'" for _ in batch)
                        like_params = [_ba._escape_like_pattern(sid) for sid in batch]
                        for rrow in conn_r.execute(
                            f"SELECT * FROM chunks WHERE {like_clauses} ORDER BY chunk_id ASC",
                            like_params,
                        ).fetchall():
                            if rrow["chunk_id"] not in seen_rcids:
                                seen_rcids.add(rrow["chunk_id"])
                                related_chunks.append(_sqlite_row_to_chunk(rrow))
                finally:
                    conn_r.close()
            elif has_idx:
                jdata = json.loads(idx_path.read_text(encoding="utf-8"))
                rel_set = set(cand_sids)
                for ch in jdata.get("chunks", []):
                    if set(ch.get("source_ids") or ()) & rel_set:
                        related_chunks.append(ch)
    active_conflicts, safety_warnings = _brk._collect_conflicts_and_safety(
        [target_chunk],
        related_chunks,
        reg_res=reg_res,
        safety_status=safety_status,
    )

    returned_body = str(target_chunk.get("body") or "")
    returned_body_sha = C.sha256_bytes(returned_body.encode("utf-8"))
    body_reconciled_at_fetch = returned_body != indexed_body

    return {
        "status": "FOUND",
        "index_generation_id": actual_gen,
        "body_sha256_verified": indexed_sha_verified and (not body_reconciled_at_fetch),
        "body_sha256_computed": returned_body_sha,
        "indexed_body_sha256": indexed_body_sha,
        "indexed_body_sha256_verified": indexed_sha_verified,
        "returned_body_sha256": returned_body_sha,
        "body_reconciled_at_fetch": body_reconciled_at_fetch,
        "body_sha256_scope": "live_reconciled_metadata_overlay" if body_reconciled_at_fetch else "indexed_stored_body",
        "live_eligibility_reconciled": live_reconciled,
        "live_safety_reconciled": live_safety_reconciled,
        "safety_state_verified": safety_status["verified"],
        "safety_verification_status": safety_status["status"],
        "active_conflicts": active_conflicts,
        "safety_warnings": safety_warnings,
        "chunk": target_chunk,
    }
