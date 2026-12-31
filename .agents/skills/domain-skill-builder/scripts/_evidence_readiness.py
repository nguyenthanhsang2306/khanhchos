"""10-dimension evidence scoring, readiness rollup, and safe registry/claims loading for _evidence."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence_claims as _evclm  # noqa: E402
import _evidence_identity as _evid  # noqa: E402
import _evidence_registry as _evreg  # noqa: E402
import _evidence_topics_and_locators as _evtop  # noqa: E402


def evaluate_dimensions_and_readiness(
    reg_res: dict[str, Any],
    claims_res: dict[str, Any] | None = None,
    *,
    skill_validation_valid: bool | None = None,
    checked_skills: int | None = None,
    project_root_checked: bool = True,
) -> tuple[dict[str, str], str]:
    """Compute all 10 separate evidence dimensions and conservative readiness state."""
    src_cnt = int(reg_res.get("source_count", 0))
    valid_reg = bool(reg_res.get("valid", False))
    subs_cnt = len(reg_res.get("substantive_verified_source_ids", []))
    outdated_cnt = len(reg_res.get("outdated_source_ids", []))
    conflicting_cnt = len(reg_res.get("conflicting_source_ids", []))
    unavail_cnt = len(reg_res.get("unavailable_source_ids", []))
    sources_by_id = reg_res.get("sources_by_id", {})
    elig_by_id = reg_res.get("eligibility_by_id", {})

    structural_validity = "PASS" if valid_reg and (skill_validation_valid is not False) else "FAIL"

    if src_cnt == 0:
        source_accessibility = "UNKNOWN"
    elif unavail_cnt == src_cnt:
        source_accessibility = "UNAVAILABLE"
    elif unavail_cnt > 0 or any(s.get("access_status") in ("PAYWALLED", "FULL_TEXT_UNAVAILABLE", "OFFLINE_UNCHECKED") for s in sources_by_id.values()):
        source_accessibility = "PARTIAL"
    else:
        source_accessibility = "PASS"

    if src_cnt == 0:
        source_authenticity = "UNKNOWN"
    elif not valid_reg:
        source_authenticity = "FAIL"
    elif not project_root_checked and any(s.get("verification_status") == "LOCAL_VERIFIED" for s in sources_by_id.values()):
        source_authenticity = "DECLARED_LOCAL_UNHASHED"
    elif subs_cnt > 0 and all(
        sources_by_id[sid].get("verification_status") == "LOCAL_VERIFIED"
        for sid in reg_res.get("substantive_verified_source_ids", [])
    ):
        source_authenticity = "HASH_MATCHED_LOCAL"
    else:
        source_authenticity = "DECLARED_PROVENANCE_ONLY"

    depths = {e.get("effective_depth") for e in elig_by_id.values()}
    if src_cnt == 0:
        extraction_depth = "NOT_ASSESSED"
    elif subs_cnt == 0:
        if "EXTRACTED_UNREVIEWED" in depths:
            extraction_depth = "EXTRACTED_UNREVIEWED"
        elif "OCR_REQUIRED" in depths:
            extraction_depth = "OCR_REQUIRED"
        elif "ABSTRACT_REVIEWED" in depths:
            extraction_depth = "ABSTRACT_ONLY"
        else:
            extraction_depth = "METADATA_ONLY"
    elif depths <= {"FULL_REVIEWED"}:
        extraction_depth = "FULL"
    else:
        extraction_depth = "PARTIAL"

    unlinked_set = set(reg_res.get("unlinked_supplementary_source_ids") or [])
    on_topic_subs_cnt = len([sid for sid in reg_res.get("substantive_verified_source_ids", []) if sid not in unlinked_set])
    if src_cnt == 0 or subs_cnt == 0 or on_topic_subs_cnt == 0:
        evidence_sufficiency = "INSUFFICIENT"
    elif outdated_cnt > 0 or conflicting_cnt > 0 or unavail_cnt > 0:
        evidence_sufficiency = "PARTIAL"
    else:
        evidence_sufficiency = "PASS"

    supported_cnt = int(claims_res.get("supported_claim_count", 0)) if claims_res else 0
    raw_sub_cnt = int(claims_res.get("distinct_supported_substantive_claim_count", 0)) if claims_res else 0
    comp_sub_cnt = int(claims_res.get("distinct_completion_eligible_substantive_claim_count", 0)) if claims_res else 0
    ungrounded_cnt = len(claims_res.get("ungrounded_claim_ids", [])) if claims_res else 0
    only_non_substantive_facts = bool(
        claims_res
        and comp_sub_cnt == 0
        and any(
            c.get("eligible") and c.get("claim_category") in ("BIBLIOGRAPHIC", "OVERVIEW")
            for c in claims_res.get("claims_summary", [])
        )
    )
    if claims_res is None:
        claim_grounding = "NOT_ASSESSED"
    elif (
        not claims_res.get("valid", False)
        or (claims_res.get("claim_count", 0) > 0 and (supported_cnt == 0 or comp_sub_cnt == 0))
        or (raw_sub_cnt > 0 and comp_sub_cnt == 0)
        or only_non_substantive_facts
    ):
        claim_grounding = "INSUFFICIENT"
    elif claims_res.get("claim_count", 0) == 0:
        claim_grounding = "NOT_ASSESSED"
    elif ungrounded_cnt > 0 or bool(claims_res.get("off_topic_claim_ids")):
        claim_grounding = "PARTIAL_WITH_UNGROUNDED"
    else:
        claim_grounding = "MECHANICALLY_VERIFIED"

    if conflicting_cnt > 0 or bool(reg_res.get("conflict_records")):
        conflict_status = "CONFLICT_PRESENT"
    elif src_cnt == 0:
        conflict_status = "NOT_ASSESSED"
    else:
        conflict_status = "NO_CONFLICT_DECLARED"

    active_versions = [
        str(s.get("version") or "").strip().lower()
        for s in sources_by_id.values()
        if s.get("verification_status") not in ("OUTDATED", "REJECTED", "UNAVAILABLE")
    ]
    if src_cnt == 0:
        freshness = "UNKNOWN"
    elif outdated_cnt == src_cnt:
        freshness = "OUTDATED"
    elif outdated_cnt > 0:
        freshness = "MIXED_WITH_OUTDATED"
    elif any(v in _evid._UNPINNED_VERSIONS for v in active_versions):
        freshness = "UNPINNED_VERSIONS"
    else:
        freshness = "DECLARED_PINNED_NO_LIVE_CHECK"

    if skill_validation_valid is False or structural_validity == "FAIL":
        knowledge_quality = "FAIL"
    elif checked_skills == 0:
        knowledge_quality = "NOT_ASSESSED"
    elif subs_cnt == 0 or claim_grounding == "INSUFFICIENT":
        knowledge_quality = "INSUFFICIENT"
    elif claim_grounding == "MECHANICALLY_VERIFIED" and extraction_depth in ("FULL", "PARTIAL") and conflict_status == "NO_CONFLICT_DECLARED":
        knowledge_quality = "PASS_MECHANICAL"
    else:
        knowledge_quality = "PARTIAL"

    if (
        structural_validity == "FAIL"
        or subs_cnt == 0
        or on_topic_subs_cnt == 0
        or claim_grounding == "INSUFFICIENT"
        or (claims_res is not None and not claims_res.get("valid", False))
        or skill_validation_valid is False
    ):
        readiness = "NOT_READY"
    elif checked_skills == 0:
        readiness = "NOT_ASSESSED"
    elif (
        claim_grounding in ("NOT_ASSESSED", "PARTIAL_WITH_UNGROUNDED")
        or extraction_depth in ("PARTIAL", "EXTRACTED_UNREVIEWED", "METADATA_ONLY", "ABSTRACT_ONLY", "OCR_REQUIRED")
        or conflict_status == "CONFLICT_PRESENT"
        or freshness in ("UNKNOWN", "OUTDATED", "MIXED_WITH_OUTDATED", "UNPINNED_VERSIONS")
        or source_accessibility != "PASS"
        or "LEGACY_FULL_UNSPECIFIED" in depths
        or "LEGACY_PARTIAL_UNSPECIFIED" in depths
        or not project_root_checked
    ):
        readiness = "READY_WITH_LIMITATIONS"
    else:
        readiness = "READY"

    dims = {
        "structural_validity": structural_validity,
        "source_accessibility": source_accessibility,
        "source_authenticity": source_authenticity,
        "extraction_depth": extraction_depth,
        "evidence_sufficiency": evidence_sufficiency,
        "claim_grounding": claim_grounding,
        "conflict_status": conflict_status,
        "freshness": freshness,
        "knowledge_quality": knowledge_quality,
        "readiness": readiness,
    }
    return dims, readiness


def load_registry_and_claims(
    kb_dir: Path,
    project_root: Path | None = None,
    *,
    plan_state: dict[str, Any] | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[str]]:
    """Safely load and validate source-registry.json and optional claims.json without swallowing errors."""
    errors: list[str] = []
    reg_res: dict[str, Any] | None = None
    claims_res: dict[str, Any] | None = None
    eff_plan = plan_state if isinstance(plan_state, dict) else _evid._ev_hook("_load_plan_state_optional", _evtop._load_plan_state_optional)(kb_dir)
    reg_path = kb_dir / "source-registry.json"
    if os.path.lexists(reg_path):
        if C.is_reparse_point(reg_path) or not reg_path.is_file():
            errors.append("Unsafe source-registry.json (symlink/reparse or non-file)")
            return None, None, errors
        try:
            reg_data = json.loads(reg_path.read_text(encoding="utf-8"))
            reg_res = _evid._ev_hook("validate_source_registry_data", _evreg.validate_source_registry_data)(reg_data, project_root=project_root, plan_state=eff_plan)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            errors.append(f"Corrupt or unreadable source-registry.json: {exc}")
            return None, None, errors

    claims_path = kb_dir / "claims.json"
    if os.path.lexists(claims_path):
        if C.is_reparse_point(claims_path) or not claims_path.is_file():
            errors.append("Unsafe claims.json (symlink/reparse or non-file)")
        elif reg_res is None:
            errors.append("claims.json present without source-registry.json")
        else:
            try:
                cdata = json.loads(claims_path.read_text(encoding="utf-8"))
                claims_res = _evid._ev_hook("validate_claims_data", _evclm.validate_claims_data)(
                    cdata,
                    reg_res["sources_by_id"],
                    reg_res["eligibility_by_id"],
                    reg_res["work_groups"],
                    kb_dir=kb_dir,
                    plan_state=eff_plan,
                    unlinked_supplementary_source_ids=reg_res.get("unlinked_supplementary_source_ids", []),
                )
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                errors.append(f"Corrupt or unreadable claims.json: {exc}")
    return reg_res, claims_res, errors
