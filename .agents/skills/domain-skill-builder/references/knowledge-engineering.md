# Knowledge Engineering & Local Retrieval Architecture

## 1. `.domain-kb/` Directory Layout

```text
<PROJECT_ROOT>/.domain-kb/
├── source-registry.json   # Provenance ledger v2.0.0 (7 classes, 8 statuses, reading stages)
├── claims.json            # Claim-to-source paired evidence & support levels
├── research-state.json    # Runtime depth plan, budgets & checkpoints (excluded from 3-way KB diff)
├── state.json             # Builder ownership state (generation_id, 3-way hashes)
├── index.md               # Compact human/agent navigation & topic maps
├── index.json             # Machine index + JSON fallback corpus
├── kb.sqlite              # SQLite FTS5 + BM25 index (WAL flushed before snapshot)
├── glossary.md            # Domain terms, acronyms, EN-VI equivalents
├── formulas.md            # Verified equations, symbols, units, validity bounds
├── common-errors.md       # Failure signatures, root causes, verified fixes
├── conflicts.md           # Unresolved or version-dependent disagreements
├── topics/                # Normalized modular synthesis notes (<topic>.md)
└── backups/<tx_id>/       # Journaled snapshots for rollback/recovery
```

Keep raw textbooks, bulky PDFs, and external clones **outside** `.domain-kb/` and `.agents/skills/`. Store concise, paraphrased synthesis linked via `source_id` and `evidence_location`.

## 2. Knowledge Categories (13)

Organize notes across only the categories relevant to the project:
1. `Fundamentals` | 2. `Concepts` | 3. `Definitions` | 4. `Mathematical foundations` | 5. `Algorithms` | 6. `Implementation` | 7. `Worked examples` | 8. `Experimental procedures` | 9. `Troubleshooting` | 10. `Common misconceptions` | 11. `Limitations` | 12. `Advanced topics` | 13. `Research directions`.

## 3. Epistemic & Local-First Distinction Tags

Tag statements explicitly so assumptions and supplementary additions never masquerade as primary facts:
- **Authority & Distinction Tags (7):** `[PRIMARY MATERIAL]` (from user-provided primary sources; never apply when registry has 0 primary sources), `[SUPPLEMENTARY]` (external source), `[DERIVED]` (step-by-step derivation/synthesis), `[PROJECT POLICY]`, `[ASSUMPTION]`, `[CONFLICT]` (disagreement preserved visibly), `[UNVERIFIED]`.
- **Epistemic Granularity Tags:** `[VERIFIED FACT]`, `[DOCUMENTED REQUIREMENT]`, `[DERIVATION]`, `[INFERENCE]`, `[HYPOTHESIS]`, `[PROJECT-SPECIFIC]` (plus hardware `[SAFETY WARNING]`).
- **Default 5-Part Vietnamese Answer Structure** (use only relevant sections): `1. Nội dung theo tài liệu của bạn` · `2. Giải thích và phân tích` · `3. Kiến thức bổ sung từ nguồn ngoài` · `4. Điểm khác biệt hoặc mâu thuẫn` · `5. Nguồn tham khảo và vị trí trích dẫn`.

## 4. Required Knowledge Maps (`index.md`)

Use `./templates/knowledge-index-template.md` to maintain:
- **Concept Dependency Graph** (Mermaid or text adjacency list) + **Prerequisite Map**.
- **Topic-to-Source Mapping** (`topic -> [SRC-01, SRC-02]`) preserving `source_role` (`PRIMARY_USER_MATERIAL` vs `SUPPLEMENTARY_*`).
- **Topic-to-Skill Mapping** (`topic -> domain-<topic>-<role>`).
- **Manual User Notes Fence:** Put manual notes inside `<!-- USER-NOTES:START -->` ... `<!-- USER-NOTES:END -->`; `build_knowledge_index.py` preserves that block across rebuilds.

## 5. Progressive Retrieval via `build_knowledge_index.py` (Schema `2.2.0`)

Chunks are classified into 12 `chunk_type`s with `is_metadata_only`, `evidence_posture`, citation-resolved chunk `source_role`, `source_origin`, `primary_source_ids` (direct primary citations only), `linked_primary_source_ids` (supplementary metadata links), `supplementary_source_ids`, `provenance_status` (`PURE`, `SEPARATED_PRIMARY`, `SEPARATED_SUPPLEMENTARY`, `UNCERTAIN_MIXED`), `role_directive_warning`, `conflict_status`, and `has_safety_warning` (optionally annotated inline via `<!-- source_role: ... -->` and `<!-- conflict_status: ... -->` placed immediately above the section heading; stale directives cannot promote uncited or supplementary passages). Mixed primary+supplementary sections are partitioned cleanly when separable, or excluded under strict scopes as `UNCERTAIN_MIXED` (preserving sibling/excluded `safety_warnings`).

