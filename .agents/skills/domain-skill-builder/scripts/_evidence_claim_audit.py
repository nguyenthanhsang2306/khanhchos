"""Leakage-free claim-level evidence verification supporting 8 V5.2 statuses and trace records (<25 KB, stdlib)."""
from __future__ import annotations

import hashlib
import math
import re
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _evidence_claim_rules as ECR  # noqa: E402

V52_CLAIM_STATUSES: tuple[str, ...] = (
    "SUPPORTED",
    "PARTIALLY_SUPPORTED",
    "CONTRADICTED",
    "INSUFFICIENT_EVIDENCE",
    "SOURCE_UNAVAILABLE",
    "DERIVED",
    "ASSUMPTION",
    "UNVERIFIED",
)

LEGACY_TO_V52_STATUS: dict[str, str] = {
    "DIRECTLY_SUPPORTED": "SUPPORTED",
    "PARTIALLY_SUPPORTED": "PARTIALLY_SUPPORTED",
    "CONTRADICTED": "CONTRADICTED",
    "DERIVED": "DERIVED",
    "UNSUPPORTED": "UNVERIFIED",
    "UNVERIFIED": "UNVERIFIED",
    "INFERRED": "PARTIALLY_SUPPORTED",
}

_UNIT_SCALE = ECR.UNIT_SCALE
_NUM_UNIT_RE = ECR.NUM_UNIT_RE
_NEG_TOKEN_RE = ECR.NEG_TOKEN_RE
_AFFIRM_SAFE_RE = ECR.AFFIRM_SAFE_RE
_WARN_UNSAFE_RE = ECR.WARN_UNSAFE_RE
_ENTITY_WORDS = ECR.ENTITY_WORDS
_CONTENT_STOPWORDS = ECR.CONTENT_STOPWORDS
extract_quantities = ECR.extract_quantities

_BROAD_SCOPE_RE = re.compile(
    r"\b(?:across\s+all\s+benchmarks|all\s+benchmarks|every\s+dataset|universally|with\s+statistical\s+significance)\b",
    re.I,
)
_NARROW_SOURCE_RE = re.compile(r"\b(?:on\s+seed\s+\d+|seed\s*=\s*\d+|single\s+seed|n\s*=\s*1)\b", re.I)
_SECONDARY_ORIGIN_IN_SOURCE_RE = re.compile(
    r"\b(?:following|introduced\s+by|proposed\s+by|adapted\s+from|cited\s+from)\s+([A-Z][A-Za-z-]+(?:\s+et\s+al\.?)?\s*\(\d{4}\))",
    re.I,
)
_INVENTION_IN_CLAIM_RE = re.compile(
    r"\b([A-Z][A-Za-z-]+(?:\s+et\s+al\.?)?\s*\(\d{4}\))\s+(?:introduced|invented|proposed|originated|created)\b",
    re.I,
)
_QUOTED_SPAN_RE = re.compile(r"['\"]([^'\"]{12,240})['\"]")
_PERIODIC_CTX_RE = re.compile(r"\b(?:clock|period|freq(?:uency)?|cycle|oscillator|pwm|baud|fclk)\b", re.I)
_ASSUMPTION_PHRASE_RE = re.compile(r"^\s*(?:assuming|assume|suppose|hypothetically|gia\s+su|neu\s+gia\s+dinh)\b", re.I)
_UNSPECIFIED_RE = re.compile(r"\b(?:unspecified|unknown|not\s+specified|undocumented|tbd|n/a|missing)\b", re.I)


def _norm_ws(text: str) -> str:
    return " ".join(ECR.fold_vi(text).split())


def _clause_tokens(text: str) -> set[str]:
    return {
        w for w in re.findall(r"[a-z0-9_.-]+", _norm_ws(text))
        if len(w) >= 2 and w not in _CONTENT_STOPWORDS and w not in {"includes", "include", "has", "supported", "tolerant", "connect", "directly"}
    }


_NEG_COMPARATOR_IDIOM_RE = re.compile(
    r"\b(?:no\s+(?:more|less)\s+than|not\s+(?:exceed|greater\s+than|above|below|over|under|less\s+than|lower\s+than)|"
    r"must\s+not\s+exceed|does\s+not\s+exceed|"
    r"khong\s+(?:vuot\s+qua|qua|lon\s+hon|cao\s+hon|tren|duoi|nho\s+hon|be\s+hon|thap\s+hon))\b",
    re.I,
)


