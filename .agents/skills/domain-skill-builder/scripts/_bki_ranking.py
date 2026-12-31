"""Candidate ranking, supplementary deduplication, safety warnings, and search response formatting for build_knowledge_index."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _bki_authority as _ba  # noqa: E402
import _bki_live_state as _bls  # noqa: E402
import _bki_query_expand as _bqe  # noqa: E402
import _common as C  # noqa: E402

_WARNING_BOUNDARY_RE = _ba._WARNING_BOUNDARY_RE
_extract_safety_warnings = _ba._extract_safety_warnings
_CITATION_META_WORDS = frozenset(
    {
        "doi", "url", "bibtex", "citation", "cite", "source", "lookup", "author", "authors",
        "publisher", "version", "title", "paper", "repo", "repository", "reference", "official",
        "link", "id", "cua", "la", "gi", "of", "the", "what",
    }
)
_QUERY_STOPWORDS = frozenset(
    {
        "how", "does", "do", "what", "why", "is", "are", "the", "of", "in", "on", "for", "and", "or", "to", "with",
        "work", "works", "working", "explain", "describe", "cause", "causes", "happen", "use", "used", "using",
        "la", "gi", "nhu", "the", "nao", "vi", "sao", "tai", "cua", "va", "ve", "trong", "cho", "hoat", "dong",
        "bi", "co", "khong", "duoc", "nhung", "cac", "mot", "giai", "thich", "nguyen", "nhan", "khac", "phuc",
        "implementation", "concept", "formula", "equation", "citation", "doi", "source", "lookup",
        "mechanism", "cong", "thuc", "trien", "khai",
    }
)


def _make_snippet(text: str, query: str, max_len: int = 180) -> str:
    flat = " ".join(text.split())
    if len(flat) <= max_len:
        return flat
    q_low = C.fold_vietnamese(query)
    f_low = C.fold_vietnamese(flat)
    pos = f_low.find(q_low) if q_low else -1
    if pos == -1:
        toks = [t for t in _ba._WORD_RE.findall(q_low) if len(t) >= 2]
        for t in toks:
            pos = f_low.find(t)
            if pos != -1:
                break
    if pos == -1:
        return flat[: max_len - 3] + "..."
    start = max(0, pos - 40)
    end = min(len(flat), start + max_len)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(flat) else ""
    return f"{prefix}{flat[start:end]}{suffix}"


def _has_special_ident(query_tok: str) -> bool:
    clean = query_tok.strip("\"'")
    return any(ch in clean for ch in ("-", "+", ":", "/", ".", "_", "#"))


def _exact_ident_match(text: str, ident: str) -> bool:
    pat = re.compile(r"(?<![A-Za-z0-9_+:#/-])" + re.escape(ident) + r"(?![A-Za-z0-9_+:#/-])", re.I)
    return bool(pat.search(text))


def _escape_fts5_terms(tokens: list[str], *, use_or: bool = False) -> str:
    sep = " OR " if use_or else " "
    return sep.join(f'"{t}"' for t in tokens if t)


def _json_or_list(val: Any) -> list[str]:
    if isinstance(val, str):
        try:
            loaded = json.loads(val)
            return list(loaded) if isinstance(loaded, list) else []
        except json.JSONDecodeError:
            return []
    return list(val) if isinstance(val, list) else []


def _row_to_candidate(item: Any, q: str, *, match_mode: str, lexical_score: float) -> dict[str, Any]:
    body = item["body"]
    keys = item.keys() if hasattr(item, "keys") else item
    srole = item["source_role"] if "source_role" in keys else "UNVERIFIED"
    sorig = item["source_origin"] if "source_origin" in keys else "UNKNOWN"
    pri_ids = _json_or_list(item["primary_source_ids"]) if "primary_source_ids" in keys else []
    linked_pri_ids = _json_or_list(item["linked_primary_source_ids"]) if "linked_primary_source_ids" in keys else []
    sup_ids = _json_or_list(item["supplementary_source_ids"]) if "supplementary_source_ids" in keys else []
    cstat = item["conflict_status"] if "conflict_status" in keys else "NONE"
    hsafe = bool(item["has_safety_warning"]) if "has_safety_warning" in keys else False
    cworks = _json_or_list(item["canonical_work_ids"]) if "canonical_work_ids" in keys else []
    prov_st = item["provenance_status"] if "provenance_status" in keys else ""
    role_warn = item["role_directive_warning"] if "role_directive_warning" in keys else ""
    return {
        "chunk_id": item["chunk_id"],
        "rel_path": item["rel_path"],
        "section_title": item["section_title"],
        "chunk_type": item["chunk_type"],
        "is_metadata_only": bool(item["is_metadata_only"]),
        "evidence_posture": item["evidence_posture"],
        "provenance_status": prov_st,
        "source_role": srole,
        "source_origin": sorig,
        "primary_source_ids": pri_ids,
        "linked_primary_source_ids": linked_pri_ids,
        "supplementary_source_ids": sup_ids,
        "conflict_status": cstat,
        "has_safety_warning": hsafe,
        "canonical_work_ids": cworks,
        "role_directive_warning": role_warn,
        "snippet": _make_snippet(body, q),
        "_body": body,
        "lexical_score": lexical_score,
        "score": lexical_score,
        "match_mode": match_mode,
        "source_ids": _json_or_list(item["source_ids"]),
        "epistemic_tags": _json_or_list(item["epistemic_tags"]),
        "content_sha256": item["content_sha256"],
    }


def _min_or_quorum(words: list[str]) -> int:
    uniq = set(words)
    return 1 if len(uniq) <= 2 else max(2, (len(uniq) + 1) // 2)


def _match_special_token_items(
    items: list[Any],
    *,
    special_tokens: list[str],
    core_plain: list[str],
    q: str,
    scope: str = "local_first",
    reg_res: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Shared special-identifier matcher with scope-aware AND->OR core_plain fallback (R1-09)."""
    exact_hits: list[dict[str, Any]] = []
    or_hits: list[dict[str, Any]] = []
    seen_or: set[str] = set()
    quorum = _min_or_quorum(core_plain) if core_plain else 0
    for item in items:
        cid = item["chunk_id"]
        stitle = item["section_title"]
        body = item["body"]
        idents = item["identifiers"]
        body_ascii = item["body_ascii"]
        hay = stitle + "\n" + body + "\n" + idents
        if not all(_exact_ident_match(hay, tok) for tok in special_tokens):
            continue
        row_tokens = set(_ba._WORD_RE.findall(body_ascii))
        if not core_plain or all(w in row_tokens for w in core_plain):
            exact_hits.append(_row_to_candidate(item, q, match_mode="exact_identifier", lexical_score=-1000.0))
        elif cid not in seen_or:
            overlap = sum(1 for w in set(core_plain) if w in row_tokens)
            if overlap >= quorum:
                seen_or.add(cid)
                sc = round(-(500.0 + 10.0 * overlap), 4)
                or_hits.append(_row_to_candidate(item, q, match_mode="exact_identifier_or", lexical_score=sc))
    if _bls._filter_candidates_by_scope(
        exact_hits,
        scope,
        reg_res=reg_res,
        check_live=scope in ("local_only", "supplementary_only"),
    ):
        return exact_hits
    return exact_hits + or_hits


