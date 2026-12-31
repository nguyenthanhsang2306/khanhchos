"""Source work identity, deduplication, normalization, and eligibility checks for _evidence."""
from __future__ import annotations

from contextvars import ContextVar
import functools
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402

_ACTIVE_EV_FACADE_NS: ContextVar[dict[str, Any] | None] = ContextVar("_ev_active_facade_ns", default=None)


def _bind_facade(fn: Any, facade_ns: dict[str, Any]) -> Any:
    @functools.wraps(fn)
    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        tok = _ACTIVE_EV_FACADE_NS.set(facade_ns)
        try:
            return fn(*args, **kwargs)
        finally:
            _ACTIVE_EV_FACADE_NS.reset(tok)

    return _wrapped


def _ev_hook(name: str, default: Any) -> Any:
    ns = _ACTIVE_EV_FACADE_NS.get()
    if ns is not None:
        return ns.get(name, default)
    mod = sys.modules.get("_evidence")
    if mod is not None and hasattr(mod, name):
        return getattr(mod, name)
    return default

PLACEHOLDER_HOSTS: frozenset[str] = frozenset(
    {"example.com", "example.org", "example.net", "localhost", "127.0.0.1", "0.0.0.0", "::1"}
)
SOURCE_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,31}$")
CLAIM_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,31}$")
_PLACEHOLDER_DATES: frozenset[str] = frozenset({"", "yyyy-mm-dd", "0000-00-00", "1900-01-01", "tbd", "unknown", "n/a"})
_PLACEHOLDER_VERSIONS: frozenset[str] = frozenset({"", "tbd", "unknown", "n/a", "<version>"})
_DATE_ISO_RE = re.compile(r"^\d{4}(?:-\d{2}(?:-\d{2})?)?$")
_ARXIV_ID_RE = re.compile(r"(?:arxiv\.org/(?:abs|pdf)/|arxiv:)(\d{4}\.\d{4,5})(v\d+)?", re.I)
_HEX64_RE = re.compile(r"^[a-f0-9]{64}$")

REQUIRED_SOURCE_FIELDS: tuple[str, ...] = (
    "source_id",
    "title",
    "author",
    "publisher",
    "source_type",
    "url",
    "doi",
    "publication_date",
    "accessed_date",
    "version",
    "license",
    "relevant_topics",
    "verification_status",
    "evidence_location",
    "limitations",
)

CLAIM_CATEGORIES: tuple[str, ...] = (
    "BIBLIOGRAPHIC",
    "OVERVIEW",
    "METHOD_DETAIL",
    "FORMULA",
    "HYPERPARAMETER",
    "BENCHMARK_RESULT",
    "ABLATION",
    "IMPLEMENTATION_DETAIL",
    "HARDWARE_REQUIREMENT",
    "HISTORICAL_BACKGROUND",
    "DISPUTED_CONFLICT",
    "GENERAL_CONCEPT",
)

