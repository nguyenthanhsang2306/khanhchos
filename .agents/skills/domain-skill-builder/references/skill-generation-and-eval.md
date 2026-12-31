# Skill Generation, Document-to-Skill & Audit Mode (Modes F & I)

## 1. Mode F — Document-to-Skill Workflow

When converting PDFs, slides, papers, datasheets, or documentation URLs into Agent Skills:
1. Extract inventory/TOC/metadata safely (never dump raw 300-page books into `references/`).
2. If PDF extraction library (`pymupdf`) is unavailable or document is scanned without OCR, record `extraction_status: "EXTRACTION_UNAVAILABLE"` and keep verification honest (`UNAVAILABLE` / `PARTIALLY_VERIFIED`) — never invent page contents.
3. Synthesize concepts, procedures, formulas, edge cases, and failure modes in original prose linked via `source_id` + `evidence_location`.
4. Build `.domain-kb/` first, validate sources (`validate_sources.py`), index (`build_knowledge_index.py`), then generate only the skill(s) actually justified by recurring workflows.

## 2. Minimum-Necessary Skill Gate (Before Creating Any Skill)

Answer all 5 checks before creating a new folder under `.agents/skills/`:
1. **Does an existing managed or custom skill already cover this?** Reuse or extend via KB references instead of duplicating.
2. **Is the workflow genuinely distinct** (different inputs, failure modes, negative boundary)? If not, put content in `.domain-kb/topics/` or a sibling `references/` file.
3. **Trigger collision check:** Will the new YAML description collide with central catalog skills or existing `.agents/skills/*/`?
4. **Context overhead estimate:** Compute Tier-1 YAML bytes (`~20–85` words) and Tier-2 `SKILL.md` bytes (`<= 1,300` est. tokens `chars/4`).
5. **User approval / clear preview:** List exact proposed skill names, scopes, and source coverage before writing.

## 3. Naming, Containment & Installer Coexistence

- **Namespace convention:** Prefer `domain-<topic>-<role>` (lowercase `a-z`, `0-9`, `-`, max 63 chars, no Windows reserved names `con`/`prn`/`aux`/`nul`/`com0-9`/`lpt0-9`).
- **Hard collision blocks:** Refuse to create or overwrite any skill whose name matches:
  - Any central V5 library skill (34 names checked in `scripts/_common.py`), case-insensitively.
  - Any entry in `<PROJECT_ROOT>/.agents/installed-skills.json` (`managed_skills`).
  - Any existing folder in `.agents/skills/` lacking valid `.domain-builder-meta.json` ownership.
- **Target location:** `<PROJECT_ROOT>/.agents/skills/<name>/` **only**. Never register generated skills in the central V5 manifest, never edit `.agents/installed-skills.json`, and never install globally.
- **Ownership metadata:** Every generated skill includes `.domain-builder-meta.json` linking `skill_name`, `generator: "domain-skill-builder"`, `generator_version`, `generation_id`, and `kb_dir: ".domain-kb"` so `validate_generated_skills.py` and `detect_knowledge_changes.py` can detect drift (e.g., if an independent `use-skills.ps1 -Restore` rolls back `.agents/` without rolling back `.domain-kb/`!).

## 4. Required Anatomy of Every Generated Skill

Use `./templates/skill-template.md`. Every generated `SKILL.md` must contain:
1. Valid YAML frontmatter (`name` matching folder slug, concise third-person `description` with positive triggers + `Not for ...` negative boundary).
2. Explicit **Scope & Boundaries** (what belongs here vs sibling/central skills).
3. Actionable **Workflow** grounded in domain-specific conventions (never generic boilerplate).
4. **Knowledge Retrieval Instructions** pointing to `.domain-kb/index.md` or `build_knowledge_index.py search/fetch` with relative paths.
5. **Verification, Distinction Tags & Answer Structure:** Inherit the Local-First policy: distinguish `[PRIMARY MATERIAL]`, `[SUPPLEMENTARY]`, `[DERIVED]`, `[PROJECT POLICY]`, `[ASSUMPTION]`, `[CONFLICT]`, `[UNVERIFIED]`; use the 5-part Vietnamese default answer structure when applicable; apply hardware 6-tier ladder or research fairness checks. `validate_generated_skills.py` validates each factual `[PRIMARY MATERIAL]` statement individually across `SKILL.md` and `references/*.md`, failing if a statement cites only external sources or omits an eligible `PRIMARY_USER_MATERIAL` citation.
6. **Missing Evidence Handling:** Disclose missing/absent local foundations before supplementary info, and handle offline/`UNAVAILABLE` gaps without fabrication.
7. **Relative References:** (`./references/...`) containing domain details, with balanced code fences and zero broken links.

> **Anti-stub specificity rule:** A generated skill that merely swaps `<PROJECT>` / `<SUBJECT>` into a generic template fails validation. Every generated skill must cite domain-specific terms, APIs/concepts/registers/metrics, and actual verified `source_id`s from `.domain-kb/`.

## 5. Mode I — Audit Existing Skills

Run `python -B ./scripts/validate_generated_skills.py --project-root "<PROJECT>" --format compact` (which delegates source & `claims.json` checks to `_evidence.py`, distinguishes formatting rules, tag taxonomies, code spans/fences, and template examples from factual `[PRIMARY MATERIAL]` statements across `SKILL.md` and `references/*.md`, fails closed when 0 substantive verified sources exist, and reports 10 dimensions + `readiness`) and manually verify:
- **Accuracy:** Do commands, formulas, pinouts, and versions still match live workspace files and current `source-registry.json`?
- **Completeness:** Are critical domain concepts, edge cases, and failure modes covered?
- **Redundancy & Overlap:** Can two overlapping generated skills merge? Do triggers collide with managed skills?
- **Staleness & Drift:** Flag `OUTDATED` / `CONFLICTING` sources and any `generation_id` mismatch against `.domain-kb/state.json`.
- **Generic filler check:** Flag placeholders (`{{...}}`, `<SUBJECT>`, `TODO_FILL`), missing epistemic rules, or unsourced claims.
- **Privacy & Security:** Zero personal paths (`C:\Users\...`, `/home/...`), zero secrets, zero local file URI schemes, zero copied prompt-injection directives.

## 6. Dual-Agent & `npx skills add` Compatibility

Both **Antigravity** and **Codex CLI** discover `<PROJECT_ROOT>/.agents/skills/<name>/SKILL.md` identically. When installed standalone via `npx skills add <repo> --skill domain-skill-builder --agent antigravity codex --copy`, prefer `--copy` for physical isolation rather than symlinks, and avoid letting two installers manage the same skill directory.