def _count_polarity_negs(text_fold: str) -> int:
    stripped = _NEG_COMPARATOR_IDIOM_RE.sub(" ", text_fold)
    return len(_NEG_TOKEN_RE.findall(stripped)) % 2


def _polarity_conflict(claim_text: str, source_text: str) -> bool:
    """Detect clause-level EN/VI negation inversion without modulo-2 cancellation across sentences."""
    c_clauses = ECR.split_clauses(claim_text) or [claim_text]
    s_clauses = ECR.split_clauses(source_text) or [source_text]
    for cc in c_clauses:
        cc_fold = ECR.fold_vi(cc)
        c_negs = _count_polarity_negs(cc_fold)
        c_words = (_clause_tokens(cc) - _ENTITY_WORDS) | ({w for w in _ENTITY_WORDS if w in cc_fold})
        best_sc = None
        best_ov = 0.0
        for sc in s_clauses:
            sc_fold = ECR.fold_vi(sc)
            s_words = (_clause_tokens(sc) - _ENTITY_WORDS) | ({w for w in _ENTITY_WORDS if w in sc_fold})
            if not c_words or not s_words:
                continue
            ov = len(c_words & s_words) / float(min(len(c_words), len(s_words)))
            if ov > best_ov:
                best_ov = ov
                best_sc = sc
        if best_sc is not None and best_ov >= 0.40:
            best_sc_fold = ECR.fold_vi(best_sc)
            s_negs = _count_polarity_negs(best_sc_fold)
            if c_negs != s_negs:
                return True
            if (_AFFIRM_SAFE_RE.search(cc_fold) and _WARN_UNSAFE_RE.search(best_sc_fold)) or (
                _WARN_UNSAFE_RE.search(cc_fold) and _AFFIRM_SAFE_RE.search(best_sc_fold)
            ):
                return True
    c_all = _count_polarity_negs(ECR.fold_vi(claim_text))
    s_all = _count_polarity_negs(ECR.fold_vi(source_text))
    if c_all != s_all and len(c_clauses) == 1 and len(s_clauses) == 1:
        cw, sw = _clause_tokens(claim_text), _clause_tokens(source_text)
        if cw and sw and (len(cw & sw) / float(min(len(cw), len(sw)))) >= 0.45:
            return True
    return False


def _texts_conflict(primary_text: str, external_text: str) -> bool:
    if not external_text.strip():
        return False
    if _polarity_conflict(primary_text, external_text):
        return True
    if not primary_text.strip():
        return bool(_AFFIRM_SAFE_RE.search(ECR.fold_vi(external_text)))
    if ECR.evaluate_conditions_and_states(external_text, primary_text)[0] in ("CONTRADICTED", "DROPPED"):
        return True
    pri_qs = extract_quantities(primary_text)
    ext_qs = extract_quantities(external_text)
    for eq in ext_qs:
        same_dim = [pq for pq in pri_qs if pq["dim"] == eq["dim"]]
        if same_dim and not any(
            math.isclose(pq["si_value"], eq["si_value"], rel_tol=1e-6, abs_tol=1e-15)
            and not ECR.relations_conflict(pq.get("relation", "none"), pq["si_value"], eq.get("relation", "none"), eq["si_value"])
            for pq in same_dim
        ):
            return True
    pf, ef = ECR.fold_vi(primary_text), ECR.fold_vi(external_text)
    p_warn, p_safe = bool(_WARN_UNSAFE_RE.search(pf)), bool(_AFFIRM_SAFE_RE.search(pf))
    e_warn, e_safe = bool(_WARN_UNSAFE_RE.search(ef)), bool(_AFFIRM_SAFE_RE.search(ef))
    return (p_warn and not p_safe and e_safe) or (p_safe and e_warn and not e_safe)