### Tier 1 — Scope-Filtered & Authority-Ranked Search
```text
python -B ./scripts/build_knowledge_index.py build --project-root "<PROJECT>"
python -B ./scripts/build_knowledge_index.py search --project-root "<PROJECT>" --query "ESP32-S3" --scope local_first --limit 5 --format compact
```
Supports `--scope local_first` (default) | `local_only` | `supplementary_only` | `all`, reconciles live canonical source eligibility (`substantive_eligible`, `publication_stage=RETRACTED`, `semantic_review_status=UNREVIEWED`, `verification_status`, file existence/hash with per-query memoized hashing) before returning `VERIFIED_ELIGIBLE` results (`STALE_EVIDENCE` when excluded; `HISTORICAL_ONLY` / `PARTIALLY_ANSWERABLE` for valid `historical_use_only=true` `OUTDATED` material), enforces relevance-scaled role bonuses (relevant `PRIMARY_USER_MATERIAL` outranks 20+ external refs while irrelevant partial local notes cannot beat genuinely relevant evidence), deduplicates mirror external works (`deduplicated_external_count`), surfaces `mixed_result_count`, `excluded_mixed_count`, `excluded_stale_count`, `active_conflicts`, `safety_warnings`, and `primary_limitation_note` (when `local_foundation_present=false` or historical/stale limits apply), and reports honest `answerability`, `index_generation_id`, and `content_sha256`.

### Tier 2 — Targeted Chunk Fetch with Provenance & Scope Verification
```text
python -B ./scripts/build_knowledge_index.py fetch --project-root "<PROJECT>" --chunk-id "<id>" --scope local_only --expected-generation "<gen>" --expected-sha256 "<sha>" --format compact
```
Loads ONLY the selected chunk, verifies generation/hash parity, reconciles live canonical eligibility and file drift (`STALE_SOURCE_DRIFT` on `RETRACTED`/`UNREVIEWED`/missing/changed citations while permitting intact `HISTORICAL_ONLY` material under `HISTORICAL_ONLY` posture), and fails closed (`SCOPE_VIOLATION`) when `--scope` (`local_only` or `supplementary_only`) excludes the fetched chunk.

## 6. SQLite FTS5 & Vietnamese Edge-Case Guarantees

Why raw FTS5 `MATCH` breaks in real engineering workspaces:
- `ESP32-S3` -> FTS5 parses `-` as column negation (`no such column: S3`).
- `C++` -> syntax error unquoted; `"C++"` drops `+` and matches bare `C`.
- `remove_diacritics 2` does **not** fold Vietnamese `đ`/`Đ` to `d`/`D` (`dien tu` misses `điện tử`).

How `build_knowledge_index.py` handles all three:
1. **Runtime FTS5 probe + JSON fallback:** Automatically falls back to pure-Python JSON search when FTS5 is unavailable (or with `--force-fallback`).
2. **Exact identifier pass:** Technical tokens containing `-`, `+`, `:`, `/`, or `.` (e.g., `ESP32-S3`, `C++`, `w:ins`, `AXI-Stream`) are matched case-insensitively with token boundary safety before FTS5 ranking.
3. **Vietnamese folding:** Stores Unicode NFC `body` plus `body_ascii` (NFD combining-mark stripping + explicit `đ/Đ -> d/D` mapping) computed strictly from **redacted** text so sensitive strings never leak into secondary fields.
4. **Escaped FTS5 queries + stable sort:** Escapes every FTS5 operator token outside SQL parameter binding, orders by `bm25(chunks_fts) ASC, chunk_id ASC`.
5. **WAL-safe snapshots:** Uses `DELETE` journal mode (and fails closed if `PRAGMA wal_checkpoint(TRUNCATE)` reports busy/incomplete before backup; backups use SQLite Backup API).
6. **Atomic rebuild & integrity check:** Rebuilds into a validated temporary DB, checks `chunks_fts` with `integrity-check` (`rank=1`), stores matching `index_generation_id` in both `kb_meta` and `index.json`, removes stale SQLite files when building in fallback mode, and preserves both `DOMAIN-MAPS` and `USER-NOTES` fences in `index.md`.
