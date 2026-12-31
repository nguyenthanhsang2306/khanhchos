"""Topic matching, primary/safety predicates, and evidence locator parsers for _evidence."""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence_identity as _evid  # noqa: E402

_SECTION_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:section|sec\.?|chapter|ch\.?|slide)\s+([A-Za-z0-9_.-]*[A-Za-z0-9_-])",
    re.I,
)


def _norm_topic(value: str) -> str:
    return re.sub(r"\s+", " ", C.fold_vietnamese(str(value or ""))).strip()


def topic_matches_text(topic: str, text: str) -> bool:
    """Return True when normalized topic appears as a token-bounded phrase inside text."""
    t = _norm_topic(topic)
    h = _norm_topic(text)
    if not t or not h:
        return False
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", h))


def _topic_overlaps(topic: str, candidates: set[str]) -> bool:
    t = _norm_topic(topic)
    if not t or not candidates:
        return False
    for c in candidates:
        cn = _norm_topic(c)
        if not cn:
            continue
        if t == cn or topic_matches_text(t, cn) or (len(cn) >= 3 and topic_matches_text(cn, t)):
            return True
    return False


def _topic_overlaps_any(topics: set[str], candidates: set[str]) -> bool:
    return any(_topic_overlaps(t, candidates) for t in topics)


