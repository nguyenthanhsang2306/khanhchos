"""SQLite FTS5 + JSON fallback search execution for build_knowledge_index."""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _bki_authority as _ba  # noqa: E402
import _bki_live_state as _bls  # noqa: E402
import _bki_query_expand as _bqe  # noqa: E402
import _bki_ranking as _brk  # noqa: E402
import _common as C  # noqa: E402


def _read_index_json_header_meta(idx_path: Path) -> tuple[str | None, str | None, bool | None]:
    """Read schema_version, index_generation_id, local_foundation_present without parsing all chunks when possible."""
    with idx_path.open("r", encoding="utf-8", errors="replace") as fh:
        head = fh.read(2048)
    m_ver = re.search(r'"schema_version"\s*:\s*"([^"]+)"', head)
    m_gen = re.search(r'"index_generation_id"\s*:\s*"([^"]*)"', head)
    m_lf = re.search(r'"local_foundation_present"\s*:\s*(true|false)', head)
    if m_ver and m_gen:
        lf_val = None if not m_lf else (m_lf.group(1) == "true")
        return m_ver.group(1), m_gen.group(1), lf_val
    data = json.loads(idx_path.read_text(encoding="utf-8"))
    lf_val = bool(data["local_foundation_present"]) if "local_foundation_present" in data else None
    return str(data.get("schema_version") or ""), data.get("index_generation_id"), lf_val


