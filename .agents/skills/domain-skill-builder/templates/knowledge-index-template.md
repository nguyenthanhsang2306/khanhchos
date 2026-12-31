# Knowledge Base Index

> Auto-indexed by `domain-skill-builder` (`build_knowledge_index.py`). Edit manual notes ONLY inside the `USER-NOTES` fence below so rebuilds preserve them.

## 1. Domain Summary

- **Project / Subject:** `<replace-with-domain-name>`
- **Operating Mode(s):** `<A..J>` | **Research Depth:** `<QUICK | STANDARD | DEEP>`
- **KB Schema Version:** `2.2.0`
- **Last Indexed (UTC):** `<YYYY-MM-DDTHH:MM:SSZ>`
- **Retrieval Backend:** `<sqlite-fts5 | json-fallback>`
- **Scopes:** `--scope local_first` (default) | `local_only` | `supplementary_only` | `all`

<!-- DOMAIN-MAPS:START -->
## 2. Concept Dependency Graph & Prerequisite Map

```mermaid
flowchart LR
    CORE["Foundations"] --> NEXT["Core Topic"]
```

| Topic | Prerequisites | Knowledge Category | Maturity / Status |
|---|---|---|---|
| `<topic-slug>` | `<prereq>` | `Concepts` | `[VERIFIED FACT]` / `[UNVERIFIED]` |

## 3. Topic-to-Source Mapping

| Topic | Source IDs | Source Role | Primary Class | Verification Status |
|---|---|---|---|---|
| `<topic-slug>` | `SRC-01` | `PRIMARY_USER_MATERIAL` | `UNIVERSITY_MATERIAL` | `LOCAL_VERIFIED` |

## 4. Topic-to-Skill Mapping

| Topic | Project-Local Skill | Role |
|---|---|---|
| `<topic-slug>` | `domain-<topic>-<role>` | Primary workflow |
<!-- DOMAIN-MAPS:END -->

## 5. Quick Files

- Source Registry: `./source-registry.json`
- Claim Evidence Map: `./claims.json`
- Research Plan State: `./research-state.json`
- Ownership State: `./state.json`
- Glossary: `./glossary.md`
- Formulas: `./formulas.md`
- Common Errors: `./common-errors.md`
- Conflicts: `./conflicts.md`

<!-- USER-NOTES:START -->
## 6. User Notes (Preserved Across Rebuilds)

Add project-specific notes or manual pointers here.
<!-- USER-NOTES:END -->
