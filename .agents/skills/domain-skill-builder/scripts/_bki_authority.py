"""Authority resolution, citation scanning, chunk classification, posture, and intent detection for build_knowledge_index."""
from __future__ import annotations

from contextvars import ContextVar
import functools
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402

_ACTIVE_BKI_FACADE_NS: ContextVar[dict[str, Any] | None] = ContextVar("_bki_active_facade_ns", default=None)


def _bind_facade(fn: Any, facade_ns: dict[str, Any]) -> Any:
    @functools.wraps(fn)
    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        tok = _ACTIVE_BKI_FACADE_NS.set(facade_ns)
        try:
            return fn(*args, **kwargs)
        finally:
            _ACTIVE_BKI_FACADE_NS.reset(tok)

    return _wrapped


def _bki_hook(name: str, default: Any) -> Any:
    ns = _ACTIVE_BKI_FACADE_NS.get()
    if ns is not None:
        return ns.get(name, default)
    mod = sys.modules.get("build_knowledge_index")
    if mod is not None and hasattr(mod, name):
        return getattr(mod, name)
    return default

INDEX_SCHEMA_VERSION = "2.2.0"

SEARCH_SCOPES: tuple[str, ...] = ("local_first", "local_only", "supplementary_only", "all")

_ROLE_PRIVILEGE: dict[str, int] = {
    "PRIMARY_USER_MATERIAL": 5,
    "MIXED_PRIMARY_AND_SUPPLEMENTARY": 4,
    "SUPPLEMENTARY_OFFICIAL": 3,
    "SUPPLEMENTARY_ACADEMIC": 2,
    "SUPPLEMENTARY_COMMUNITY": 1,
    "UNVERIFIED": 0,
}

_ROLE_BONUS: dict[str, int] = {
    "PRIMARY_USER_MATERIAL": 45,
    "MIXED_PRIMARY_AND_SUPPLEMENTARY": 35,
    "SUPPLEMENTARY_OFFICIAL": 18,
    "SUPPLEMENTARY_ACADEMIC": 12,
    "SUPPLEMENTARY_COMMUNITY": 0,
    "UNVERIFIED": -25,
}

_CONFLICT_SEVERITY: dict[str, int] = {
    "NONE": 0,
    "UNRESOLVED_DISPUTE": 1,
    "VERSION_OR_SCOPE_DIFF": 2,
    "NOTATION_OR_CONVENTION_DIFF": 3,
    "FACTUAL_CONTRADICTION": 4,
    "SAFETY_OVERRIDE_REQUIRED": 5,
}

CHUNK_TYPES: tuple[str, ...] = (
    "concept",
    "definition",
    "formula",
    "derivation",
    "algorithm",
    "implementation",
    "example",
    "troubleshooting",
    "limitation",
    "source_metadata",
    "citation",
    "project_state",
)

QUERY_INTENTS: tuple[str, ...] = (
    "CONCEPT_QUERY",
    "IMPLEMENTATION_QUERY",
    "FORMULA_QUERY",
    "TROUBLESHOOTING_QUERY",
    "CITATION_QUERY",
    "SOURCE_LOOKUP",
    "PROJECT_QUERY",
)

_CHUNK_PRIORITY_BY_INTENT: dict[str, dict[str, int]] = {
    "CONCEPT_QUERY": {
        "concept": 100, "definition": 95, "algorithm": 90, "formula": 80, "derivation": 75,
        "example": 75, "implementation": 70, "troubleshooting": 65, "limitation": 60,
        "project_state": 25, "citation": -80, "source_metadata": -100,
    },
    "IMPLEMENTATION_QUERY": {
        "implementation": 100, "algorithm": 85, "example": 75, "troubleshooting": 70,
        "concept": 55, "definition": 50, "limitation": 45, "formula": 40, "derivation": 30,
        "project_state": 20, "citation": -80, "source_metadata": -100,
    },
    "FORMULA_QUERY": {
        "formula": 100, "derivation": 95, "definition": 80, "algorithm": 70, "concept": 60,
        "example": 55, "limitation": 45, "implementation": 40, "troubleshooting": 25,
        "project_state": 15, "citation": -80, "source_metadata": -100,
    },
    "TROUBLESHOOTING_QUERY": {
        "troubleshooting": 100, "limitation": 85, "implementation": 70, "example": 55,
        "concept": 45, "definition": 35, "algorithm": 30, "formula": 25, "derivation": 20,
        "project_state": 15, "citation": -80, "source_metadata": -100,
    },
    "CITATION_QUERY": {
        "source_metadata": 100, "citation": 95, "project_state": 20,
    },
    "SOURCE_LOOKUP": {
        "source_metadata": 100, "citation": 95, "project_state": 20,
    },
    "PROJECT_QUERY": {
        "project_state": 100, "concept": 50, "limitation": 45, "source_metadata": -40, "citation": -40,
    },
}

