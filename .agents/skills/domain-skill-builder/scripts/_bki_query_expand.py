"""Contextual query expansion, safety-preserving dedup guards, and contained retrieval cache (<20 KB, stdlib)."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _bki_authority as _ba  # noqa: E402
import _common as C  # noqa: E402
import git_privacy as GP  # noqa: E402

MAX_MEM_ENTRIES = 128
MAX_DISK_ENTRIES = 256
CACHE_SCHEMA_VERSION = "2.0.0"
EXPANSION_POLICY_VERSION = "5.2.1"
RANKING_POLICY_VERSION = "5.2.1"
_CANDIDATE_FIELDS: frozenset[str] = frozenset({"chunk_id", "match_mode", "lexical_score"})

# Unambiguous technical acronyms only ("pin" removed; "lora"/"sta" context-gated below).
_ACRONYM_AND_SYNONYM_MAP: dict[str, tuple[str, ...]] = {
    "bwt": ("backward", "transfer"),
    "fwt": ("forward", "transfer"),
    "opi": ("octal", "psram", "spi"),
    "psram": ("ram", "octal", "memory"),
    "dma": ("direct", "memory", "access"),
    "adc": ("analog", "digital", "converter"),
    "uart": ("serial", "baud"),
    "spi": ("serial", "peripheral"),
    "i2c": ("sccb", "pullup"),
    "cdc": ("clock", "domain", "crossing"),
    "bms": ("battery", "protection", "overcurrent"),
    "peft": ("lora", "adapter", "vram"),
}

_LORA_RADIO_RE = re.compile(r"\b(?:radio|wireless|sx1262|sx1276|lorawan|chirp|sub-?ghz|868\s*mhz|915\s*mhz|rf|transceiver)\b")
_STA_WIFI_RE = re.compile(r"\b(?:wifi|wi-?fi|wlan|ap/sta|station|softap|dhcp|ssid)\b")

_PHRASE_SYNONYMS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\bnguon\s+cap\b"), ("voltage", "supply", "power")),
    (re.compile(r"\bdien\s+ap\b"), ("voltage",)),
    (re.compile(r"\bdong\s+dien\b"), ("current",)),
    (re.compile(r"\bqua\s+dong\b"), ("overcurrent", "overload", "protection")),
    (re.compile(r"\bbao\s+ve\b"), ("protection",)),
    (re.compile(r"\bchuyen\s+doi\b"), ("converter",)),
    (re.compile(r"\btoi\s+da\b"), ("maximum", "max")),
    (re.compile(r"\bcam\s+bien\b"), ("sensor",)),
    (re.compile(r"\bdau\s+ra\b"), ("output",)),
    (re.compile(r"\bxung\s+nhip\b"), ("clock",)),
    (re.compile(r"\bpin\s+(?:lithium|sac|lipo|18650|cr123a|cell)\b"), ("battery", "cell")),
)

_POLARITY_RE = re.compile(
    r"\b(?:not|no|never|without|cannot|can't|forbidden|unsafe|max|must|only|khong|cam|bat)\b",
    re.I,
)
# Case-sensitive SI units + signed values (R2-P1-03: 1 mOhm != 1 MOhm, +5 V != -5 V).
_EXACT_SI_SPEC_RE = re.compile(
    r"(?<![A-Za-z0-9_.])([+-]?\d+(?:\.\d+)?)\s*(uV|mV|kV|V|nA|uA|mA|A|GHz|MHz|kHz|mHz|Hz|mOhm|kOhm|MOhm|GOhm|Ohm|ps|ns|us|ms|s|%|-bit)\b"
)
_HW_IDENT_SPEC_RE = re.compile(
    r"\b(?:gpio\s*_?(?:num_?)?\d+|pin\s*_?\d+|io\s*_?\d+|p[abcd]\d+|0x[0-9a-f]+|rev\s*[A-Za-z0-9._-]+|v\d+(?:\.\d+)*)\b",
    re.I,
)

_IN_MEM_CACHE: dict[str, dict[str, Any]] = {}


def expand_query_terms_with_meta(match_words: list[str], q_fold: str) -> tuple[list[str], set[str]]:
    """Return context-safe expansion terms plus subset originating from matched VI multi-word phrases."""
    orig = set(match_words)
    expanded: list[str] = []
    phrase_terms: set[str] = set()
    seen = set(orig)

    for pat, syns in _PHRASE_SYNONYMS:
        if pat.search(q_fold):
            for s in syns:
                phrase_terms.add(s)
                if s not in seen:
                    seen.add(s)
                    expanded.append(s)

    for w in match_words:
        syns: tuple[str, ...] = _ACRONYM_AND_SYNONYM_MAP.get(w, ())
        if not syns and w == "lora" and not _LORA_RADIO_RE.search(q_fold):
            syns = ("low", "rank", "adapter", "peft")
        elif not syns and w == "sta" and not _STA_WIFI_RE.search(q_fold):
            syns = ("static", "timing", "analysis")
        for syn in syns:
            if syn not in seen:
                seen.add(syn)
                expanded.append(syn)
    return expanded, phrase_terms


def expand_query_terms(match_words: list[str], q_fold: str) -> list[str]:
    terms, _ = expand_query_terms_with_meta(match_words, q_fold)
    return terms


def passes_expanded_quorum(
    orig_hits: int,
    syn_hits: int,
    orig_len: int,
    exp_len: int,
    *,
    phrase_syn_hits: int = 0,
) -> bool:
    """Require strict synonym quorum so single generic words never cause false expansion hits."""
    if syn_hits < 1:
        return False
    if phrase_syn_hits >= 1 and (orig_hits + syn_hits >= 2 or orig_len <= 2):
        return True
    if orig_len == 1 and exp_len >= 2:
        return syn_hits >= 2 or orig_hits >= 1
    if orig_len >= 2:
        return (orig_hits + syn_hits) >= 2
    return True


def _extract_case_sensitive_specs(text: str) -> list[str]:
    norm = (text or "").replace("\u00b5", "u").replace("\u03bc", "u").replace("\u2126", "Ohm").replace("\u03a9", "Ohm")
    specs: list[str] = []
    for m in _EXACT_SI_SPEC_RE.finditer(norm):
        raw_num, unit = m.group(1), m.group(2)
        sign_tag = "NEG" if raw_num.startswith("-") else ("POS" if raw_num.startswith("+") else "UNS")
        try:
            num_val = abs(float(raw_num))
        except ValueError:
            num_val = raw_num
        specs.append(f"{sign_tag}:{num_val}:{unit}")
    for m in _HW_IDENT_SPEC_RE.finditer(norm):
        specs.append("ID:" + re.sub(r"\s+", "", m.group(0).lower()))
    return sorted(specs)


def can_merge_supplementary_near_dup(
    cand_raw: str,
    prev_raw: str,
    cand: dict[str, Any],
    prev: dict[str, Any],
) -> bool:
    """Refuse merging supplementary near-duplicates when safety, polarity, SI-case, sign, or pins differ."""
    if cand.get("has_safety_warning") or prev.get("has_safety_warning"):
        return False
    if str(cand.get("conflict_status") or "NONE") != "NONE" or str(prev.get("conflict_status") or "NONE") != "NONE":
        return False
    if cand.get("evidence_posture") == "CONFLICTING" or prev.get("evidence_posture") == "CONFLICTING":
        return False
    if sorted(_POLARITY_RE.findall(C.fold_vietnamese(cand_raw))) != sorted(_POLARITY_RE.findall(C.fold_vietnamese(prev_raw))):
        return False
    if _extract_case_sensitive_specs(cand_raw) != _extract_case_sensitive_specs(prev_raw):
        return False
    return True


def _hash_if_regular(path: Path) -> str:
    if not os.path.lexists(path):
        return "MISSING"
    if C.is_reparse_point(path) or not path.is_file():
        return "UNREADABLE"
    try:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest().lower()
    except OSError:
        return "UNREADABLE"


def snapshot_kb_artifacts(kb_dir: Path) -> dict[str, Any]:
    """Capture deterministic SHA-256 snapshot of all indexed KB markdown files and claims.json."""
    md_map: dict[str, str] = {}
    skip_dirs = C.KB_RUNTIME_DIRS | {"cache"}
    for cur_root, dirnames, filenames in os.walk(kb_dir, topdown=True, followlinks=False):
        wr = Path(cur_root)
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs and not C.is_reparse_point(wr / d))
        for fn in sorted(filenames):
            fp = wr / fn
            if C.is_reparse_point(fp) or C.is_sensitive_filename(fn):
                continue
            if wr == kb_dir and (fn.lower() in _ba._SKIP_MD_NAMES or fn in C.KB_RUNTIME_FILES):
                continue
            if fp.suffix.lower() == ".md" and fp.is_file():
                rel = fp.relative_to(kb_dir).as_posix()
                md_map[rel] = _hash_if_regular(fp)
    return {"markdown": md_map, "claims_json": _hash_if_regular(kb_dir / "claims.json")}


def detect_kb_artifact_drift(kb_dir: Path, indexed_artifacts: dict[str, Any] | None) -> list[str]:
    """Fail closed on missing/malformed snapshots or markdown/claims drift relative to build_index snapshot."""
    if not isinstance(indexed_artifacts, dict):
        return ["missing_or_malformed_indexed_kb_artifacts"]
    raw_md = indexed_artifacts.get("markdown")
    idx_clm = indexed_artifacts.get("claims_json")
    if not isinstance(raw_md, dict) or not isinstance(idx_clm, str) or not idx_clm.strip():
        return ["missing_or_malformed_indexed_kb_artifacts"]
    for k, v in raw_md.items():
        if not isinstance(k, str) or not k or not isinstance(v, str) or not re.fullmatch(r"[0-9a-f]{64}|missing|unreadable", v.lower()):
            return ["missing_or_malformed_indexed_kb_artifacts"]
    if not re.fullmatch(r"[0-9a-f]{64}|missing|unreadable", idx_clm.lower()):
        return ["missing_or_malformed_indexed_kb_artifacts"]
    live = snapshot_kb_artifacts(kb_dir)
    idx_md: dict[str, str] = {str(k): str(v).lower() for k, v in raw_md.items()}
    live_md: dict[str, str] = {str(k): str(v).lower() for k, v in live["markdown"].items()}
    drifts: list[str] = []
    for rel in sorted(set(idx_md) | set(live_md)):
        if rel not in idx_md:
            drifts.append(f"markdown_added:{rel}")
        elif rel not in live_md:
            drifts.append(f"markdown_deleted_or_renamed:{rel}")
        elif idx_md[rel] != live_md[rel]:
            drifts.append(f"markdown_modified:{rel}")
    if idx_clm.lower() != str(live["claims_json"]).lower():
        drifts.append("claims_json_drifted")
    return drifts


def collect_live_safety_target_sids(reg_res: dict[str, Any] | None) -> list[str]:
    """Return sorted source IDs for live safety/conflict sources AND all targets they reference."""
    if reg_res is None or not reg_res.get("valid", False):
        return []
    smap = reg_res.get("sources_by_id") or {}
    out: set[str] = set()
    for sid, src in smap.items():
        if _ba._is_source_safety_or_conflict(src):
            out.add(str(sid))
            for fld in ("conflict_with", "primary_source_ids", "supplementary_source_ids"):
                for target in (src.get(fld) or ()):
                    if target:
                        out.add(str(target))
    return sorted(out)


def recover_cached_safety_candidates(
    candidates: list[dict[str, Any]],
    safety_pool: list[dict[str, Any]],
    *,
    q_fold: str,
    match_words: list[str],
    expanded_words: list[str],
    phrase_terms: set[str],
    special_tokens: list[str],
    enable_query_expansion: bool,
) -> bool:
    """Append any query-matching safety/conflict-linked candidates absent from a cached subset."""
    seen = {str(c.get("chunk_id") or "") for c in candidates}
    added = False
    for sc in safety_pool:
        cid = str(sc.get("chunk_id") or "")
        if not cid or cid in seen:
            continue
        if candidate_matches_query(
            sc,
            q_fold=q_fold,
            match_words=match_words,
            expanded_words=expanded_words,
            phrase_terms=phrase_terms,
            special_tokens=special_tokens,
            enable_query_expansion=enable_query_expansion,
        ):
            candidates.append(sc)
            seen.add(cid)
            added = True
    return added


def recover_json_cached_safety(
    candidates: list[dict[str, Any]],
    all_chunks: list[dict[str, Any]],
    reg_res: dict[str, Any] | None,
    row_to_cand_fn: Any,
    q: str,
    **match_kw: Any,
) -> bool:
    """Collect safety/linked chunks in JSON fallback and recover any query-matching entries omitted from cache."""
    target_sids = set(collect_live_safety_target_sids(reg_res))
    pool = [
        row_to_cand_fn(c, q, match_mode="meta", lexical_score=0.0)
        for c in all_chunks
        if (target_sids & set(c.get("source_ids") or ()))
        or str(c.get("conflict_status") or "NONE") != "NONE"
        or bool(c.get("has_safety_warning", False))
        or c.get("evidence_posture") == "CONFLICTING"
    ]
    return recover_cached_safety_candidates(candidates, pool, **match_kw)


def collect_sqlite_meta_chunks(
    conn: Any,
    meta_rows: Any,
    extra_cols: str,
    reg_res: dict[str, Any] | None,
    row_to_cand_fn: Any,
    q: str,
) -> list[dict[str, Any]]:
    """Collect SQLite conflict/safety metadata chunks + live-safety/linked target chunks."""
    out = [row_to_cand_fn(r, q, match_mode="meta", lexical_score=0.0) for r in meta_rows]
    seen = {mc["chunk_id"] for mc in out}
    for i in range(0, len(sids := collect_live_safety_target_sids(reg_res)), 200):
        batch = sids[i : i + 200]
        clauses = " OR ".join("source_ids LIKE ? ESCAPE '\\'" for _ in batch)
        params = [_ba._escape_like_pattern(sid) for sid in batch]
        sql = (
            f"SELECT chunk_id, rel_path, section_title, chunk_type, is_metadata_only, evidence_posture, "
            f"body, body_ascii, identifiers, epistemic_tags, source_ids, content_sha256{extra_cols} "
            f"FROM chunks WHERE {clauses} ORDER BY chunk_id ASC"
        )
        for lr in conn.execute(sql, params).fetchall():
            if lr["chunk_id"] not in seen:
                seen.add(lr["chunk_id"])
                out.append(row_to_cand_fn(lr, q, match_mode="meta", lexical_score=0.0))
    return out


def compute_kb_live_fingerprint(
    project_root: Path,
    kb_dir: Path,
    active_gen: str,
    *,
    reg_res: dict[str, Any] | None = None,
    reg_sha: str | None = None,
) -> dict[str, str]:
    """Compute live SHA-256 fingerprint from validated registry snapshot, cited sources, and all indexed KB MDs."""
    eff_reg_sha = reg_sha if reg_sha is not None else _hash_if_regular(kb_dir / "source-registry.json")
    source_hashes: list[str] = []
    if reg_res is not None and isinstance(reg_res.get("sources_by_id"), dict):
        for sid, src in sorted(reg_res["sources_by_id"].items()):
            lp = str(src.get("local_path") or "").strip()
            if lp:
                cand = C.safe_resolve_within(project_root, lp, allow_missing=True)
                if cand is not None and cand.is_file() and not C.is_reparse_point(cand):
                    source_hashes.append(f"{sid}:{lp}:{C.sha256_file(cand)}")
                else:
                    source_hashes.append(f"{sid}:{lp}:MISSING")

    kb_snap = snapshot_kb_artifacts(kb_dir)
    md_hashes = [f"{rel}:{sha}" for rel, sha in sorted(kb_snap["markdown"].items())]

    artifact_hashes = {
        "kb.sqlite": _hash_if_regular(kb_dir / "kb.sqlite"),
        "index.json": _hash_if_regular(kb_dir / "index.json"),
        "claims.json": kb_snap["claims_json"],
    }

    combined = hashlib.sha256(
        json.dumps(
            {
                "gen": active_gen,
                "reg_sha": eff_reg_sha,
                "artifacts": artifact_hashes,
                "sources": source_hashes,
                "markdown": md_hashes,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest().lower()
    return {
        "index_generation_id": active_gen,
        "registry_sha256": eff_reg_sha,
        "live_fingerprint": combined,
    }


def make_cache_key(
    *,
    kb_dir: Path,
    query: str,
    scope: str,
    limit: int,
    intent: str,
    backend: str,
    fingerprint: dict[str, str],
    enable_query_expansion: bool = True,
    special_tokens: list[str] | None = None,
) -> str:
    payload = json.dumps(
        {
            "cache_schema": CACHE_SCHEMA_VERSION,
            "expansion_policy": EXPANSION_POLICY_VERSION,
            "ranking_policy": RANKING_POLICY_VERSION,
            "kb": str(kb_dir.resolve()),
            "q": query,
            "scope": scope,
            "limit": limit,
            "intent": intent,
            "backend": backend,
            "enable_query_expansion": bool(enable_query_expansion),
            "special_tokens": list(special_tokens or []),
            "fp": fingerprint["live_fingerprint"],
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest().lower()


def resolve_safe_cache_path(project_root: Path, kb_dir: Path, cache_path: Path | None) -> Path:
    """Contain retrieval cache strictly inside <project_root>/.domain-kb/cache/retrieval/ (zero protected overwrite)."""
    cache_root = C.safe_resolve_within(project_root, kb_dir / "cache" / "retrieval", allow_missing=True, refuse_hardlink=True)
    target = (cache_root / "retrieval_cache.json") if cache_path is None else cache_path
    resolved = C.safe_resolve_within(cache_root, target, allow_missing=True, refuse_hardlink=True)
    if C.has_reparse_ancestor(resolved, stop_at=project_root):
        raise ValueError(f"Reparse ancestor refused in cache path: {resolved}")
    if resolved.name in C.KB_PROTECTED_SYSTEM_FILES or resolved.suffix.lower() != ".json":
        raise ValueError(f"Disallowed retrieval cache filename: {resolved.name}")
    return resolved


def _extract_candidate_refs(candidates: Any) -> list[dict[str, Any]] | None:
    if not isinstance(candidates, list):
        return None
    out: list[dict[str, Any]] = []
    seen_cids: set[str] = set()
    for item in candidates:
        if not isinstance(item, dict):
            return None
        cid = item.get("chunk_id")
        mm = item.get("match_mode")
        ls = item.get("lexical_score")
        if not isinstance(cid, str) or not cid or cid in seen_cids:
            return None
        if not isinstance(mm, str) or not mm.strip():
            return None
        if not isinstance(ls, (int, float)) or isinstance(ls, bool) or not math.isfinite(float(ls)):
            return None
        seen_cids.add(cid)
        out.append({"chunk_id": cid, "match_mode": mm, "lexical_score": float(ls)})
    return out


def _normalize_candidate_refs(candidates: Any) -> list[dict[str, Any]] | None:
    if not isinstance(candidates, list):
        return None
    for item in candidates:
        if not isinstance(item, dict) or not _CANDIDATE_FIELDS.issuperset(item.keys()):
            return None
    return _extract_candidate_refs(candidates)


def _candidate_set_digest(cache_key: str, live_fp: str, refs: list[dict[str, Any]]) -> str:
    return hashlib.sha256(
        json.dumps({"k": cache_key, "fp": live_fp, "refs": refs}, sort_keys=True).encode("utf-8")
    ).hexdigest().lower()


def _validate_cache_entry(cache_key: str, ent: Any, fingerprint: dict[str, str]) -> list[dict[str, Any]] | None:
    if not isinstance(ent, dict):
        return None
    if ent.get("cache_schema") != CACHE_SCHEMA_VERSION or ent.get("kb_drift_free") is not True:
        return None
    if ent.get("live_fingerprint") != fingerprint["live_fingerprint"]:
        return None
    if "candidate_refs" not in ent or not isinstance(ent.get("candidate_refs"), list):
        return None
    refs = _normalize_candidate_refs(ent["candidate_refs"])
    if refs is None or ent.get("candidate_count") != len(refs):
        return None
    if ent.get("candidate_set_sha256") != _candidate_set_digest(cache_key, fingerprint["live_fingerprint"], refs):
        return None
    return refs


def candidate_matches_query(
    cand: dict[str, Any],
    *,
    q_fold: str,
    match_words: list[str],
    expanded_words: list[str],
    phrase_terms: set[str],
    special_tokens: list[str],
    enable_query_expansion: bool,
) -> bool:
    """Verify every cached candidate actually satisfies current query criteria (stops unrelated valid-ID injection)."""
    raw_parts = " ".join([
        str(cand.get("section_title") or ""),
        str(cand.get("body") or cand.get("_body") or ""),
        str(cand.get("identifiers") or ""),
    ])
    hay_full = C.fold_vietnamese(raw_parts + "\n" + str(cand.get("body_ascii") or ""))
    if special_tokens:
        return all(C.fold_vietnamese(sp) in hay_full for sp in special_tokens)
    if not match_words:
        return False
    toks = set(_ba._WORD_RE.findall(C.fold_vietnamese(raw_parts))) | set(_ba._WORD_RE.findall(str(cand.get("body_ascii") or "")))
    orig_set = set(match_words)
    orig_hits = sum(1 for w in orig_set if w in toks)
    if orig_hits == len(orig_set):
        return True
    if len(match_words) > 1 and orig_hits >= max(1, (len(orig_set) + 1) // 2):
        return True
    if enable_query_expansion and expanded_words:
        syn_hits = sum(1 for w in set(expanded_words) if w in toks)
        p_hits = sum(1 for w in phrase_terms if w in toks)
        if passes_expanded_quorum(orig_hits, syn_hits, len(orig_set), len(expanded_words), phrase_syn_hits=p_hits):
            return True
    return False


def lookup_retrieval_cache(
    cache_key: str,
    fingerprint: dict[str, str],
    *,
    project_root: Path | None = None,
    kb_dir: Path | None = None,
    cache_path: Path | None = None,
    use_disk: bool = False,
) -> list[dict[str, Any]] | None:
    if fingerprint["registry_sha256"] == "UNREADABLE":
        return None
    if (use_disk or cache_path is not None) and project_root is not None and kb_dir is not None:
        safe_p = resolve_safe_cache_path(project_root, kb_dir, cache_path)
        if safe_p.is_file():
            try:
                disk = json.loads(safe_p.read_text(encoding="utf-8"))
                if not isinstance(disk, dict) or not isinstance(disk.get("entries"), dict):
                    _IN_MEM_CACHE.pop(cache_key, None)
                    return None
                ent = disk["entries"].get(cache_key)
                if ent is None:
                    _IN_MEM_CACHE.pop(cache_key, None)
                    return None
                refs = _validate_cache_entry(cache_key, ent, fingerprint)
                if refs is not None:
                    return copy.deepcopy(refs)
                _IN_MEM_CACHE.pop(cache_key, None)
                return None
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
                _IN_MEM_CACHE.pop(cache_key, None)
                return None
    mem_ent = _IN_MEM_CACHE.get(cache_key)
    refs = _validate_cache_entry(cache_key, mem_ent, fingerprint)
    if refs is not None:
        return copy.deepcopy(refs)
    _IN_MEM_CACHE.pop(cache_key, None)
    return None


def store_retrieval_cache(
    cache_key: str,
    fingerprint: dict[str, str],
    candidates: list[dict[str, Any]],
    *,
    project_root: Path,
    kb_dir: Path,
    kb_rel: str = ".domain-kb",
    cache_path: Path | None = None,
    use_disk: bool = False,
    allow_unexcluded: bool = False,
    kb_drift_free: bool = True,
) -> None:
    if fingerprint["registry_sha256"] == "UNREADABLE" or not kb_drift_free:
        return
    refs = _extract_candidate_refs(candidates)
    if refs is None:
        return
    rec = {
        "cache_schema": CACHE_SCHEMA_VERSION,
        "kb_drift_free": True,
        "live_fingerprint": fingerprint["live_fingerprint"],
        "candidate_count": len(refs),
        "candidate_set_sha256": _candidate_set_digest(cache_key, fingerprint["live_fingerprint"], refs),
        "candidate_refs": refs,
    }
    if len(_IN_MEM_CACHE) >= MAX_MEM_ENTRIES and cache_key not in _IN_MEM_CACHE:
        _IN_MEM_CACHE.pop(next(iter(_IN_MEM_CACHE)))
    _IN_MEM_CACHE[cache_key] = copy.deepcopy(rec)

    if use_disk or cache_path is not None:
        safe_p = resolve_safe_cache_path(project_root, kb_dir, cache_path)
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        with C.kb_file_lock(kb_dir, project_root, ".ret_cache.lock", allow_stale_reclaim=True):
            entries: dict[str, Any] = {}
            if safe_p.is_file():
                try:
                    loaded = json.loads(safe_p.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict) and isinstance(loaded.get("entries"), dict):
                        entries = {
                            k: v for k, v in loaded["entries"].items()
                            if isinstance(v, dict)
                            and v.get("cache_schema") == CACHE_SCHEMA_VERSION
                            and v.get("live_fingerprint") == fingerprint["live_fingerprint"]
                        }
                except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                    entries = {}
            entries[cache_key] = copy.deepcopy(rec)
            while len(entries) > MAX_DISK_ENTRIES:
                entries.pop(next(iter(entries)))
            C.atomic_write_json(safe_p, {"schema_version": CACHE_SCHEMA_VERSION, "entries": entries}, project_root=project_root)


def dedup_supplementary_with_dropped(
    ranked: list[dict[str, Any]],
    intent: str,
    *,
    word_re: Any,
    source_id_find_re: Any,
) -> tuple[list[dict[str, Any]], int, dict[str, list[dict[str, Any]]]]:
    """Dedup equivalent external sources while refusing near-dup collapse on safety/polarity/spec diffs."""
    if intent in ("CITATION_QUERY", "SOURCE_LOOKUP"):
        return ranked, 0, {}
    kept: list[dict[str, Any]] = []
    seen_work_keys: dict[tuple[str, ...], tuple[str, str, dict[str, Any]]] = {}
    seen_body_keys: dict[tuple[str, str], tuple[str, str, dict[str, Any]]] = {}
    kept_supp: list[tuple[str, str, set[str], str, dict[str, Any]]] = []
    dropped_by_winner: dict[str, list[dict[str, Any]]] = {}
    dropped = 0
    for c in ranked:
        srole = str(c.get("source_role") or "")
        if c.get("is_metadata_only") or not srole.startswith("SUPPLEMENTARY_"):
            kept.append(c)
            continue
        ctype = str(c.get("chunk_type") or "concept")
        cworks = tuple(sorted(str(w) for w in (c.get("canonical_work_ids") or []) if w))
        raw_c = str(c.get("_body") or c.get("snippet") or "")
        norm_body = source_id_find_re.sub("", raw_c)
        norm_body = re.sub(r"\s+", " ", C.fold_vietnamese(norm_body)).strip()
        body_key = (C.sha256_bytes(norm_body.encode("utf-8"))[:16], ctype)
        work_key = (ctype, *cworks) if cworks else ()
        tok_set = set(word_re.findall(norm_body))

        win_tuple = seen_body_keys.get(body_key)
        if win_tuple is None and len(tok_set) >= 6:
            for prev_cid, prev_type, prev_set, prev_raw, prev_c in kept_supp:
                if prev_type == ctype:
                    union_sz = len(tok_set | prev_set)
                    if union_sz and (len(tok_set & prev_set) / float(union_sz)) >= 0.85:
                        win_tuple = (prev_cid, prev_raw, prev_c)
                        break
        if win_tuple is None and work_key and work_key in seen_work_keys:
            wc_cid, wc_raw, wc_c = seen_work_keys[work_key]
            wc_norm = re.sub(r"\s+", " ", C.fold_vietnamese(source_id_find_re.sub("", wc_raw))).strip()
            wc_tok = set(word_re.findall(wc_norm))
            u_sz = len(tok_set | wc_tok)
            if u_sz and (len(tok_set & wc_tok) / float(u_sz)) >= 0.70:
                win_tuple = (wc_cid, wc_raw, wc_c)
        winner_cid: str | None = None
        if win_tuple is not None:
            w_cid, w_raw, w_c = win_tuple
            if can_merge_supplementary_near_dup(raw_c, w_raw, c, w_c):
                winner_cid = w_cid
        if winner_cid:
            dropped += 1
            dropped_by_winner.setdefault(winner_cid, []).append(c)
            continue
        cid = str(c.get("chunk_id") or "")
        rec_t = (cid, raw_c, c)
        if work_key:
            seen_work_keys[work_key] = rec_t
        seen_body_keys[body_key] = rec_t
        kept_supp.append((cid, ctype, tok_set, raw_c, c))
        kept.append(c)
    return kept, dropped, dropped_by_winner


def clear_in_memory_cache() -> None:
    _IN_MEM_CACHE.clear()
