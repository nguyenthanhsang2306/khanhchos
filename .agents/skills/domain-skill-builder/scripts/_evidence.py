"""Single source of truth for source eligibility, deduplication, claim grounding, and 10-dimension evidence evaluation."""
from __future__ import annotations

import json  # noqa: F401
import os  # noqa: F401
import re  # noqa: F401
import sys
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402, F401

from _evidence_claims import validate_claims_data as _raw_validate_claims_data  # noqa: E402
from _evidence_identity import (  # noqa: E402, F401
    _bind_facade,
    _ev_hook,
    CLAIM_CATEGORIES,
    CLAIM_ID_RE,
    CLAIM_TYPES,
    HIGH_RIGOR_CATEGORIES,
    MECHANICAL_CHECKS_SCOPE,
    PLACEHOLDER_HOSTS,
    REQUIRED_SOURCE_FIELDS,
    SEMANTIC_ENTAILMENT_NOTE,
    SOURCE_ID_RE,
    SUBSTANTIVE_CLAIM_CATEGORIES,
    SUPPORT_LEVELS,
    SUPPORTED_REGISTRY_SCHEMAS,
    _ARXIV_ID_RE,
    _DATE_ISO_RE,
    _HEX64_RE,
    _LOCATOR_KEYS,
    _NON_PAGE_LOCATOR_BOUNDARY_RE,
    _PAGE_INTENT_PREFIX_RE,
    _PLACEHOLDER_DATES,
    _PLACEHOLDER_LOCATORS,
    _PLACEHOLDER_VERSIONS,
    _RQ_ID_PREFIX_RE,
    _UNPINNED_VERSIONS,
    _has_valid_provenance,
    _infer_source_origin,
    _infer_source_role,
    derive_effective_depth,
    evaluate_source_eligibility,
    extract_arxiv_base_and_version,
    group_independent_works,
    is_paginated_source,
    normalize_doi,
    normalize_source_record,
    normalize_url,
    resolve_work_identity,
)
from _evidence_readiness import (  # noqa: E402
    evaluate_dimensions_and_readiness as _raw_evaluate_dimensions_and_readiness,
    load_registry_and_claims as _raw_load_registry_and_claims,
)
from _evidence_claim_audit import (  # noqa: E402, F401
    LEGACY_TO_V52_STATUS,
    V52_CLAIM_STATUSES,
    audit_claim_against_evidence,
    audit_claims_batch,
    extract_quantities,
)
from _evidence_registry import validate_source_registry_data as _raw_validate_source_registry_data  # noqa: E402
from _evidence_topics_and_locators import (  # noqa: E402, F401
    _SECTION_REF_RE,
    _canonical_location_key,
    _load_plan_state_optional,
    _norm_section_label,
    _norm_topic,
    _normalize_page_spec_separators,
    _normalize_rq_keys,
    _parse_int_pages,
    _parse_page_locators_from_text,
    _section_matches_read,
    _topic_overlaps,
    _topic_overlaps_any,
    _validate_evidence_location,
    claim_text_matches_topic_one_way,
    explicit_topic_list_matches,
    is_safety_override_source,
    is_valid_primary_source,
    normalize_topic_aliases,
    required_topic_identities,
    topic_matches_text,
    validate_topic_aliases_for_required_topics,
)

load_registry_and_claims = _bind_facade(_raw_load_registry_and_claims, globals())
evaluate_dimensions_and_readiness = _bind_facade(_raw_evaluate_dimensions_and_readiness, globals())
validate_source_registry_data = _bind_facade(_raw_validate_source_registry_data, globals())
validate_claims_data = _bind_facade(_raw_validate_claims_data, globals())