_POSTURE_BONUS: dict[str, int] = {
    "VERIFIED_ELIGIBLE": 30,
    "LOCAL_NOTE": 15,
    "PARTIALLY_ELIGIBLE": 10,
    "METADATA": 0,
    "HISTORICAL_ONLY": -10,
    "CONFLICTING": -15,
    "STALE": -30,
    "UNVERIFIED": -50,
}

_HEADING_SPLIT_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_SOURCE_ID_FIND_RE = re.compile(r"(?<![A-Za-z0-9_-])([A-Z]{2,8}[-_][A-Z0-9][A-Z0-9_-]{0,24})(?![A-Za-z0-9_-])")
_CHUNK_TYPE_DIRECTIVE_RE = re.compile(r"<!--\s*chunk_type:\s*([a-z_]+)\s*-->", re.I)
_SOURCE_ROLE_DIRECTIVE_RE = re.compile(r"<!--\s*source_role:\s*([A-Z_]+)\s*-->", re.I)
_CONFLICT_STATUS_DIRECTIVE_RE = re.compile(r"<!--\s*conflict_status:\s*([A-Z_]+)\s*-->", re.I)
_IDENT_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+(?:[-+:_/.][A-Za-z0-9_]+)+|[A-Za-z]+\+{2}|[A-Za-z]+#")
_USER_NOTES_RE = re.compile(r"(<!-- USER-NOTES:START -->[\s\S]*?<!-- USER-NOTES:END -->)")
_DOMAIN_MAPS_RE = re.compile(r"(<!-- DOMAIN-MAPS:START -->[\s\S]*?<!-- DOMAIN-MAPS:END -->)")
_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_SKIP_MD_NAMES = frozenset({"index.md"})
_DOI_IN_TEXT_RE = re.compile(r"\b10\.\d{4,9}/[^\s,;\"'<>()]+", re.I)
_URL_IN_TEXT_RE = re.compile(r"https?://[^\s,;\"'<>()]+", re.I)
_FENCED_BLOCK_STRIP_RE = re.compile(r"(?m)^ {0,3}(`{3,}|~{3,})[^\n]*\n[\s\S]*?^ {0,3}\1[ \t]*$", re.M)
_PLACEHOLDER_STRIP_RE = re.compile(r"<[A-Za-z0-9_ -]{2,40}>|\{\{[^}]+\}\}")
_EXAMPLE_ID_STRIP_RE = re.compile(
    r"(?i)(?:\b(?:e\.g\.|for\s+example)\s*[:=,]?\s*(?:[`'\"]\s*)?|\b(?:example|sample)\s*[:=]\s*(?:[`'\"(\[]\s*)?)[A-Z]{2,8}[-_][A-Z0-9][A-Z0-9_-]{0,24}\b"
)
_UNKNOWN_CITE_ID_RE = re.compile(
    r"(?<![A-Za-z0-9_-])("
    r"(?:SRC|EXT|REF|DOC|PAPER|BOOK|DUP|SUP|URL|WEB|SLIDE|LEC|TRM|DS)[-_][A-Z0-9][A-Z0-9_-]{0,24}"
    r")(?![A-Za-z0-9_-])"
)
_SUPP_PREFIX_RE = re.compile(r"^(?:EXT|SUP|DUP|WEB|URL|REF|PAPER|BOOK)[-_]", re.I)
_HTML_COMMENT_STRIP_RE = re.compile(r"<!--[\s\S]*?-->")


