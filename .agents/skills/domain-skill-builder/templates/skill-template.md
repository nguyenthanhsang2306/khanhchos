---
name: domain-topic-role
description: Use when <specific domain task, artifact, or question grounded in verified sources>. Not for <adjacent non-matching tasks, central library maintenance, or direct unrelated workflows>.
---

# Domain Role Title

Concise one-line mission statement tailored strictly to this project/subject.

## Scope & Boundaries

- **Owns:** Specific domain workflows, artifact formats, and project-local conventions.
- **Does NOT own:** Out-of-scope tasks (route to sibling project skill or central library skill if installed).
- **Local-First & Distinction Stance:** Treat user-provided primary materials as primary authority; never present external knowledge as originating from local files. Distinguish `[PRIMARY MATERIAL]`, `[SUPPLEMENTARY]`, `[DERIVED]`, `[PROJECT POLICY]`, `[ASSUMPTION]`, `[CONFLICT]`, `[UNVERIFIED]` (plus 7-tier engineering ladder `DESIGN_ONLY`..`HARDWARE_VERIFIED` + `DATASHEET_VERIFIED` provenance when applicable).

## Default Response Format (Use Relevant Sections Only)

Reply in Vietnamese by default (preserving English technical terms, identifiers, and commands) using only relevant sections concisely:
1. `Nội dung theo tài liệu của bạn` (`[PRIMARY MATERIAL]`)
2. `Giải thích và phân tích` (`[DERIVED]` / `[ASSUMPTION]`)
3. `Kiến thức bổ sung từ nguồn ngoài` (`[SUPPLEMENTARY]`)
4. `Điểm khác biệt hoặc mâu thuẫn` (`[CONFLICT]`)
5. `Nguồn tham khảo và vị trí trích dẫn` (`source_id` + locator)

## Workflow

1. Check active project context and exact constraints/versions before answering.
2. Retrieve verified domain facts from `.domain-kb/` before relying on memory (`--scope local_first` default; use `--scope local_only` for strict local queries).
3. Execute domain-specific reasoning/checks using actual conventions from verified sources.
4. State verification evidence, conflicts/safety overrides, open assumptions, and concrete next checks.

## Knowledge Retrieval

- Start with compact navigation in `.domain-kb/index.md`.
- Prefer targeted Tier-1/Tier-2 search (adjust path if builder lives elsewhere):
  - `python -B .agents/skills/domain-skill-builder/scripts/build_knowledge_index.py search --project-root . --query "<term>" --scope local_first --limit 5 --format compact`
  - `python -B .agents/skills/domain-skill-builder/scripts/build_knowledge_index.py fetch --project-root . --chunk-id "<id>" --format compact`
- Cite exact verified `source_id` and `evidence_location` from `.domain-kb/source-registry.json` and `.domain-kb/claims.json`.

## Missing Evidence & Safety Handling

- If offline or a source is `UNAVAILABLE` / `ABSTRACT_ONLY` / `METADATA_ONLY` / `OCR_REQUIRED` / `EXTRACTION_FAILED`, state the gap explicitly and do not fabricate citations, page numbers, outputs, or measurements.
- If sources conflict, report both viewpoints from `.domain-kb/conflicts.md` with version/scope conditions.
- Never flash hardware, launch GPU training, edit central library manifests, or leak private code/unpublished ideas externally.

## References

- Core domain notes: `.domain-kb/index.md` (project-root relative path; do not use fragile `../../` links).
- Add skill-local `./references/<topic>.md` links for deep checklists or tables.
