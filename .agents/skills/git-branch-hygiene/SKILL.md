---
name: git-branch-hygiene
description: >-
  Maintain clean multi-branch Git workflows, inspect branch contents read-only
  without mutating working trees, protect template main branches, prevent
  cross-branch contamination, and sync repositories across local machines,
  GitHub, Kaggle, and Colab. Use when inspecting branches, branching, staging,
  merging, or fixing cloud notebook sync. Do NOT use for algorithm debugging,
  hardware diagnostics, or skill authoring.
---

# Git Branch Hygiene & Cloud Sync

Keep multi-project repositories strictly isolated per branch, inspect cross-branch differences safely without mutating the working tree, protect template `main` branches, and sync cloud GPU notebooks reliably.

## Read-Only Inspection vs. Mutating Branch Commands

Never chain read-only `git status` with mutating `git checkout` or `git pull` (and never use POSIX `&&` chains in PowerShell 5.1).

```powershell
# Read-only cross-branch inspection (0 checkout, 0 pull, 0 file writes)
# Note: git status exits 0 even on dirty repos—always inspect its output lines
git status --porcelain=v1 --branch --untracked-files=all
git branch -a
git diff --cached --name-status
git show main:README.md
git diff main <target-branch>        # Two-tip snapshot diff between main HEAD and target HEAD
git diff main...<target-branch>     # Changes on target since common merge-base ancestor
```

```powershell
# Explicit branch creation (run step-by-step ONLY when mutating branch state is requested)
git checkout main
git pull origin main
git checkout -b <feature-branch>
```

## Core Rules

| Rule | Why It Matters | Enforcement Check |
| :--- | :--- | :--- |
| **Read-Only Audit First** | Silent `checkout`/`pull` or file writes violate inspection requests and risk dirty worktrees | Use `git show <branch>:<path>` and `git diff` with zero `checkout`/`merge`/`push` |
| **Know `..` vs `...` Diffs** | `A B` compares branch tips; `A...B` isolates changes on `B` since common ancestor | State which comparison semantic matches the user's question |
| **Deliverable Scope Only** | Cleanup questions may ask *which* files to submit rather than asking to delete files | List exact deliverables (e.g., `solution.py`); never delete or archive unless asked |
| **Protect Template `main`** | Merging experiment dumps into `main` pollutes future branches | Never merge topic branches onto `main` unless upgrading shared scaffolding |
| **Clean `.gitignore` Ladder** | `outputs/*` hides subdirectories unless each parent directory is unignored before `!file` | Unignore parent directories first (see reference `.gitignore` template) |
| **Worktree Local Isolation** | Personal AI tools belong in Git's local exclude, not shared `.gitignore` or commits (`git add .`) | Append `/.agent/`, `/.agents/`, `/AGENTS.md`, `/PROJECT_STATE.md`, `/progress.md`, `/skills-lock.json`, `/use-skills.ps1` via `git rev-parse --git-path info/exclude` (preserve existing lines; never hide `src/`/`tests/`/`docs/`/`README.md`; warn on tracked files without untracking); verify with `git check-ignore` + `git status` |

For file migration across branches, working `.gitignore` exception patterns, opt-in `.git/info/exclude`, and cloud sync snippets, see [multi-branch-and-cloud-sync.md](./references/multi-branch-and-cloud-sync.md).

## Cloud Notebook Sync (Kaggle / Colab)

- Make notebook setup cells **idempotent**: detect if already inside the repo folder before pulling, rather than nesting clones (`repo/repo/`) or wiping `data/` and `outputs/`.
- Persist long Colab runs by syncing `outputs/` to Google Drive after each seed/config and restoring finished runs on reconnect.
- When hitting cloud commit race errors (e.g., Kaggle `ConcurrencyViolation`), verify remote branch state and pull cleanly before re-committing.

## Verification Before Pushing

1. Run `git branch --show-current`, `git status -s`, and `git diff --name-status main`.
2. Confirm zero stray notebooks, `.bak` clutter, or untracked multi-MB binaries exist in staged changes.
3. Verify the exact commit target before pushing (never push without explicit user intent).
