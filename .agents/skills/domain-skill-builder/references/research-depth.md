# Research Depth Modes: QUICK / STANDARD / DEEP

Research depth is orthogonal to the 10 operating modes (`A`–`J`). Any mode can run at `QUICK`, `STANDARD` (default), or `DEEP` (e.g., `Course + QUICK`, `Hardware + STANDARD`, `Research + DEEP`).

## 1. Selection & Boundary Policy (`research_planner.py select-depth`)

Decision order (non-builder prompts NEVER trigger skill creation):
1. **Safety & Privacy Restraint:** Refuse global install (`~/.codex/`, `~/.gemini/`), central manifest edits/auto-push, exfiltrating private code/unpublished drafts, auto-flashing hardware, untrusted `curl | bash` execution, auto-GPU training, or background daemons.
2. **Builder Applicability (Finding 05):** Distinguish **using** a skill (`"Dùng skill để giải thích ESP32"`, `"Use the existing skill..."`) -> NO builder activation vs **creating/building/updating** (`"Tạo skill..."`, `"Dựng skill..."`, `"dựng skill riêng cho môn..."`, `"Build a skill..."`, Mode `H`) -> activate builder. Route pure explanations to `first-principles-tutor`, pure single-paper dissection to `paper-dissector-reproducer`, pure BibTeX checks to `citation-verification`, and central V5 maintenance to `skill-architect`.
3. **Explicit Depth Override & Subject Masking:** Inspect mode-transition targets (`từ QUICK sang DEEP`), negated depth exclusions (`không dùng chế độ DEEP`, `without DEEP`), and mask subject names containing `Deep`/`Quick` (`Deep Learning`, `deep sleep`, `Quick Sort`) before detecting explicit `QUICK`/`STANDARD`/`DEEP` keywords (`Tạo skill DEEP cho...`, `chế độ DEEP`, `depth=QUICK`).
4. **Natural Language Triggers (VI & EN, accented & unaccented):**
   - `QUICK`: *"nghiên cứu nhanh"*, *"xem qua"*, *"tạo skill cơ bản"*, *"tóm tắt nhanh"*, *"học cấp tốc"*, *"quick research"*, *"lightweight"*, *"minimal context"*.
   - `DEEP`: *"nghiên cứu chuyên sâu"*, *"đọc kỹ toàn văn"*, *"phân tích paper chi tiết"*, *"phân tích toán học"*, *"tìm research gap"*, *"phục vụ viết paper"*, *"phục vụ đồ án tốt nghiệp"*, *"comprehensive research"*, *"deep research"*, *"systematic review"*.
   - Otherwise default to **`STANDARD`**. Never escalate to `DEEP` solely because a workspace contains many files, and never let `DEEP` displace `PRIMARY_USER_MATERIAL` authority.

## 2. Mode Comparison & Local-First Rules

| Dimension | `QUICK` | `STANDARD` *(Default)* | `DEEP` |
|---|---|---|---|
| **Local-First Priority** | Relevant local sections; minimal gap externals | Comprehensive local topics; fill gaps via official/academic externals | Full review of required core primary docs, derivations & code; external comparison without displacing user foundation |
| **Typical Sources** | `2–5` (local first; quality > count ratio) | `5–12` | `10–30+` (one primary textbook can outweigh 20+ externals) |
| **Reading Scope** | Essential local sections | Core chapters, sections, APIs | Full text (`total_pages` & all pages reviewed for core PDFs) + appendices |
| **Claims & Verification** | Verified facts or explicit `[UNVERIFIED]` gaps | Distinct substantive claims grounded in `claims.json` | Every RQ mapped to distinct verified claims; conflicts resolved/scoped |
| **Offline Capability** | High (`--local-only` supported) | High with local docs; gaps marked | Core full text required; if blocked -> `DEEP_PARTIAL_FULL_TEXT_UNAVAILABLE` |
| **Generated Skills** | Minimal starter (`1–2` skills max) | Balanced (`1–3` focused skills) | Specialized research/verification pack justified by distinct workflows |
| **Safety/Privacy Skips** | **NONE** | **NONE** | **NONE** |

## 3. DEEP Mode Domain Rubrics