CLAIM_TYPES: tuple[str, ...] = (
    "VERIFIED_FACT",
    "DOCUMENTED_REQUIREMENT",
    "INFERENCE",
    "ASSUMPTION",
    "HYPOTHESIS",
    "DISPUTED_CONFLICT",
    "UNVERIFIED",
    "PROJECT_POLICY",
)
SUPPORTED_REGISTRY_SCHEMAS: frozenset[str] = frozenset({"1.0.0", "2.0.0"})
_UNPINNED_VERSIONS: frozenset[str] = frozenset({"", "main", "master", "latest", "head", "current", "rolling", "tbd", "unknown", "n/a", "<version>"})
_LOCATOR_KEYS: frozenset[str] = frozenset(
    {"section", "page", "pages", "trang", "line", "lines", "table", "figure", "equation", "symbol", "quote_anchor", "chapter", "commit", "file", "url_anchor", "slide", "cell"}
)
_PLACEHOLDER_LOCATORS: frozenset[str] = frozenset({"", "none", "null", "n/a", "na", "tbd", "unknown", "?", "-"})
_PAGE_INTENT_PREFIX_RE = re.compile(
    r"(?<![A-Za-z0-9_])"
    r"(?:"
    r"(?P<word>page\(s\)|pages|page|trang)(?:\s*[:=]\s*|\s+)"
    r"|(?P<dot>pp\.|pgs\.|pg\.|tr\.|p\.|p:)(?:\s+|(?=-?\d))"
    r"|(?P<bare>pp|pgs|pg|p)(?:\s*[:]\s*|\s+(?=-?\d+(?:\s*(?:[-–—]|đến|den|tới|toi|to|,|và|va|and|&)|\b(?![.\d]))))"
    r")"
    r"(?P<spec>[^;\n\]\)]*)",
    re.I,
)
_NON_PAGE_LOCATOR_BOUNDARY_RE = re.compile(
    r"\s*,\s*(?=(?:section|sec\.?|table|fig\.?|figure|equation|eq\.?|appendix|chapter|ch\.?|slide|line|lines|symbol|column|col\.?)\b)",
    re.I,
)
_RQ_ID_PREFIX_RE = re.compile(r"^\s*(RQ[-_]?\d+)\b", re.I)

SUPPORT_LEVELS: tuple[str, ...] = (
    "DIRECTLY_SUPPORTED",
    "PARTIALLY_SUPPORTED",
    "DERIVED",
    "INFERRED",
    "CONTRADICTED",
    "UNSUPPORTED",
    "UNVERIFIED",
)

SUBSTANTIVE_CLAIM_CATEGORIES: frozenset[str] = frozenset(
    {
        "METHOD_DETAIL",
        "FORMULA",
        "HYPERPARAMETER",
        "BENCHMARK_RESULT",
        "ABLATION",
        "IMPLEMENTATION_DETAIL",
        "HARDWARE_REQUIREMENT",
        "GENERAL_CONCEPT",
    }
)

HIGH_RIGOR_CATEGORIES: frozenset[str] = frozenset(
    {"HARDWARE_REQUIREMENT", "FORMULA", "HYPERPARAMETER", "BENCHMARK_RESULT", "ABLATION"}
)

MECHANICAL_CHECKS_SCOPE = (
    "Mechanical verification only: validates schema, file SHA-256 hashes, provenance syntax, "
    "extraction/review coverage, citation token existence, independent work deduplication, and eligibility matrix rules. "
    "Does NOT prove semantic entailment or scientific truth."
)
SEMANTIC_ENTAILMENT_NOTE = (
    "Semantic entailment (whether cited text actually supports the technical statement) requires "
    "agent/human review recorded in semantic_review_status and claims.json."
)


def normalize_url(url: str) -> str:
    s = url.strip()
    if not s:
        return ""
    try:
        p = urlparse(s)
        host = (p.hostname or "").lower()
        path = (p.path or "").rstrip("/")
        scheme = p.scheme.lower()
        return f"{scheme}://{host}{path}" + (f"?{p.query}" if p.query else "")
    except ValueError:
        return s.rstrip("/").lower()


def normalize_doi(doi: str) -> str:
    s = doi.strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.I)
    return s.lower()


def extract_arxiv_base_and_version(url: str, doi: str) -> tuple[str, str]:
    for cand in (url, doi):
        m = _ARXIV_ID_RE.search(cand or "")
        if m:
            return m.group(1), (m.group(2) or "").lower()
    m_doi = re.match(r"^10\.48550/arxiv\.(\d{4}\.\d{4,5})$", normalize_doi(doi or ""))
    if m_doi:
        return m_doi.group(1), ""
    return "", ""