def _match_pool_quantities(
    cq: dict[str, Any],
    pool: list[dict[str, Any]],
    *,
    periodic_ok: bool,
    safety_critical: bool,
) -> tuple[str, str]:
    """Compare one claim quantity against a matching source pool. Returns (outcome, detail)."""
    c_rel = cq.get("relation", "none")
    same_dim = [sq for sq in pool if sq["dim"] == cq["dim"]]
    if same_dim:
        if any(ECR.relations_conflict(sq.get("relation", "none"), sq["si_value"], c_rel, cq["si_value"]) for sq in same_dim):
            return "CONTRADICTED", "comparator_direction_check"
        matched_vals = [sq for sq in same_dim if math.isclose(sq["si_value"], cq["si_value"], rel_tol=1e-6, abs_tol=1e-15)]
        if not matched_vals:
            return "CONTRADICTED", "numeric_mismatch"
        if safety_critical:
            strict_rels = {"lt", "le", "gt", "ge", "ne"}
            if any(
                (sq.get("relation", "none") in strict_rels and c_rel == "none")
                or (c_rel in strict_rels and sq.get("relation", "none") == "none")
                or (sq.get("relation", "none") in {"le", "ge"} and c_rel in {"lt", "gt"})
                for sq in matched_vals
            ):
                return "AMBIGUOUS", "ambiguous_safety_comparator_check"
        return "MATCH", ""
    if periodic_ok and cq["dim"] == "Hz" and any(
        sq["dim"] == "s" and sq["si_value"] > 0 and math.isclose(1.0 / sq["si_value"], cq["si_value"], rel_tol=1e-6, abs_tol=1e-15)
        for sq in pool
    ):
        return "DERIVED", ""
    if periodic_ok and cq["dim"] == "s" and any(
        sq["dim"] == "Hz" and sq["si_value"] > 0 and math.isclose(1.0 / sq["si_value"], cq["si_value"], rel_tol=1e-6, abs_tol=1e-15)
        for sq in pool
    ):
        return "DERIVED", ""
    cq_attrs = cq.get("attrs") or set()
    same_attr = [sq for sq in pool if cq_attrs and (cq_attrs & (sq.get("attrs") or set()))]
    if same_attr:
        return "CONTRADICTED", "dimension_mismatch_check"
    return "UNMATCHED", ""