def _strip_non_citation_markdown(text: str) -> str:
    """Strip HTML comments, fenced blocks, inline code, placeholders, and explicit examples before citation scanning."""
    out = _HTML_COMMENT_STRIP_RE.sub(" ", text)
    out = _FENCED_BLOCK_STRIP_RE.sub(" ", out)
    out = C.strip_inline_code_preserving_source_ids(out)
    out = _PLACEHOLDER_STRIP_RE.sub(" ", out)
    return _EXAMPLE_ID_STRIP_RE.sub(" ", out)


def _extract_unknown_citation_ids(text: str, valid_ids: set[str] | None = None) -> list[str]:
    clean = _strip_non_citation_markdown(text)
    found = set(_UNKNOWN_CITE_ID_RE.findall(clean))
    if valid_ids:
        found -= valid_ids
    return sorted(found)


def _parse_semver(ver: str) -> tuple[int, int, int]:
    parts = re.findall(r"\d+", str(ver or ""))
    nums = [int(x) for x in parts[:3]]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def fts5_available() -> bool:
    conn = None
    try:
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE VIRTUAL TABLE _probe USING fts5(x, tokenize='unicode61')")
        conn.execute("INSERT INTO _probe(x) VALUES ('ok')")
        return True
    except sqlite3.Error:
        return False
    finally:
        if conn is not None:
            conn.close()


def _extract_tags(text: str) -> list[str]:
    found: list[str] = []
    for tag in (*C.EPISTEMIC_TAGS, *C.LOCAL_FIRST_DISTINCTION_TAGS):
        if tag in text and tag not in found:
            found.append(tag)
    return found


def _extract_source_link_ids(
    src: dict[str, Any],
    *,
    fields: tuple[str, ...] = ("primary_source_ids", "conflict_with"),
    valid_ids: set[str] | None = None,
) -> list[str]:
    """Extract deduplicated, sorted source link IDs from schema fields, dropping empty/self/missing IDs."""
    self_id = str(src.get("source_id") or "").strip()
    out: set[str] = set()
    for field in fields:
        vals = src.get(field)
        if not isinstance(vals, (list, tuple)):
            continue
        for raw in vals:
            if not isinstance(raw, str):
                continue
            tid = raw.strip()
            if not tid or tid == self_id:
                continue
            if valid_ids is not None and tid not in valid_ids:
                continue
            out.add(tid)
    return sorted(out)


def _is_source_safety_active(src: dict[str, Any]) -> bool:
    """Return True when source currently enforces SAFETY_OVERRIDE_REQUIRED or SAFETY_CONSTRAINT conflict."""
    cs = str(src.get("conflict_status") or "NONE")
    return E.is_safety_override_source(src) or (
        str(src.get("authority_scope") or "") == "SAFETY_CONSTRAINT" and cs != "NONE"
    )


def _is_source_safety_or_conflict(src: dict[str, Any]) -> bool:
    """Return True when source carries any active conflict or safety constraint."""
    return (
        _is_source_safety_active(src)
        or str(src.get("conflict_status") or "NONE") != "NONE"
        or str(src.get("verification_status") or "") == "CONFLICTING"
    )


