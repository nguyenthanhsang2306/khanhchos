"""Validate source-registry.json and optional claims.json across 10 independent evidence dimensions."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402


def validate_registry(
    registry_path: Path,
    project_root: Path | None = None,
    *,
    claims_path: Path | None = None,
    plan_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    eff_plan = plan_state if isinstance(plan_state, dict) else E._load_plan_state_optional(registry_path.parent)
    reg_res = E.validate_source_registry_data(data, project_root=project_root, plan_state=eff_plan)

    claims_res: dict[str, Any] | None = None
    auto_claims = claims_path
    if auto_claims is None:
        cand = registry_path.parent / "claims.json"
        if os.path.lexists(cand):
            auto_claims = cand
    if auto_claims is not None and os.path.lexists(auto_claims):
        if C.is_reparse_point(auto_claims) or not auto_claims.is_file():
            claims_res = {
                "valid": False,
                "claim_count": 0,
                "status_counts": {},
                "error_count": 1,
                "warning_count": 0,
                "errors": ["Unsafe claims.json (symlink/reparse or non-file)"],
                "warnings": [],
                "claims_summary": [],
                "mechanical_checks_scope": E.MECHANICAL_CHECKS_SCOPE,
                "semantic_entailment_note": E.SEMANTIC_ENTAILMENT_NOTE,
            }
        else:
            cdata = json.loads(auto_claims.read_text(encoding="utf-8"))
            claims_res = E.validate_claims_data(
                cdata,
                reg_res["sources_by_id"],
                reg_res["eligibility_by_id"],
                reg_res["work_groups"],
                kb_dir=registry_path.parent,
                plan_state=eff_plan,
                unlinked_supplementary_source_ids=reg_res.get("unlinked_supplementary_source_ids", []),
            )

    dims, readiness = E.evaluate_dimensions_and_readiness(
        reg_res,
        claims_res,
        project_root_checked=project_root is not None,
    )

    out = {
        "valid": reg_res["valid"],
        "schema_version": reg_res["schema_version"],
        "source_count": reg_res["source_count"],
        "type_counts": reg_res["type_counts"],
        "role_counts": reg_res.get("role_counts", {}),
        "origin_counts": reg_res.get("origin_counts", {}),
        "status_counts": reg_res["status_counts"],
        "effective_depth_counts": reg_res["effective_depth_counts"],
        "eligibility_counts": reg_res["eligibility_counts"],
        "independent_work_count": reg_res["independent_work_count"],
        "substantive_verified_source_ids": reg_res["substantive_verified_source_ids"],
        "primary_source_ids": reg_res.get("primary_source_ids", []),
        "supplementary_source_ids": reg_res.get("supplementary_source_ids", []),
        "unlinked_supplementary_source_ids": reg_res.get("unlinked_supplementary_source_ids", []),
        "resolved_gap_links": reg_res.get("resolved_gap_links", {}),
        "invalid_gap_links": reg_res.get("invalid_gap_links", {}),
        "safety_override_source_ids": reg_res.get("safety_override_source_ids", []),
        "conflict_records": reg_res.get("conflict_records", []),
        "error_count": reg_res["error_count"],
        "warning_count": reg_res["warning_count"],
        "errors": [C.redact_sensitive_text(str(e)) for e in reg_res["errors"]],
        "warnings": [C.redact_sensitive_text(str(w)) for w in reg_res["warnings"]],
        "claims_validation": (
            {
                **claims_res,
                "errors": [C.redact_sensitive_text(str(e)) for e in claims_res.get("errors", [])],
                "warnings": [C.redact_sensitive_text(str(w)) for w in claims_res.get("warnings", [])],
            }
            if isinstance(claims_res, dict)
            else claims_res
        ),
        "dimensions": dims,
        "readiness": readiness,
        "mechanical_checks_scope": E.MECHANICAL_CHECKS_SCOPE,
        "semantic_entailment_note": E.SEMANTIC_ENTAILMENT_NOTE,
    }
    return C.redact_recursive(out)


def _to_compact(res: dict[str, Any]) -> str:
    lines = [
        f"SOURCE_VALIDATION valid={res['valid']} readiness={res['readiness']} sources={res['source_count']} "
        f"independent_works={res['independent_work_count']} substantive={len(res['substantive_verified_source_ids'])} "
        f"errors={res['error_count']} warnings={res['warning_count']}",
        f"TYPES={json.dumps(res['type_counts'], sort_keys=True)}",
        f"ROLES={json.dumps(res.get('role_counts', {}), sort_keys=True)}",
        f"ORIGINS={json.dumps(res.get('origin_counts', {}), sort_keys=True)}",
        f"STATUSES={json.dumps(res['status_counts'], sort_keys=True)}",
        f"EFFECTIVE_DEPTHS={json.dumps(res['effective_depth_counts'], sort_keys=True)}",
        f"DIMENSIONS={json.dumps(res['dimensions'], sort_keys=True)}",
    ]
    if res.get("claims_validation"):
        cv = res["claims_validation"]
        lines.append(f"CLAIMS valid={cv['valid']} count={cv['claim_count']} errs={cv['error_count']} warns={cv['warning_count']}")
    for e in res["errors"]:
        lines.append(f"ERR: {e}")
    for w in res["warnings"]:
        lines.append(f"WARN: {w}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Validate domain-skill-builder source-registry.json and claims.json.")
    parser.add_argument("--registry", required=True, help="Path to source-registry.json.")
    parser.add_argument("--claims", help="Optional path to claims.json (auto-detected beside registry if present).")
    parser.add_argument("--project-root", help="Optional project root for verifying LOCAL_VERIFIED files and hashes.")
    parser.add_argument("--format", choices=("json", "compact"), default="json")
    args = parser.parse_args(argv)

    try:
        root = C.resolve_project_root(args.project_root) if args.project_root else None
        reg_path = C.safe_resolve_within(root, args.registry, allow_missing=False) if root else Path(os.path.abspath(args.registry))
        if root is None and C.is_reparse_point(reg_path):
            raise ValueError("Symlink/ReparsePoint registry refused")
        c_path = None
        if args.claims:
            c_path = C.safe_resolve_within(root, args.claims, allow_missing=False) if root else Path(os.path.abspath(args.claims))
            if root is None and C.is_reparse_point(c_path):
                raise ValueError("Symlink/ReparsePoint claims.json refused")
        res = validate_registry(reg_path, project_root=root, claims_path=c_path)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.format == "compact":
        print(_to_compact(res), end="")
    else:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    claims_ok = res.get("claims_validation") is None or res["claims_validation"]["valid"]
    return 0 if (res["valid"] and claims_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
