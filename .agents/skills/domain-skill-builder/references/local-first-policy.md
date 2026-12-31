# Local-First Knowledge Policy

User-provided materials are the primary knowledge foundation across every workflow phase, research depth, retrieval query, skill update, and answer.

## 1. Core Principle

Local materials (`PRIMARY_USER_MATERIAL`) govern:
- Learning objectives, curriculum structure, chapter order, and project scope.
- Domain terminology, mathematical notation, definitions, and lecturer conventions.
- Required formulations, assignment/examination rules, architecture, and implementation constraints.
- Existing research hypotheses, objectives, hardware board revisions, and component selections.

External research is supplementary by default. Never silently replace, rewrite, or redirect the user's foundation using external sources.

## 2. Source Authority & Origin Model

| `source_role` | Covers | Notes |
|---|---|---|
| `PRIMARY_USER_MATERIAL` | Textbooks, PDFs, slides, personal notes, project code/specs, datasets, schematics, exams, or external docs with `user_designated_primary=true` | Authority for user/course/project conventions; local origin alone never proves factual accuracy |
| `SUPPLEMENTARY_OFFICIAL` | Official documentation, datasheets, errata, official repos, standards | Preferred for verification, API/errata deltas, and safety overrides |
| `SUPPLEMENTARY_ACADEMIC` | Peer-reviewed papers, university materials, academic surveys/textbooks | Used for missing proofs, ablations, and literature comparisons |
| `SUPPLEMENTARY_COMMUNITY` | Technical blogs, community repos, tutorials, Q&A discussions | Lower trust; requires corroboration before substantive claims |
| `UNVERIFIED` | Unconfirmed claims, unsupported assumptions, unknown sources | Cannot justify `VERIFIED_FACT` or `DOCUMENTED_REQUIREMENT` |

Independent fields tracked per source: `source_origin` (`LOCAL_USER_PROVIDED`, `EXTERNAL_DOWNLOADED_LOCAL`, `EXTERNAL_REMOTE`, `AI_GENERATED_ARTIFACT`, `USER_DESIGNATED_PRIMARY_EXTERNAL`), `source_role`, `authority_scope`, `verification_status`, `conflict_status`, `evidence_location`, and 10-stage reading depth. Downloaded files under `cache/`, `external/`, `downloads/`, or `web_cache/` remain `EXTERNAL_DOWNLOADED_LOCAL`; AI-generated summaries remain `AI_GENERATED_ARTIFACT` and can never auto-promote to `PRIMARY_USER_MATERIAL`. `USER_DESIGNATED_PRIMARY_EXTERNAL` is accepted only when `user_designated_primary=true` on a non-AI source.

## 3. Local-First Pipeline (Phases A–E)

1. **Phase A — Local Discovery:** `inspect_workspace.py` inventories user docs/code, detects duplicate versions, dependencies, chapters/CLOs, potential conflicts, and enforces containment/privacy exclusions.
2. **Phase B — Local Knowledge Construction:** Extract content via `extract_document.py`, preserve original notation/formulas and exact locators (pages/sections/slides), and map local scope before searching externally.
3. **Phase C — Knowledge Gap Analysis:** Classify gaps via `research_planner.py record-gap` using: `MISSING_PREREQUISITE`, `INSUFFICIENT_EXPLANATION`, `MISSING_EXAMPLE`, `MISSING_DERIVATION`, `IMPLEMENTATION_GAP`, `OUTDATED_INFORMATION`, `CONFLICTING_EVIDENCE`, `SAFETY_CRITICAL_GAP`, `RESEARCH_EXTENSION`.
4. **Phase D — Targeted External Research:** Search externally only when `research_planner.py check-external-gate` confirms an active gap, verification need, safety concern, or explicit external request (`local_only_mode=true` blocks external searches). Every supplementary source must declare `supported_local_topics`, active `knowledge_gap_ids` (verified against `research-state.json` gaps and topic overlap), `primary_source_ids`, additional knowledge provided, and conflict status. Unlinked or off-topic external sources trigger `OFF_TOPIC_EXTERNAL_DRIFT` and cannot satisfy completion.
5. **Phase E — Integrated Knowledge Construction:** Resolve chunk roles from verified direct citations (`build_knowledge_index.py`, Schema `2.2.0`)—stale `<!-- source_role: PRIMARY_USER_MATERIAL -->` directives cannot promote supplementary or uncited chunks; partition mixed sections cleanly or exclude `UNCERTAIN_MIXED` chunks under strict scopes while preserving safety warnings, deduplicate mirror external works, and report `missing_required_primary_topics` and primary coverage alongside conflicts and limitations.

## 4. Research Modes Under Local-First

- **QUICK:** Prioritize relevant local sections, minimize external searches, fill essential gaps only, preserve original scope and `--required-primary-topics`.
- **STANDARD (default):** Build full local topic coverage and required primary topic evidence, close key gaps/dependencies, prefer `SUPPLEMENTARY_OFFICIAL` / `SUPPLEMENTARY_ACADEMIC`.
- **DEEP:** Examine all required primary docs in full (`total_pages` + all pages reviewed for core PDFs), derivations, assumptions, implementation details, required primary topics, and competing literature without letting external research replace user scope or hypotheses.

No arbitrary local/external count ratio applies; external source volume never compensates for `UNREAD`, `UNREVIEWED`, or `PARTIAL_REVIEWED` required primary material.

## 5. Conflict Resolution by Domain

Preserve the local statement, record external evidence in `.domain-kb/conflicts.md`, explain assumption/version/convention differences, and surface `[CONFLICT]`:
- **Course:** Follow lecturer conventions for coursework/exams while explicitly flagging factual errors.
- **Software:** Respect pinned versions and actual local implementation behavior vs upstream `main`.
- **Scientific Research:** Preserve user hypotheses/direction while honestly identifying unsupported assumptions and contradicting evidence.
- **Hardware:** Respect actual board revision (e.g., ESP32-S3 N16R8 Octal PSRAM GPIO33–37) and **never follow unsafe local instructions**—prioritize verified electrical limits (`3.3V` vs `5V`, absolute maximums) and `SAFETY_OVERRIDE_REQUIRED` warnings, blocking unsafe recommendations from `VERIFIED_FACT`.

## 6. Retrieval, Generated Skills & Incremental Updates

- Query scopes: `--scope local_first` (default), `local_only`, `supplementary_only`, `all`. If `local_foundation_present=false`, disclose missing local foundation before external results.
- Generated skills default to Vietnamese answers structured (using only relevant sections) as:
  1. `Nội dung theo tài liệu của bạn`
  2. `Giải thích và phân tích`
  3. `Kiến thức bổ sung từ nguồn ngoài`
  4. `Điểm khác biệt hoặc mâu thuẫn`
  5. `Nguồn tham khảo và vị trí trích dẫn`
- Distinguish every claim/section with `[PRIMARY MATERIAL]`, `[SUPPLEMENTARY]`, `[DERIVED]`, `[PROJECT POLICY]`, `[ASSUMPTION]`, `[CONFLICT]`, `[UNVERIFIED]`.
- When local files change or arrive (`detect_knowledge_changes.py diff`, `research_planner.py upgrade-depth`), re-evaluate primary authority, invalidate stale supplementary mappings/claims, trigger reassessment of supplementary relevance, keep user notes untouched, and never auto-promote external sources.