def _expand_related_safety_source_ids(
    seed_sids: set[str],
    sources_by_id: dict[str, dict[str, Any]],
) -> set[str]:
    """Cycle-safe traversal of conflict_with and safety-active links without leaking across benign hubs."""
    if not seed_sids or not sources_by_id:
        return set(seed_sids)
    valid_ids = set(sources_by_id.keys())
    conflict_adj: dict[str, set[str]] = {}
    for sid, src in sources_by_id.items():
        for tid in _extract_source_link_ids(src, fields=("conflict_with",), valid_ids=valid_ids):
            conflict_adj.setdefault(sid, set()).add(tid)
            conflict_adj.setdefault(tid, set()).add(sid)

    related: set[str] = set()
    frontier: list[str] = []
    for seed in seed_sids:
        s_clean = str(seed or "").strip()
        if not s_clean:
            continue
        related.add(s_clean)
        if s_clean in valid_ids and s_clean not in frontier:
            frontier.append(s_clean)

    # Include 1-hop safety/conflict links via primary_source_ids / supplementary_source_ids
    # only when the linking/linked endpoint actually has an active safety/conflict condition.
    seed_extras: list[str] = []
    for seed in frontier:
        seed_src = sources_by_id[seed]
        seed_active = _is_source_safety_or_conflict(seed_src)
        for tid in _extract_source_link_ids(
            seed_src, fields=("primary_source_ids", "supplementary_source_ids"), valid_ids=valid_ids
        ):
            if seed_active or _is_source_safety_or_conflict(sources_by_id[tid]):
                if tid not in related:
                    related.add(tid)
                    seed_extras.append(tid)
        for cand_id, cand_src in sources_by_id.items():
            if cand_id == seed or cand_id in related:
                continue
            cand_links = _extract_source_link_ids(
                cand_src, fields=("primary_source_ids", "supplementary_source_ids"), valid_ids=valid_ids
            )
            if seed in cand_links and _is_source_safety_or_conflict(cand_src):
                related.add(cand_id)
                seed_extras.append(cand_id)
    frontier.extend(seed_extras)

    # Bounded BFS strictly along conflict_with edges, stopping at benign NONE nodes unless they are direct seeds.
    seed_set = set(frontier)
    visited = set(frontier)
    queue = list(frontier)
    while queue:
        cur = queue.pop(0)
        related.add(cur)
        if cur not in seed_set and cur in valid_ids and not _is_source_safety_or_conflict(sources_by_id[cur]):
            continue
        for nxt in sorted(conflict_adj.get(cur, ())):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return related