def search_index(
    project_root: Path,
    query: str,
    kb_rel: str = ".domain-kb",
    *,
    limit: int = 5,
    intent: str | None = None,
    scope: str = "local_first",
    force_fallback: bool = False,
    use_cache: bool = False,
    cache_path: Path | None = None,
    enable_query_expansion: bool = True,
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    if scope not in _ba.SEARCH_SCOPES:
        raise ValueError(f"Invalid search scope '{scope}' (expected one of {_ba.SEARCH_SCOPES})")
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=False, allow_subdirs=False)
    q = unicodedata.normalize("NFC", query.strip())
    eff_intent = intent if intent in _ba.QUERY_INTENTS else _ba._bki_hook("detect_query_intent", _ba.detect_query_intent)(q)
    if not q:
        return {
            "query": query,
            "intent": eff_intent,
            "scope": scope,
            "backend": "none",
            "answerability": "INSUFFICIENT_KNOWLEDGE",
            "local_foundation_present": False,
            "primary_result_count": 0,
            "supplementary_result_count": 0,
            "mixed_result_count": 0,
            "excluded_mixed_count": 0,
            "excluded_stale_count": 0,
            "stale_sources": [],
            "primary_limitation_note": "",
            "deduplicated_external_count": 0,
            "active_conflicts": [],
            "safety_warnings": [],
            "count": 0,
            "results": [],
        }

    idx_path = kb_dir / "index.json"
    has_idx_json = idx_path.is_file() and not C.is_reparse_point(idx_path)
    json_meta_gen: str | None = None
    json_schema_ver: str | None = None
    json_lf_present: bool | None = None
    if has_idx_json:
        json_schema_ver, json_meta_gen, json_lf_present = _read_index_json_header_meta(idx_path)

    special_tokens = [tok.strip("\"'").rstrip("?.,!;:") for tok in q.split() if _brk._has_special_ident(tok.rstrip("?.,!;:"))]
    q_fold = C.fold_vietnamese(q)
    plain_raw_words = [w for w in _ba._WORD_RE.findall(q_fold) if not any(w in C.fold_vietnamese(sp) for sp in special_tokens)]
    match_words = _brk._strip_intent_boilerplate_words(plain_raw_words, eff_intent, has_special=bool(special_tokens))

    db_path = kb_dir / "kb.sqlite"
    use_fts5 = (not force_fallback) and db_path.is_file() and not C.is_reparse_point(db_path) and _ba.fts5_available()
    candidates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    active_gen = json_meta_gen or ""
    strict_scope = scope in ("local_only", "supplementary_only")
    reg_res, reg_load_errs, reg_sha = _bls._load_live_registry_snapshot(kb_dir)
    reg_snapshot_ok = (not reg_load_errs) and (reg_res is None or bool(reg_res.get("valid", False)))
    source_cache: dict[str, dict[str, Any]] = {}
    file_cache: dict[str, dict[str, Any]] = {}
    indexed_source_hashes: dict[str, Any] = {}
    if enable_query_expansion and not special_tokens:
        expanded_words, phrase_terms = _bqe.expand_query_terms_with_meta(match_words, q_fold)
    else:
        expanded_words, phrase_terms = [], set()
    eff_cache = use_cache or (cache_path is not None)
    eff_backend = "sqlite-fts5" if use_fts5 else "json-fallback"
    cache_fp: dict[str, str] | None = None
    cache_key: str | None = None
    if eff_cache and cache_path is not None:
        _bqe.resolve_safe_cache_path(project_root, kb_dir, cache_path)

    def _lookup_cached_refs(resolved_gen: str) -> list[dict[str, Any]] | None:
        nonlocal cache_fp, cache_key
        if not eff_cache or not reg_snapshot_ok:
            return None
        cache_fp = _bqe.compute_kb_live_fingerprint(
            project_root, kb_dir, resolved_gen, reg_res=reg_res, reg_sha=reg_sha
        )
        cache_key = _bqe.make_cache_key(
            kb_dir=kb_dir, query=q, scope=scope, limit=limit,
            intent=eff_intent, backend=eff_backend, fingerprint=cache_fp,
            enable_query_expansion=enable_query_expansion, special_tokens=special_tokens,
        )
        return _bqe.lookup_retrieval_cache(
            cache_key, cache_fp, project_root=project_root, kb_dir=kb_dir,
            cache_path=cache_path, use_disk=eff_cache,
        )

    def _publish_cache_if_fresh(resolved_gen: str, res_out: dict[str, Any]) -> None:
        if not eff_cache or cache_fp is None or cache_key is None or not reg_snapshot_ok:
            return
        if not res_out.get("safety_state_verified", True) or res_out.get("kb_drift_detected") or res_out.get("answerability") == "INDEX_REBUILD_REQUIRED":
            return
        r2, e2, s2 = _bls._load_live_registry_snapshot(kb_dir)
        if e2 or s2 != reg_sha or (r2 is not None and not r2.get("valid", False)):
            return
        fp_now = _bqe.compute_kb_live_fingerprint(project_root, kb_dir, resolved_gen, reg_res=r2, reg_sha=s2)
        if fp_now["live_fingerprint"] != cache_fp["live_fingerprint"]:
            return
        _bqe.store_retrieval_cache(
            cache_key, cache_fp, candidates,
            project_root=project_root, kb_dir=kb_dir, kb_rel=kb_rel,
            cache_path=cache_path, use_disk=eff_cache, allow_unexcluded=allow_unexcluded,
            kb_drift_free=True,
        )

    if use_fts5:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            row_ver = conn.execute("SELECT value FROM kb_meta WHERE key='index_schema_version'").fetchone()
            row_gen = conn.execute("SELECT value FROM kb_meta WHERE key='index_generation_id'").fetchone()
            row_lf = conn.execute("SELECT value FROM kb_meta WHERE key='local_foundation_present'").fetchone()
            row_sh = conn.execute("SELECT value FROM kb_meta WHERE key='indexed_source_hashes'").fetchone()
            if row_sh and row_sh[0]:
                try:
                    loaded_sh = json.loads(str(row_sh[0]))
                    if isinstance(loaded_sh, dict):
                        indexed_source_hashes = loaded_sh
                except json.JSONDecodeError:
                    indexed_source_hashes = {}
            indexed_kb_artifacts = None
            row_art = conn.execute("SELECT value FROM kb_meta WHERE key='indexed_kb_artifacts'").fetchone()
            if row_art and row_art[0]:
                try:
                    loaded_art = json.loads(str(row_art[0]))
                    if isinstance(loaded_art, dict):
                        indexed_kb_artifacts = loaded_art
                except json.JSONDecodeError:
                    indexed_kb_artifacts = None
            kb_drifts = _bqe.detect_kb_artifact_drift(kb_dir, indexed_kb_artifacts)
            if kb_drifts:
                conn.close()
                return {
                    "query": q, "intent": eff_intent, "scope": scope, "backend": "sqlite-fts5",
                    "index_generation_id": row_gen[0] if row_gen else "", "answerability": "INDEX_REBUILD_REQUIRED",
                    "kb_drift_detected": True, "drifted_artifacts": kb_drifts, "safety_state_verified": False,
                    "safety_verification_status": "STALE_INDEX_DRIFT", "excluded_stale_count": 0,
                    "stale_sources": [], "count": 0, "results": [],
                }
            ver_str = str(row_ver[0]) if row_ver else ""
            if not ver_str.startswith("2.") or (strict_scope and _ba._parse_semver(ver_str) < (2, 2, 0)):
                conn.close()
                return {
                    "query": q,
                    "intent": eff_intent,
                    "scope": scope,
                    "backend": "sqlite-fts5",
                    "index_generation_id": row_gen[0] if row_gen else "",
                    "answerability": "INDEX_REBUILD_REQUIRED",
                    "excluded_stale_count": 0,
                    "stale_sources": [],
                    "count": 0,
                    "results": [],
                }
            if json_meta_gen is not None and (not row_gen or row_gen[0] != json_meta_gen):
                conn.close()
                return {
                    "query": q,
                    "intent": eff_intent,
                    "scope": scope,
                    "backend": "sqlite-fts5",
                    "index_generation_id": f"sqlite={row_gen[0] if row_gen else ''},json={json_meta_gen}",
                    "answerability": "INDEX_REBUILD_REQUIRED",
                    "excluded_stale_count": 0,
                    "stale_sources": [],
                    "count": 0,
                    "results": [],
                    "error": "SQLite/JSON index_generation_id mismatch; run build",
                }
            if strict_scope and json_schema_ver is not None and _ba._parse_semver(json_schema_ver) < (2, 2, 0):
                conn.close()
                return {
                    "query": q,
                    "intent": eff_intent,
                    "scope": scope,
                    "backend": "sqlite-fts5",
                    "index_generation_id": row_gen[0] if row_gen else "",
                    "answerability": "INDEX_REBUILD_REQUIRED",
                    "excluded_stale_count": 0,
                    "stale_sources": [],
                    "count": 0,
                    "results": [],
                }

            active_gen = row_gen[0] if row_gen else active_gen
            cached_refs = _lookup_cached_refs(active_gen)
            has_v21 = _ba._parse_semver(ver_str) >= (2, 1, 0)
            has_v22 = _ba._parse_semver(ver_str) >= (2, 2, 0)
            if row_lf is not None:
                local_foundation_present = row_lf[0] == "1"
            elif json_lf_present is not None:
                local_foundation_present = json_lf_present
            else:
                pri_hit = conn.execute("SELECT 1 FROM chunks WHERE source_role='PRIMARY_USER_MATERIAL' LIMIT 1").fetchone() if has_v21 else None
                local_foundation_present = bool(pri_hit)

            extra_cols = ""
            extra_c_cols = ""
            if has_v21:
                extra_cols = ", source_role, source_origin, primary_source_ids, supplementary_source_ids, conflict_status, has_safety_warning, canonical_work_ids"
                extra_c_cols = ", c.source_role, c.source_origin, c.primary_source_ids, c.supplementary_source_ids, c.conflict_status, c.has_safety_warning, c.canonical_work_ids"
            if has_v22:
                extra_cols += ", linked_primary_source_ids, provenance_status, role_directive_warning"
                extra_c_cols += ", c.linked_primary_source_ids, c.provenance_status, c.role_directive_warning"

            used_cache_hit = False
            if cached_refs is not None:
                cids = [r["chunk_id"] for r in cached_refs]
                if cids:
                    ph = ",".join("?" for _ in cids)
                    ref_rows = conn.execute(
                        f"SELECT chunk_id, rel_path, section_title, chunk_type, is_metadata_only, evidence_posture, body, body_ascii, identifiers, epistemic_tags, source_ids, content_sha256{extra_cols} FROM chunks WHERE chunk_id IN ({ph})",
                        cids,
                    ).fetchall()
                    by_id = {r["chunk_id"]: r for r in ref_rows}
                    if len(by_id) == len(set(cids)):
                        tmp_cands = [_brk._row_to_candidate(by_id[ref["chunk_id"]], q, match_mode=ref["match_mode"], lexical_score=ref["lexical_score"]) for ref in cached_refs]
                        if all(_bqe.candidate_matches_query(c, q_fold=q_fold, match_words=match_words, expanded_words=expanded_words, phrase_terms=phrase_terms, special_tokens=special_tokens, enable_query_expansion=enable_query_expansion) for c in tmp_cands):
                            candidates.extend(tmp_cands)
                            used_cache_hit = True
                else:
                    used_cache_hit = True

            if not used_cache_hit and special_tokens:
                where_parts: list[str] = []
                params: list[str] = []
                for sp in special_tokens:
                    sp_fold = C.fold_vietnamese(sp)
                    esc = sp_fold.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                    pat = f"%{esc}%"
                    where_parts.append(
                        "(body_ascii LIKE ? ESCAPE '\\' OR identifiers LIKE ? ESCAPE '\\' OR body LIKE ? ESCAPE '\\' OR section_title LIKE ? ESCAPE '\\')"
                    )
                    params.extend([pat, pat, pat, pat])
                where_sql = (" WHERE " + " AND ".join(where_parts)) if where_parts else ""
                rows = conn.execute(
                    f"SELECT chunk_id, rel_path, section_title, chunk_type, is_metadata_only, evidence_posture, body, body_ascii, identifiers, epistemic_tags, source_ids, content_sha256{extra_cols} FROM chunks{where_sql} ORDER BY chunk_id ASC",
                    params,
                ).fetchall()
                core_plain = _brk._strip_intent_boilerplate_words(plain_raw_words, eff_intent, has_special=True)
                matched = _brk._match_special_token_items(
                    rows,
                    special_tokens=special_tokens,
                    core_plain=core_plain,
                    q=q,
                    scope=scope,
                    reg_res=reg_res,
                )
                for item in matched:
                    seen_ids.add(item["chunk_id"])
                    candidates.append(item)
            elif not used_cache_hit:
                fts_q = _brk._escape_fts5_terms(match_words)
                if fts_q:
                    rows = conn.execute(
                        f"""
                        SELECT c.chunk_id, c.rel_path, c.section_title, c.chunk_type, c.is_metadata_only, c.evidence_posture,
                               c.body, c.epistemic_tags, c.source_ids, c.content_sha256{extra_c_cols}, bm25(chunks_fts) AS score
                        FROM chunks_fts
                        JOIN chunks c ON c.id = chunks_fts.rowid
                        WHERE chunks_fts MATCH ?
                        ORDER BY score ASC, c.chunk_id ASC
                        """,
                        (fts_q,),
                    ).fetchall()
                    for row in rows:
                        if row["chunk_id"] in seen_ids:
                            continue
                        seen_ids.add(row["chunk_id"])
                        sc = round(float(row["score"]), 4)
                        candidates.append(_brk._row_to_candidate(row, q, match_mode="fts5_bm25", lexical_score=sc))
                    if not _bls._filter_candidates_by_scope(candidates, scope, reg_res=reg_res, check_live=strict_scope) and len(match_words) > 1:
                        quorum = _brk._min_or_quorum(match_words)
                        uniq_q = set(match_words)
                        fts_or = _brk._escape_fts5_terms(match_words, use_or=True)
                        or_rows = conn.execute(
                            f"""
                            SELECT c.chunk_id, c.rel_path, c.section_title, c.chunk_type, c.is_metadata_only, c.evidence_posture,
                                   c.body, c.body_ascii, c.epistemic_tags, c.source_ids, c.content_sha256{extra_c_cols}, bm25(chunks_fts) AS score
                            FROM chunks_fts
                            JOIN chunks c ON c.id = chunks_fts.rowid
                            WHERE chunks_fts MATCH ?
                            ORDER BY score ASC, c.chunk_id ASC
                            """,
                            (fts_or,),
                        ).fetchall()
                        for row in or_rows:
                            if row["chunk_id"] in seen_ids:
                                continue
                            row_tok_set = set(_ba._WORD_RE.findall(row["body_ascii"]))
                            if sum(1 for w in uniq_q if w in row_tok_set) < quorum:
                                continue
                            seen_ids.add(row["chunk_id"])
                            sc = round(float(row["score"]), 4)
                            candidates.append(_brk._row_to_candidate(row, q, match_mode="fts5_bm25_or", lexical_score=sc))
                    if expanded_words:
                        exp_terms = list(dict.fromkeys(match_words + expanded_words))
                        fts_exp = _brk._escape_fts5_terms(exp_terms, use_or=True)
                        if fts_exp:
                            exp_rows = conn.execute(
                                f"""
                                SELECT c.chunk_id, c.rel_path, c.section_title, c.chunk_type, c.is_metadata_only, c.evidence_posture,
                                       c.body, c.body_ascii, c.epistemic_tags, c.source_ids, c.content_sha256{extra_c_cols}, bm25(chunks_fts) AS score
                                FROM chunks_fts
                                JOIN chunks c ON c.id = chunks_fts.rowid
                                WHERE chunks_fts MATCH ?
                                ORDER BY score ASC, c.chunk_id ASC
                                """,
                                (fts_exp,),
                            ).fetchall()
                            exp_set = set(expanded_words)
                            orig_set = set(match_words)
                            for row in exp_rows:
                                if row["chunk_id"] in seen_ids:
                                    continue
                                row_tok_set = set(_ba._WORD_RE.findall(row["body_ascii"]))
                                orig_hits = sum(1 for w in orig_set if w in row_tok_set)
                                syn_hits = sum(1 for w in exp_set if w in row_tok_set)
                                p_hits = sum(1 for w in phrase_terms if w in row_tok_set)
                                if _bqe.passes_expanded_quorum(orig_hits, syn_hits, len(orig_set), len(expanded_words), phrase_syn_hits=p_hits):
                                    seen_ids.add(row["chunk_id"])
                                    sc = round(-0.35 * (orig_hits + 0.5 * syn_hits), 4)
                                    candidates.append(_brk._row_to_candidate(row, q, match_mode="fts5_expanded_or", lexical_score=sc))

            where_meta = "conflict_status != 'NONE' OR has_safety_warning = 1 OR evidence_posture = 'CONFLICTING'" if has_v21 else "evidence_posture = 'CONFLICTING'"
            meta_rows = conn.execute(
                f"SELECT chunk_id, rel_path, section_title, chunk_type, is_metadata_only, evidence_posture, body, epistemic_tags, source_ids, content_sha256{extra_cols} FROM chunks WHERE {where_meta} ORDER BY chunk_id ASC"
            ).fetchall()
            meta_chunks = _bqe.collect_sqlite_meta_chunks(conn, meta_rows, extra_cols, reg_res, _brk._row_to_candidate, q)
            if used_cache_hit and _bqe.recover_cached_safety_candidates(
                candidates, meta_chunks, q_fold=q_fold, match_words=match_words,
                expanded_words=expanded_words, phrase_terms=phrase_terms,
                special_tokens=special_tokens, enable_query_expansion=enable_query_expansion,
            ):
                used_cache_hit = False
            res_out = _brk._finalize_search_response(
                candidates=candidates,
                all_chunks=meta_chunks,
                local_foundation_present=local_foundation_present,
                backend="sqlite-fts5",
                active_gen=active_gen,
                q=q,
                eff_intent=eff_intent,
                q_fold=q_fold,
                match_words=match_words,
                special_tokens=special_tokens,
                limit=limit,
                scope=scope,
                project_root=project_root,
                reg_res=reg_res,
                reg_load_errs=reg_load_errs,
                indexed_source_hashes=indexed_source_hashes,
                source_cache=source_cache,
                file_cache=file_cache,
            )
            if used_cache_hit:
                res_out["cache_hit"] = True
            else:
                _publish_cache_if_fresh(active_gen, res_out)
            return res_out
        finally:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    if not has_idx_json:
        raise FileNotFoundError("Missing both usable kb.sqlite and index.json; run 'build' first")
    json_data = json.loads(idx_path.read_text(encoding="utf-8"))
    json_meta_gen = json_data.get("index_generation_id")
    if isinstance(json_data.get("indexed_source_hashes"), dict):
        indexed_source_hashes = json_data["indexed_source_hashes"]
    kb_drifts_j = _bqe.detect_kb_artifact_drift(kb_dir, json_data.get("indexed_kb_artifacts"))
    if kb_drifts_j:
        return {
            "query": q, "intent": eff_intent, "scope": scope, "backend": "json-fallback",
            "index_generation_id": str(json_meta_gen or ""), "answerability": "INDEX_REBUILD_REQUIRED",
            "kb_drift_detected": True, "drifted_artifacts": kb_drifts_j, "safety_state_verified": False,
            "safety_verification_status": "STALE_INDEX_DRIFT", "excluded_stale_count": 0,
            "stale_sources": [], "count": 0, "results": [],
        }
    all_chunks: list[dict[str, Any]] = list(json_data.get("chunks", []))
    if "local_foundation_present" in json_data:
        local_foundation_present = bool(json_data["local_foundation_present"])
    else:
        local_foundation_present = any(c.get("source_role") == "PRIMARY_USER_MATERIAL" for c in all_chunks)

    jver = str(json_data.get("schema_version") or "")
    if not jver.startswith("2.") or (strict_scope and _ba._parse_semver(jver) < (2, 2, 0)):
        return {
            "query": q,
            "intent": eff_intent,
            "scope": scope,
            "backend": "json-fallback",
            "index_generation_id": str(json_meta_gen or ""),
            "answerability": "INDEX_REBUILD_REQUIRED",
            "excluded_stale_count": 0,
            "stale_sources": [],
            "count": 0,
            "results": [],
        }

    active_gen = str(json_meta_gen or "")
    cached_refs = _lookup_cached_refs(active_gen)
    used_cache_hit = False
    chunk_by_id = {str(c.get("chunk_id") or ""): c for c in all_chunks}
    if cached_refs is not None:
        if all(r["chunk_id"] in chunk_by_id for r in cached_refs):
            tmp_cands = [_brk._row_to_candidate(chunk_by_id[r["chunk_id"]], q, match_mode=r["match_mode"], lexical_score=r["lexical_score"]) for r in cached_refs]
            if all(_bqe.candidate_matches_query(c, q_fold=q_fold, match_words=match_words, expanded_words=expanded_words, phrase_terms=phrase_terms, special_tokens=special_tokens, enable_query_expansion=enable_query_expansion) for c in tmp_cands):
                candidates.extend(tmp_cands)
                used_cache_hit = True

    def _json_tokens(chunk: dict[str, Any]) -> tuple[list[str], str]:
        raw_parts = " ".join([
            str(chunk.get("section_title") or ""),
            str(chunk.get("body") or ""),
            str(chunk.get("identifiers") or ""),
        ])
        raw_word_toks = [C.fold_vietnamese(w) for w in _ba._WORD_RE.findall(raw_parts)]
        ascii_word_toks = _ba._WORD_RE.findall(str(chunk.get("body_ascii") or ""))
        toks = [t for t in raw_word_toks + ascii_word_toks if t]
        hay_full = C.fold_vietnamese(raw_parts + "\n" + str(chunk.get("body_ascii") or ""))
        return toks, hay_full

    if not used_cache_hit and special_tokens:
        core_plain = _brk._strip_intent_boilerplate_words(plain_raw_words, eff_intent, has_special=True)
        candidates = _brk._match_special_token_items(
            all_chunks,
            special_tokens=special_tokens,
            core_plain=core_plain,
            q=q,
            scope=scope,
            reg_res=reg_res,
        )
    elif not used_cache_hit:
        for c in all_chunks:
            hay_tokens, hay_full_fold = _json_tokens(c)
            hay_token_set = set(hay_tokens)
            if match_words and all(w in hay_token_set for w in match_words):
                hits = sum(hay_tokens.count(w) for w in match_words)
                if q_fold in hay_full_fold:
                    hits += 5
                candidates.append(_brk._row_to_candidate(c, q, match_mode="json_keyword", lexical_score=round(-float(hits), 4)))

    if not used_cache_hit and not _bls._filter_candidates_by_scope(candidates, scope, reg_res=reg_res, check_live=strict_scope) and not special_tokens and match_words and len(match_words) > 1:
        quorum = _brk._min_or_quorum(match_words)
        uniq_q = set(match_words)
        existing_cids = {c["chunk_id"] for c in candidates}
        for c in all_chunks:
            if c["chunk_id"] in existing_cids:
                continue
            hay_tokens, _ = _json_tokens(c)
            hay_token_set = set(hay_tokens)
            matched_distinct = sum(1 for w in uniq_q if w in hay_token_set)
            if matched_distinct >= quorum:
                hits = sum(hay_tokens.count(w) for w in match_words) + (matched_distinct * 3)
                candidates.append(_brk._row_to_candidate(c, q, match_mode="json_keyword_or", lexical_score=round(-float(hits), 4)))

    if not used_cache_hit and expanded_words and not special_tokens:
        existing_cids = {c["chunk_id"] for c in candidates}
        exp_set = set(expanded_words)
        orig_set = set(match_words)
        for c in all_chunks:
            if c["chunk_id"] in existing_cids:
                continue
            hay_tokens, _ = _json_tokens(c)
            hay_token_set = set(hay_tokens)
            orig_hits = sum(1 for w in orig_set if w in hay_token_set)
            syn_hits = sum(1 for w in exp_set if w in hay_token_set)
            p_hits = sum(1 for w in phrase_terms if w in hay_token_set)
            if _bqe.passes_expanded_quorum(orig_hits, syn_hits, len(orig_set), len(expanded_words), phrase_syn_hits=p_hits):
                candidates.append(_brk._row_to_candidate(c, q, match_mode="json_expanded_or", lexical_score=round(-0.35 * (orig_hits + 0.5 * syn_hits), 4)))

    if used_cache_hit and _bqe.recover_json_cached_safety(
        candidates, all_chunks, reg_res, _brk._row_to_candidate, q,
        q_fold=q_fold, match_words=match_words, expanded_words=expanded_words,
        phrase_terms=phrase_terms, special_tokens=special_tokens, enable_query_expansion=enable_query_expansion,
    ):
        used_cache_hit = False

    res_out = _brk._finalize_search_response(
        candidates=candidates,
        all_chunks=all_chunks,
        local_foundation_present=local_foundation_present,
        backend="json-fallback",
        active_gen=str(json_meta_gen or ""),
        q=q,
        eff_intent=eff_intent,
        q_fold=q_fold,
        match_words=match_words,
        special_tokens=special_tokens,
        limit=limit,
        scope=scope,
        project_root=project_root,
        reg_res=reg_res,
        reg_load_errs=reg_load_errs,
        indexed_source_hashes=indexed_source_hashes,
        source_cache=source_cache,
        file_cache=file_cache,
    )
    if used_cache_hit:
        res_out["cache_hit"] = True
    else:
        _publish_cache_if_fresh(active_gen, res_out)
    return res_out