def normalize_topic_aliases(raw: Any) -> dict[str, list[str]]:
    """Validate and normalize an explicit topic alias mapping {canonical_topic: [alias, ...]}."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("topic_aliases must be a JSON object mapping canonical topic to alias list")
    merged: dict[str, list[str]] = {}
    norm_to_key: dict[str, str] = {}
    seen_per_key: dict[str, set[str]] = {}
    for k, vals in raw.items():
        if not isinstance(k, str) or not k.strip():
            raise ValueError(f"topic_aliases key {k!r} must be a non-empty string")
        kn = _norm_topic(k)
        if not kn:
            raise ValueError(f"topic_aliases key {k!r} normalizes to empty topic")
        if not isinstance(vals, (list, tuple)):
            raise ValueError(f"topic_aliases[{k!r}] must be a list of alias strings")
        canon_k = norm_to_key.setdefault(kn, k.strip())
        bucket = merged.setdefault(canon_k, [])
        seen = seen_per_key.setdefault(kn, set())
        for v in vals:
            if not isinstance(v, str):
                raise ValueError(f"topic_aliases[{k!r}] contains non-string alias {v!r}")
            vs = v.strip()
            vn = _norm_topic(vs)
            if not vs or not vn or vn == kn or vn in seen:
                continue
            seen.add(vn)
            bucket.append(vs)
    return {k: v for k, v in merged.items() if v}


def validate_topic_aliases_for_required_topics(
    required_topics: list[str],
    topic_aliases: dict[str, list[str]] | None,
) -> list[str]:
    """Reject aliases that collapse two distinct required topics into each other."""
    norm_aliases = normalize_topic_aliases(topic_aliases)
    req_norms = {_norm_topic(t) for t in required_topics if _norm_topic(t)}
    errors: list[str] = []
    for k, aliases in norm_aliases.items():
        kn = _norm_topic(k)
        for a in aliases:
            an = _norm_topic(a)
            if an in req_norms and an != kn:
                errors.append(f"topic_aliases collision: alias {a!r} for {k!r} matches distinct required topic")
    return errors


def required_topic_identities(required_topic: str, topic_aliases: dict[str, list[str]] | None = None) -> set[str]:
    """Return normalized canonical identity and explicitly defined aliases for a required topic."""
    req_norm = _norm_topic(required_topic)
    if not req_norm:
        return set()
    idents = {req_norm}
    for k, vals in (topic_aliases or {}).items():
        if _norm_topic(k) == req_norm:
            for v in vals:
                vn = _norm_topic(v)
                if vn:
                    idents.add(vn)
    return idents


def explicit_topic_list_matches(
    required_topic: str,
    declared_topics: list[str] | tuple[str, ...],
    topic_aliases: dict[str, list[str]] | None = None,
) -> bool:
    """Match required_topic against an explicit topic list by normalized identity or defined alias only."""
    idents = required_topic_identities(required_topic, topic_aliases)
    if not idents:
        return False
    return any(_norm_topic(t) in idents for t in declared_topics if str(t or "").strip())


def claim_text_matches_topic_one_way(
    required_topic: str,
    claim_text: str,
    topic_aliases: dict[str, list[str]] | None = None,
) -> bool:
    """Infer topic coverage from claim_text strictly one-way (required topic/alias inside claim text)."""
    idents = required_topic_identities(required_topic, topic_aliases)
    txt = str(claim_text or "").strip()
    if not idents or not txt:
        return False
    return any(topic_matches_text(ident, txt) for ident in idents)


def is_valid_primary_source(src: dict[str, Any]) -> bool:
    """Return True iff src is genuinely PRIMARY_USER_MATERIAL (local or explicitly user-designated external, non-AI)."""
    if str(src.get("source_role") or "") != "PRIMARY_USER_MATERIAL":
        return False
    if str(src.get("source_origin") or "") == "AI_GENERATED_ARTIFACT" or src.get("generated_by_ai") is True:
        return False
    if str(src.get("source_origin") or "") == "LOCAL_USER_PROVIDED":
        lpath = str(src.get("local_path") or "").strip()
        if not lpath or C.is_external_cache_path(lpath):
            return False
        if str(src.get("downloaded_from_url") or "").strip():
            return False
        if str(src.get("verification_status") or "") == "ONLINE_VERIFIED":
            return False
        return True
    return src.get("user_designated_primary") is True


def is_safety_override_source(src: dict[str, Any]) -> bool:
    """Honor either validated safety flag, including when only one is true."""
    if src.get("safety_critical") is True or src.get("conflict_status") == "SAFETY_OVERRIDE_REQUIRED":
        return True
    cd = src.get("conflict_details")
    return isinstance(cd, dict) and (cd.get("safety_critical") is True)


def _load_plan_state_optional(kb_dir: Path | None) -> dict[str, Any] | None:
    if kb_dir is None:
        return None
    rp = kb_dir / "research-state.json"
    if not os.path.lexists(rp) or C.is_reparse_point(rp) or not rp.is_file():
        return None
    try:
        data = json.loads(rp.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _normalize_page_spec_separators(spec: str) -> str:
    norm = unicodedata.normalize("NFC", spec).strip()
    norm = _evid._NON_PAGE_LOCATOR_BOUNDARY_RE.split(norm, maxsplit=1)[0]
    norm = norm.split("(", 1)[0].strip().rstrip(".,;")
    norm = re.sub(r"(?i)(?:^|\b)(?:đến|den|tới|toi|to)(?:\b|$)", "-", norm)
    norm = norm.replace("–", "-").replace("—", "-")
    norm = re.sub(r"(?i)(?:^|\b)(?:và|va|and)(?:\b|$)", ",", norm)
    norm = norm.replace("&", ",")
    norm = re.sub(r"\s*-\s*", "-", norm)
    return norm.strip()


def _parse_page_locators_from_text(text: str) -> tuple[list[int], list[str]]:
    norm = unicodedata.normalize("NFC", text)
    pages: list[int] = []
    errs: list[str] = []
    for m in _evid._PAGE_INTENT_PREFIX_RE.finditer(norm):
        raw_spec = (m.group("spec") or "").strip()
        spec = _normalize_page_spec_separators(raw_spec)
        if not spec:
            errs.append(f"unparseable empty page locator near {m.group(0).strip()!r}")
            continue
        pgs, p_errs = _parse_int_pages(spec)
        pages.extend(pgs)
        errs.extend(p_errs)
    return pages, errs


def _parse_int_pages(val: Any) -> tuple[list[int], list[str]]:
    pages: list[int] = []
    errs: list[str] = []
    if val is None or isinstance(val, bool):
        return pages, errs
    if isinstance(val, int):
        if val <= 0:
            errs.append(f"non-positive page number {val}")
        else:
            pages.append(val)
        return pages, errs
    if isinstance(val, list):
        for item in val:
            sp, se = _parse_int_pages(item)
            pages.extend(sp)
            errs.extend(se)
        return pages, errs
    if isinstance(val, str):
        parts = val.split(",")
        if not any(p.strip() for p in parts):
            errs.append("empty page reference")
            return pages, errs
        for part in parts:
            s = part.strip()
            if not s:
                continue
            if re.match(r"^-?\d+$", s):
                n = int(s)
                if n <= 0:
                    errs.append(f"non-positive page number {n}")
                else:
                    pages.append(n)
            elif re.match(r"^-?\d+\s*[-–]\s*-?\d+$", s):
                a_s, b_s = re.split(r"\s*[-–]\s*", s, maxsplit=1)
                a, b = int(a_s), int(b_s)
                if a <= 0 or b < a:
                    errs.append(f"invalid page range '{s}'")
                elif b - a > 2000:
                    errs.append(f"unreasonably large page range '{s}'")
                else:
                    pages.extend(range(a, b + 1))
            else:
                errs.append(f"unparseable page reference '{s}'")
        return pages, errs
    return pages, [f"unsupported page field type {type(val).__name__}"]


def _norm_section_label(val: str) -> str:
    s = C.fold_vietnamese(str(val or "")).strip().rstrip(".,;:")
    s = re.sub(r"^(?:section|sec\.?|chapter|ch\.?|slide)\s+", "", s).strip().rstrip(".,;:")
    return re.sub(r"\s+", " ", s)


def _section_matches_read(ref: str, sections_read: list[str]) -> bool:
    nr = _norm_section_label(ref)
    if not nr:
        return True
    for sr in sections_read:
        ns = _norm_section_label(sr)
        if not ns:
            continue
        if nr == ns:
            return True
        if re.search(rf"(?<![a-z0-9_.-]){re.escape(nr)}(?![a-z0-9_.-])", ns):
            return True
    return False


def _validate_evidence_location(loc: Any, src: dict[str, Any]) -> list[str]:
    """Validate claim locator strictly: reject null/placeholder/unparseable/out-of-range/unread pages & sections (R2-09, Finding 02, R1-16)."""
    errs: list[str] = []
    referenced_pages: list[int] = []
    referenced_sections: list[str] = []
    has_structured_page = False
    if loc is None or isinstance(loc, bool):
        return ["missing or null evidence location"]
    if isinstance(loc, str):
        s = loc.strip()
        if s.lower() in _evid._PLACEHOLDER_LOCATORS:
            return [f"missing/placeholder evidence location {loc!r}"]
        pgs, p_errs = _parse_page_locators_from_text(s)
        errs.extend(p_errs)
        referenced_pages.extend(pgs)
        if not _evid.is_paginated_source(src):
            for sm in _SECTION_REF_RE.finditer(s):
                referenced_sections.append(sm.group(0).strip())
    elif isinstance(loc, dict):
        meaningful = 0
        for k, v in loc.items():
            kl = str(k).strip().lower()
            if v is None or isinstance(v, bool):
                continue
            if kl in ("page", "pages", "trang"):
                if isinstance(v, str):
                    nf = unicodedata.normalize("NFC", v)
                    if _evid._PAGE_INTENT_PREFIX_RE.search(nf):
                        pgs, p_errs = _parse_page_locators_from_text(nf)
                    else:
                        pgs, p_errs = _parse_int_pages(_normalize_page_spec_separators(nf))
                else:
                    pgs, p_errs = _parse_int_pages(v)
                errs.extend(p_errs)
                if pgs:
                    referenced_pages.extend(pgs)
                    has_structured_page = True
                    meaningful += 1
            elif kl in _evid._LOCATOR_KEYS:
                if isinstance(v, (list, dict, tuple, set)):
                    if not v:
                        errs.append(f"empty container in structured location key '{kl}'")
                    elif isinstance(v, (list, tuple, set)) and any(x is not None and str(x).strip().lower() not in _evid._PLACEHOLDER_LOCATORS for x in v):
                        meaningful += 1
                        if kl in ("section", "chapter", "slide"):
                            referenced_sections.extend(str(x).strip() for x in v if x is not None and str(x).strip())
                    else:
                        errs.append(f"structured location container '{kl}' lacks non-empty values")
                else:
                    sv = str(v).strip()
                    if sv.lower() not in _evid._PLACEHOLDER_LOCATORS:
                        meaningful += 1
                        if kl in ("section", "chapter", "slide"):
                            referenced_sections.append(sv)
                    else:
                        errs.append(f"placeholder value in structured location key '{kl}'")
        if meaningful == 0 and not errs:
            errs.append("structured location missing non-empty locator field")
    else:
        return [f"unsupported location type {type(loc).__name__}"]

    total_p = src.get("total_pages")
    pages_r = src.get("pages_read") or []
    pages_r_set = {p for p in pages_r if type(p) is int}
    if referenced_pages:
        if type(total_p) is int and total_p > 0:
            over = [p for p in referenced_pages if p > total_p]
            if over:
                errs.append(f"location page {over[0]} exceeds total_pages={total_p}")
        if pages_r_set:
            unread = [p for p in referenced_pages if p not in pages_r_set]
            if unread:
                errs.append(f"location page {unread[0]} not present in source pages_read")
        elif (type(total_p) is int and total_p > 0) or _evid.is_paginated_source(src):
            errs.append(f"location cites page {referenced_pages[0]} while source pages_read is empty")
    if referenced_sections and (not _evid.is_paginated_source(src) or not has_structured_page):
        est = str(src.get("extraction_status") or "")
        mst = str(src.get("machine_extraction_status") or "")
        secs_read = [str(x).strip() for x in (src.get("sections_read") or []) if str(x).strip()]
        if est == "READ_PARTIAL" or mst == "READ_PARTIAL":
            if not secs_read:
                errs.append(f"location section '{referenced_sections[0]}' cited while READ_PARTIAL source sections_read is empty")
            else:
                for sref in referenced_sections:
                    if not _section_matches_read(sref, secs_read):
                        errs.append(f"location section '{sref}' not present in source sections_read")
    return errs


def _normalize_rq_keys(raw_rq: str) -> list[str]:
    s = str(raw_rq or "").strip()
    if not s:
        return []
    keys: list[str] = []
    m = _evid._RQ_ID_PREFIX_RE.match(s)
    if m:
        keys.append(re.sub(r"[-_]", "", m.group(1)).upper())
    full = re.sub(r"\s+", " ", C.fold_vietnamese(s)).strip()
    if full and full not in keys:
        keys.append(full)
    return keys


def _canonical_location_key(loc: Any) -> str:
    if isinstance(loc, dict):
        return json.dumps(loc, sort_keys=True, ensure_ascii=False)
    return re.sub(r"\s+", " ", C.fold_vietnamese(str(loc or ""))).strip()