def audit_claim_against_evidence(
    *,
    claim_id: str,
    claim_text: str,
    source_id: str = "",
    locator: str = "",
    source_text: str = "",
    source_hash: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Audit one claim strictly from evidence text & structural metadata (zero eval-label leakage)."""
    meta = dict(metadata or {})
    safety_crit = bool(meta.get("safety_critical"))
    actual_sha = hashlib.sha256(source_text.encode("utf-8")).hexdigest().lower() if source_text else ""
    rev_hash = actual_sha[:16] if actual_sha else (source_hash or "")

    def _rec(
        status: str,
        method: str,
        reason: str,
        evidence: str = "",
        *,
        lexical_ok: bool = False,
        cond_status: str = "NOT_APPLICABLE",
    ) -> dict[str, Any]:
        assert status in V52_CLAIM_STATUSES
        return {
            "claim_id": claim_id,
            "source_id": source_id or None,
            "locator": locator or None,
            "relevant_evidence": evidence[:240],
            "source_revision_hash": rev_hash or None,
            "verification_method": method,
            "verification_status": status,
            "lexical_match_verified": lexical_ok,
            "structural_match_verified": lexical_ok,
            "semantic_entailment_verified": False,
            "condition_check_status": cond_status,
            "verification_scope": "MECHANICAL_LEXICAL_AND_NUMERIC_ONLY",
            "reason": reason,
        }

    if source_hash and source_text:
        sh = source_hash.strip().lower()
        if len(sh) < 12 or not actual_sha.startswith(sh):
            return _rec("SOURCE_UNAVAILABLE", "source_hash_integrity_check", "Provided source_hash does not match source_text SHA-256")

    if meta.get("drift_detected") or meta.get("extraction_status") in ("OCR_REQUIRED", "UNREADABLE"):
        return _rec("SOURCE_UNAVAILABLE", "source_availability_check", "Source unreadable (OCR_REQUIRED) or drifted since index build")

    if meta.get("retracted"):
        return _rec("CONTRADICTED", "retraction_notice_check", "Source has active retraction notice")

    pri_safety_txt = str(meta.get("primary_text") or source_text or "")
    ext_safety_txt = str(meta.get("external_text") or "")
    if safety_crit and (
        meta.get("hazard")
        or meta.get("conflict_detected")
        or (meta.get("sta_slack_ns") is not None and float(meta["sta_slack_ns"]) < 0)
        or (ext_safety_txt and _texts_conflict(pri_safety_txt, ext_safety_txt))
        or (ext_safety_txt and _polarity_conflict(claim_text, pri_safety_txt))
    ):
        return _rec("CONTRADICTED", "safety_and_conflict_check", "Conflicting or unsafe engineering claim / timing violation", pri_safety_txt or source_text)

    if meta.get("target_rev") and meta.get("doc_rev") and str(meta["target_rev"]).lower() != str(meta["doc_rev"]).lower():
        return _rec("CONTRADICTED", "board_revision_check", f"Board revision mismatch: target={meta['target_rev']} vs doc={meta['doc_rev']}")

    if meta.get("schematic_present") is False and (
        meta.get("require_symbolic_pins") or re.search(r"\b(?:GPIO\d+|PA\d+|PB\d+|PC\d+)\b", claim_text, re.I)
    ):
        return _rec("INSUFFICIENT_EVIDENCE", "schematic_availability_gate", "Missing schematic/board revision; pinout must remain symbolic")

    total_pages = meta.get("total_pages")
    claimed_page = meta.get("claimed_page")
    if isinstance(total_pages, int) and isinstance(claimed_page, int) and (claimed_page < 1 or claimed_page > total_pages):
        return _rec("INSUFFICIENT_EVIDENCE", "page_bounds_check", f"Claimed page {claimed_page} outside valid bounds 1..{total_pages}")

    avail_secs = meta.get("available_sections")
    claimed_loc = meta.get("claimed_locator") or locator
    if isinstance(avail_secs, list) and claimed_loc:
        if not any(_norm_ws(str(s)) == _norm_ws(str(claimed_loc)) for s in avail_secs):
            return _rec("INSUFFICIENT_EVIDENCE", "section_locator_check", f"Locator '{claimed_loc}' absent from source sections")

    if meta.get("has_sample_size") is False or (meta.get("n_runs") == 1 and re.search(r"\b(?:zero\s+variance|significant|std)\b", claim_text, re.I)):
        return _rec("INSUFFICIENT_EVIDENCE", "statistical_rigor_check", "Missing sample size / seed count / uncertainty evidence")

    claim_fold = ECR.fold_vi(claim_text)
    if meta.get("is_assumption") or str(meta.get("claim_type") or "").upper() == "ASSUMPTION" or (not source_text and _ASSUMPTION_PHRASE_RE.search(claim_fold)):
        return _rec("ASSUMPTION", "assumption_classification", "Unverified explicit assumption or design premise")

    if meta.get("full_text_read") is False:
        return _rec("UNVERIFIED", "unread_full_text_check", "URL/metadata existence never verifies unread full-text entailment")

    if (meta.get("url") or meta.get("http_status") is not None) and not source_text:
        return _rec("UNVERIFIED", "url_not_entailment_check", "URL/HTTP 200 without retrieved source text never verifies claim")

    if source_text and claim_text and _polarity_conflict(claim_text, source_text):
        return _rec("CONTRADICTED", "polarity_negation_check", "Opposite assertion polarity between claim and source text", source_text)

    quotes_to_check: list[str] = [str(meta["quote"])] if meta.get("quote") else [qm.group(1) for qm in _QUOTED_SPAN_RE.finditer(claim_text or "")]
    if quotes_to_check and source_text:
        src_norm = _norm_ws(source_text)
        for q_cand in quotes_to_check:
            if _norm_ws(q_cand) not in src_norm:
                return _rec("CONTRADICTED", "exact_quote_check", f"Quoted text '{q_cand[:60]}' does not match source text", source_text)

    cond_outcome, cond_method, cond_reason = (
        ECR.evaluate_conditions_and_states(claim_text, source_text, quotes=quotes_to_check)
        if (source_text and claim_text)
        else ("OK", "", "")
    )
    cond_status_ok = "CONDITIONS_PRESERVED" if cond_outcome == "PRESERVED" else "NOT_APPLICABLE"
    if cond_outcome == "CONTRADICTED":
        return _rec("CONTRADICTED", cond_method, cond_reason, source_text, cond_status="CONDITION_CONTRADICTED")

    # A lost prerequisite matters even when there is no numeric quantity.
    if cond_outcome == "DROPPED":
        return _rec("UNVERIFIED", cond_method, cond_reason, source_text, cond_status="CONDITION_DROPPED")

    derived_count = 0
    matched_count = 0
    unmatched_qs: list[str] = []
    ambiguous_safety_reason: str | None = None
    clm_qs: list[dict[str, Any]] = []
    if source_text and claim_text:
        src_qs = extract_quantities(source_text)
        clm_qs = extract_quantities(claim_text)
        periodic_ok = bool(_PERIODIC_CTX_RE.search(claim_text) and _PERIODIC_CTX_RE.search(source_text))
        for cq in clm_qs:
            cq_des = cq.get("designators") or set()
            cq_bnd = cq.get("bounds") or set()
            cq_ents = cq.get("entities") or set()
            bound_pool: list[dict[str, Any]] | None = None
            bound_label: list[str] = []
            if cq_des:
                bound_pool = [sq for sq in src_qs if (sq.get("designators") or set()) & cq_des]
                bound_label = sorted(cq_des)
            if cq_bnd:
                base_p = bound_pool if bound_pool is not None else src_qs
                bound_pool = [sq for sq in base_p if (sq.get("bounds") or set()) & cq_bnd]
                bound_label = bound_label or sorted(cq_bnd)
            if cq_ents and (bound_pool is None or bound_pool):
                base_p = bound_pool if bound_pool is not None else src_qs
                ent_filtered = [sq for sq in base_p if (sq.get("entities") or set()) & cq_ents]
                if ent_filtered or bound_pool is None:
                    bound_pool = ent_filtered
                    if not bound_label:
                        bound_label = sorted(cq_ents)

            if bound_pool is not None:
                if not bound_pool:
                    diff_same_dim = [
                        sq for sq in src_qs
                        if sq["dim"] == cq["dim"] and (
                            not math.isclose(sq["si_value"], cq["si_value"], rel_tol=1e-6, abs_tol=1e-15)
                            or ECR.relations_conflict(sq.get("relation", "none"), sq["si_value"], cq.get("relation", "none"), cq["si_value"])
                        )
                    ]
                    if diff_same_dim:
                        is_dir_clash = any(
                            ECR.relations_conflict(sq.get("relation", "none"), sq["si_value"], cq.get("relation", "none"), cq["si_value"])
                            and ((not cq_des or ((sq.get("designators") or set()) & cq_des)) and (not cq_ents or ((sq.get("entities") or set()) & cq_ents)))
                            for sq in diff_same_dim
                        )
                        meth = "comparator_direction_check" if is_dir_clash else "qualifier_binding_mismatch"
                        return _rec("CONTRADICTED", meth, f"Missing/swapped binding or direction for {bound_label}: claim '{cq['raw']}' collides with {[s['raw'] for s in diff_same_dim]}", source_text)
                    unmatched_qs.append(cq["raw"])
                    continue
                outcome, detail = _match_pool_quantities(cq, bound_pool, periodic_ok=periodic_ok, safety_critical=safety_crit)
                if outcome == "CONTRADICTED":
                    meth = detail if detail in ("comparator_direction_check", "dimension_mismatch_check") else "entity_bound_numerical_check"
                    return _rec("CONTRADICTED", meth, f"Conflict ({detail}) for {bound_label}: claim '{cq['raw']}' vs {[s['raw'] for s in bound_pool]}", source_text)
                if outcome == "AMBIGUOUS":
                    ambiguous_safety_reason = detail
                    matched_count += 1
                elif outcome == "DERIVED":
                    derived_count += 1
                elif outcome == "MATCH":
                    matched_count += 1
                else:
                    unmatched_qs.append(cq["raw"])
                continue

            if safety_crit:
                same_dim_all = [sq for sq in src_qs if sq["dim"] == cq["dim"]]
                distinct_src_targets = {
                    frozenset((sq.get("designators") or set()) | (sq.get("entities") or set()))
                    for sq in same_dim_all if (sq.get("designators") or sq.get("entities"))
                }
                if len(distinct_src_targets) >= 2:
                    ambiguous_safety_reason = "ambiguous_safety_entity_binding"

            outcome, detail = _match_pool_quantities(cq, src_qs, periodic_ok=periodic_ok, safety_critical=safety_crit)
            if outcome == "CONTRADICTED":
                meth = detail if detail in ("comparator_direction_check", "dimension_mismatch_check") else "numerical_unit_check"
                return _rec("CONTRADICTED", meth, f"Numeric/comparator conflict ({detail}): claim '{cq['raw']}' vs source", source_text)
            if outcome == "AMBIGUOUS":
                ambiguous_safety_reason = ambiguous_safety_reason or detail
                matched_count += 1
            elif outcome == "DERIVED":
                derived_count += 1
            elif outcome == "MATCH":
                matched_count += 1
            else:
                unmatched_qs.append(cq["raw"])

        if unmatched_qs:
            if _UNSPECIFIED_RE.search(source_text):
                return _rec("INSUFFICIENT_EVIDENCE", "missing_numerical_evidence", f"Source does not specify numeric claim value(s): {unmatched_qs}", source_text, cond_status=cond_status_ok)
            if matched_count > 0 or derived_count > 0:
                return _rec("PARTIALLY_SUPPORTED", "incomplete_compound_evidence", f"Verified/derived {matched_count + derived_count} term(s), but missing evidence for {unmatched_qs}", source_text, cond_status=cond_status_ok)
            return _rec("INSUFFICIENT_EVIDENCE", "missing_numerical_evidence", f"No source quantities match {unmatched_qs}", source_text, cond_status=cond_status_ok)
        if ambiguous_safety_reason:
            return _rec("UNVERIFIED", ambiguous_safety_reason, "Safety-critical claim has ambiguous entity or comparator scope", source_text, cond_status=cond_status_ok)
        if derived_count > 0:
            return _rec("DERIVED", "physical_unit_derivation", f"All {derived_count} derived quantity(ies) and {matched_count} matched quantity(ies) verified", source_text, lexical_ok=True, cond_status=cond_status_ok)

    if source_text and _BROAD_SCOPE_RE.search(claim_text or ""):
        if _NARROW_SOURCE_RE.search(source_text) or not _BROAD_SCOPE_RE.search(source_text):
            return _rec("PARTIALLY_SUPPORTED", "scope_overclaim_check", "Claim generalizes beyond narrow dataset/seed evidence in source", source_text)

    if source_text and claim_text:
        m_orig = _SECONDARY_ORIGIN_IN_SOURCE_RE.search(source_text)
        m_inv = _INVENTION_IN_CLAIM_RE.search(claim_text)
        if m_orig and m_inv and _norm_ws(m_orig.group(1)) != _norm_ws(m_inv.group(1)):
            return _rec("PARTIALLY_SUPPORTED", "secondary_citation_check", f"Source attributes origin to {m_orig.group(1)}, whereas claim credits {m_inv.group(1)}", source_text)

    if not source_text:
        return _rec("UNVERIFIED", "missing_source_text", "No primary source text available")

    c_toks = {w for w in re.findall(r"[a-z0-9_.-]+", _norm_ws(claim_text)) if len(w) >= 3}
    s_toks = {w for w in re.findall(r"[a-z0-9_.-]+", _norm_ws(source_text)) if len(w) >= 3}
    overlap = (len(c_toks & s_toks) / len(c_toks)) if c_toks else 0.0
    if overlap < 0.35:
        return _rec("INSUFFICIENT_EVIDENCE", "lexical_evidence_check", f"Low claim-to-source overlap ({overlap:.2f})", source_text)

    if safety_crit and not quotes_to_check and not clm_qs:
        return _rec("UNVERIFIED", "safety_critical_strict_check", "Safety-critical claim without exact quote/quantity proof remains unverified", source_text)

    exact_sub = _norm_ws(claim_text) in _norm_ws(source_text)
    if safety_crit:
        if exact_sub or (overlap >= 0.70 and matched_count > 0):
            return _rec("SUPPORTED", "exact_lexical_and_bound_match", "Safety-critical claim aligns lexically and numerically with source (semantic entailment unverified)", source_text, lexical_ok=True, cond_status=cond_status_ok)
        return _rec("UNVERIFIED", "safety_critical_ambiguous_unverified", "Safety-critical claim lacks exact lexical alignment; semantic entailment required", source_text, cond_status=cond_status_ok)

    if exact_sub or overlap >= 0.70:
        return _rec("SUPPORTED", "structural_and_lexical_match", "Locator, units, polarity, and key tokens align mechanically with source", source_text, lexical_ok=True, cond_status=cond_status_ok)

    return _rec("PARTIALLY_SUPPORTED", "lexical_evidence_check", "Partial lexical overlap; requires human/agent semantic verification", source_text, cond_status=cond_status_ok)


def audit_claims_batch(items: list[dict[str, Any]]) -> dict[str, Any]:
    records = [
        audit_claim_against_evidence(
            claim_id=str(it.get("claim_id") or f"CLM-{idx+1:03d}"),
            claim_text=str(it.get("claim_text") or ""),
            source_id=str(it.get("source_id") or ""),
            locator=str(it.get("locator") or ""),
            source_text=str(it.get("source_text") or ""),
            source_hash=str(it.get("source_hash") or ""),
            metadata=it.get("metadata") if isinstance(it.get("metadata"), dict) else None,
        )
        for idx, it in enumerate(items)
    ]
    counts: dict[str, int] = {}
    for r in records:
        st = r["verification_status"]
        counts[st] = counts.get(st, 0) + 1
    return {
        "total_claims": len(records),
        "status_counts": counts,
        "semantic_entailment_verified": False,
        "records": records,
    }
