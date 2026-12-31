# Document Extraction & Multi-Dimensional Evidence Model

## 1. 10-Stage Reading & Verification Ladder

Track real engagement explicitly (never treat discovery or download as full reading):
1. `SOURCE_DISCOVERED` — candidate identified.
2. `SOURCE_REACHABLE` — local file readable or live URL verified (beyond silent HTTP-200 error pages).
3. `METADATA_VERIFIED` — bibliographic metadata (title, author, date, version, DOI/URL) confirmed.
4. `ABSTRACT_READ` — abstract or executive summary extracted and read.
5. `RELEVANT_SECTIONS_READ` — targeted chapters/APIs/sections extracted and semantically reviewed.
6. `FULL_TEXT_READ` — complete document text extracted and semantically reviewed.
7. `SUPPLEMENTARY_READ` — appendices, proofs, or errata reviewed. *(Applicability depends on document type.)*
8. `IMPLEMENTATION_INSPECTED` — official source code, HDL, or driver verified against prose claims.
9. `CLAIMS_CROSS_VERIFIED` — key claims cross-checked across independent canonical works (not mirrors).
10. `EXPERIMENT_REPRODUCED` — runnable/experimental artifact verified when applicable and authorized.

## 2. Extraction Pipeline (`extract_document.py`)

- **Formats:** PDF (`pymupdf` optional), Markdown, HTML (`html.parser`), DOCX/PPTX/XLSX (`zipfile` + `ElementTree` with zip-bomb/entry/size caps), TXT, LaTeX, Jupyter Notebook (strip base64 blobs), source code.
- **Machine Extraction Statuses:** `NOT_READ`, `METADATA_ONLY`, `ABSTRACT_READ`, `READ_PARTIAL`, `READ_FULL`, `OCR_REQUIRED`, `EXTRACTION_FAILED`, `EXTRACTION_UNAVAILABLE`, `NOT_APPLICABLE`.
- **Per-Page Scanned PDF Guard:** Inspects every sampled page for `>= 20` non-whitespace characters. A PDF with a text cover page and scanned image body pages returns `OCR_REQUIRED` (not `READ_FULL`), records `ocr_needed_pages`, checks local `tesseract` availability, and NEVER uploads private documents for remote OCR.
- **Machine vs. Semantic Separation:** `extract_document.py` ALWAYS outputs `semantic_review_status: "UNREVIEWED"`. Substantive eligibility requires agent/human review (`PARTIALLY_REVIEWED` / `REVIEWED` / `CROSS_VERIFIED`) alongside extraction coverage (`pages_read` vs `total_pages`, `sections_read`).

## 3. Evidence Eligibility Matrix (`scripts/_evidence.py`)

| Source / Depth Posture | Permitted Claim Categories | Substantive Verified Gate |
|---|---|---|
| `READ_FULL` + `REVIEWED` + Verified | All categories allowed by `source_type` | **ELIGIBLE** (`ELIGIBLE_FULL`) |
| `READ_PARTIAL` + `REVIEWED` + Verified | Categories strictly within `sections_read` / `pages_read` | **ELIGIBLE** (`ELIGIBLE_PARTIAL`) |
| `READ_FULL` + `UNREVIEWED` | `BIBLIOGRAPHIC` only (`EXTRACTED_UNREVIEWED`) | **INELIGIBLE** |
| `ABSTRACT_READ` / `ABSTRACT_ONLY` | `BIBLIOGRAPHIC`, `OVERVIEW` (reported contributions only) | **INELIGIBLE** for methods, formulas, hyperparameters, benchmarks, ablations, implementation, hardware |
| `METADATA_ONLY` | `BIBLIOGRAPHIC` only | **INELIGIBLE** |
| `OCR_REQUIRED` / `EXTRACTION_FAILED` / `NOT_READ` | None (or `BIBLIOGRAPHIC` if metadata verified) | **INELIGIBLE** |
| `OUTDATED` | `HISTORICAL_BACKGROUND` only if `historical_use_only=true` + limitations | **INELIGIBLE** for current specs/SOTA |
| `CONFLICTING` | `DISPUTED_CONFLICT` with `conflict_with` + `limitations` + `conflicts.md` | **INELIGIBLE** for auto-`VERIFIED_FACT` |
| `REJECTED` / `UNAVAILABLE` / `UNVERIFIED` / `RETRACTED` | None | **INELIGIBLE** |
| `COMMUNITY_REFERENCE` | Concepts/troubleshooting only (cross-check) | **INELIGIBLE** as sole basis for `HARDWARE_REQUIREMENT`, `BENCHMARK_RESULT`, `ABLATION` |