def _rank_candidates(
    candidates: list[dict[str, Any]],
    intent: str,
    *,
    q_fold: str = "",
    core_words: list[str] | None = None,
    special_tokens: list[str] | None = None,
    scope: str = "local_first",
) -> list[dict[str, Any]]:
    """Shared deterministic pre-LIMIT ranking with relevance-scaled source authority (R1-17, R2-20, Local-First)."""
    pri_map = _ba._CHUNK_PRIORITY_BY_INTENT.get(intent, _ba._CHUNK_PRIORITY_BY_INTENT["CONCEPT_QUERY"])
    core_set = set(core_words or ())
    spec_fold = [C.fold_vietnamese(sp) for sp in (special_tokens or ()) if C.fold_vietnamese(sp)]
    req_terms = list(core_set) + spec_fold
    wants_example = bool(q_fold and re.search(r"\b(?:example|worked|vi du|minh hoa)\b", q_fold))
    wants_algorithm = bool(q_fold and re.search(r"\b(?:hoat dong|co che|mechanism|algorithm)\b|\bhow\s+(?:does|do)\b", q_fold))
    wants_doi = bool(q_fold and re.search(r"\bdoi\b", q_fold))
    wants_url = bool(q_fold and re.search(r"\burl\b", q_fold))
    entity_words = {w for w in core_set if w not in ("doi", "url", "bibtex", "citation", "cite", "source", "lookup", "author", "publisher")}

    def _sort_key(c: dict[str, Any]) -> tuple[float, float, str]:
        ctype = c.get("chunk_type", "concept")
        posture = c.get("evidence_posture", "LOCAL_NOTE")
        srole = c.get("source_role", "UNVERIFIED")
        pri = pri_map.get(ctype, 10)
        p_bonus = _ba._POSTURE_BONUS.get(posture, 0) if intent not in ("CITATION_QUERY", "SOURCE_LOOKUP") else 0
        q_bonus = 0.0
        raw_body = str(c.get("_body") or c.get("snippet") or "")
        title_fold = C.fold_vietnamese(c.get("section_title", ""))
        body_fold = C.fold_vietnamese(raw_body)
        hay_fold = title_fold + "\n" + body_fold
        hay_tok_set = set(_ba._WORD_RE.findall(hay_fold))

        if req_terms:
            cov_hits = 0
            for t in core_set:
                if t in hay_tok_set or t in hay_fold:
                    cov_hits += 1
            for sp in spec_fold:
                if sp in hay_fold:
                    cov_hits += 1
            term_cov = cov_hits / float(len(req_terms))
        else:
            term_cov = 1.0

        if intent not in ("CITATION_QUERY", "SOURCE_LOOKUP"):
            mm = c.get("match_mode")
            if mm in ("exact_identifier", "fts5_bm25", "json_keyword"):
                q_bonus += 60.0 if term_cov >= 0.999 else round(35.0 * term_cov, 2)
            elif mm in ("fts5_expanded_or", "json_expanded_or"):
                q_bonus += round(12.0 * term_cov, 2)
            else:
                q_bonus += round(35.0 * term_cov, 2)
            if core_set:
                title_tokens = set(_ba._WORD_RE.findall(title_fold))
                title_hits = len(core_set & title_tokens)
                if title_hits:
                    q_bonus += 15.0 + round(15.0 * (title_hits / float(len(core_set))), 2)
            if wants_example and ctype == "example":
                q_bonus += 30.0
            if wants_algorithm and ctype == "algorithm":
                q_bonus += 15.0
            if scope in ("local_first", "all") and not c.get("is_metadata_only"):
                raw_role_bonus = _ba._ROLE_BONUS.get(srole, 0)
                if raw_role_bonus >= 0:
                    q_bonus += round(raw_role_bonus * term_cov, 2)
                else:
                    q_bonus += float(raw_role_bonus)
        else:
            if entity_words:
                ent_hits = sum(1 for ew in entity_words if ew in body_fold)
                q_bonus += ent_hits * 25.0
            if wants_doi:
                if _ba._DOI_IN_TEXT_RE.search(raw_body):
                    q_bonus += 120.0
                else:
                    q_bonus -= 80.0
            if wants_url:
                if _ba._URL_IN_TEXT_RE.search(raw_body):
                    q_bonus += 60.0
                else:
                    q_bonus -= 40.0
            if "PEER_REVIEWED" in raw_body or "OFFICIAL_DOCUMENTATION" in raw_body:
                q_bonus += 15.0
        rank_score = -(pri + p_bonus + q_bonus)
        body_words_list = _ba._WORD_RE.findall(body_fold)
        tf_sum = sum(body_words_list.count(w) for w in core_set) if core_set else 0
        phrase_hit = 1.0 if (q_fold and q_fold in body_fold) else 0.0
        shared_lex = -round(float(tf_sum) + phrase_hit * 5.0 - min(len(body_words_list), 2000) * 0.001, 4)
        c["score"] = shared_lex
        return (rank_score, shared_lex, str(c.get("chunk_id", "")))
    return sorted(candidates, key=_sort_key)


