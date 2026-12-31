# Workspace Discovery, Gap Analysis & Source Verification

## 1. Local Discovery (Phase A — Bounded & Safe)

Run `python -B ./scripts/inspect_workspace.py --project-root "<PROJECT>" --format compact` first (emits `local_discovery` inventory, duplicate version alerts, document dependencies, chapters/objectives, and potential conflicts).
Inventory without loading huge files whole:
- **Documents:** PDF, DOCX, PPTX, XLSX, Markdown, LaTeX, Jupyter Notebook (`.ipynb`).
- **Software:** Source files, `README`, `docs/`, configs, manifests (`pyproject.toml`, `package.json`, `CMakeLists.txt`, lockfiles), tests.
- **Hardware:** Datasheets, schematics, `.ioc`, `sdkconfig`, `partitions.csv`, Verilog/SystemVerilog/VHDL, `run.do`, constraint files (`.xdc`, `.qsf`).
- **Existing Skills & State:** `.agents/skills/`, `.agents/installed-skills.json` (read-only), `.domain-kb/source-registry.json`, `.domain-kb/state.json`.

Never read `.env`, `*.pem`, `*.key`, credentials, or private tokens. Respect `--max-files` and `--max-read-bytes`. Prefer TOC/headings, keyword search, and bounded slices over full-file reads. Files under external cache directories (`cache/`, `external/`, `downloads/`, `web_cache/`) retain `source_origin="EXTERNAL_DOWNLOADED_LOCAL"` and cannot auto-promote to `PRIMARY_USER_MATERIAL`.

## 2. Knowledge Gap Analysis (Phase C)

Before any external lookup, map user-provided materials (Phase B) preserving original terminology, notation, and exact locators, then classify gaps via `research_planner.py record-gap`:
1. `MISSING_PREREQUISITE` | `INSUFFICIENT_EXPLANATION` | `MISSING_EXAMPLE` | `MISSING_DERIVATION`
2. `IMPLEMENTATION_GAP` | `OUTDATED_INFORMATION` | `CONFLICTING_EVIDENCE` | `SAFETY_CRITICAL_GAP` | `RESEARCH_EXTENSION`
3. Also separate existing local knowledge, experimental requirements, version/board constraints, and unverified assumptions.

## 3. Targeted External Research Strategy (Phase D)

Search externally **only** when `research_planner.py check-external-gate` identifies a gap, verification need, safety concern, or explicit external request (`local_only_mode=true` blocks external lookup). Every supplementary source must declare `supported_local_topics`, `knowledge_gap_ids` (resolved against active `research-state.json` gaps with overlapping topics, or explicit `MISSING_PREREQUISITE` link), `primary_source_ids`, additional knowledge provided, and conflict agreement. Unlinked or off-topic external sources trigger `OFF_TOPIC_EXTERNAL_DRIFT` / `GAP_TOPIC_MISMATCH` and are excluded from depth completion (`QUICK`/`STANDARD`/`DEEP`).
- **Sanitize queries first:** Strip private code, unpublished hypotheses, internal codenames, filenames containing secrets, and personal identifiers.
- **Start focused:** Target only the sources required to close identified gaps—never collect unrelated popular sources.
- **Priority ladder:**
  1. Official specifications, chip datasheets, Technical Reference Manuals, standards.
  2. Official framework/library documentation and maintainer GitHub repositories.
  3. Peer-reviewed papers (CVPR/ICLR/NeurIPS/ECCV/ACL/IEEE/ACM) and open textbooks.
  4. Reputable university courses (e.g., MIT OCW, Stanford, university syllabi).
  5. Maintainer examples and reproducible reference implementations.
  6. Community references (only when higher tiers lack coverage; never sole basis for safety/hardware facts).
- **HTTP-200 Silent Failure Traps:** HTTP `200` does NOT prove valid content. Check payload schema (`arXiv` error entries titled `Error`, `Europe PMC` `errCode`, empty XML `<body>`, paywall login HTML pages, `OpenCitations` returning `[{"count":"0"}]` on missing DOIs).

## 4. Source Credibility Taxonomy (7 Classes)

| Class | Meaning | Primary Trust |
|---|---|---|
| `PRIMARY_SOURCE` | Original standard, datasheet, TRM, official spec, original paper | Highest |
| `OFFICIAL_DOCUMENTATION` | Vendor/maintainer official docs & API references | High |
| `PEER_REVIEWED` | Published peer-reviewed conference/journal paper | High |
| `UNIVERSITY_MATERIAL` | University syllabus, OCW lectures, open textbooks, course labs | High (for courses) |
| `MAINTAINER_REFERENCE` | Official repo examples, reference code, release notes | Medium–High |
| `COMMUNITY_REFERENCE` | Blogs, Q&A, tutorials, third-party mirrors | Low–Medium (cross-check) |
| `UNVERIFIED` | Unchecked URL, memory mention, or inaccessible citation | Lowest (flag clearly) |

## 5. Verification Status vs Extraction Depth & Semantic Review

Keep *existence*, *hash integrity*, *machine extraction depth*, *semantic review*, and *claim verification* strictly distinct — see **[evidence-model.md](./evidence-model.md)** for the full 10-stage ladder, 10 evidence dimensions, and `claims.json` schema.

- **Extraction script:** Run `python -B ./scripts/extract_document.py --file "<DOC>" --project-root "<P>" --format compact` to extract PDF (`pymupdf` optional), Markdown, HTML, DOCX/PPTX/XLSX, TXT, LaTeX, `.ipynb`, or source code with per-page OCR detection (`OCR_REQUIRED` when text layer is missing/sparse) and `semantic_review_status: "UNREVIEWED"` until reviewed.
- **Registry & Claims Validation:** Record `schema_version: "2.0.0"` sources in `.domain-kb/source-registry.json` and claim mappings in `.domain-kb/claims.json`, then run `validate_sources.py`.
- **Hard rules:** `METADATA_ONLY`, `ABSTRACT_READ`, `OCR_REQUIRED`, `EXTRACTION_FAILED`, `UNREVIEWED`, `OUTDATED`, `CONFLICTING`, `REJECTED`, and `UNAVAILABLE` never satisfy the substantive verified gate (`READY` requires reviewed substantive evidence and validated `claims.json`).

## 6. Conflict Resolution Rubric

When two sources disagree:
1. Record both claims, exact `source_id`, `evidence_location`, and version/date in `.domain-kb/conflicts.md`.
2. Check if disagreement stems from **version drift** (e.g., ESP-IDF v4 vs v5, PyTorch 1 vs 2), **board/silicon revision**, or **scope/conditions** (IID vs CIL, single-core vs dual-core).
3. Prefer `PRIMARY_SOURCE` / `OFFICIAL_DOCUMENTATION` matching the project's exact version.
4. If evidence remains inconclusive, keep BOTH viewpoints flagged `[CONFLICTING]` — never pick one silently.

## 7. Offline Fallback Workflow

When offline or external access is unavailable:
- Index and synthesize strictly from verified local workspace files.
- Emit a structured `Missing External Sources` list with exact sanitized search queries the user can run later.
- Mark all unchecked claims `[UNVERIFIED]` and unresolved external specs `UNAVAILABLE` (zero memory fabrication).