def resolve_work_identity(src: dict[str, Any]) -> dict[str, Any]:
    """Extract canonical work & version identity keys for deduplicating mirrors/preprints."""
    url = str(src.get("url") or "").strip()
    doi = normalize_doi(str(src.get("doi") or ""))
    chash = str(src.get("content_hash") or "").strip().lower()
    canon_explicit = str(src.get("canonical_work_id") or "").strip()
    arxiv_base, arxiv_ver = extract_arxiv_base_and_version(url, doi)
    norm_url = normalize_url(url)

    keys: list[str] = []
    if canon_explicit:
        keys.append(f"work:{canon_explicit}")
    if arxiv_base:
        keys.append(f"arxiv:{arxiv_base}")
    if doi:
        keys.append(f"doi:{doi}")
    if norm_url:
        keys.append(f"url:{norm_url}")
    if _HEX64_RE.match(chash):
        keys.append(f"sha256:{chash}")
    if not keys:
        keys.append(f"source:{src.get('source_id', '')}")

    return {
        "source_id": str(src.get("source_id") or ""),
        "canonical_work_id": canon_explicit or (f"arxiv:{arxiv_base}" if arxiv_base else (f"doi:{doi}" if doi else keys[0])),
        "arxiv_base_id": arxiv_base,
        "arxiv_version": arxiv_ver or str(src.get("version") or "").strip(),
        "normalized_doi": doi,
        "normalized_url": norm_url,
        "content_hash": chash,
        "identity_keys": keys,
    }


def group_independent_works(sources: list[dict[str, Any]]) -> dict[str, Any]:
    """Union-find transitive deduplication of sources representing the same underlying work."""
    valid_sources = [s for s in sources if isinstance(s, dict) and isinstance(s.get("source_id"), str) and s.get("source_id")]
    n = len(valid_sources)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    key_owner: dict[str, int] = {}
    identities: list[dict[str, Any]] = []
    for idx, src in enumerate(valid_sources):
        ident = resolve_work_identity(src)
        identities.append(ident)
        for k in ident["identity_keys"]:
            if k in key_owner:
                union(idx, key_owner[k])
            else:
                key_owner[k] = idx

    groups: dict[int, list[dict[str, Any]]] = {}
    for idx in range(n):
        groups.setdefault(find(idx), []).append(identities[idx])

    source_to_work: dict[str, str] = {}
    work_to_sources: dict[str, list[str]] = {}
    for root_idx in sorted(groups):
        members = groups[root_idx]
        work_id = sorted(m["canonical_work_id"] for m in members)[0]
        sids = sorted(m["source_id"] for m in members)
        work_to_sources[work_id] = sids
        for sid in sids:
            source_to_work[sid] = work_id

    return {
        "source_to_work": source_to_work,
        "work_to_sources": work_to_sources,
        "independent_work_count": len(work_to_sources),
    }


def is_paginated_source(src: dict[str, Any]) -> bool:
    """Return True if a source represents a paginated document (e.g., PDF) rather than unpaginated code/HTML/Markdown."""
    tp = src.get("total_pages")
    if type(tp) is int:
        return True
    cov_u = str(src.get("coverage_unit") or "").strip().lower()
    if cov_u == "page":
        return True
    em = str(src.get("extraction_method") or "").strip().lower()
    if em.startswith("pymupdf") or "pdf" in em:
        return True
    lpath = str(src.get("local_path") or "").strip().lower()
    if lpath.endswith(".pdf"):
        return True
    url = str(src.get("url") or "").strip()
    if url:
        try:
            upath = (urlparse(url).path or "").lower()
            if upath.endswith(".pdf") or "/pdf/" in upath:
                return True
        except ValueError:
            pass
    if isinstance(src.get("pages_read"), list) and len(src["pages_read"]) > 0:
        return True
    return False


def _infer_source_origin(out: dict[str, Any]) -> str:
    if out.get("generated_by_ai") is True:
        return "AI_GENERATED_ARTIFACT"
    raw = str(out.get("source_origin") or "").strip()
    if raw:
        return raw
    user_des = out.get("user_designated_primary") is True
    lpath = str(out.get("local_path") or "").strip()
    url_s = str(out.get("url") or "").strip()
    doi_s = str(out.get("doi") or "").strip()
    dl_url = str(out.get("downloaded_from_url") or "").strip()
    if lpath:
        if C.is_external_cache_path(lpath) or url_s or doi_s or dl_url:
            return "USER_DESIGNATED_PRIMARY_EXTERNAL" if user_des else "EXTERNAL_DOWNLOADED_LOCAL"
        return "LOCAL_USER_PROVIDED"
    if user_des and (url_s or doi_s):
        return "USER_DESIGNATED_PRIMARY_EXTERNAL"
    return "EXTERNAL_REMOTE"