def _resolve_chunk_authority(
    rel_path: str,
    body: str,
    sids: list[str],
    posture: str,
    reg_res: dict[str, Any] | None,
    *,
    explicit_role: str | None = None,
    explicit_conflict: str | None = None,
    extra_warnings: list[str] | None = None,
    unknown_cites: list[str] | None = None,
) -> dict[str, Any]:
    src_map = reg_res.get("sources_by_id", {}) if reg_res else {}
    work_map = reg_res.get("work_groups", {}).get("source_to_work", {}) if reg_res else {}
    cited_srcs = [src_map[sid] for sid in sids if sid in src_map]

    pri_ids: list[str] = []
    linked_pri_ids: list[str] = []
    sup_ids: list[str] = []
    origins: list[str] = []
    cited_roles: list[str] = []
    has_unverified_cited = bool(unknown_cites)
    canon_works: list[str] = []
    has_safety = "[SAFETY WARNING]" in body

    best_conflict = "UNRESOLVED_DISPUTE" if (rel_path.lower() == "conflicts.md" or "[CONFLICT]" in body) else "NONE"
    if explicit_conflict and explicit_conflict in C.CONFLICT_STATUSES:
        if _CONFLICT_SEVERITY.get(explicit_conflict, 0) > _CONFLICT_SEVERITY.get(best_conflict, 0):
            best_conflict = explicit_conflict

    for sid in sids:
        w = work_map.get(sid, sid)
        if w not in canon_works:
            canon_works.append(w)

    for s in cited_srcs:
        sid = str(s.get("source_id") or "")
        sr = str(s.get("source_role") or "")
        so = str(s.get("source_origin") or "")
        cs = str(s.get("conflict_status") or "NONE")
        asc = str(s.get("authority_scope") or "")
        if so and so not in origins:
            origins.append(so)
        if E.is_valid_primary_source(s):
            cited_roles.append("PRIMARY_USER_MATERIAL")
            if sid not in pri_ids:
                pri_ids.append(sid)
        elif sr.startswith("SUPPLEMENTARY_"):
            cited_roles.append(sr)
            if sid not in sup_ids:
                sup_ids.append(sid)
            valid_src_ids = set(src_map.keys()) if src_map else None
            explicit_pri = set(_extract_source_link_ids(s, fields=("primary_source_ids",), valid_ids=None))
            for psid in _extract_source_link_ids(s, fields=("primary_source_ids", "conflict_with"), valid_ids=valid_src_ids):
                target = src_map.get(psid)
                if psid in explicit_pri or (target and E.is_valid_primary_source(target)):
                    if psid not in linked_pri_ids:
                        linked_pri_ids.append(psid)
            if valid_src_ids is None:
                for psid in sorted(explicit_pri):
                    if psid != sid and psid not in linked_pri_ids:
                        linked_pri_ids.append(psid)
        else:
            cited_roles.append("UNVERIFIED")
            has_unverified_cited = True
        if _CONFLICT_SEVERITY.get(cs, 0) > _CONFLICT_SEVERITY.get(best_conflict, 0):
            best_conflict = cs
        if E.is_safety_override_source(s) or (asc == "SAFETY_CONSTRAINT" and cs != "NONE"):
            has_safety = True

    clean_body = _strip_non_citation_markdown(body)
    has_supp_tag = "[SUPPLEMENTARY]" in clean_body
    has_pri_tag = "[PRIMARY MATERIAL]" in clean_body
    has_unv_tag = "[UNVERIFIED]" in clean_body
    has_supp_unknown = any(_SUPP_PREFIX_RE.match(u) for u in (unknown_cites or []))

    if "PRIMARY_USER_MATERIAL" in cited_roles and (any(r.startswith("SUPPLEMENTARY_") for r in cited_roles) or has_unverified_cited or has_supp_tag):
        derived_role = "MIXED_PRIMARY_AND_SUPPLEMENTARY"
    elif "PRIMARY_USER_MATERIAL" in cited_roles:
        derived_role = "PRIMARY_USER_MATERIAL"
    elif "SUPPLEMENTARY_OFFICIAL" in cited_roles:
        derived_role = "SUPPLEMENTARY_OFFICIAL"
    elif "SUPPLEMENTARY_ACADEMIC" in cited_roles:
        derived_role = "SUPPLEMENTARY_ACADEMIC"
    elif "SUPPLEMENTARY_COMMUNITY" in cited_roles:
        derived_role = "SUPPLEMENTARY_COMMUNITY"
    elif reg_res is None:
        if has_pri_tag and (has_supp_tag or has_supp_unknown or has_unv_tag or (explicit_role and explicit_role.startswith("SUPPLEMENTARY_"))):
            derived_role = "MIXED_PRIMARY_AND_SUPPLEMENTARY"
        elif has_supp_tag or has_supp_unknown or (explicit_role and explicit_role.startswith("SUPPLEMENTARY_")):
            derived_role = explicit_role if (explicit_role and explicit_role.startswith("SUPPLEMENTARY_")) else "SUPPLEMENTARY_OFFICIAL"
        elif has_unv_tag or unknown_cites or (explicit_role == "UNVERIFIED"):
            derived_role = "UNVERIFIED"
        elif posture == "LOCAL_NOTE":
            derived_role = "PRIMARY_USER_MATERIAL"
        else:
            derived_role = "UNVERIFIED"
    else:
        derived_role = "UNVERIFIED"

    role_warnings: list[str] = list(extra_warnings or [])
    eff_role = derived_role
    if explicit_role and (explicit_role in C.SOURCE_ROLES or explicit_role == "MIXED_PRIMARY_AND_SUPPLEMENTARY"):
        if explicit_role != derived_role:
            if _ROLE_PRIVILEGE.get(explicit_role, 0) > _ROLE_PRIVILEGE.get(derived_role, 0):
                role_warnings.append(
                    f"{rel_path}: conflicting source_role directive '{explicit_role}' ignored; direct citation(s) {sids or ['none']} resolve to '{derived_role}'"
                )
                eff_role = derived_role
            else:
                role_warnings.append(
                    f"{rel_path}: source_role directive '{explicit_role}' downgrades direct citation role '{derived_role}'"
                )
                eff_role = explicit_role

    if has_pri_tag and not pri_ids and reg_res is not None:
        role_warnings.append(
            f"{rel_path}: [PRIMARY MATERIAL] tag lacks a valid primary citation (resolved role '{eff_role}')"
        )

    if origins:
        eff_origin = origins[0] if len(origins) == 1 else "MIXED"
    elif eff_role == "PRIMARY_USER_MATERIAL" and posture == "LOCAL_NOTE":
        eff_origin = "LOCAL_USER_PROVIDED"
    elif eff_role.startswith("SUPPLEMENTARY_"):
        eff_origin = "EXTERNAL_REMOTE"
    else:
        eff_origin = "UNKNOWN"

    return {
        "source_role": eff_role,
        "source_origin": eff_origin,
        "primary_source_ids": pri_ids,
        "linked_primary_source_ids": linked_pri_ids,
        "supplementary_source_ids": sup_ids,
        "conflict_status": best_conflict,
        "has_safety_warning": has_safety,
        "canonical_work_ids": canon_works,
        "role_directive_warning": "; ".join(role_warnings),
    }


