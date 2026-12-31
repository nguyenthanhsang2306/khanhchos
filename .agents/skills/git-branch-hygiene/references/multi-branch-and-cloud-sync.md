# Multi-Branch Git & Cloud GPU Sync Playbook

Operational recipes for read-only branch comparison, multi-branch repositories, `.gitignore` exceptions, and cloud notebook synchronization.

## 1. Read-Only Comparison & Clean Branching

Use non-mutating commands whenever inspecting another branch without altering disk state:
- **Inspect file at another branch:** `git show main:README.md`
- **Compare two branch tips directly (current snapshot differences):** `git diff main esp32-s3-n16r8`
- **Compare changes introduced since common ancestor (`merge-base`):** `git diff main...esp32-s3-n16r8`
- **Summarize modified paths:** `git diff --name-status main esp32-s3-n16r8`

Only run mutating branch switches when explicitly starting or updating a branch:
```powershell
git checkout main
git pull origin main
git checkout -b <new-experiment-branch>
```

If an active branch accidentally inherited files from a sibling branch:
1. Diff against the template baseline: `git diff --name-only main`
2. Inspect which files belong strictly to the sibling branch.
3. Move valuable misplaced work to its target branch **before** removing it from the current branch:
   ```powershell
   # Save misplaced file onto target branch
   git checkout <target-branch>
   git checkout <source-branch> -- <path/to/file>
   git add <path/to/file>
   git commit -m "chore: move <file> to <target-branch>"

   # Remove leftover file from source branch
   git checkout <source-branch>
   git rm <path/to/file>
   git commit -m "chore: remove unrelated <file> from <source-branch>"
   ```

### Local Pre-Push Hook to Lock Template `main`
Guard `main` locally against accidental experiment pushes by saving this hook at `.git/hooks/pre-push` (LF line endings):
```sh
#!/bin/sh
while read local_ref local_sha remote_ref remote_sha; do
  if [ "$remote_ref" = "refs/heads/main" ] && [ "${ALLOW_MAIN_PUSH:-0}" != "1" ]; then
    echo "Blocked: direct push to template 'main'. Use a feature branch or set ALLOW_MAIN_PUSH=1."
    exit 1
  fi
done
```

---

## 2. Standard `.gitignore` & Opt-In `.git/info/exclude`

In Git, once a rule ignores a parent directory (`outputs/*`), Git never descends into `outputs/checkpoints/` unless each parent directory along the path is explicitly unignored **and** wildcard weight rules (`*.npz`, `*.pt`) appear *above* the `!` exception:

```gitignore
__pycache__/
*.pyc
.venv/
.idea/
.vscode/
data/
wandb/
*.pt
*.pth
*.ckpt
*.safetensors
*.bak

# Allowlist compact deployable checkpoint inside ignored outputs/
outputs/*
!outputs/checkpoints/
outputs/checkpoints/*
!outputs/checkpoints/best_policy.npz
```

### Local-Only `.git/info/exclude` Defaults (Worktree-Safe & Never Hide Project Files)
Isolate personal AI workspace tools via Git's local exclude file resolved with `git rev-parse --git-path info/exclude` (works on standard repos and linked `git worktree` checkouts) without modifying `.gitignore`, hiding `src/`/`tests/`/`docs/`/`README.md`, duplicating rules, overwriting custom entries, or auto-untracking files already in `git ls-files` (warn only):

```gitignore
# Appended non-destructively to info/exclude (UTF-8 without BOM)
/.agent/
/.agents/
/AGENTS.md
/PROJECT_STATE.md
/progress.md
/skills-lock.json
/use-skills.ps1
```

**Verify before `git add .`:** Run `git check-ignore -v -- .agent/ .agents/ AGENTS.md PROJECT_STATE.md progress.md skills-lock.json use-skills.ps1` (exits `0` when all are matched by `info/exclude`, or warn only if `git ls-files` shows any tracked) and check `git status --porcelain=v1 --untracked-files=all` shows zero unwanted `??` AI tooling entries.

**Opt-In Skeleton-`main` Override:** *Only* when a multi-project repo intentionally keeps remote `main` locked to a bare starter skeleton, append `pyproject.toml`, `uv.lock`, `tests/`, `docs/`, and `notebooks/` manually to `info/exclude` (never commit personal credentials, student IDs, or chat transcripts).

---

## 3. Idempotent Cloud Notebook Sync (Kaggle / Google Colab)

Use this idempotent bootstrap snippet in Cell 1 so re-running the notebook never creates nested clones or wipes `data/` and `outputs/`:

```python
import os, subprocess

REPO_URL = "https://github.com/<owner>/<repo>.git"
BRANCH = "<branch-name>"
REPO_DIR = "<repo>"

if os.path.basename(os.getcwd()) == REPO_DIR:
    pass
elif os.path.exists(REPO_DIR):
    os.chdir(REPO_DIR)
else:
    subprocess.check_call(["git", "clone", "-b", BRANCH, REPO_URL])
    os.chdir(REPO_DIR)

subprocess.check_call(["git", "fetch", "origin"])
subprocess.check_call(["git", "checkout", BRANCH])
subprocess.check_call(["git", "pull", "origin", BRANCH])
print("Synced branch:", BRANCH, "at", os.getcwd())
```

### Colab Long-Run Persistence
- Mount Drive at `/content/drive` and copy or symlink `outputs/` (checkpoints, CSV logs, plots) to `/content/drive/MyDrive/<project>/<branch>/outputs/` after each completed seed.
- On session restart, restore completed seed outputs first and skip already-finished seeds instead of restarting from epoch 1.