def _infer_source_role(out: dict[str, Any], origin: str) -> str:
    raw = str(out.get("source_role") or "").strip()
    if raw:
        return raw
    stype = str(out.get("source_type") or "")
    vstat = str(out.get("verification_status") or "")
    if stype == "UNVERIFIED" or vstat in ("REJECTED", "UNAVAILABLE"):
        return "UNVERIFIED"
    if origin in ("LOCAL_USER_PROVIDED", "USER_DESIGNATED_PRIMARY_EXTERNAL"):
        return "PRIMARY_USER_MATERIAL"
    if stype in ("PRIMARY_SOURCE", "OFFICIAL_DOCUMENTATION", "MAINTAINER_REFERENCE"):
        return "SUPPLEMENTARY_OFFICIAL"
    if stype in ("PEER_REVIEWED", "UNIVERSITY_MATERIAL"):
        return "SUPPLEMENTARY_ACADEMIC"
    return "SUPPLEMENTARY_COMMUNITY"


_RAW_STR_FIELDS = (
    "conflict_status", "authority_scope", "source_role", "source_origin", "source_type",
    "verification_status", "extraction_status", "machine_extraction_status",
    "semantic_review_status", "access_status", "reading_stage",
)
_RAW_STR_LIST_FIELDS = (
    "conflict_with", "primary_source_ids", "supplementary_source_ids",
    "supported_local_topics", "knowledge_gap_ids", "sections_read", "relevant_topics",
)
_RAW_ID_LIST_FIELDS = frozenset({"conflict_with", "primary_source_ids", "supplementary_source_ids"})


def _validate_raw_source_types(raw_src: dict[str, Any], sid: str, errors: list[str]) -> None:
    """Reject null, blank, mistyped, or invalid raw safety/registry fields fail-closed before normalization."""
    for sf in _RAW_STR_FIELDS:
        if sf in raw_src:
            val = raw_src[sf]
            if not isinstance(val, str):
                kind = "null" if val is None else type(val).__name__
                errors.append(f"{sid}: {sf} must be a non-empty JSON string (got {kind})")
            elif not val.strip():
                errors.append(f"{sid}: {sf} must be a non-empty string (got blank)")
    for lf in _RAW_STR_LIST_FIELDS:
        if lf in raw_src:
            val = raw_src[lf]
            if not isinstance(val, list):
                kind = "null" if val is None else type(val).__name__
                errors.append(f"{sid}: {lf} must be a JSON list of strings (got {kind})")
            else:
                for item in val:
                    if not isinstance(item, str) or not item.strip():
                        errors.append(f"{sid}: {lf} contains invalid or blank element {item!r}")
                        break
                    if lf in _RAW_ID_LIST_FIELDS and not SOURCE_ID_RE.match(item):
                        errors.append(f"{sid}: {lf} contains invalid source_id syntax {item!r}")
                        break