def _extract_identifiers(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for m in _IDENT_TOKEN_RE.finditer(text):
        tok = m.group(0)
        low = tok.lower()
        if low not in seen:
            seen.add(low)
            found.append(tok)
    return found


def _extract_source_ids(text: str, valid_ids: set[str] | None = None) -> list[str]:
    clean = _strip_non_citation_markdown(text)
    if valid_ids:
        found = {
            sid
            for sid in valid_ids
            if re.search(rf"(?<![A-Za-z0-9_-]){re.escape(sid)}(?![A-Za-z0-9_-])", clean)
        }
        return sorted(found)
    return sorted(set(_SOURCE_ID_FIND_RE.findall(clean)))


def _classify_chunk_type(
    rel_path: str,
    title: str,
    body: str,
    *,
    default_chunk_type: str | None = None,
) -> tuple[str, bool]:
    m_dir = _CHUNK_TYPE_DIRECTIVE_RE.search(body)
    if m_dir:
        ct = m_dir.group(1).lower()
        if ct in CHUNK_TYPES:
            return ct, ct in ("source_metadata", "citation")

    rel_low = rel_path.lower()
    head_low = C.fold_vietnamese(title)
    if rel_low == "source-registry.json":
        return "source_metadata", True
    if default_chunk_type and default_chunk_type in CHUNK_TYPES:
        return default_chunk_type, default_chunk_type in ("source_metadata", "citation")
    if "project-state" in rel_low or "roadmap" in rel_low or any(k in head_low for k in ("project state", "trang thai du an", "roadmap")):
        return "project_state", False
    if rel_low == "common-errors.md" or any(k in head_low for k in ("troubleshoot", "error", "brownout", "overflow", "bug", "fix", "loi", "khac phuc", "bring-up", "bringup")):
        return "troubleshooting", False
    if rel_low == "formulas.md" or any(k in head_low for k in ("formula", "cong thuc", "equation", "phuong trinh")):
        return "formula", False
    if any(k in head_low for k in ("derivation", "chung minh", "bien doi")):
        return "derivation", False
    if rel_low == "glossary.md" or any(k in head_low for k in ("glossary", "definition", "dinh nghia", "thuat ngu")):
        return "definition", False
    if any(k in head_low for k in ("algorithm", "thuat toan", "pseudocode", "mechanism", "co che")):
        return "algorithm", False
    if rel_low == "conflicts.md" or any(k in head_low for k in ("limitation", "gioi han", "conflict", "mau thuan")):
        return "limitation", False
    if any(k in head_low for k in ("example", "worked", "vi du")):
        return "example", False
    if any(k in head_low for k in ("implementation", "driver", "dma", "api", "firmware", "trien khai", "cau hinh")):
        return "implementation", False
    if any(k in head_low for k in ("citation", "bibtex", "tai lieu tham khao")):
        return "citation", True
    return "concept", False


def _compute_chunk_posture(
    rel_path: str,
    chunk_type: str,
    is_meta: bool,
    body: str,
    source_ids: list[str],
    reg_res: dict[str, Any] | None,
    *,
    reg_present: bool = False,
    reg_valid: bool = True,
    claims_valid: bool | None = None,
) -> str:
    if is_meta or chunk_type in ("source_metadata", "citation"):
        return "METADATA"
    if "[UNVERIFIED]" in body and "[VERIFIED FACT]" not in body and "[DOCUMENTED REQUIREMENT]" not in body:
        return "UNVERIFIED"
    if rel_path.lower() == "conflicts.md":
        return "CONFLICTING"
    if reg_present and (reg_res is None or not reg_valid):
        return "UNVERIFIED"
    if reg_res is None:
        if "[VERIFIED FACT]" in body or "[DOCUMENTED REQUIREMENT]" in body:
            return "UNVERIFIED"
        return "LOCAL_NOTE"
    if not source_ids:
        return "UNVERIFIED"

    elig_map = reg_res.get("eligibility_by_id", {})
    src_map = reg_res.get("sources_by_id", {})
    has_substantive = False
    has_conflicting = False
    has_historical = False
    has_outdated = False
    has_partial = False
    has_ineligible = False
    for sid in source_ids:
        src = src_map.get(sid)
        elig = elig_map.get(sid)
        if not src or not elig:
            has_ineligible = True
            continue
        tier = str(elig.get("tier") or "")
        vstat = str(src.get("verification_status") or "")
        if vstat == "CONFLICTING" or tier == "CONFLICTING_DISPUTED":
            has_conflicting = True
        elif tier == "HISTORICAL_ONLY":
            has_historical = True
        elif vstat == "OUTDATED" or tier == "INELIGIBLE_OUTDATED":
            has_outdated = True
        elif elig.get("substantive_eligible"):
            has_substantive = True
        elif tier in ("ELIGIBLE_ABSTRACT_ONLY", "EXTRACTED_UNREVIEWED"):
            has_partial = True
        else:
            has_ineligible = True
    if has_conflicting:
        return "CONFLICTING"
    if has_historical and not has_substantive and not has_outdated and not has_ineligible and not has_partial:
        return "HISTORICAL_ONLY"
    if (has_outdated or has_historical) and not has_substantive:
        return "STALE"
    if has_substantive and (has_outdated or has_historical or has_partial or has_ineligible):
        return "PARTIALLY_ELIGIBLE"
    if has_substantive:
        return "PARTIALLY_ELIGIBLE" if claims_valid is False else "VERIFIED_ELIGIBLE"
    if has_partial:
        return "PARTIALLY_ELIGIBLE"
    return "UNVERIFIED"


def detect_query_intent(query: str) -> str:
    q_fold = C.fold_vietnamese(query)
    if re.search(r"\b(doi|arxiv|bibtex|citation|cite|trich dan|tai lieu tham khao)\b", q_fold):
        return "CITATION_QUERY"
    if re.search(r"\b(source lookup|tac gia|nguon nao|nguon cua|author|publisher|url)\b", q_fold):
        return "SOURCE_LOOKUP"
    if re.search(r"\b(formula|equation|derive|derivation|cong thuc|phuong trinh|chung minh)\b", q_fold):
        return "FORMULA_QUERY"
    if re.search(r"\b(error|bug|fail|failure|fault|brownout|overflow|ovf|troubleshoot|debug|vi sao|tai sao|loi|khac phuc|sua loi|crash)\b", q_fold):
        return "TROUBLESHOOTING_QUERY"
    if re.search(r"\b(implement|implementation|code|driver|api|config|sdkconfig|dma|psram|gpio|setup|trien khai|cau hinh)\b", q_fold):
        return "IMPLEMENTATION_QUERY"
    if re.search(r"\b(project state|roadmap|trang thai du an|tien do)\b", q_fold):
        return "PROJECT_QUERY"
    return "CONCEPT_QUERY"


_WARNING_BOUNDARY_RE = re.compile(
    r"\[(?:SUPPLEMENTARY|PRIMARY MATERIAL|DERIVED|PROJECT POLICY|ASSUMPTION|CONFLICT|UNVERIFIED|SAFETY WARNING)\]"
)


def _escape_like_pattern(sid: str) -> str:
    """Escape LIKE wildcards for parameterized SQLite queries cleanly across Python 3.10+."""
    esc = sid.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f'%"{esc}"%'


def _extract_explicit_safety_warnings(pool_item: dict[str, Any]) -> list[str]:
    """Return explicit inline [SAFETY WARNING] or SAFETY_OVERRIDE_REQUIRED spans without section fallback."""
    raw_body = str(pool_item.get("_body") or pool_item.get("body") or "")
    if not raw_body:
        return []
    found: list[str] = []
    for ln in raw_body.splitlines():
        pos = 0
        while pos < len(ln):
            idx = ln.find("[SAFETY WARNING]", pos)
            if idx == -1:
                break
            tail = ln[idx:]
            m_bound = _WARNING_BOUNDARY_RE.search(tail, len("[SAFETY WARNING]"))
            span = tail[: m_bound.start()] if m_bound else tail
            cleaned = " ".join(span.split())[:240].strip()
            if cleaned:
                found.append(cleaned)
            pos = (idx + m_bound.start()) if m_bound else len(ln)
    if found:
        return found
    m_ov = re.search(r"SAFETY_OVERRIDE_REQUIRED[^\r\n]*", raw_body)
    if m_ov and not pool_item.get("is_metadata_only"):
        tail_ov = m_ov.group(0)
        m_bound = _WARNING_BOUNDARY_RE.search(tail_ov)
        span_ov = tail_ov[: m_bound.start()] if m_bound else tail_ov
        cleaned_ov = " ".join(span_ov.split())[:240].strip()
        if cleaned_ov:
            return [cleaned_ov]
    return []


def _extract_safety_warnings(pool_item: dict[str, Any]) -> list[str]:
    """Extract explicit safety warnings or fall back to source/section summary (R2-04)."""
    explicit = _extract_explicit_safety_warnings(pool_item)
    if explicit:
        return explicit
    sids = [str(x) for x in (pool_item.get("source_ids") or []) if str(x)]
    section = str(pool_item.get("section_title") or "")
    sid_txt = ", ".join(sids) if sids else "unknown"
    return [f"SAFETY_OVERRIDE_REQUIRED ({sid_txt}): {section}"[:240]]


def _append_live_registry_safety_entries(
    *,
    safety_cited_ids: set[str],
    cited_ids: set[str],
    src_map: dict[str, dict[str, Any]],
    meta_cid_by_sid: dict[str, str],
    seen_conf: set[str],
    seen_safe: set[tuple[tuple[str, ...], str]],
    covered_conflict_sids: set[str],
    covered_safety_sids: set[str],
    active_conflicts: list[dict[str, Any]],
    safety_warnings: list[dict[str, Any]],
    format_warning_fn: Any,
) -> None:
    """Emit live registry safety warnings and conflicts for related sources lacking indexed chunks."""
    for sid in sorted(safety_cited_ids):
        src = src_map.get(sid)
        if not src:
            continue
        is_safe_src = _is_source_safety_active(src)
        cstat = str(src.get("conflict_status") or "NONE")
        is_conf_src = is_safe_src or cstat != "NONE" or str(src.get("verification_status") or "") == "CONFLICTING"
        target_cid = meta_cid_by_sid.get(sid) or f"live-registry:{sid}"
        if is_conf_src and sid in cited_ids and sid not in covered_conflict_sids and target_cid not in seen_conf:
            seen_conf.add(target_cid)
            covered_conflict_sids.add(sid)
            active_conflicts.append(
                {
                    "chunk_id": target_cid,
                    "rel_path": "source-registry.json",
                    "section_title": f"Source {sid}",
                    "conflict_status": cstat if cstat != "NONE" else "SAFETY_OVERRIDE_REQUIRED",
                    "source_ids": [sid],
                }
            )
        if is_safe_src and sid not in covered_safety_sids:
            w_txt = format_warning_fn(sid, src)
            w_key = ((sid,), " ".join(w_txt.lower().split()))
            if w_key not in seen_safe:
                seen_safe.add(w_key)
                covered_safety_sids.add(sid)
                safety_warnings.append(
                    {
                        "chunk_id": target_cid,
                        "rel_path": "source-registry.json",
                        "section_title": f"Source {sid}",
                        "conflict_status": cstat if cstat != "NONE" else "SAFETY_OVERRIDE_REQUIRED",
                        "warning": w_txt,
                    }
                )
