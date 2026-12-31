# Incremental Knowledge Update & Three-Way Preservation (Mode H)

## 1. Natural-Language Triggers

Activate Mode H on requests such as:
- `"Update knowledge"` / `"Cập nhật kiến thức môn này"`
- `"Có tài liệu mới, hãy đọc và bổ sung"`
- `"Đồng bộ skill với source code hiện tại"`
- `"Kiểm tra kiến thức lỗi thời"`
- `"Sync KB and skills with latest docs"`

No background daemon, watcher, or scheduled task is ever created. Updates run strictly on explicit user request.

## 2. Ownership State (`.domain-kb/state.json`)

Maintained exclusively by `scripts/detect_knowledge_changes.py`:
- `schema_version`: `"1.0.0"`
- `project_root_tag`: relative label (never leaks private username)
- `generator`: `"domain-skill-builder"`, `generator_version`: `"5.0.0-db4"`
- `generation_id`: unique transaction/snapshot ID shared with each generated skill's `.domain-builder-meta.json`
- `updated_utc`: ISO-8601 UTC timestamp
- `sources`: map of normalized relative path -> `{sha256, size, mtime_epoch}`
- `kb_files`: map of `.domain-kb/` relative path -> `sha256` (includes `claims.json` under three-way protection; excludes runtime artifacts `state.json`, `research-state.json`, `index.json`, `index.md`, `kb.sqlite*`, `.tx.lock`, `backups/`, `_proposed/`, `conflicts/`, `reports/`, `extracts/`)
- `generated_skills`: map of builder-owned skill name -> `{files: {rel_path: sha256}, tree_sha256, generation_id}`

## 3. Three-Way Edit Preservation Matrix

Compare `(recorded_hash, live_hash, source_status)` before mutating any generated skill file:

| Condition | Classification | Required Action |
|---|---|---|
| `live == recorded` | `SAFE_TO_UPDATE` | Update allowed after backup |
| `live != recorded` AND mapped sources unchanged | `USER_MODIFIED_PRESERVE` | **Preserve user file untouched** |
| `live != recorded` AND mapped sources changed (or proposed differs) | `CONFLICT_USER_AND_SOURCE` | **Preserve user file**; write `.conflict.diff` for human merge |
| `state.json` missing, corrupted JSON, wrong schema, or foreign | `REFUSE_CORRUPT_OR_FOREIGN_STATE` | **Fail closed (exit 2)**; refuse all overwrites |
| Live `.domain-builder-meta.json` `generation_id != state.json` | `DRIFT_GENERATION_ID` | Warn & require explicit reconciliation (catches `.agents/` rollback mismatch!) |
| Skill directory exists without builder ownership / managed by central installer | `UNMANAGED_REFUSED` | **Never modify or delete** |
| Previously indexed source file removed or renamed | `STALE_SOURCE` | Mark referencing KB entries `OUTDATED`/stale; inspect provenance before removing |

## 4. 10-Step Safe Update Pipeline

1. **Inspect current state:** Verify `.domain-kb/source-registry.json` and `.domain-kb/state.json` (`diff` fails closed if corrupt).
2. **Compute source hashes, stale claims & stale supplementary mappings:** Run `python -B ./scripts/detect_knowledge_changes.py diff --project-root "<PROJECT>" --format compact` (outputs `stale_claims`, `primary_sources_changed`, `stale_supplementary_mappings`, and `reassess_supplementary_sources`).
3. **Identify new/changed/deleted sources:** Focus strictly on delta files — do not re-read unchanged docs; when local primary docs change or arrive, invalidate dependent external mappings (`research_planner.py upgrade-depth` moves affected links into `stale_external_mappings` and `invalidated_claims`), reassess supplementary relevance, and **never** auto-promote external/cached sources to `PRIMARY_USER_MATERIAL`.
4. **Map impacted KB notes & skills:** Use `source-registry.json` (`local_path` -> union of `relevant_topics`) and topic-to-skill maps.
5. **Read only affected sections:** Extract changed sections via `extract_document.py`, preserving `OCR_REQUIRED` / `EXTRACTION_FAILED` honesty when unreadable.
6. **Verify new facts & conflicts:** Update `claims.json` hashes, run `validate_sources.py`; log contradictions in `.domain-kb/conflicts.md`.
7. **Git Privacy & Staging:** Ensure `git_privacy.py verify` passes (`apply_update`, `snapshot`, and `research_planner` fail closed on tracked/staged KB). Stage proposed updates in `.domain-kb/_proposed/` and run `apply-update --dry-run`.
8. **Backup + Journaled Swap (locked via `.domain-kb/.tx.lock`):** Refuses pending transactions or `DRIFT_GENERATION_ID`, checkpoints SQLite fail-closed (using SQLite Backup API for backup), snapshots `.domain-kb/` (excluding `backups/`/`_proposed/`) and builder-owned `.agents/skills/<name>/` into `.domain-kb/backups/<tx_id>/`, applies **three-way preservation to BOTH `.domain-kb/` and skill files** (emitting unique `<name>__<rel>__<hash8>.conflict.diff` on conflicts, never overwriting user-added or user-deleted baselines), rechecks live hashes right before commit, and updates `generation_id`.
9. **Rebuild index & validate:** Run `build_knowledge_index.py build` and `validate_generated_skills.py`.
10. **Verify idempotency:** Re-running `diff` immediately after commit reports zero pending updates.

*Note on first claim:* Initial `snapshot --skills "<csv>"` requires explicit `--adopt-new` to adopt brand-new directories lacking `.domain-builder-meta.json` (central/managed skills remain hard-blocked). Rollback preflights every journal entry and refuses with `POST_COMMIT_MODIFIED` if live files were edited after commit.

## 5. Rollback & Recovery Commands

```text
python -B ./scripts/detect_knowledge_changes.py backup --project-root "<PROJECT>"
python -B ./scripts/detect_knowledge_changes.py rollback --project-root "<PROJECT>" --tx-id "<TX_ID>"
python -B ./scripts/detect_knowledge_changes.py recover --project-root "<PROJECT>"
```

Rollback restores `.domain-kb/` and **only** builder-owned skill directories recorded in that transaction journal. It never touches central-installer managed skills or `.agents/installed-skills.json`.

## 6. Interaction with `use-skills.ps1`

- `use-skills.ps1 -Verify` warns `UNMANAGED` on builder-generated skills (does not fail solely because they exist).
- `use-skills.ps1 -Upgrade` and `-Remove` never touch builder-generated skills.
- `use-skills.ps1 -Backup` / `-Restore` snapshots the entire `.agents/` tree; after any `-Restore`, immediately run `validate_generated_skills.py` and `detect_knowledge_changes.py diff` to detect any `DRIFT_GENERATION_ID` between `.agents/` and `.domain-kb/`.