def normalize_source_record(src: dict[str, Any], schema_version: str = "2.0.0") -> dict[str, Any]:
    """Normalize v1.0.0 and v2.0.0 source records without ever fabricating semantic review or auto-promoting external origins."""
    out = dict(src)
    is_v1 = str(schema_version) == "1.0.0"
    m_ext = out.get("machine_extraction_status") or out.get("extraction_status") or ("METADATA_ONLY" if not is_v1 else "NOT_APPLICABLE")
    ext = out.get("extraction_status") or m_ext
    out["extraction_status"] = ext
    out["machine_extraction_status"] = m_ext

    if "semantic_review_status" not in out or not out.get("semantic_review_status"):
        out["semantic_review_status"] = "LEGACY_UNSPECIFIED" if is_v1 else "UNREVIEWED"
    if "access_status" not in out or not out.get("access_status"):
        if out.get("verification_status") == "UNAVAILABLE":
            out["access_status"] = "UNAVAILABLE"
        elif out.get("local_path"):
            out["access_status"] = "LOCAL_AVAILABLE"
        elif out.get("url") or out.get("doi"):
            out["access_status"] = "ONLINE_ACCESSIBLE"
        else:
            out["access_status"] = "UNAVAILABLE"
    if "pages_read" not in out or not isinstance(out.get("pages_read"), list):
        out["pages_read"] = []
    if "sections_read" not in out or not isinstance(out.get("sections_read"), list):
        out["sections_read"] = []
    if "conflict_with" not in out or not isinstance(out.get("conflict_with"), list):
        out["conflict_with"] = []
    else:
        out["conflict_with"] = [str(x).strip() for x in out["conflict_with"] if isinstance(x, str) and x.strip()]
    out["historical_use_only"] = out.get("historical_use_only") is True
    out["publication_stage"] = str(out.get("publication_stage") or "PUBLISHED").upper()
    out["user_designated_primary"] = out.get("user_designated_primary") is True
    out["generated_by_ai"] = out.get("generated_by_ai") is True
    out["_source_role_explicit"] = bool(out.get("source_role"))
    out["_source_origin_explicit"] = bool(out.get("source_origin"))
    origin = _infer_source_origin(out)
    out["source_origin"] = origin
    out["source_role"] = _infer_source_role(out, origin)
    out["authority_scope"] = str(out.get("authority_scope") or "UNSCOPED").strip() or "UNSCOPED"
    out["conflict_status"] = str(out.get("conflict_status") or "NONE").strip() or "NONE"
    for lf_list in ("supported_local_topics", "knowledge_gap_ids", "primary_source_ids", "supplementary_source_ids"):
        val = out.get(lf_list)
        out[lf_list] = [str(x).strip() for x in val if str(x).strip()] if isinstance(val, list) else []
    out["_is_legacy_v1"] = is_v1
    return out