def _dedup_supplementary_with_dropped(
    ranked: list[dict[str, Any]], intent: str
) -> tuple[list[dict[str, Any]], int, dict[str, list[dict[str, Any]]]]:
    return _bqe.dedup_supplementary_with_dropped(
        ranked, intent, word_re=_ba._WORD_RE, source_id_find_re=_ba._SOURCE_ID_FIND_RE
    )


def _deduplicate_supplementary_candidates(ranked: list[dict[str, Any]], intent: str) -> tuple[list[dict[str, Any]], int]:
    kept, dropped, _ = _dedup_supplementary_with_dropped(ranked, intent)
    return kept, dropped


def _collect_conflicts_and_safety(
    sliced: list[dict[str, Any]],
    all_chunks: list[dict[str, Any]],
    extra_safety_candidates: list[dict[str, Any]] | None = None,
    extra_related_candidates: list[dict[str, Any]] | None = None,
    *,
    reg_res: dict[str, Any] | None = None,
    safety_status: dict[str, Any] | None = None,
    tail_query_candidates: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if safety_status and not safety_status.get("can_read_sources", True) and not safety_status.get("verified", True):
        return (
            [],
            [
                {
                    "chunk_id": "live-registry",
                    "rel_path": "source-registry.json",
                    "section_title": "Safety Registry Status",
                    "conflict_status": "SAFETY_STATE_UNVERIFIED",
                    "source_ids": [],
                    "warning": f"SAFETY_STATE_UNVERIFIED: {safety_status.get('detail', 'registry unreadable or missing')}",
                }
            ],
        )

    src_map = reg_res.get("sources_by_id", {}) if reg_res else {}
    active_conflicts: list[dict[str, Any]] = []
    safety_warnings: list[dict[str, Any]] = []
    seen_conf: set[str] = set()
    seen_safe: set[tuple[tuple[str, ...], str]] = set()
    covered_safety_sids: set[str] = set()
    covered_conflict_sids: set[str] = set()
    meta_cid_by_sid: dict[str, str] = {}

    sliced_cids = {str(c.get("chunk_id") or "") for c in sliced}
    extra_safe_cids = {str(c.get("chunk_id") or "") for c in (extra_safety_candidates or [])}
    conflict_pool = list(sliced) + list(tail_query_candidates or [])
    sliced_sections = {(str(c.get("rel_path") or ""), str(c.get("section_title") or "")) for c in conflict_pool}
    base_cited = {sid for c in conflict_pool for sid in _bls._chunk_relation_sids(c)}
    safety_pool = list(conflict_pool) + list(extra_related_candidates or [])
    safety_sections = {(str(c.get("rel_path") or ""), str(c.get("section_title") or "")) for c in safety_pool}
    base_safety_cited = {sid for c in safety_pool for sid in _bls._chunk_relation_sids(c)}
    cited_ids = _ba._expand_related_safety_source_ids(base_cited, src_map) if src_map else base_cited
    safety_cited_ids = _ba._expand_related_safety_source_ids(base_safety_cited, src_map) if src_map else base_safety_cited

    raw_pool = list(conflict_pool) + list(extra_safety_candidates or []) + list(all_chunks)
    reconciled_pool: list[dict[str, Any]] = []
    for item in raw_pool:
        rec = _bls._reconcile_chunk_live_safety(item, reg_res) if reg_res is not None else item
        reconciled_pool.append(rec)
        if rec.get("is_metadata_only"):
            for sid in rec.get("source_ids") or ():
                if str(sid) and str(sid) not in meta_cid_by_sid:
                    meta_cid_by_sid[str(sid)] = str(rec.get("chunk_id") or "")

    # Process non-metadata content chunks first so rich [SAFETY WARNING] spans take precedence over metadata summaries.
    ordered_pool = sorted(reconciled_pool, key=lambda it: 1 if it.get("is_metadata_only") else 0)
    for pool_item in ordered_pool:
        cid = str(pool_item.get("chunk_id") or "")
        cstat = str(pool_item.get("conflict_status") or "NONE")
        hsafe = bool(pool_item.get("has_safety_warning", False)) or cstat == "SAFETY_OVERRIDE_REQUIRED"
        posture = str(pool_item.get("evidence_posture") or "")
        is_meta = bool(pool_item.get("is_metadata_only", False))
        item_sids = set(_bls._chunk_relation_sids(pool_item))
        in_sliced = cid in sliced_cids
        item_sec = (str(pool_item.get("rel_path") or ""), str(pool_item.get("section_title") or ""))
        same_section = item_sec in sliced_sections
        related = in_sliced or (cid in extra_safe_cids) or same_section or bool(cited_ids & item_sids)
        related_safety = related or (item_sec in safety_sections) or bool(safety_cited_ids & item_sids)
        if not related and not (hsafe and related_safety):
            continue
        direct_sids = [str(x) for x in (pool_item.get("source_ids") or ()) if str(x)]
        if related and (cstat != "NONE" or posture == "CONFLICTING") and cid not in seen_conf:
            if not (is_meta and direct_sids and all(s in covered_conflict_sids for s in direct_sids)):
                seen_conf.add(cid)
                covered_conflict_sids.update(direct_sids)
                active_conflicts.append(
                    {
                        "chunk_id": cid,
                        "rel_path": pool_item.get("rel_path", ""),
                        "section_title": pool_item.get("section_title", ""),
                        "conflict_status": cstat,
                        "source_ids": direct_sids,
                    }
                )
        if hsafe and related_safety:
            if is_meta and direct_sids and all(s in covered_safety_sids for s in direct_sids):
                continue
            emitted = False
            if is_meta and len(direct_sids) == 1 and direct_sids[0] in src_map:
                w_list = [_bls._format_live_source_safety_warning(direct_sids[0], src_map[direct_sids[0]])]
            else:
                w_list = _ba._extract_explicit_safety_warnings(pool_item)
                if not w_list:
                    w_list = [
                        _bls._format_live_source_safety_warning(sid, src_map[sid])
                        for sid in direct_sids
                        if sid in src_map and _ba._is_source_safety_active(src_map[sid])
                    ] or _extract_safety_warnings(pool_item)
            sid_scope = tuple(sorted(direct_sids)) if direct_sids else (cid,)
            for w_txt in w_list:
                w_key = (sid_scope, " ".join(w_txt.lower().split()))
                if w_key in seen_safe:
                    continue
                seen_safe.add(w_key)
                emitted = True
                safety_warnings.append(
                    {
                        "chunk_id": cid,
                        "rel_path": pool_item.get("rel_path", ""),
                        "section_title": pool_item.get("section_title", ""),
                        "conflict_status": cstat,
                        "warning": w_txt,
                    }
                )
            if emitted:
                covered_safety_sids.update(direct_sids)

    # Emit live registry safety warnings/conflicts for related sources lacking indexed chunks or added post-build.
    _ba._append_live_registry_safety_entries(
        safety_cited_ids=safety_cited_ids,
        cited_ids=cited_ids,
        src_map=src_map,
        meta_cid_by_sid=meta_cid_by_sid,
        seen_conf=seen_conf,
        seen_safe=seen_safe,
        covered_conflict_sids=covered_conflict_sids,
        covered_safety_sids=covered_safety_sids,
        active_conflicts=active_conflicts,
        safety_warnings=safety_warnings,
        format_warning_fn=_bls._format_live_source_safety_warning,
    )
    return active_conflicts, safety_warnings


def _compute_answerability(
    results: list[dict[str, Any]],
    intent: str,
    *,
    schema_compatible: bool,
    q_fold: str = "",
    core_words: list[str] | None = None,
    special_tokens: list[str] | None = None,
    excluded_stale_non_meta: int = 0,
    excluded_stale_total: int = 0,
) -> str:
    if not schema_compatible:
        return "INDEX_REBUILD_REQUIRED"
    if not results:
        return "STALE_EVIDENCE" if excluded_stale_total > 0 else "INSUFFICIENT_KNOWLEDGE"
    if intent in ("CITATION_QUERY", "SOURCE_LOOKUP"):
        wants_doi = bool(q_fold and re.search(r"\bdoi\b", q_fold))
        wants_url = bool(q_fold and re.search(r"\burl\b", q_fold))
        entity_words = [w for w in (core_words or []) if w not in _CITATION_META_WORDS]
        req_special = [C.fold_vietnamese(sp) for sp in (special_tokens or []) if C.fold_vietnamese(sp)]

        def _row_matches_entity(r: dict[str, Any]) -> bool:
            raw = str(r.get("_body") or r.get("snippet") or "")
            if wants_doi and not _ba._DOI_IN_TEXT_RE.search(raw):
                return False
            if wants_url and not _ba._URL_IN_TEXT_RE.search(raw):
                return False
            hay_fold = C.fold_vietnamese(raw + "\n" + str(r.get("section_title") or ""))
            toks = set(_ba._WORD_RE.findall(hay_fold))
            if entity_words and not all(ew in toks for ew in entity_words):
                return False
            if req_special and not all(sp in hay_fold for sp in req_special):
                return False
            return True

        if not any(_row_matches_entity(r) for r in results):
            return "STALE_EVIDENCE" if excluded_stale_total > 0 else "INSUFFICIENT_KNOWLEDGE"
        return "ANSWERABLE"
    non_meta = [r for r in results if not r.get("is_metadata_only", False)]
    if not non_meta:
        return "STALE_EVIDENCE" if excluded_stale_non_meta > 0 else "INSUFFICIENT_KNOWLEDGE"
    postures = {r.get("evidence_posture", "LOCAL_NOTE") for r in non_meta}
    if postures == {"UNVERIFIED"}:
        return "STALE_EVIDENCE" if excluded_stale_non_meta > 0 else "INSUFFICIENT_KNOWLEDGE"
    if postures == {"HISTORICAL_ONLY"}:
        return "HISTORICAL_ONLY"
    if postures <= {"STALE", "HISTORICAL_ONLY"}:
        return "STALE_EVIDENCE"
    if postures == {"CONFLICTING"}:
        return "CONFLICTING_EVIDENCE"
    if postures & {"CONFLICTING", "STALE", "HISTORICAL_ONLY", "UNVERIFIED", "PARTIALLY_ELIGIBLE"}:
        return "PARTIALLY_ANSWERABLE"
    return "ANSWERABLE"


def _strip_intent_boilerplate_words(words: list[str], intent: str, *, has_special: bool = False) -> list[str]:
    core = [w for w in words if w not in _QUERY_STOPWORDS]
    if core:
        return core
    return [] if has_special else words


def _finalize_search_response(
    *,
    candidates: list[dict[str, Any]],
    all_chunks: list[dict[str, Any]],
    local_foundation_present: bool,
    backend: str,
    active_gen: str,
    q: str,
    eff_intent: str,
    q_fold: str,
    match_words: list[str],
    special_tokens: list[str],
    limit: int,
    scope: str,
    project_root: Path,
    reg_res: dict[str, Any] | None = None,
    reg_load_errs: list[str] | None = None,
    indexed_source_hashes: dict[str, Any] | None = None,
    source_cache: dict[str, dict[str, Any]] | None = None,
    file_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    scoped = _bls._filter_candidates_by_scope(
        candidates,
        scope,
        reg_res=reg_res,
        check_live=scope in ("local_only", "supplementary_only"),
    )
    mixed_before = sum(1 for c in candidates if c.get("source_role") == "MIXED_PRIMARY_AND_SUPPLEMENTARY")
    mixed_after = sum(1 for c in scoped if c.get("source_role") == "MIXED_PRIMARY_AND_SUPPLEMENTARY")
    excluded_mixed_cnt = max(0, mixed_before - mixed_after)
    safety_status = _bls._assess_registry_safety_status(reg_res, list(reg_load_errs or ()), indexed_source_hashes)
    extra_safety = []
    for cand in candidates:
        rec_cand = _bls._reconcile_chunk_live_safety(cand, reg_res, include_related_safety=True) if safety_status["can_read_sources"] else cand
        if bool(rec_cand.get("has_safety_warning", False)) or str(rec_cand.get("conflict_status") or "NONE") != "NONE" or rec_cand.get("evidence_posture") == "CONFLICTING":
            extra_safety.append(rec_cand)
    s_cache = source_cache if source_cache is not None else {}
    f_cache = file_cache if file_cache is not None else {}
    fresh, stale_cands, stale_sources = _bls._filter_fresh_candidates(
        scoped,
        reg_res=reg_res,
        reg_load_errs=list(reg_load_errs or ()),
        project_root=project_root,
        indexed_source_hashes=indexed_source_hashes,
        source_cache=s_cache,
        file_cache=f_cache,
    )
    excluded_stale_cnt = len(stale_cands)
    excluded_stale_non_meta = sum(1 for c in stale_cands if not c.get("is_metadata_only", False))
    fresh_rec = [
        _bls._reconcile_chunk_live_safety(c, reg_res, include_related_safety=True) if safety_status["can_read_sources"] else c
        for c in fresh
    ]
    for rec_cand in fresh_rec:
        if bool(rec_cand.get("has_safety_warning", False)) or str(rec_cand.get("conflict_status") or "NONE") != "NONE":
            extra_safety.append(rec_cand)
    ranked = _rank_candidates(
        fresh_rec,
        eff_intent,
        q_fold=q_fold,
        core_words=match_words,
        special_tokens=special_tokens,
        scope=scope,
    )
    deduped, dedup_cnt, dropped_by_winner = _dedup_supplementary_with_dropped(ranked, eff_intent)
    sliced = deduped[:limit]
    tail_candidates = deduped[limit:]
    dropped_for_sliced = [dc for item in sliced + tail_candidates for dc in dropped_by_winner.get(str(item.get("chunk_id") or ""), ())]
    ans = _compute_answerability(
        sliced,
        eff_intent,
        schema_compatible=True,
        q_fold=q_fold,
        core_words=match_words,
        special_tokens=special_tokens,
        excluded_stale_non_meta=excluded_stale_non_meta,
        excluded_stale_total=excluded_stale_cnt,
    )
    active_conflicts, safety_warnings = _collect_conflicts_and_safety(
        sliced,
        all_chunks,
        extra_safety_candidates=extra_safety,
        extra_related_candidates=list(stale_cands) + dropped_for_sliced,
        reg_res=reg_res,
        safety_status=safety_status,
        tail_query_candidates=tail_candidates,
    )
    pri_cnt = sum(1 for r in sliced if r.get("source_role") == "PRIMARY_USER_MATERIAL")
    sup_cnt = sum(1 for r in sliced if str(r.get("source_role") or "").startswith("SUPPLEMENTARY_"))
    mixed_cnt = sum(1 for r in sliced if r.get("source_role") == "MIXED_PRIMARY_AND_SUPPLEMENTARY")
    if not local_foundation_present:
        pri_note = "No primary user materials exist in this KB; results reflect supplementary sources only."
    elif scope in ("local_only", "supplementary_only") and not sliced and excluded_mixed_cnt > 0:
        pri_note = (
            f"Excluded {excluded_mixed_cnt} uncertain mixed-provenance chunk(s) under strict scope '{scope}'."
        )
    elif scope != "supplementary_only" and pri_cnt == 0 and (sup_cnt > 0 or mixed_cnt > 0):
        pri_note = (
            "Local primary materials did not cover this query purely; mixed or supplementary external sources are shown."
            if mixed_cnt > 0
            else "Local primary materials did not cover this query directly; supplementary external sources are shown."
        )
    else:
        pri_note = ""
    if any(not r.get("is_metadata_only", False) and r.get("evidence_posture") == "HISTORICAL_ONLY" for r in sliced):
        hist_note = "Results include historical-only material (superseded; not valid as current verified evidence)."
        pri_note = f"{pri_note} {hist_note}".strip() if pri_note else hist_note
    if excluded_stale_cnt > 0:
        stale_sids = ", ".join(sorted({d["source_id"] for d in stale_sources if d.get("source_id")}))
        stale_note = (
            f"Excluded {excluded_stale_cnt} stale chunk(s) citing changed/missing/ineligible source(s) ({stale_sids}); "
            "update evidence and rebuild index."
        )
        pri_note = f"{pri_note} {stale_note}".strip() if pri_note else stale_note
    if not safety_status["verified"]:
        unver_note = f"SAFETY_STATE_UNVERIFIED: {safety_status['detail']}"
        pri_note = f"{pri_note} {unver_note}".strip() if pri_note else unver_note
    for item in sliced:
        item.pop("_body", None)
    return {
        "query": q,
        "intent": eff_intent,
        "scope": scope,
        "backend": backend,
        "index_generation_id": active_gen,
        "answerability": ans,
        "safety_state_verified": safety_status["verified"],
        "safety_verification_status": safety_status["status"],
        "local_foundation_present": local_foundation_present,
        "primary_result_count": pri_cnt,
        "supplementary_result_count": sup_cnt,
        "mixed_result_count": mixed_cnt,
        "excluded_mixed_count": excluded_mixed_cnt,
        "excluded_stale_count": excluded_stale_cnt,
        "stale_sources": stale_sources,
        "primary_limitation_note": pri_note,
        "deduplicated_external_count": dedup_cnt,
        "active_conflicts": active_conflicts,
        "safety_warnings": safety_warnings,
        "safety_override_required": any(
            str(w.get("conflict_status") or "") == "SAFETY_OVERRIDE_REQUIRED"
            or "SAFETY_OVERRIDE_REQUIRED" in str(w.get("warning") or "")
            for w in safety_warnings
        ),
        "operation_allowed": bool(
            safety_status["verified"]
            and not safety_warnings
            and ans == "ANSWERABLE"
            and len(sliced) > 0
        ),
        "count": len(sliced),
        "results": sliced,
    }