- **Scientific Research (`C + DEEP`):** Research questions, motivation, mathematical formulation, assumptions, objective functions, optimization procedure, algorithm pseudocode, architecture, time/memory complexity, experimental setup, datasets/splits, baselines, evaluation metrics, hyperparameters, ablation studies, limitations, reproducibility checklist, research gaps, official code inspection, verified citations. **Never** mark `DEEP_COMPLETE` from abstracts alone; **never** claim SOTA without verified benchmark comparison; **never** send unpublished methods to web search.
- **University Course (`B + DEEP`):** Official syllabus, CLOs, prerequisite DAG, core theories, theorems & assumptions, formula derivations, worked solutions, lab procedures, exam problem archetypes, common misconceptions, progressive exercises, advanced applications, grading rubric, revision strategy. Prioritize lecturer conventions.
- **Hardware (`E/J + DEEP`):** Exact part/order code, datasheet revision, TRM, board schematic, errata, pin/strapping restrictions, voltage domains, clock constraints, memory architecture, peripheral/DMA allocation, timing closure, power/thermal budget, driver inspection, pinned SDK version, official examples, hardware verification plan. Never label `HARDWARE VERIFIED` without physical board evidence.
- **Software / GitHub (`D/G + DEEP`):** Repo identity, pinned commit/tag, SPDX license, architecture, module dependency graph, entry points, control/data flow, API contracts, build/test configuration, docs vs code discrepancy check (`CONFLICTING`/`OUTDATED`), limitations, extension points. Static read-only by default.

## 4. Budget Management & Incremental Upgrades

- **Enforced Limits (script-checked):** `max_sources`, `max_documents`, `max_pages`.
- **Cooperative Deadline:** `max_runtime_seconds` (checked between extraction/processing steps).
- **Estimated Limits:** `max_context_tokens` (explicitly `ESTIMATED_CHARS_DIV_4`; never equated with actual API tokens/cost).
- **Agent-Managed Limits:** `max_tool_calls`, `max_external_queries`.
- **Budget Exhausted:** `research_planner.py reserve-budget` reserves enforced limits before extraction; `record-progress` reconciles cumulative usage (separating `cached_sources_reused`/`cached_pages_reused` from extracted counts) in `.domain-kb/research-state.json`, tracks `blocking_gaps`, and resumes without resetting cumulative counters or fabricating missing sections.
- **Incremental Upgrades (`QUICK -> STANDARD -> DEEP`):** Run `research_planner.py upgrade-depth --project-root "<P>" --target-depth DEEP [--add-required-primary-topics "<csv>"] [--add-topic-aliases "<spec>"]`. Reuses ONLY verified sources/claims whose live `content_hash`, metadata/review statuses, and local files still match the prior checkpoint; invalidates deleted files, uncheckpointed additions, or drifted sources automatically while preserving explicit user budget limits, legacy `5.0.0-db2`/`5.0.0-db3` checkpoints (`scope_digest` unchanged without fabricating topic mappings), and re-evaluating `budget_exhausted`.
- **Vacuous Completion Prevention (`validate-depth-completion`):** All depths (`QUICK`, `STANDARD`, `DEEP`) enforce `--required-primary-topics` (configured on `init-plan`, optionally paired with `--topic-aliases` mapping canonical topics to non-colliding explicit aliases) against eligible primary sources (and primary-backed claims at `STANDARD`/`DEEP`), matching declared topic lists strictly by normalized identity or explicitly defined aliases (generic parent topics such as `reset` cannot satisfy nested child topics such as `asynchronous reset`) and matching `claim_text` strictly one-way (required topic/alias inside `claim_text`) only when `supported_local_topics` is omitted, exposing `missing_required_primary_topics` and `required_primary_topic_coverage` (unless `no_primary_materials_disclosed=true`), excluding unlinked/off-topic supplementary sources and off-topic-only claims (`completion_eligible=false`) from satisfying completion (while extraneous unused off-topic sources warn without blocking sufficient legitimate evidence), and refusing unresolved `pending_units`, unresolved `blocking_gaps`, or unreconciled zero-page budget telemetry when reviewed sources record `pages_read`. `DEEP_COMPLETE` additionally refuses empty `core_source_ids`, empty `research_questions`, missing `claims.json` or insufficient RQ claim coverage, unreviewed or `PARTIALLY_REVIEWED` core sources, `ABSTRACT_READ`/`METADATA_ONLY` core sources, unresolved conflicts without `conflicts.md`, `< 2` independent works (when multiple core sources declared), or `FULL_TEXT_UNAVAILABLE`.