def derive_effective_depth(src: dict[str, Any], schema_version: str = "2.0.0") -> tuple[str, list[str]]:
    """Compute honest weakest-link reading depth across extraction, semantic review, access, and coverage (R2-08)."""
    norm = normalize_source_record(src, schema_version)
    is_v1 = bool(norm.get("_is_legacy_v1"))
    warnings: list[str] = []
    sid = str(norm.get("source_id") or "?")
    ext = str(norm.get("extraction_status", ""))
    m_ext = str(norm.get("machine_extraction_status", ""))
    sem = str(norm.get("semantic_review_status", ""))
    vstat = str(norm.get("verification_status", ""))
    astat = str(norm.get("access_status", ""))
    pages_read = norm.get("pages_read") or []
    total_pages = norm.get("total_pages")
    ocr_needed = norm.get("ocr_needed_pages") or []

    if ext == "OCR_REQUIRED" or m_ext == "OCR_REQUIRED":
        return "OCR_REQUIRED", warnings
    if ext in ("EXTRACTION_FAILED", "EXTRACTION_UNAVAILABLE") or m_ext in ("EXTRACTION_FAILED", "EXTRACTION_UNAVAILABLE"):
        return "FAILED_OR_UNAVAILABLE", warnings
    if ext == "NOT_READ" or m_ext == "NOT_READ":
        if ext != "NOT_READ":
            warnings.append(f"{sid}: {ext} downgraded to NOT_READ because machine_extraction_status=NOT_READ")
        return "NOT_READ", warnings
    if not is_v1 and m_ext == "NOT_APPLICABLE" and ext in ("READ_FULL", "READ_PARTIAL"):
        warnings.append(f"{sid}: {ext} with schema v{schema_version} machine_extraction_status=NOT_APPLICABLE downgraded to METADATA_ONLY")
        return "METADATA_ONLY", warnings

    if astat == "UNAVAILABLE":
        return "FAILED_OR_UNAVAILABLE", warnings
    if astat in ("PAYWALLED", "FULL_TEXT_UNAVAILABLE"):
        if ext in ("READ_FULL", "READ_PARTIAL") or m_ext in ("READ_FULL", "READ_PARTIAL"):
            warnings.append(f"{sid}: {ext} downgraded because access_status={astat}")
        if ext == "ABSTRACT_READ" or m_ext == "ABSTRACT_READ" or vstat == "ABSTRACT_ONLY":
            return ("EXTRACTED_UNREVIEWED" if sem == "UNREVIEWED" else "ABSTRACT_REVIEWED"), warnings
        return "METADATA_ONLY", warnings

    if ext == "METADATA_ONLY" or m_ext == "METADATA_ONLY":
        if vstat == "ABSTRACT_ONLY" or ext in ("READ_FULL", "READ_PARTIAL", "ABSTRACT_READ"):
            warnings.append(f"{sid}: {ext}/{vstat} downgraded to METADATA_ONLY due to machine/extraction status")
        return "METADATA_ONLY", warnings

    if sem == "UNREVIEWED" or (sem == "LEGACY_UNSPECIFIED" and not is_v1):
        if sem == "LEGACY_UNSPECIFIED" and not is_v1:
            warnings.append(f"{sid}: LEGACY_UNSPECIFIED rejected under schema v{schema_version}; treated as EXTRACTED_UNREVIEWED")
        return "EXTRACTED_UNREVIEWED", warnings

    if ext == "ABSTRACT_READ" or m_ext == "ABSTRACT_READ" or vstat == "ABSTRACT_ONLY":
        if ext == "READ_FULL":
            warnings.append(f"{sid}: READ_FULL downgraded to ABSTRACT_REVIEWED due to abstract-level scope")
        return "ABSTRACT_REVIEWED", warnings

    if ext in ("READ_FULL", "READ_PARTIAL"):
        if type(total_pages) is int:
            if total_pages <= 0:
                warnings.append(f"{sid}: invalid total_pages={total_pages}; downgraded to METADATA_ONLY")
                return "METADATA_ONLY", warnings
            covered = {p for p in pages_read if type(p) is int and 1 <= p <= total_pages}
            if len(covered) == 0:
                warnings.append(f"{sid}: {ext} declared with 0/{total_pages} pages_read; downgraded to METADATA_ONLY")
                return "METADATA_ONLY", warnings
            if ext == "READ_FULL" and len(covered) < total_pages:
                warnings.append(
                    f"{sid}: READ_FULL declared with {len(covered)}/{total_pages} pages_read; effective depth capped at PARTIAL_REVIEWED"
                )
                return ("LEGACY_PARTIAL_UNSPECIFIED" if sem == "LEGACY_UNSPECIFIED" else "PARTIAL_REVIEWED"), warnings
        elif is_paginated_source(norm):
            covered = {p for p in pages_read if type(p) is int and p >= 1}
            if len(covered) == 0:
                warnings.append(f"{sid}: paginated source missing total_pages and pages_read; downgraded to METADATA_ONLY")
                return "METADATA_ONLY", warnings
            warnings.append(
                f"{sid}: paginated source missing total_pages; cannot verify full page coverage (capped at PARTIAL_REVIEWED)"
            )
            return ("LEGACY_PARTIAL_UNSPECIFIED" if sem == "LEGACY_UNSPECIFIED" else "PARTIAL_REVIEWED"), warnings
        if isinstance(ocr_needed, list) and len(ocr_needed) > 0:
            warnings.append(f"{sid}: {ext} has ocr_needed_pages; effective depth capped at PARTIAL_REVIEWED")
            return ("LEGACY_PARTIAL_UNSPECIFIED" if sem == "LEGACY_UNSPECIFIED" else "PARTIAL_REVIEWED"), warnings
        if m_ext == "READ_PARTIAL" and ext == "READ_FULL":
            warnings.append(f"{sid}: READ_FULL capped at PARTIAL_REVIEWED because machine_extraction_status=READ_PARTIAL")
            return ("LEGACY_PARTIAL_UNSPECIFIED" if sem == "LEGACY_UNSPECIFIED" else "PARTIAL_REVIEWED"), warnings
        if sem == "PARTIALLY_REVIEWED":
            return "PARTIAL_REVIEWED", warnings
        if sem == "LEGACY_UNSPECIFIED":
            return ("LEGACY_PARTIAL_UNSPECIFIED" if (ext == "READ_PARTIAL" or m_ext == "READ_PARTIAL") else "LEGACY_FULL_UNSPECIFIED"), warnings
        return ("PARTIAL_REVIEWED" if ext == "READ_PARTIAL" else "FULL_REVIEWED"), warnings

    return "METADATA_ONLY", warnings


