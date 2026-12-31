# Project Knowledge State Summary

> Human-readable summary accompanying machine ledger `.domain-kb/state.json`. Do not store secrets, tokens, or personal credentials here.

## 1. Identity & Mode

- **Project Label:** `<sanitized-project-label>`
- **Operating Mode(s):** `<A..J>` | **Research Depth:** `<QUICK | STANDARD | DEEP>`
- **Domain Stack / Topic:** `<stack-or-subject>`
- **Generation ID:** `<generation-id>`
- **Last Verified UTC:** `<YYYY-MM-DDTHH:MM:SSZ>`

## 2. Verified vs Missing Knowledge

- **Substantive Verified Sources:** `<count>` (`LOCAL_VERIFIED`: `<n>`, `ONLINE_VERIFIED`: `<n>`, `PARTIALLY_VERIFIED`: `<n>`)
- **Local-First Foundation:** `<PRIMARY_USER_MATERIAL count>` primary sources | `local_only_mode`: `<YES | NO>` | Knowledge gaps open: `<count>`
- **Non-Substantive / Unreadable:** `<METADATA_ONLY / ABSTRACT_READ / OCR_REQUIRED / UNAVAILABLE>`
- **Overall Readiness:** `<READY | READY_WITH_LIMITATIONS | NOT_READY>`
- **Active Conflicts & Safety Overrides:** `<count>` (details in `.domain-kb/conflicts.md`; never suppress `SAFETY_OVERRIDE_REQUIRED`)

## 3. Active Project-Local Skills

| Skill Name | Owner | Generation ID Match | Role |
|---|---|---|---|
| `domain-<topic>-<role>` | `domain-skill-builder` | `YES` | `<role>` |

## 4. Safety & Isolation Status

- Central `.agents/installed-skills.json` untouched: `YES`
- `.domain-kb/` excluded from Git (`.git/info/exclude`): `<YES | PENDING_USER_CHECK>`
- Last validation exit code (`validate_generated_skills.py`): `<0 | non-zero>`
- Last backup transaction ID: `<tx_id>`