## 4. Source Authority, Roles, Origins & 10 Derived Dimensions

Track `source_role` (`PRIMARY_USER_MATERIAL`, `SUPPLEMENTARY_OFFICIAL`, `SUPPLEMENTARY_ACADEMIC`, `SUPPLEMENTARY_COMMUNITY`, `UNVERIFIED`), `source_origin` (`LOCAL_USER_PROVIDED`, `EXTERNAL_DOWNLOADED_LOCAL`, `EXTERNAL_REMOTE`, `AI_GENERATED_ARTIFACT`, `USER_DESIGNATED_PRIMARY_EXTERNAL`), `authority_scope`, `conflict_status`, and `evidence_location` independently of accuracy and reading depth:
- Downloaded external caches (`EXTERNAL_DOWNLOADED_LOCAL`) and `AI_GENERATED_ARTIFACT` entries **never** auto-promote to `PRIMARY_USER_MATERIAL`; `USER_DESIGNATED_PRIMARY_EXTERNAL` is valid only with explicit `user_designated_primary=true` on non-AI sources.
- Unsafe local hardware notes (`SAFETY_OVERRIDE_REQUIRED`) are blocked from qualifying as `VERIFIED_FACT` or `DOCUMENTED_REQUIREMENT`.
- Missing `total_pages` on paginated PDFs caps `derive_effective_depth` at `PARTIAL_REVIEWED` (with `pages_read`) or `METADATA_ONLY` (empty) and blocks `DEEP_COMPLETE` (Finding 01).
- Validators report each dimension independently (using `UNKNOWN`, `NOT_ASSESSED`, `DECLARED_PROVENANCE_ONLY`, `HASH_MATCHED_LOCAL`, `UNPINNED_VERSIONS`, or `DECLARED_PINNED_NO_LIVE_CHECK`):
`structural_validity`, `source_accessibility`, `source_authenticity`, `extraction_depth`, `evidence_sufficiency`, `claim_grounding`, `conflict_status`, `freshness`, `knowledge_quality`, and overall `readiness` (`READY` | `READY_WITH_LIMITATIONS` | `NOT_READY` | `NOT_ASSESSED`).

## 5. Claim-Level Evidence, Distinct RQ Coverage & Work Deduplication (`.domain-kb/claims.json`)

- Store paired evidence entries linking `claim_id`, `claim_category`, `claim_text`, closed `claim_type` (`VERIFIED_FACT` | `DOCUMENTED_REQUIREMENT` | `INFERENCE` | `ASSUMPTION` | `HYPOTHESIS` | `DISPUTED_CONFLICT` | `UNVERIFIED` | `PROJECT_POLICY`), optional `distinction_tag`, `research_question_ids`, `supported_local_topics`, `knowledge_gap_ids`, `primary_source_ids`, `supplementary_source_ids`, and `evidence: [{source_id, source_content_hash, location, support_level}]`.
- `validate_sources.py` and `validate_generated_skills.py` check schema (`1.0.0`/`2.0.0`), VI/EN page locators (`p.`, `pp.`, `page:`, `trang`, `tr.`, ranges with `-`/`đến`/`tới`/`to`/`và`/`and`, dict `"page"`/`"trang"`, rejecting unparseable page tokens without false-positiving on p-values like `p = 0.05` — Finding 02), hash parity, active `research-state.json` gap resolution (`resolved_gap_links`, `invalid_gap_links`: `UNRESOLVED_GAP_ID`, `OFF_SCOPE_GAP_LINK`, `GAP_TOPIC_MISMATCH`), completion eligibility (`distinct_completion_eligible_substantive_claim_count` excluding unlinked/off-topic supplementary evidence), claim deduplication (`distinct_supported_substantive_claim_count`, refusing cloned claims — Finding 03), statement-level `[PRIMARY MATERIAL]` citations across `SKILL.md` and `references/*.md` (rejecting statements citing only external sources or lacking primary IDs), and transitive work deduplication (`canonical_work_id`, DOI, arXiv base ID, `content_hash`).
- **Scope Boundary:** Python validators perform **mechanical verification only** (schema, hashes, locators, eligibility rules, citation boundaries). They cannot verify semantic entailment—that remains the responsibility of semantic review.