def _has_valid_provenance(norm: dict[str, Any]) -> bool:
    url = str(norm.get("url") or "").strip()
    doi = str(norm.get("doi") or "").strip()
    local_path = str(norm.get("local_path") or "").strip()
    chash = str(norm.get("content_hash") or "").strip().lower()
    if local_path and _HEX64_RE.match(chash):
        return True
    if url and C.is_valid_url(url):
        host = (urlparse(url).hostname or "").lower()
        if host not in PLACEHOLDER_HOSTS:
            return True
    if doi and C.is_valid_doi(doi):
        return True
    return False


def evaluate_source_eligibility(
    src: dict[str, Any],
    *,
    schema_version: str = "2.0.0",
    allow_legacy_v1_compat: bool = True,
) -> dict[str, Any]:
    """Single canonical eligibility evaluation for a source record."""
    norm = normalize_source_record(src, schema_version)
    sid = str(norm.get("source_id") or "")
    stype = str(norm.get("source_type") or "")
    vstat = str(norm.get("verification_status") or "")
    ev_loc = str(norm.get("evidence_location") or "").strip()
    lims = str(norm.get("limitations") or "").strip()
    pub_stage = str(norm.get("publication_stage") or "PUBLISHED").upper()

    eff_depth, depth_warns = derive_effective_depth(norm, schema_version)
    has_prov = _has_valid_provenance(norm)
    reasons: list[str] = list(depth_warns)

    if pub_stage == "RETRACTED" or vstat in ("REJECTED", "UNAVAILABLE") or stype == "UNVERIFIED" or norm.get("source_role") == "UNVERIFIED":
        return {
            "source_id": sid,
            "tier": "INELIGIBLE",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": {"BIBLIOGRAPHIC"} if (has_prov and norm.get("source_role") == "UNVERIFIED" and stype != "UNVERIFIED" and vstat not in ("REJECTED", "UNAVAILABLE") and pub_stage != "RETRACTED") else set(),
            "reasons": reasons + [f"ineligible status={vstat}/type={stype}/role={norm.get('source_role')}/stage={pub_stage}"],
        }

    if vstat == "OUTDATED":
        allowed = {"BIBLIOGRAPHIC"}
        if norm.get("historical_use_only") and lims and eff_depth in ("FULL_REVIEWED", "PARTIAL_REVIEWED", "LEGACY_FULL_UNSPECIFIED", "LEGACY_PARTIAL_UNSPECIFIED", "ABSTRACT_REVIEWED"):
            allowed.add("HISTORICAL_BACKGROUND")
            tier = "HISTORICAL_ONLY"
        else:
            tier = "INELIGIBLE_OUTDATED"
        return {
            "source_id": sid,
            "tier": tier,
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": allowed,
            "reasons": reasons + ["OUTDATED source excluded from current substantive facts"],
        }

    if vstat == "CONFLICTING":
        allowed = {"BIBLIOGRAPHIC", "DISPUTED_CONFLICT"} if lims and norm.get("conflict_with") else {"BIBLIOGRAPHIC"}
        return {
            "source_id": sid,
            "tier": "CONFLICTING_DISPUTED",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": allowed,
            "reasons": reasons + ["CONFLICTING source requires dispute tracking"],
        }

    if eff_depth in ("OCR_REQUIRED", "FAILED_OR_UNAVAILABLE", "NOT_READ"):
        return {
            "source_id": sid,
            "tier": "INELIGIBLE",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": {"BIBLIOGRAPHIC"} if has_prov else set(),
            "reasons": reasons + [f"unreadable extraction depth {eff_depth}"],
        }

    if eff_depth == "EXTRACTED_UNREVIEWED":
        return {
            "source_id": sid,
            "tier": "EXTRACTED_UNREVIEWED",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": {"BIBLIOGRAPHIC"},
            "reasons": reasons + ["semantic_review_status is UNREVIEWED"],
        }

    if eff_depth == "METADATA_ONLY":
        return {
            "source_id": sid,
            "tier": "ELIGIBLE_METADATA_ONLY",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": {"BIBLIOGRAPHIC"},
            "reasons": reasons + ["METADATA_ONLY restricts claims to bibliographic metadata"],
        }

    if eff_depth == "ABSTRACT_REVIEWED" or vstat == "ABSTRACT_ONLY":
        return {
            "source_id": sid,
            "tier": "ELIGIBLE_ABSTRACT_ONLY",
            "substantive_eligible": False,
            "effective_depth": "ABSTRACT_REVIEWED",
            "allowed_claim_categories": {"BIBLIOGRAPHIC", "OVERVIEW"},
            "reasons": reasons + ["ABSTRACT_READ permits only overview/reported-objective claims"],
        }

    is_legacy_depth = eff_depth in ("LEGACY_FULL_UNSPECIFIED", "LEGACY_PARTIAL_UNSPECIFIED")
    if is_legacy_depth and not allow_legacy_v1_compat:
        return {
            "source_id": sid,
            "tier": "EXTRACTED_UNREVIEWED",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": {"BIBLIOGRAPHIC"},
            "reasons": reasons + ["legacy v1 source lacks explicit semantic_review_status"],
        }

    if not has_prov:
        return {
            "source_id": sid,
            "tier": "INELIGIBLE",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": set(),
            "reasons": reasons + ["missing valid provenance (non-placeholder URL, DOI, or local_path+hash)"],
        }

    if not ev_loc:
        return {
            "source_id": sid,
            "tier": "INELIGIBLE",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": {"BIBLIOGRAPHIC"},
            "reasons": reasons + ["missing non-empty evidence_location"],
        }

    if vstat == "PARTIALLY_VERIFIED" and not lims:
        return {
            "source_id": sid,
            "tier": "INELIGIBLE",
            "substantive_eligible": False,
            "effective_depth": eff_depth,
            "allowed_claim_categories": {"BIBLIOGRAPHIC", "OVERVIEW"},
            "reasons": reasons + ["PARTIALLY_VERIFIED requires explicit limitations"],
        }

    allowed = set(CLAIM_CATEGORIES) - {"HISTORICAL_BACKGROUND", "DISPUTED_CONFLICT"}
    if stype == "COMMUNITY_REFERENCE":
        allowed -= {"HARDWARE_REQUIREMENT", "BENCHMARK_RESULT", "ABLATION"}
    elif stype == "MAINTAINER_REFERENCE":
        allowed -= {"HARDWARE_REQUIREMENT"}

    tier = "ELIGIBLE_FULL" if eff_depth in ("FULL_REVIEWED", "LEGACY_FULL_UNSPECIFIED") else "ELIGIBLE_PARTIAL"
    return {
        "source_id": sid,
        "tier": tier,
        "substantive_eligible": vstat in ("LOCAL_VERIFIED", "ONLINE_VERIFIED", "PARTIALLY_VERIFIED"),
        "effective_depth": eff_depth,
        "allowed_claim_categories": allowed,
        "reasons": reasons,
    }
