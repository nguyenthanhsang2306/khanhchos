#!/usr/bin/env python3
"""Minimalist Git-native session handoff tool for KhanhChos.

Uses Python 3 standard library and Git only (no third-party packages, no gh CLI,
no shell=True). Read-only by default. Never executes text read from HANDOFF.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

# Module-level executable name so unit tests can wrap/simulate git faults.
GIT_BIN = "git"

HANDOFF_FILENAME = "HANDOFF.md"
DEFAULT_MAX_LINES = 60

PROTECTED_BRANCHES = frozenset(
    {"main", "master", "esp32-s3-n16r8", "arduino-uno-r3", "research-framework"}
)
VALID_STATUSES = ("READY", "ACTIVE", "BLOCKED", "DONE")
VALID_UPDATE_KINDS = ("init", "claim", "code_save", "note", "release", "takeover", "done")
VALID_TEST_STATUSES = ("PASS", "FAIL", "NOT_RUN_WIP")

REQUIRED_KEYS = (
    "task_id",
    "goal",
    "scope",
    "base_branch",
    "work_branch",
    "status",
    "session_id",
    "updated_utc",
    "last_update_kind",
    "pr",
    "tested_code_sha",
    "tested_code_fingerprint",
    "test_status",
    "unblock_condition",
)

REQUIRED_SECTIONS = (
    "Đã xong",
    "Còn dở",
    "File liên quan",
    "Kiểm thử",
    "Lỗi còn lại",
    "Bước tiếp theo",
    "Tiêu chí hoàn thành",
)

SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
SESSION_ID_RE = re.compile(r"^sess-[0-9a-f]{12}$")
UTC_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
FINGERPRINT_RE = re.compile(r"^tree256:[0-9a-f]{16}$")
PR_RE = re.compile(r"^(none|#[1-9]\d*|https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/[1-9]\d*)$")
TASK_ID_WHITESPACE_RE = re.compile(r"\s")
PR_URL_PARSE_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9]\d*)$")
GITHUB_REMOTE_RE = re.compile(
    r"^(?:https?://github\.com/|ssh://git@github\.com/|git@github\.com:)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)

SENSITIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key_block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "secret_token",
        re.compile(
            r"\b(gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}"
            r"|sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{20,}"
            r"|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,})\b"
        ),
    ),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}")),
    (
        "env_secret_assignment",
        re.compile(
            r"(?i)\b(FIREBASE_TOKEN|GH_TOKEN|GITHUB_TOKEN|API_KEY|SECRET_KEY"
            r"|ACCESS_TOKEN|PASSWORD|PASSWD|COOKIE)\s*[:=]\s*['\"]?[^\s'\"]{6,}"
        ),
    ),
    ("email_address", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (
        "personal_path",
        re.compile(
            r"(/home/[A-Za-z0-9._-]+/|/Users/[A-Za-z0-9._-]+/"
            r"|[A-Za-z]:\\Users\\|\b[A-Za-z]:\\|/opt/antigravity/tokens)"
        ),
    ),
)

FRONTMATTER_SHELL_META_RE = re.compile(r"(;|&&|\|\||\||\$\(|`|\r|\n)")

BODY_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("prompt_ignore_previous", re.compile(r"(?i)ignore\s+(all\s+)?previous\s+instructions")),
    ("prompt_override_permissions", re.compile(r"(?i)override\s+(all\s+)?permissions")),
    ("shell_command_subst", re.compile(r"\$\([^)]+\)")),
    ("curl_pipe_shell", re.compile(r"(?i)curl\s+[^|\n]+\|\s*(sh|bash)")),
    ("wget_pipe_shell", re.compile(r"(?i)wget\s+[^|\n]+\|\s*(sh|bash)")),
    ("destructive_rm_rf", re.compile(r"(?i)\brm\s+-rf\b")),
    ("force_push_cmd", re.compile(r"(?i)\bgit\s+push\s+(--force|-f)\b")),
    ("dynamic_eval_exec", re.compile(r"\b(eval|exec)\s*\(")),
)

FORBIDDEN_EXACT_PATHS = frozenset(
    {
        ".env",
        "services/ai_config.local.json",
        ".agents/setup_env.sh",
        ".agents/environment.json",
        ".domain-kb/.kb-lock.mutex",
    }
)
FORBIDDEN_DIR_SEGMENTS = frozenset({"__pycache__", "build", ".pytest_cache", ".venv", "venv", ".agents-tx"})
FORBIDDEN_SUFFIXES = (".key", ".pem", ".p12", ".pfx", ".pyc", ".pyo", ".bak", ".tmp")


class HandoffError(Exception):
    """Domain error with machine-readable code and sync state."""

    def __init__(self, code: str, message: str, *, sync_state: str | None = None, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.sync_state = sync_state
        self.details = details or {}


def utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_session_id() -> str:
    return f"sess-{secrets.token_hex(6)}"


def run_git(
    repo: Path,
    args: list[str],
    *,
    check: bool = True,
    env_extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [GIT_BIN, "-C", str(repo), *args],
        shell=False,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if check and proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip()
        raise HandoffError("GIT_ERROR", f"git {' '.join(args)} failed: {msg}")
    return proc


def run_git_bytes(repo: Path, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    proc = subprocess.run(
        [GIT_BIN, "-C", str(repo), *args],
        shell=False,
        capture_output=True,
        env=env,
    )
    if check and proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).decode("utf-8", errors="replace").strip()
        raise HandoffError("GIT_ERROR", f"git {' '.join(args)} failed: {msg}")
    return proc


def get_repo_root(start: Path | None = None) -> Path:
    base = start or Path.cwd()
    proc = subprocess.run(
        [GIT_BIN, "-C", str(base), "rev-parse", "--show-toplevel"],
        shell=False,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise HandoffError("NOT_A_GIT_REPO", "Current directory is not inside a Git repository.")
    return Path(proc.stdout.strip()).resolve()


def current_branch(repo: Path) -> str:
    proc = run_git(repo, ["symbolic-ref", "--quiet", "HEAD"], check=False)
    if proc.returncode != 0:
        return "DETACHED"
    full_ref = proc.stdout.strip()
    if not full_ref.startswith("refs/heads/"):
        return "DETACHED"
    branch = full_ref[len("refs/heads/") :]
    return branch if branch else "DETACHED"


def _normalize_branch_arg(raw: str | None) -> str | None:
    if raw is None:
        return None
    b = raw.strip()
    if b.startswith("refs/heads/"):
        b = b[len("refs/heads/") :]
    return b


def _is_protected_branch(name: str) -> bool:
    norm = name.strip()
    if norm in PROTECTED_BRANCHES:
        return True
    stripped = norm
    if stripped.startswith("refs/heads/"):
        stripped = stripped[len("refs/heads/") :]
    if stripped in PROTECTED_BRANCHES:
        return True
    if stripped.startswith("heads/") and stripped[len("heads/") :] in PROTECTED_BRANCHES:
        return True
    return False


def _verify_checked_out_work_branch(repo: Path, requested_branch: str | None, *, action: str) -> str:
    actual = current_branch(repo)
    if actual == "DETACHED":
        raise HandoffError(
            "DETACHED_HEAD",
            f"Cannot {action} from a detached HEAD. Checkout the target work branch first.",
        )
    if _is_protected_branch(actual):
        raise HandoffError(
            "PROTECTED_BRANCH",
            f"Cannot {action} while checked out on protected branch '{actual}'.",
        )
    req = _normalize_branch_arg(requested_branch)
    branch = req if req is not None else actual
    if not branch or branch == "DETACHED":
        raise HandoffError("DETACHED_HEAD", f"Cannot {action} on detached HEAD.")
    if _is_protected_branch(branch):
        raise HandoffError("PROTECTED_BRANCH", f"Cannot {action} on protected branch '{branch}'.")
    if run_git(repo, ["check-ref-format", f"refs/heads/{branch}"], check=False).returncode != 0:
        raise HandoffError("INVALID_BRANCH_NAME", f"Invalid branch name: '{branch}'.")
    if branch != actual:
        raise HandoffError(
            "BRANCH_MISMATCH",
            f"Target work branch '{branch}' does not match checked-out branch '{actual}'. "
            f"Checkout '{branch}' first (no auto-switch).",
        )
    return branch


def _normalize_task_id(raw: str) -> str:
    tid = (raw or "").strip()
    if not tid or TASK_ID_WHITESPACE_RE.search(tid):
        raise HandoffError("INVALID_TASK_ID", "task_id must be non-empty and must not contain whitespace.")
    return tid


def parse_pr_reference(pr_val: str) -> tuple[str | None, int] | None:
    s = (pr_val or "").strip()
    if s == "none" or not PR_RE.match(s):
        return None
    if s.startswith("#"):
        return (None, int(s[1:]))
    m = PR_URL_PARSE_RE.match(s)
    if not m:
        return None
    return (m.group(1).lower(), int(m.group(2)))


def extract_github_repo_slug(remote_url: str) -> str | None:
    m = GITHUB_REMOTE_RE.match((remote_url or "").strip())
    return m.group(1).lower() if m else None


def get_remote_github_slug(repo: Path, remote: str) -> str | None:
    proc = run_git(repo, ["config", "--get", f"remote.{remote}.url"], check=False)
    url = proc.stdout.strip() if proc.returncode == 0 else ""
    if not url:
        proc2 = run_git(repo, ["remote", "get-url", remote], check=False)
        url = proc2.stdout.strip() if proc2.returncode == 0 else ""
    return extract_github_repo_slug(url)


def is_same_pr_reference(pr_a: str, pr_b: str, *, default_repo_slug: str | None = None) -> bool:
    pa = parse_pr_reference(pr_a)
    pb = parse_pr_reference(pr_b)
    if pa is None or pb is None:
        return False
    slug_a, num_a = pa
    slug_b, num_b = pb
    if num_a != num_b:
        return False
    norm_default = default_repo_slug.lower() if default_repo_slug else None
    eff_a = slug_a if slug_a is not None else norm_default
    eff_b = slug_b if slug_b is not None else norm_default
    if eff_a is not None and eff_b is not None:
        return eff_a == eff_b
    return True


def rev_parse(repo: Path, ref: str) -> str | None:
    proc = run_git(repo, ["rev-parse", "--verify", f"{ref}^{{commit}}"], check=False)
    if proc.returncode != 0:
        return None
    val = proc.stdout.strip()
    return val if SHA40_RE.match(val) else None


def ls_remote_branch(repo: Path, remote: str, branch: str) -> tuple[bool, str | None, str]:
    """Return (reachable, sha_or_none, error_message)."""
    proc = run_git(repo, ["ls-remote", remote, f"refs/heads/{branch}"], check=False)
    if proc.returncode != 0:
        return False, None, (proc.stderr or proc.stdout).strip() or "ls-remote failed"
    out = proc.stdout.strip()
    if not out:
        return True, None, ""
    first = out.splitlines()[0].split()
    if not first or not SHA40_RE.match(first[0]):
        return False, None, f"Unexpected ls-remote output: {out}"
    return True, first[0], ""


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    proc = run_git(repo, ["merge-base", "--is-ancestor", ancestor, descendant], check=False)
    return proc.returncode == 0


def read_blob(repo: Path, ref: str, path: str) -> str | None:
    proc = run_git(repo, ["show", f"{ref}:{path}"], check=False)
    if proc.returncode != 0:
        return None
    return proc.stdout


def read_blob_bytes(repo: Path, ref: str, path: str) -> bytes | None:
    proc = run_git_bytes(repo, ["show", f"{ref}:{path}"], check=False)
    if proc.returncode != 0:
        return None
    return proc.stdout


def get_staged_files(repo: Path) -> list[str]:
    proc = run_git(repo, ["diff", "--cached", "--name-only", "-z"], check=True)
    raw = proc.stdout
    if not raw:
        return []
    return [p for p in raw.split("\0") if p]


def get_status_porcelain(repo: Path) -> list[str]:
    proc = run_git(repo, ["status", "--porcelain=v1", "--untracked-files=all"], check=True)
    return [line for line in proc.stdout.splitlines() if line]


def _inspect_working_tree(repo: Path) -> dict[str, Any]:
    """Parse porcelain -z status (gitignored paths are automatically excluded)."""
    proc = run_git_bytes(repo, ["status", "--porcelain=v1", "--untracked-files=all", "-z"], check=True)
    tokens = proc.stdout.split(b"\0")
    staged: list[str] = []
    unstaged: list[str] = []
    untracked: list[str] = []
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if not entry:
            continue
        if len(entry) < 4:
            continue
        x = chr(entry[0])
        y = chr(entry[1])
        path = entry[3:].decode("utf-8", errors="replace")
        old_path: str | None = None
        if x in ("R", "C") or y in ("R", "C"):
            if i < len(tokens) and tokens[i]:
                old_path = tokens[i].decode("utf-8", errors="replace")
                i += 1
        if x == "?" and y == "?":
            untracked.append(path)
            continue
        if x != " ":
            staged.append(path)
            if old_path and old_path != path:
                staged.append(old_path)
        if y != " ":
            unstaged.append(path)
            if old_path and old_path != path and x == " ":
                unstaged.append(old_path)

    handoff_dirty = (
        HANDOFF_FILENAME in staged
        or HANDOFF_FILENAME in unstaged
        or HANDOFF_FILENAME in untracked
    )
    dirty = bool(staged or unstaged or untracked)
    return {
        "staged": staged,
        "unstaged": unstaged,
        "untracked": untracked,
        "handoff_dirty": handoff_dirty,
        "dirty": dirty,
    }


def _assert_clean_index(repo: Path) -> None:
    staged = get_staged_files(repo)
    if staged:
        raise HandoffError(
            "OUT_OF_SCOPE_STAGED_FILES",
            f"Index already has staged files ({', '.join(staged)}). Refusing to modify or commit them; unstage or save your work separately first.",
            details={"staged": staged},
        )


def _assert_handoff_clean(repo: Path) -> dict[str, Any]:
    wt = _inspect_working_tree(repo)
    if wt["handoff_dirty"]:
        raise HandoffError(
            "LOCAL_HANDOFF_DIRTY",
            "Local HANDOFF.md has uncommitted changes (modified, deleted, staged, or untracked). "
            "Refusing to overwrite local HANDOFF.md; preserve your notes and apply updates via "
            "tools/handoff.py save --session-id <SESSION_ID> ... (or --wip for WIP).",
            details=wt,
        )
    return wt


def _snapshot_clean_handoff_bytes(repo: Path) -> bytes:
    wt = _assert_handoff_clean(repo)
    handoff_path = repo / HANDOFF_FILENAME
    if not handoff_path.exists():
        raise HandoffError(
            "LOCAL_HANDOFF_DIRTY",
            "Local HANDOFF.md is missing from working tree; refusing to overwrite or recreate it.",
            details=wt,
        )
    return handoff_path.read_bytes()


def _assert_clean_worktree_for_release(repo: Path) -> None:
    wt = _inspect_working_tree(repo)
    if not wt["dirty"]:
        return
    if wt["handoff_dirty"]:
        raise HandoffError(
            "LOCAL_HANDOFF_DIRTY",
            "Local HANDOFF.md has uncommitted changes (modified, deleted, staged, or untracked). "
            "Refusing to release or overwrite local HANDOFF.md. Preserve your notes, restore clean "
            "HANDOFF.md, and save work properly via tools/handoff.py save --session-id <SESSION_ID> "
            "--files <paths> --test-status PASS --test-cmd <cmd> --test-result <res> (or --wip for WIP) "
            "before releasing.",
            details=wt,
        )
    parts: list[str] = []
    if wt["staged"]:
        parts.append(f"staged={', '.join(wt['staged'])}")
    if wt["unstaged"]:
        parts.append(f"unstaged={', '.join(wt['unstaged'])}")
    if wt["untracked"]:
        parts.append(f"untracked={', '.join(wt['untracked'])}")
    raise HandoffError(
        "DIRTY_WORKTREE",
        f"Working tree has unsaved changes ({'; '.join(parts)}). Refusing to release before saving. "
        "Save properly with tools/handoff.py save --session-id <SESSION_ID> --files <paths> "
        "--test-status PASS --test-cmd <cmd> --test-result <res> (or use --wip for untested WIP) "
        "before calling release.",
        details=wt,
    )


def _assert_exact_staged_files(repo: Path, expected: set[str]) -> None:
    actual = set(get_staged_files(repo))
    if actual != expected:
        raise HandoffError(
            "UNEXPECTED_STAGED_FILES",
            f"Staged file set mismatch right before commit: expected={sorted(expected)} actual={sorted(actual)}.",
            details={"expected": sorted(expected), "actual": sorted(actual)},
        )


def _git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def _get_index_blobs(repo: Path) -> tuple[dict[str, str], list[str]]:
    """Return (stage0_blobs_by_path, unmerged_paths) from the Git index."""
    proc = run_git_bytes(repo, ["ls-files", "-s", "-z"], check=True)
    stage0: dict[str, str] = {}
    unmerged: list[str] = []
    for raw in proc.stdout.split(b"\0"):
        if not raw:
            continue
        meta, path_b = raw.split(b"\t", 1)
        _mode, blob_sha_b, stage_b = meta.split(b" ")
        path = path_b.decode("utf-8", errors="surrogateescape")
        stage = stage_b.decode("ascii", errors="replace")
        if stage == "0":
            stage0[path] = blob_sha_b.decode("ascii", errors="replace")
        elif path not in unmerged:
            unmerged.append(path)
    return stage0, unmerged


def _get_index_blob_sha(repo: Path, rel_path: str) -> str | None:
    stage0, unmerged = _get_index_blobs(repo)
    if rel_path in unmerged:
        raise HandoffError("UNMERGED_INDEX", f"Index has unmerged entries for '{rel_path}'.")
    return stage0.get(rel_path)


def _get_head_blobs(repo: Path, paths: list[str]) -> dict[str, str | None]:
    """Return HEAD blob SHA for each path (or None if absent / unborn HEAD)."""
    result: dict[str, str | None] = {p: None for p in paths}
    if not paths or rev_parse(repo, "HEAD") is None:
        return result
    proc = run_git_bytes(repo, ["ls-tree", "-z", "HEAD", "--", *paths], check=False)
    if proc.returncode != 0:
        return result
    for raw in proc.stdout.split(b"\0"):
        if not raw:
            continue
        meta, path_b = raw.split(b"\t", 1)
        _mode, obj_type, blob_sha_b = meta.split(b" ")
        if obj_type == b"blob":
            path = path_b.decode("utf-8", errors="surrogateescape")
            if path in result:
                result[path] = blob_sha_b.decode("ascii", errors="replace")
    return result


def _snapshot_requested_code_blobs(repo: Path, rel_paths: list[str]) -> dict[str, str | None]:
    """Snapshot expected Git blob SHAs for explicitly requested files before staging."""
    expected: dict[str, str | None] = {}
    for rel_path in rel_paths:
        full = repo / rel_path
        if full.is_symlink():
            target_1 = os.readlink(full)
            blob_sha = _git_blob_sha1(target_1.encode("utf-8", errors="surrogateescape"))
            if not full.is_symlink() or os.readlink(full) != target_1:
                raise HandoffError(
                    "CONCURRENT_FILE_MODIFICATION",
                    f"Symlink '{rel_path}' changed concurrently while snapshotting.",
                )
            expected[rel_path] = blob_sha
        elif full.exists():
            if full.is_dir():
                raise HandoffError("DIR_NOT_ALLOWED", f"Directory paths are not allowed in --files: {rel_path}")
            b1 = full.read_bytes()
            proc = run_git(repo, ["hash-object", "--path", rel_path, "--", rel_path], check=True)
            blob_sha = proc.stdout.strip()
            if not full.exists() or full.is_symlink() or full.read_bytes() != b1 or not SHA40_RE.match(blob_sha):
                raise HandoffError(
                    "CONCURRENT_FILE_MODIFICATION",
                    f"File '{rel_path}' changed concurrently while snapshotting.",
                )
            expected[rel_path] = blob_sha
        else:
            expected[rel_path] = None
    return expected


def _verify_staged_code_blobs(repo: Path, expected_code_blobs: dict[str, str | None]) -> set[str]:
    """Verify no unrequested path is staged and every requested path matches its expected blob."""
    stage0, unmerged = _get_index_blobs(repo)
    if unmerged:
        raise HandoffError(
            "UNMERGED_INDEX",
            f"Index has unmerged entries: {', '.join(unmerged)}",
            details={"unmerged": unmerged},
        )
    actual_staged = set(get_staged_files(repo)) - {HANDOFF_FILENAME}
    extra = sorted(actual_staged - set(expected_code_blobs.keys()))
    if extra:
        raise HandoffError(
            "OUT_OF_SCOPE_STAGED_FILES",
            f"Unexpected file(s) staged concurrently: {', '.join(extra)}",
            details={"expected": sorted(expected_code_blobs.keys()), "extra": extra},
        )
    mismatched: list[str] = []
    for path, exp_blob in expected_code_blobs.items():
        cur_blob = stage0.get(path)
        if cur_blob != exp_blob:
            mismatched.append(f"{path} (expected={exp_blob}, actual={cur_blob})")
    if mismatched:
        raise HandoffError(
            "CONCURRENT_INDEX_MODIFICATION",
            f"Requested file(s) changed in index concurrently: {', '.join(mismatched)}",
            details={"mismatched": mismatched},
        )
    return actual_staged


def _rollback_staged_code_blobs(
    repo: Path,
    expected_code_blobs: dict[str, str | None],
    head_code_blobs: dict[str, str | None],
    *,
    expected_head_sha: str | None,
) -> None:
    """Unstage only requested files whose index blob still matches what this run staged.

    Never runs after a commit has already advanced HEAD. Never touches other paths or
    blobs restaged concurrently by another process.
    """
    if not expected_code_blobs:
        return
    try:
        cur_head = rev_parse(repo, "HEAD")
    except Exception:
        return
    if cur_head != expected_head_sha:
        return
    try:
        stage0, unmerged = _get_index_blobs(repo)
    except Exception:
        return
    unmerged_set = set(unmerged)
    for path, exp_blob in expected_code_blobs.items():
        if path in unmerged_set:
            continue
        if exp_blob == head_code_blobs.get(path):
            continue
        if stage0.get(path) == exp_blob:
            if cur_head is not None:
                run_git(repo, ["reset", "HEAD", "--", path], check=False)
            else:
                run_git(repo, ["rm", "--cached", "-f", "--", path], check=False)


def _read_commit_tree_and_parents(repo: Path, commit_sha: str) -> tuple[str | None, list[str]]:
    """Read (tree_sha, parent_shas) from commit object headers."""
    proc = run_git(repo, ["cat-file", "-p", commit_sha], check=True)
    tree_sha: str | None = None
    parents: list[str] = []
    for line in proc.stdout.splitlines():
        if not line:
            break
        if line.startswith("tree "):
            tree_sha = line[5:].strip()
        elif line.startswith("parent "):
            parents.append(line[7:].strip())
    return tree_sha, parents


def get_latest_code_sha(repo: Path, ref: str = "HEAD") -> str | None:
    proc = run_git(repo, ["log", "-1", "--format=%H", ref, "--", ".", f":!{HANDOFF_FILENAME}"], check=False)
    if proc.returncode != 0:
        return None
    val = proc.stdout.strip()
    return val if SHA40_RE.match(val) else None


def compute_code_fingerprint(repo: Path, ref: str = "HEAD") -> str:
    """Hash all tracked (mode, blob_sha, path) entries at ref except HANDOFF.md."""
    proc = run_git_bytes(repo, ["ls-tree", "-r", "-z", ref], check=True)
    entries: list[bytes] = []
    for raw in proc.stdout.split(b"\0"):
        if not raw:
            continue
        meta, path = raw.split(b"\t", 1)
        if path == HANDOFF_FILENAME.encode("utf-8"):
            continue
        mode, obj_type, blob_sha = meta.split(b" ")
        if obj_type != b"blob":
            continue
        entries.append(mode + b" " + blob_sha + b"\t" + path)
    entries.sort()
    h = hashlib.sha256()
    for item in entries:
        h.update(item)
        h.update(b"\n")
    return f"tree256:{h.hexdigest()[:16]}"


def compute_index_code_fingerprint(repo: Path) -> str:
    """Hash all staged (mode, blob_sha, path) entries in index except HANDOFF.md."""
    proc = run_git_bytes(repo, ["ls-files", "-s", "-z"], check=True)
    entries: list[bytes] = []
    for raw in proc.stdout.split(b"\0"):
        if not raw:
            continue
        meta, path = raw.split(b"\t", 1)
        if path == HANDOFF_FILENAME.encode("utf-8"):
            continue
        mode, blob_sha, _stage = meta.split(b" ")
        entries.append(mode + b" " + blob_sha + b"\t" + path)
    entries.sort()
    h = hashlib.sha256()
    for item in entries:
        h.update(item)
        h.update(b"\n")
    return f"tree256:{h.hexdigest()[:16]}"


def check_forbidden_path(rel_path: str) -> str | None:
    norm = PurePosixPath(rel_path.replace("\\", "/")).as_posix()
    while norm.startswith("./"):
        norm = norm[2:]
    if norm.startswith("/") or ".." in PurePosixPath(norm).parts:
        return f"PATH_TRAVERSAL:{norm}"
    parts = PurePosixPath(norm).parts
    name = parts[-1] if parts else norm
    if norm in FORBIDDEN_EXACT_PATHS:
        return f"FORBIDDEN_PATH:{norm}"
    if name == ".env" or name.startswith(".env."):
        return f"SECRET_ENV_FILE:{norm}"
    if name.startswith("id_rsa") or name.startswith("id_ed25519"):
        return f"SECRET_KEY_FILE:{norm}"
    if any(seg in FORBIDDEN_DIR_SEGMENTS for seg in parts[:-1]):
        return f"BUILD_OR_CACHE_PATH:{norm}"
    if name.endswith(FORBIDDEN_SUFFIXES):
        return f"FORBIDDEN_SUFFIX:{norm}"
    return None


def scan_sensitive_content(text: str) -> list[str]:
    findings: list[str] = []
    for label, pattern in SENSITIVE_PATTERNS:
        if pattern.search(text):
            findings.append(label)
    return findings


def scan_injection_content(frontmatter: dict[str, str], body: str) -> list[str]:
    findings: list[str] = []
    for key, val in frontmatter.items():
        if FRONTMATTER_SHELL_META_RE.search(val):
            findings.append(f"frontmatter_shell_meta:{key}")
    for label, pattern in BODY_INJECTION_PATTERNS:
        if pattern.search(body):
            findings.append(f"body_injection:{label}")
    return findings


def parse_handoff(text: str) -> tuple[dict[str, str], dict[str, list[str]], str, list[str]]:
    """Parse HANDOFF.md into (frontmatter, sections, body, parse_errors)."""
    errors: list[str] = []
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, {}, normalized, ["Missing opening YAML frontmatter delimiter '---'."]
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return {}, {}, normalized, ["Missing closing YAML frontmatter delimiter '---'."]

    fm: dict[str, str] = {}
    for line_no, raw in enumerate(lines[1:end_idx], start=2):
        stripped = raw.strip()
        if not stripped:
            continue
        if ":" not in raw:
            errors.append(f"Malformed frontmatter line {line_no}: expected 'key: value'.")
            continue
        key, val = raw.split(":", 1)
        key = key.strip()
        val = val.strip()
        if key in fm:
            errors.append(f"Duplicate frontmatter key: {key}")
        fm[key] = val

    body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")
    sections: dict[str, list[str]] = {}
    current_heading: str | None = None
    for line in body.split("\n"):
        if line.startswith("## "):
            heading = line[3:].strip()
            if heading in sections:
                errors.append(f"Duplicate section heading: ## {heading}")
            current_heading = heading
            sections.setdefault(heading, [])
        elif current_heading is not None:
            stripped = line.strip()
            if stripped:
                sections[current_heading].append(stripped)
    return fm, sections, body, errors


def _format_bullets(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        s = item.strip()
        if not s:
            continue
        if s.startswith("- "):
            out.append(s)
        else:
            out.append(f"- {s}")
    return out or ["- Chưa có."]


def render_handoff(fm: dict[str, str], sections: dict[str, list[str]]) -> str:
    lines = ["---"]
    for key in REQUIRED_KEYS:
        val = fm.get(key, "none").replace("\r", " ").replace("\n", " ").strip()
        lines.append(f"{key}: {val}")
    lines.append("---")
    lines.append("")
    for heading in REQUIRED_SECTIONS:
        lines.append(f"## {heading}")
        lines.extend(_format_bullets(sections.get(heading, [])))
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def validate_handoff_text(
    text: str,
    *,
    repo: Path | None = None,
    ref: str | None = None,
    expected_branch: str | None = None,
    max_lines: int = DEFAULT_MAX_LINES,
    check_staged: bool = False,
) -> dict[str, Any]:
    issues: list[str] = []
    warnings: list[str] = []
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    line_count = len(normalized.rstrip("\n").split("\n")) if normalized.strip() else 0
    if line_count > max_lines:
        issues.append(f"LINE_LIMIT_EXCEEDED: {line_count} > {max_lines}")

    fm, sections, body, parse_errors = parse_handoff(normalized)
    issues.extend(f"PARSE_ERROR: {e}" for e in parse_errors)

    for key in REQUIRED_KEYS:
        if key not in fm:
            issues.append(f"MISSING_KEY: {key}")
        elif not fm[key]:
            issues.append(f"EMPTY_KEY: {key}")

    extra_keys = [k for k in fm if k not in REQUIRED_KEYS]
    if extra_keys:
        issues.append(f"UNKNOWN_KEYS: {', '.join(extra_keys)}")

    for sec in REQUIRED_SECTIONS:
        if sec not in sections:
            issues.append(f"MISSING_SECTION: ## {sec}")
        elif not sections[sec]:
            issues.append(f"EMPTY_SECTION: ## {sec}")

    task_id = fm.get("task_id", "")
    if task_id and TASK_ID_WHITESPACE_RE.search(task_id):
        issues.append(f"INVALID_TASK_ID: whitespace not allowed in '{task_id}'")

    work_branch = fm.get("work_branch", "")
    if work_branch and _is_protected_branch(work_branch):
        issues.append(f"PROTECTED_WORK_BRANCH: {work_branch}")
    if expected_branch and work_branch and work_branch != expected_branch:
        issues.append(f"BRANCH_MISMATCH: expected '{expected_branch}', found '{work_branch}'")

    base_branch = fm.get("base_branch", "")
    if base_branch and base_branch == work_branch:
        issues.append("BASE_EQUALS_WORK_BRANCH")

    status = fm.get("status", "")
    if status and status not in VALID_STATUSES:
        issues.append(f"INVALID_STATUS: {status}")

    session_id = fm.get("session_id", "")
    if status == "ACTIVE":
        if not SESSION_ID_RE.match(session_id):
            issues.append(f"INVALID_ACTIVE_SESSION_ID: {session_id}")
    elif status in ("READY", "DONE"):
        if session_id != "none":
            issues.append(f"SESSION_ID_MUST_BE_NONE_WHEN_{status}: {session_id}")
    elif status == "BLOCKED":
        if session_id != "none" and not SESSION_ID_RE.match(session_id):
            issues.append(f"INVALID_BLOCKED_SESSION_ID: {session_id}")
        unblock = fm.get("unblock_condition", "none")
        if not unblock or unblock.lower() == "none":
            issues.append("BLOCKED_REQUIRES_UNBLOCK_CONDITION")

    updated_utc = fm.get("updated_utc", "")
    if updated_utc and not UTC_TS_RE.match(updated_utc):
        issues.append(f"INVALID_UPDATED_UTC: {updated_utc}")

    kind = fm.get("last_update_kind", "")
    if kind and kind not in VALID_UPDATE_KINDS:
        issues.append(f"INVALID_UPDATE_KIND: {kind}")

    pr_val = fm.get("pr", "")
    if pr_val and not PR_RE.match(pr_val):
        issues.append(f"INVALID_PR_REF: {pr_val}")

    test_status = fm.get("test_status", "")
    if test_status and test_status not in VALID_TEST_STATUSES:
        issues.append(f"INVALID_TEST_STATUS: {test_status}")

    tested_sha = fm.get("tested_code_sha", "")
    if tested_sha and tested_sha not in ("none", "current_commit") and not SHA40_RE.match(tested_sha):
        issues.append(f"INVALID_TESTED_CODE_SHA: {tested_sha}")

    tested_fp = fm.get("tested_code_fingerprint", "")
    if tested_fp and tested_fp != "untested" and not FINGERPRINT_RE.match(tested_fp):
        issues.append(f"INVALID_TESTED_CODE_FINGERPRINT: {tested_fp}")

    if test_status in ("PASS", "FAIL"):
        if tested_fp == "untested":
            issues.append("TEST_STATUS_REQUIRES_FINGERPRINT")
        if tested_sha == "none":
            issues.append("TEST_STATUS_REQUIRES_CODE_SHA")
    elif test_status == "NOT_RUN_WIP":
        if tested_fp != "untested":
            warnings.append("WIP_WITH_NON_UNTESTED_FINGERPRINT")

    actual_fp: str | None = None
    ref_commit_sha: str | None = None
    if repo is not None:
        if check_staged:
            actual_fp = compute_index_code_fingerprint(repo)
            staged = get_staged_files(repo)
            for p in staged:
                reason = check_forbidden_path(p)
                if reason:
                    issues.append(f"FORBIDDEN_STAGED_FILE: {reason}")
        elif ref is not None:
            ref_commit_sha = rev_parse(repo, ref)
            if ref_commit_sha is None:
                issues.append(f"UNRESOLVABLE_REF: {ref}")
            else:
                actual_fp = compute_code_fingerprint(repo, ref_commit_sha)
                if tested_sha == ref_commit_sha:
                    issues.append(f"SELF_EMBEDDED_COMMIT_SHA: {tested_sha}")
        else:
            head_sha = rev_parse(repo, "HEAD")
            if head_sha:
                actual_fp = compute_code_fingerprint(repo, head_sha)

    if actual_fp is not None and test_status in ("PASS", "FAIL") and FINGERPRINT_RE.match(tested_fp):
        if tested_fp != actual_fp:
            issues.append(f"STALE_TEST_RESULT: recorded={tested_fp} actual={actual_fp}")

    for finding in scan_sensitive_content(normalized):
        issues.append(f"SENSITIVE_DATA: {finding}")
    for finding in scan_injection_content(fm, body):
        issues.append(f"INJECTION_RISK: {finding}")

    if test_status == "NOT_RUN_WIP":
        code_test_match = "UNTESTED_WIP"
    elif actual_fp is None or not FINGERPRINT_RE.match(tested_fp):
        code_test_match = "UNKNOWN"
    elif tested_fp == actual_fp:
        code_test_match = "MATCH"
    else:
        code_test_match = "STALE"

    return {
        "ok": len(issues) == 0,
        "line_count": line_count,
        "max_lines": max_lines,
        "frontmatter": fm,
        "sections": sections,
        "issues": issues,
        "warnings": warnings,
        "actual_code_fingerprint": actual_fp,
        "code_test_match": code_test_match,
    }


def _semantic_snapshot(fm: dict[str, str], sections: dict[str, list[str]]) -> tuple[dict[str, str], dict[str, list[str]]]:
    fm_copy = {k: v for k, v in fm.items() if k not in ("updated_utc", "last_update_kind")}
    sec_copy = {k: _format_bullets(v) for k, v in sections.items()}
    return fm_copy, sec_copy


def _resolve_code_sha_for_metadata(repo: Path, fm: dict[str, str]) -> str:
    cur = fm.get("tested_code_sha", "none")
    if cur == "current_commit":
        latest_code = get_latest_code_sha(repo, "HEAD")
        return latest_code or "none"
    return cur


def _fetch_and_verify_checkpoint(
    repo: Path,
    remote: str,
    branch: str,
    expected_sha: str,
    expected_handoff_text: str,
) -> tuple[str, str | None, str]:
    """Fetch remote branch and confirm FETCH_HEAD SHA and HANDOFF.md content match expected_sha."""
    fproc = run_git(repo, ["fetch", "--quiet", remote, f"refs/heads/{branch}"], check=False)
    if fproc.returncode != 0:
        return "SYNC_UNKNOWN", expected_sha, "Fetch verification failed."
    fetched_sha = rev_parse(repo, "FETCH_HEAD")
    if fetched_sha is None:
        return "SYNC_UNKNOWN", expected_sha, "Cannot resolve FETCH_HEAD after fetch."
    if fetched_sha != expected_sha:
        return (
            "SYNC_CONFLICT",
            fetched_sha,
            f"Remote branch moved to {fetched_sha} (expected {expected_sha}).",
        )
    rtext = read_blob(repo, fetched_sha, HANDOFF_FILENAME)
    if rtext is None or rtext.replace("\r\n", "\n") != expected_handoff_text.replace("\r\n", "\n"):
        return "SYNC_UNKNOWN", fetched_sha, "Remote HANDOFF.md content did not match expected checkpoint."
    return "SYNCED", fetched_sha, "Remote SHA, FETCH_HEAD SHA, and HANDOFF.md content verified."


def _push_and_verify(
    repo: Path,
    remote: str,
    branch: str,
    local_sha: str,
    expected_handoff_text: str,
    *,
    expected_remote_sha: str | None = None,
    allow_create: bool = False,
) -> tuple[str, str | None, str]:
    """Fast-forward push of an immutable verified SHA with CAS lease check.

    Never recreates deleted remote refs unless allow_create=True.
    Returns (sync_state, remote_sha, detail).
    """
    if not local_sha or not SHA40_RE.match(local_sha):
        return "SYNC_UNKNOWN", None, f"Invalid verified local commit SHA: {local_sha}"
    # R2-04: Push the exact immutable verified commit SHA, never a movable branch name.
    refspec = f"{local_sha}:refs/heads/{branch}"
    if allow_create:
        reachable, pre_sha, ls_err = ls_remote_branch(repo, remote, branch)
        if not reachable:
            return "SYNC_UNKNOWN", None, f"Pre-push ls-remote failed: {ls_err}"
        if pre_sha is not None:
            return (
                "SYNC_CONFLICT",
                pre_sha,
                f"Remote branch {remote}/{branch} already exists at {pre_sha}; refusing to overwrite on init.",
            )
        lease_arg = f"--force-with-lease=refs/heads/{branch}:"
    else:
        if not expected_remote_sha or not SHA40_RE.match(expected_remote_sha):
            return (
                "REMOTE_BRANCH_MISSING",
                None,
                f"Missing expected remote SHA for {remote}/{branch}; refusing push that could recreate a deleted ref.",
            )
        if not is_ancestor(repo, expected_remote_sha, local_sha):
            return (
                "SYNC_CONFLICT",
                expected_remote_sha,
                f"Verified commit ({local_sha}) is not a fast-forward descendant of expected remote SHA ({expected_remote_sha}).",
            )
        reachable, pre_sha, ls_err = ls_remote_branch(repo, remote, branch)
        if not reachable:
            return "SYNC_UNKNOWN", None, f"Pre-push ls-remote failed: {ls_err}"
        if pre_sha is None:
            return (
                "REMOTE_BRANCH_MISSING",
                None,
                f"Remote branch {remote}/{branch} disappeared before push; refusing to recreate ref. Local commit preserved.",
            )
        if pre_sha != expected_remote_sha:
            return (
                "SYNC_CONFLICT",
                pre_sha,
                f"Remote branch {remote}/{branch} moved to {pre_sha} before push (expected {expected_remote_sha}). Local commit preserved.",
            )
        # Strictly fast-forward (proven by is_ancestor above), while --force-with-lease
        # atomically rejects if remote ref was deleted or moved in the pre-push race window.
        lease_arg = f"--force-with-lease=refs/heads/{branch}:{expected_remote_sha}"

    push_proc = run_git(repo, ["push", lease_arg, remote, refspec], check=False)
    if push_proc.returncode != 0:
        err = (push_proc.stderr or push_proc.stdout).strip()
        reachable, remote_sha, ls_err = ls_remote_branch(repo, remote, branch)
        if not reachable:
            return "SYNC_UNKNOWN", None, f"Push failed ({err}); ls-remote also unreachable ({ls_err})."
        if remote_sha is None and not allow_create:
            return (
                "REMOTE_BRANCH_MISSING",
                None,
                f"Push rejected because remote branch {remote}/{branch} is missing/deleted; ref not recreated, local commit preserved.",
            )
        if remote_sha == local_sha:
            return _fetch_and_verify_checkpoint(repo, remote, branch, local_sha, expected_handoff_text)
        if allow_create and remote_sha is not None:
            return (
                "SYNC_CONFLICT",
                remote_sha,
                f"Push rejected; remote branch {remote}/{branch} was created concurrently at {remote_sha}. Local commit preserved.",
            )
        if remote_sha is not None and (remote_sha != expected_remote_sha or not is_ancestor(repo, remote_sha, local_sha)):
            return "SYNC_CONFLICT", remote_sha, f"Push rejected; remote moved to {remote_sha}. Local commit preserved."
        return "LOCAL_ONLY", remote_sha, f"Push failed ({err}); commit remains local."

    reachable, remote_sha, ls_err = ls_remote_branch(repo, remote, branch)
    if not reachable:
        return "SYNC_UNKNOWN", None, f"Push returned 0 but ls-remote failed: {ls_err}"
    if remote_sha != local_sha:
        return "SYNC_UNKNOWN", remote_sha, f"Push returned 0 but remote SHA ({remote_sha}) != local ({local_sha})."
    return _fetch_and_verify_checkpoint(repo, remote, branch, local_sha, expected_handoff_text)


def _precheck_write(
    repo: Path,
    remote: str,
    branch: str,
    *,
    expected_sha: str | None = None,
    require_clean_index: bool = True,
) -> tuple[str, str]:
    if _is_protected_branch(branch) or branch == "DETACHED":
        raise HandoffError("PROTECTED_BRANCH", f"Refusing write on branch '{branch}'.")
    if require_clean_index:
        staged = get_staged_files(repo)
        if staged:
            raise HandoffError(
                "OUT_OF_SCOPE_STAGED_FILES",
                f"Index already has staged files: {', '.join(staged)}",
                details={"staged": staged},
            )
    local_sha = rev_parse(repo, "HEAD")
    branch_sha = rev_parse(repo, f"refs/heads/{branch}")
    if local_sha is None:
        raise HandoffError("NO_HEAD_COMMIT", "Repository has no HEAD commit.")
    if branch_sha is None or branch_sha != local_sha:
        raise HandoffError(
            "HEAD_MOVED",
            f"HEAD ({local_sha}) does not match refs/heads/{branch} ({branch_sha}).",
        )
    reachable, remote_sha, ls_err = ls_remote_branch(repo, remote, branch)
    if not reachable:
        raise HandoffError(
            "REMOTE_UNREACHABLE",
            f"Cannot reach {remote} refs/heads/{branch}: {ls_err}",
            sync_state="SYNC_UNKNOWN",
        )
    if remote_sha is None:
        raise HandoffError(
            "REMOTE_BRANCH_MISSING",
            f"Remote branch {remote}/{branch} does not exist yet.",
            sync_state="LOCAL_ONLY",
        )
    norm_expected = expected_sha.strip() if expected_sha else None
    if norm_expected and not remote_sha.startswith(norm_expected.lower()):
        raise HandoffError(
            "SHA_MISMATCH",
            f"Expected remote SHA {norm_expected}, got {remote_sha}.",
            sync_state="SYNC_CONFLICT",
            details={"expected_sha": norm_expected, "remote_sha": remote_sha},
        )
    if local_sha != remote_sha:
        state = "LOCAL_ONLY" if is_ancestor(repo, remote_sha, local_sha) else "SYNC_CONFLICT"
        raise HandoffError(
            "LOCAL_REMOTE_MISMATCH",
            f"Local HEAD ({local_sha}) != remote ({remote_sha}). Resolve or run sync before writing.",
            sync_state=state,
            details={"local_sha": local_sha, "remote_sha": remote_sha},
        )
    return local_sha, remote_sha


def _output(payload: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    for key, val in payload.items():
        if isinstance(val, list):
            if not val:
                continue
            print(f"{key}:")
            for item in val:
                print(f"  - {item}")
        elif isinstance(val, dict):
            print(f"{key}: {json.dumps(val, ensure_ascii=False)}")
        else:
            print(f"{key}: {val}")


def _stage_handoff_and_commit(
    repo: Path,
    *,
    branch: str,
    expected_head_sha: str | None,
    expected_handoff_bytes: bytes | None,
    content: str,
    commit_message: str,
    allowed_staged_code: set[str],
    require_clean_worktree: bool,
    expected_code_blobs: dict[str, str | None] | None = None,
    max_lines: int = DEFAULT_MAX_LINES,
) -> str:
    """Re-verify branch/HEAD/index/worktree/HANDOFF.md immediately before write and commit.

    On any pre-commit failure after writing/staging HANDOFF.md, rollback ONLY when HEAD
    has not moved and only if the disk bytes / index blob still match what this call
    wrote/staged. After `git commit` returns 0, never rollback; instead verify parent,
    tree, and HANDOFF.md blob before allowing push.
    """
    handoff_path = repo / HANDOFF_FILENAME
    # 1. Post-network / pre-write re-verification
    _verify_checked_out_work_branch(repo, branch, action="commit checkpoint")
    if expected_head_sha is not None:
        if rev_parse(repo, "HEAD") != expected_head_sha or rev_parse(repo, f"refs/heads/{branch}") != expected_head_sha:
            raise HandoffError(
                "HEAD_MOVED",
                "Local HEAD or branch ref changed concurrently during operation; aborting without overwriting.",
            )
    if require_clean_worktree:
        _assert_clean_worktree_for_release(repo)
    else:
        _assert_handoff_clean(repo)
        if expected_code_blobs is not None:
            verified = _verify_staged_code_blobs(repo, expected_code_blobs)
            if verified != allowed_staged_code:
                raise HandoffError(
                    "OUT_OF_SCOPE_STAGED_FILES",
                    "Index changed concurrently before writing HANDOFF.md; aborting without modifying staged files.",
                    details={"expected": sorted(allowed_staged_code), "actual": sorted(verified)},
                )
        elif set(get_staged_files(repo)) != allowed_staged_code:
            raise HandoffError(
                "OUT_OF_SCOPE_STAGED_FILES",
                "Index changed concurrently before writing HANDOFF.md; aborting without modifying staged files.",
                details={"expected": sorted(allowed_staged_code), "actual": sorted(get_staged_files(repo))},
            )
    if expected_handoff_bytes is None:
        if handoff_path.exists():
            raise HandoffError(
                "ALREADY_EXISTS",
                "HANDOFF.md appeared concurrently; refusing to overwrite.",
            )
    else:
        if not handoff_path.exists() or handoff_path.read_bytes() != expected_handoff_bytes:
            raise HandoffError(
                "LOCAL_HANDOFF_DIRTY",
                "HANDOFF.md was modified or deleted concurrently; refusing to overwrite user edits.",
            )

    # 2. Validate in memory BEFORE touching HANDOFF.md on disk.
    pre_val = validate_handoff_text(
        content,
        repo=repo,
        ref=None,
        expected_branch=branch,
        max_lines=max_lines,
        check_staged=bool(allowed_staged_code),
    )
    if not pre_val["ok"]:
        raise HandoffError(
            "VALIDATION_FAILED",
            f"Generated HANDOFF.md failed validation: {'; '.join(pre_val['issues'])}",
            details={"issues": pre_val["issues"]},
        )

    # 3. Safe write to HANDOFF.md (O_CREAT|O_EXCL when creating fresh)
    content_bytes = content.encode("utf-8")
    expected_handoff_blob = _git_blob_sha1(content_bytes)
    wrote_file = False
    staged_by_us = False
    if expected_handoff_bytes is None:
        try:
            fd = os.open(handoff_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError as exc:
            raise HandoffError(
                "ALREADY_EXISTS",
                "HANDOFF.md appeared concurrently; refusing to overwrite.",
            ) from exc
        with os.fdopen(fd, "wb") as f:
            f.write(content_bytes)
        wrote_file = True
    else:
        if not handoff_path.exists() or handoff_path.read_bytes() != expected_handoff_bytes:
            raise HandoffError(
                "LOCAL_HANDOFF_DIRTY",
                "HANDOFF.md was modified or deleted concurrently right before write; refusing to overwrite user edits.",
            )
        handoff_path.write_bytes(content_bytes)
        wrote_file = True

    # 4. Stage, validate staged, verify index blobs + tree, commit; rollback ONLY pre-commit.
    expected_tree_sha: str | None = None
    try:
        run_git(repo, ["add", "--", HANDOFF_FILENAME])
        staged_by_us = True
        val = validate_handoff_text(
            content,
            repo=repo,
            expected_branch=branch,
            max_lines=max_lines,
            check_staged=True,
        )
        if not val["ok"]:
            raise HandoffError(
                "VALIDATION_FAILED",
                f"Generated HANDOFF.md failed validation: {'; '.join(val['issues'])}",
                details={"issues": val["issues"]},
            )
        _verify_checked_out_work_branch(repo, branch, action="commit checkpoint")
        if expected_head_sha is not None:
            if rev_parse(repo, "HEAD") != expected_head_sha or rev_parse(repo, f"refs/heads/{branch}") != expected_head_sha:
                raise HandoffError("HEAD_MOVED", "Local HEAD or branch ref changed right before commit.")
        if not handoff_path.exists() or handoff_path.read_bytes() != content_bytes:
            raise HandoffError(
                "LOCAL_HANDOFF_DIRTY",
                "HANDOFF.md was modified concurrently right before commit; preserving user file.",
            )
        if _get_index_blob_sha(repo, HANDOFF_FILENAME) != expected_handoff_blob:
            raise HandoffError(
                "LOCAL_HANDOFF_DIRTY",
                "Staged HANDOFF.md blob changed concurrently right before commit; preserving user index entry.",
            )
        if expected_code_blobs is not None:
            verified = _verify_staged_code_blobs(repo, expected_code_blobs)
            if verified != allowed_staged_code:
                raise HandoffError(
                    "OUT_OF_SCOPE_STAGED_FILES",
                    "Staged file set changed concurrently right before commit.",
                    details={"expected": sorted(allowed_staged_code), "actual": sorted(verified)},
                )
        _assert_exact_staged_files(repo, allowed_staged_code | {HANDOFF_FILENAME})
        if require_clean_worktree:
            wt_now = _inspect_working_tree(repo)
            if wt_now["unstaged"] or wt_now["untracked"] or set(wt_now["staged"]) != {HANDOFF_FILENAME}:
                raise HandoffError(
                    "DIRTY_WORKTREE",
                    "Unsaved work appeared concurrently during release/init; refusing to commit. "
                    "Save properly with tools/handoff.py save --session-id <SESSION_ID> ... (or --wip for WIP).",
                    details=wt_now,
                )
        expected_tree_sha = run_git(repo, ["write-tree"]).stdout.strip()
        if not SHA40_RE.match(expected_tree_sha):
            raise HandoffError("GIT_ERROR", f"Unexpected write-tree output: {expected_tree_sha}")
        if not handoff_path.exists() or handoff_path.read_bytes() != content_bytes:
            raise HandoffError(
                "LOCAL_HANDOFF_DIRTY",
                "HANDOFF.md was modified concurrently right before commit; preserving user file.",
            )
        if _get_index_blob_sha(repo, HANDOFF_FILENAME) != expected_handoff_blob:
            raise HandoffError(
                "LOCAL_HANDOFF_DIRTY",
                "Staged HANDOFF.md blob changed concurrently right before commit; preserving user index entry.",
            )
        run_git(repo, ["commit", "-m", commit_message])
    except Exception:
        # Roll back ONLY when HEAD has not moved and ONLY for entries still matching our exact bytes/blob.
        try:
            cur_head = rev_parse(repo, "HEAD")
        except Exception:
            cur_head = object()  # type: ignore[assignment]
        if cur_head == expected_head_sha:
            if staged_by_us:
                try:
                    cur_idx_blob = _get_index_blob_sha(repo, HANDOFF_FILENAME)
                except Exception:
                    cur_idx_blob = None
                if cur_idx_blob == expected_handoff_blob:
                    if cur_head is not None:
                        run_git(repo, ["reset", "HEAD", "--", HANDOFF_FILENAME], check=False)
                    else:
                        run_git(repo, ["rm", "--cached", "-f", "--", HANDOFF_FILENAME], check=False)
            if wrote_file and handoff_path.exists() and handoff_path.read_bytes() == content_bytes:
                if expected_handoff_bytes is None:
                    handoff_path.unlink(missing_ok=True)
                else:
                    handoff_path.write_bytes(expected_handoff_bytes)
        raise

    # 5. Post-commit verification (NEVER triggers rollback): confirm exact parent, tree, and HANDOFF.md blob.
    _verify_checked_out_work_branch(repo, branch, action="verify new commit")
    new_sha = rev_parse(repo, "HEAD")
    branch_sha = rev_parse(repo, f"refs/heads/{branch}")
    if new_sha is None or branch_sha != new_sha:
        raise HandoffError(
            "HEAD_MOVED",
            f"HEAD ({new_sha}) or refs/heads/{branch} ({branch_sha}) changed right after commit; "
            "preserving local commits without pushing.",
            sync_state="LOCAL_ONLY",
        )
    commit_tree, commit_parents = _read_commit_tree_and_parents(repo, new_sha)
    expected_parents = [] if expected_head_sha is None else [expected_head_sha]
    if commit_parents != expected_parents:
        raise HandoffError(
            "HEAD_MOVED",
            f"HEAD ({new_sha}) parent mismatch after commit; concurrent commit intervened. "
            "Preserving local commits without pushing.",
            sync_state="LOCAL_ONLY",
            details={
                "head_sha": new_sha,
                "expected_parents": expected_parents,
                "actual_parents": commit_parents,
            },
        )
    if commit_tree != expected_tree_sha:
        raise HandoffError(
            "POST_COMMIT_TREE_MISMATCH",
            f"HEAD ({new_sha}) tree ({commit_tree}) != expected tree ({expected_tree_sha}); "
            "refusing to push unexpected commit.",
            sync_state="LOCAL_ONLY",
            details={"head_sha": new_sha, "expected_tree": expected_tree_sha, "actual_tree": commit_tree},
        )
    shown = run_git_bytes(repo, ["show", f"{new_sha}:{HANDOFF_FILENAME}"], check=False)
    if shown.returncode != 0 or shown.stdout != content_bytes:
        raise HandoffError(
            "POST_COMMIT_CONTENT_MISMATCH",
            f"HEAD ({new_sha}) {HANDOFF_FILENAME} blob does not match expected checkpoint; refusing to push.",
            sync_state="LOCAL_ONLY",
        )
    return new_sha


def _apply_section_updates(sections: dict[str, list[str]], args: argparse.Namespace) -> None:
    mapping = {
        "Đã xong": getattr(args, "done", None),
        "Còn dở": getattr(args, "remaining", None),
        "File liên quan": getattr(args, "related_files", None),
        "Lỗi còn lại": getattr(args, "issues", None),
        "Bước tiếp theo": getattr(args, "next_step", None),
        "Tiêu chí hoàn thành": getattr(args, "criteria", None),
    }
    for heading, val in mapping.items():
        if val is not None:
            sections[heading] = list(val)
    test_cmd = getattr(args, "test_cmd", None)
    test_result = getattr(args, "test_result", None)
    if test_cmd is not None or test_result is not None:
        bullets: list[str] = []
        if test_cmd:
            bullets.append(f"Lệnh: `{test_cmd}`")
        if test_result:
            bullets.append(f"Kết quả: {test_result}")
        sections["Kiểm thử"] = bullets


def cmd_status(args: argparse.Namespace) -> int:
    repo = get_repo_root()
    remote = args.remote
    local_branch = current_branch(repo)
    req_branch = _normalize_branch_arg(args.branch)
    target_branch = req_branch or (local_branch if local_branch != "DETACHED" else "")
    if not target_branch:
        raise HandoffError("BRANCH_REQUIRED", "Specify --branch when HEAD is detached.")

    local_sha = rev_parse(repo, "HEAD")
    dirty_lines = get_status_porcelain(repo)
    staged_lines = get_staged_files(repo)

    remote_reachable = False
    remote_sha: str | None = None
    remote_err = ""
    if not args.ref:
        remote_reachable, remote_sha, remote_err = ls_remote_branch(repo, remote, target_branch)
        if not args.no_fetch and remote_reachable and remote_sha:
            fproc = run_git(repo, ["fetch", "--quiet", remote, f"refs/heads/{target_branch}"], check=False)
            if fproc.returncode != 0:
                remote_reachable = False
                remote_err = (fproc.stderr or fproc.stdout).strip()
            else:
                fetched_sha = rev_parse(repo, "FETCH_HEAD")
                if fetched_sha is None:
                    remote_reachable = False
                    remote_err = "Cannot resolve FETCH_HEAD after fetch."
                elif fetched_sha != remote_sha:
                    remote_sha = fetched_sha

    if args.ref:
        inspect_ref = args.ref
        checkpoint_sha = rev_parse(repo, inspect_ref)
    elif remote_sha:
        if args.no_fetch:
            resolved_remote = rev_parse(repo, remote_sha)
            if resolved_remote is None:
                local_unverified: dict[str, Any] | None = None
                if local_sha:
                    ltext = read_blob(repo, local_sha, HANDOFF_FILENAME)
                    if ltext is not None:
                        lfm, _lsec, _lbody, _lerr = parse_handoff(ltext)
                        local_unverified = {
                            "local_sha": local_sha,
                            "task_id": lfm.get("task_id"),
                            "status": lfm.get("status"),
                            "session_id": lfm.get("session_id"),
                            "updated_utc": lfm.get("updated_utc"),
                        }
                payload = {
                    "ok": False,
                    "error_code": "UNFETCHED_REMOTE_COMMIT",
                    "sync_state": "UNFETCHED_REMOTE",
                    "remote": remote,
                    "repo_branch_local": local_branch,
                    "work_branch": target_branch,
                    "checkpoint_sha": None,
                    "status": None,
                    "remote_sha": remote_sha,
                    "local_sha": local_sha,
                    "local_unverified": local_unverified,
                    "workspace_dirty": bool(dirty_lines),
                    "staged_files": staged_lines,
                    "error": (
                        f"Remote commit {remote_sha} is not available locally (--no-fetch); "
                        "run status without --no-fetch to read the verified remote checkpoint."
                    ),
                }
                _output(payload, args.json)
                return 2
            inspect_ref = remote_sha
            checkpoint_sha = resolved_remote
        else:
            inspect_ref = "FETCH_HEAD"
            if rev_parse(repo, inspect_ref) != remote_sha:
                inspect_ref = remote_sha
            checkpoint_sha = rev_parse(repo, inspect_ref)
    else:
        inspect_ref = "HEAD"
        checkpoint_sha = local_sha

    if not args.ref and not remote_reachable:
        payload = {
            "ok": False,
            "sync_state": "SYNC_UNKNOWN",
            "repo_branch_local": local_branch,
            "work_branch": target_branch,
            "remote": remote,
            "local_sha": local_sha,
            "remote_sha": None,
            "workspace_dirty": bool(dirty_lines),
            "staged_files": staged_lines,
            "error": f"Remote unreachable: {remote_err}",
        }
        _output(payload, args.json)
        return 2

    if not checkpoint_sha:
        payload = {
            "ok": False,
            "sync_state": "LOCAL_ONLY" if local_sha else "MISSING",
            "repo_branch_local": local_branch,
            "work_branch": target_branch,
            "error": f"Cannot resolve commit SHA for '{inspect_ref}'.",
        }
        _output(payload, args.json)
        return 2

    handoff_text = read_blob(repo, checkpoint_sha, HANDOFF_FILENAME)
    agents_exists = read_blob(repo, checkpoint_sha, "AGENTS.md") is not None
    if handoff_text is None:
        payload = {
            "ok": False,
            "sync_state": "MISSING_CHECKPOINT",
            "repo_branch_local": local_branch,
            "work_branch": target_branch,
            "remote": remote,
            "checkpoint_sha": checkpoint_sha,
            "agents_md_present": agents_exists,
            "error": f"{HANDOFF_FILENAME} not found at {checkpoint_sha}.",
        }
        _output(payload, args.json)
        return 2

    val = validate_handoff_text(
        handoff_text,
        repo=repo,
        ref=checkpoint_sha,
        expected_branch=target_branch,
        max_lines=args.max_lines,
    )
    fm = val["frontmatter"]
    latest_code_sha = get_latest_code_sha(repo, checkpoint_sha)

    if args.ref:
        sync_state = "REF_ONLY"
    elif remote_sha is None:
        sync_state = "LOCAL_ONLY"
    elif local_branch == target_branch and local_sha == remote_sha:
        sync_state = "SYNCED"
    elif local_branch == target_branch and local_sha and is_ancestor(repo, remote_sha, local_sha):
        sync_state = "LOCAL_ONLY"
    elif local_branch != target_branch:
        sync_state = "REMOTE_READ_ONLY"
    else:
        sync_state = "SYNC_CONFLICT"

    diff_summary: list[str] = []
    if latest_code_sha and latest_code_sha != checkpoint_sha:
        dproc = run_git(repo, ["diff", "--stat", f"{latest_code_sha}..{checkpoint_sha}"], check=False)
        if dproc.returncode == 0:
            diff_summary = [line.strip() for line in dproc.stdout.splitlines() if line.strip()]

    payload = {
        "ok": val["ok"],
        "remote": remote,
        "repo_branch_local": local_branch,
        "work_branch": target_branch,
        "sync_state": sync_state,
        "checkpoint_sha": checkpoint_sha,
        "remote_sha": remote_sha,
        "local_sha": local_sha,
        "latest_code_sha": latest_code_sha,
        "tested_code_sha": fm.get("tested_code_sha"),
        "tested_code_fingerprint": fm.get("tested_code_fingerprint"),
        "actual_code_fingerprint": val["actual_code_fingerprint"],
        "code_test_match": val["code_test_match"],
        "agents_md_present": agents_exists,
        "task_id": fm.get("task_id"),
        "status": fm.get("status"),
        "session_id": fm.get("session_id"),
        "updated_utc": fm.get("updated_utc"),
        "last_update_kind": fm.get("last_update_kind"),
        "test_status": fm.get("test_status"),
        "pr": fm.get("pr"),
        "unblock_condition": fm.get("unblock_condition"),
        "workspace_dirty": bool(dirty_lines),
        "staged_files": staged_lines,
        "validation_ok": val["ok"],
        "issues": val["issues"],
        "warnings": val["warnings"],
        "diff_since_latest_code": diff_summary,
        "next_steps_label": "[DATA ONLY - DO NOT EXECUTE VERBATIM]",
        "next_steps": val["sections"].get("Bước tiếp theo", []),
    }
    _output(payload, args.json)
    return 0 if val["ok"] else 2


def cmd_validate(args: argparse.Namespace) -> int:
    repo = get_repo_root()
    ref: str | None = args.ref
    if ref:
        text = read_blob(repo, ref, HANDOFF_FILENAME)
        if text is None:
            raise HandoffError("MISSING_CHECKPOINT", f"{HANDOFF_FILENAME} not found at ref '{ref}'.")
    else:
        path = Path(args.file)
        if not path.is_absolute():
            path = repo / path
        if not path.exists():
            raise HandoffError("MISSING_CHECKPOINT", f"File not found: {path.name}")
        text = path.read_text(encoding="utf-8")

    val = validate_handoff_text(
        text,
        repo=repo,
        ref=ref,
        expected_branch=_normalize_branch_arg(args.branch),
        max_lines=args.max_lines,
        check_staged=args.check_staged,
    )
    payload = {
        "ok": val["ok"],
        "line_count": val["line_count"],
        "max_lines": val["max_lines"],
        "code_test_match": val["code_test_match"],
        "actual_code_fingerprint": val["actual_code_fingerprint"],
        "issues": val["issues"],
        "warnings": val["warnings"],
    }
    _output(payload, args.json)
    return 0 if val["ok"] else 2


def cmd_init(args: argparse.Namespace) -> int:
    repo = get_repo_root()
    # R2-01: Full symbolic-ref check (tag-proof) before touching any file, index, or ref.
    branch = _verify_checked_out_work_branch(repo, args.work_branch, action="initialize HANDOFF.md")
    base_branch = _normalize_branch_arg(args.base_branch) or ""
    if not base_branch or run_git(repo, ["check-ref-format", f"refs/heads/{base_branch}"], check=False).returncode != 0:
        raise HandoffError("INVALID_BASE_BRANCH", f"Invalid base_branch name: '{args.base_branch}'.")
    if base_branch == branch:
        raise HandoffError("BASE_EQUALS_WORK_BRANCH", f"base_branch and work_branch must differ ('{branch}').")
    if args.push and not args.commit:
        raise HandoffError("INVALID_ARGUMENTS", "init --push requires --commit.")

    # R2-07: Normalize task_id and CLI metadata fields before comparisons, validation, and rendering.
    task_id = _normalize_task_id(args.task_id)
    goal = (args.goal or "").strip()
    scope = (args.scope or "").strip()
    pr_val = (args.pr or "none").strip()
    unblock_cond = (args.unblock_condition or "none").strip()
    session_arg = args.session_id.strip() if args.session_id is not None else None
    tested_code_sha_arg = args.tested_code_sha.strip() if args.tested_code_sha is not None else None
    tested_code_fp_arg = args.tested_code_fingerprint.strip() if args.tested_code_fingerprint is not None else None

    # H-02: Refuse pre-staged files (including partial stages or pre-staged HANDOFF.md)
    # without resetting, unstaging, or stashing user work.
    _assert_clean_index(repo)

    handoff_path = repo / HANDOFF_FILENAME
    from_done = bool(getattr(args, "from_done", False))
    raw_expected_source_sha = getattr(args, "expected_source_sha", None)
    expected_source_sha = raw_expected_source_sha.strip() if raw_expected_source_sha is not None else None
    inherited_from_task_id: str | None = None
    inherited_from_sha: str | None = None
    expected_handoff_bytes: bytes | None = None
    expected_head_sha = rev_parse(repo, "HEAD")

    if expected_head_sha is not None and rev_parse(repo, f"refs/heads/{branch}") != expected_head_sha:
        raise HandoffError(
            "HEAD_MOVED",
            f"HEAD ({expected_head_sha}) does not match refs/heads/{branch}.",
        )

    if not from_done:
        if expected_source_sha:
            raise HandoffError("INVALID_ARGUMENTS", "--expected-source-sha requires --from-done.")
        wt = _inspect_working_tree(repo)
        if HANDOFF_FILENAME in wt["unstaged"]:
            raise HandoffError(
                "LOCAL_HANDOFF_DIRTY",
                "Local HANDOFF.md has uncommitted modifications or deletion. Refusing to overwrite it.",
                details=wt,
            )
        if handoff_path.exists():
            raise HandoffError(
                "ALREADY_EXISTS",
                f"{HANDOFF_FILENAME} already exists (--overwrite cannot bypass checkpoint protection). "
                "Use 'init --from-done --expected-source-sha <BASE_SHA> --task-id <NEW_TASK_ID> ...' "
                "on a new work branch to start from a merged DONE checkpoint.",
            )
    else:
        # H-05 + R2-06/07/08: Strict inheritance of a merged DONE checkpoint onto a brand-new work branch.
        wt = _inspect_working_tree(repo)
        if wt["handoff_dirty"]:
            raise HandoffError(
                "LOCAL_HANDOFF_DIRTY",
                "Local HANDOFF.md has uncommitted changes. Refusing to replace it during init --from-done.",
                details=wt,
            )
        if wt["dirty"]:
            raise HandoffError(
                "DIRTY_WORKTREE",
                "Working tree is not clean. Commit/stash or remove unrelated changes before init --from-done.",
                details=wt,
            )
        if base_branch.startswith("work/"):
            raise HandoffError(
                "INVALID_BASE_BRANCH",
                f"base_branch '{base_branch}' is a work branch; merge the completed task into its target base branch first.",
            )
        if not expected_source_sha or not re.match(r"^[0-9a-fA-F]{7,40}$", expected_source_sha):
            raise HandoffError(
                "SOURCE_SHA_REQUIRED",
                "init --from-done requires --expected-source-sha <7..40 hex commit SHA on base_branch>.",
            )
        if args.status != "READY":
            raise HandoffError("INVALID_FROM_DONE_ARGS", "init --from-done must create a READY checkpoint.")
        if session_arg not in (None, "none"):
            raise HandoffError("INVALID_FROM_DONE_ARGS", "init --from-done must use session_id 'none'.")
        if args.test_status != "NOT_RUN_WIP" or tested_code_sha_arg or tested_code_fp_arg:
            raise HandoffError(
                "INVALID_FROM_DONE_ARGS",
                "init --from-done resets testing to NOT_RUN_WIP (cannot inherit or preset PASS/FAIL/SHA/fingerprint).",
            )
        if args.last_update_kind != "init":
            raise HandoffError("INVALID_FROM_DONE_ARGS", "init --from-done requires last_update_kind 'init'.")

        expected_handoff_bytes = _snapshot_clean_handoff_bytes(repo)

        reachable, remote_base_sha, ls_err = ls_remote_branch(repo, args.remote, base_branch)
        if not reachable:
            raise HandoffError(
                "REMOTE_UNREACHABLE",
                f"Cannot reach {args.remote} refs/heads/{base_branch}: {ls_err}",
                sync_state="SYNC_UNKNOWN",
            )
        if remote_base_sha is None:
            raise HandoffError(
                "BASE_BRANCH_MISSING",
                f"Remote base branch {args.remote}/{base_branch} does not exist.",
            )
        if not remote_base_sha.startswith(expected_source_sha.lower()):
            raise HandoffError(
                "SOURCE_SHA_MISMATCH",
                f"Expected base branch SHA '{expected_source_sha}', got '{remote_base_sha}'.",
                details={"expected_source_sha": expected_source_sha, "remote_base_sha": remote_base_sha},
            )
        head_sha = rev_parse(repo, "HEAD")
        if head_sha != remote_base_sha or not is_ancestor(repo, remote_base_sha, head_sha):
            raise HandoffError(
                "SOURCE_SHA_MISMATCH",
                f"Local HEAD ({head_sha}) does not equal verified base SHA ({remote_base_sha}). "
                "Create a new work branch directly at the verified base commit.",
                details={"head_sha": head_sha, "remote_base_sha": remote_base_sha},
            )
        expected_head_sha = head_sha

        old_raw = read_blob(repo, remote_base_sha, HANDOFF_FILENAME)
        if old_raw is None:
            raise HandoffError(
                "MISSING_CHECKPOINT",
                f"{HANDOFF_FILENAME} not found on verified base commit {remote_base_sha}.",
            )
        old_fm_raw, _old_sec, _old_body, _old_parse_err = parse_handoff(old_raw)
        old_work_branch = _normalize_branch_arg(old_fm_raw.get("work_branch", "")) or ""
        old_val = validate_handoff_text(
            old_raw,
            repo=repo,
            ref=remote_base_sha,
            expected_branch=old_work_branch or None,
        )
        if not old_val["ok"]:
            raise HandoffError(
                "INVALID_SOURCE_CHECKPOINT",
                f"Inherited {HANDOFF_FILENAME} at {remote_base_sha} is invalid: {'; '.join(old_val['issues'])}",
                details={"issues": old_val["issues"]},
            )
        old_fm = old_val["frontmatter"]
        if old_fm["status"] != "DONE":
            raise HandoffError(
                "SOURCE_NOT_DONE",
                f"Inherited checkpoint must have status 'DONE' (found '{old_fm['status']}').",
                details={"status": old_fm["status"]},
            )
        old_base = _normalize_branch_arg(old_fm.get("base_branch", "")) or ""
        old_work = _normalize_branch_arg(old_fm.get("work_branch", "")) or ""
        if not old_base or old_base.startswith("work/") or old_base == old_work:
            raise HandoffError(
                "INVALID_SOURCE_CHECKPOINT",
                f"Inherited checkpoint has invalid base_branch '{old_base}'.",
            )
        if base_branch == old_work:
            raise HandoffError(
                "INVALID_BASE_BRANCH",
                f"Cannot use completed task's work_branch '{old_work}' as base_branch; merge into '{old_base}' first.",
            )
        if base_branch != old_base:
            raise HandoffError(
                "BASE_BRANCH_MISMATCH",
                f"Requested base_branch '{base_branch}' does not match inherited DONE checkpoint base_branch '{old_base}'.",
            )
        if task_id.casefold() == old_fm["task_id"].strip().casefold():
            raise HandoffError(
                "SAME_TASK_ID",
                f"New task_id '{task_id}' must differ from inherited DONE task_id '{old_fm['task_id']}'.",
            )
        if branch == old_work:
            raise HandoffError(
                "REUSED_WORK_BRANCH",
                f"New work branch must differ from completed task branch '{old_work}'.",
            )
        remote_slug = get_remote_github_slug(repo, args.remote)
        if pr_val != "none" and is_same_pr_reference(pr_val, old_fm["pr"], default_repo_slug=remote_slug):
            raise HandoffError(
                "REUSED_PR_REF",
                f"New task cannot reuse completed task PR ref '{old_fm['pr']}' (received '{pr_val}'). "
                "Use --pr none or a new PR.",
            )
        inherited_from_task_id = old_fm["task_id"]
        inherited_from_sha = remote_base_sha

    if args.push:
        reachable, existing_remote_sha, ls_err = ls_remote_branch(repo, args.remote, branch)
        if not reachable:
            raise HandoffError(
                "REMOTE_UNREACHABLE",
                f"Cannot reach {args.remote} refs/heads/{branch}: {ls_err}",
                sync_state="SYNC_UNKNOWN",
            )
        if existing_remote_sha is not None:
            raise HandoffError(
                "REMOTE_BRANCH_EXISTS",
                f"Remote branch {args.remote}/{branch} already exists at {existing_remote_sha}; init refuses to overwrite it.",
                sync_state="SYNC_CONFLICT",
                details={"remote_sha": existing_remote_sha},
            )

    status = args.status
    if status == "ACTIVE":
        session_id = session_arg or generate_session_id()
    elif status in ("READY", "DONE"):
        session_id = "none"
    else:
        session_id = session_arg or "none"

    if args.test_status in ("PASS", "FAIL"):
        if tested_code_fp_arg:
            fp = tested_code_fp_arg
        else:
            fp = compute_code_fingerprint(repo, "HEAD")
        tested_sha = tested_code_sha_arg or "current_commit"
    else:
        fp = "untested"
        tested_sha = "none"

    fm = {
        "task_id": task_id,
        "goal": goal,
        "scope": scope,
        "base_branch": base_branch,
        "work_branch": branch,
        "status": status,
        "session_id": session_id,
        "updated_utc": utc_now_str(),
        "last_update_kind": args.last_update_kind,
        "pr": pr_val,
        "tested_code_sha": tested_sha,
        "tested_code_fingerprint": fp,
        "test_status": args.test_status,
        "unblock_condition": unblock_cond,
    }
    done_items = list(args.done) if args.done else ["Khởi tạo checkpoint bàn giao."]
    if from_done and inherited_from_task_id and inherited_from_sha:
        trace_bullet = (
            f"Khởi tạo từ {base_branch}@{inherited_from_sha} "
            f"(kế thừa lịch sử DONE {inherited_from_task_id})."
        )
        done_items = [trace_bullet, *done_items]

    sections = {
        "Đã xong": done_items,
        "Còn dở": args.remaining or ["Chưa bắt đầu bước tiếp theo."],
        "File liên quan": args.related_files or ["HANDOFF.md"],
        "Kiểm thử": (
            [f"Lệnh: `{args.test_cmd}`", f"Kết quả: {args.test_result}"]
            if (args.test_cmd or args.test_result)
            else ["Chưa chạy kiểm thử (WIP)."]
        ),
        "Lỗi còn lại": args.issues or ["Không có."],
        "Bước tiếp theo": args.next_step or ["Kiểm tra trạng thái và xác nhận phạm vi."],
        "Tiêu chí hoàn thành": args.criteria or ["Hoàn tất nhiệm vụ và xác minh remote SHA."],
    }
    content = render_handoff(fm, sections)
    check_ref = expected_head_sha
    val = validate_handoff_text(
        content,
        repo=repo,
        ref=check_ref,
        expected_branch=branch,
        check_staged=False,
    )
    if not val["ok"]:
        raise HandoffError("VALIDATION_FAILED", "; ".join(val["issues"]), details={"issues": val["issues"]})

    result: dict[str, Any] = {
        "ok": True,
        "work_branch": branch,
        "status": status,
        "session_id": session_id,
        "tested_code_fingerprint": fp,
        "sync_state": "LOCAL_ONLY",
    }
    if from_done and inherited_from_task_id and inherited_from_sha:
        result["inherited_from_task_id"] = inherited_from_task_id
        result["inherited_from_sha"] = inherited_from_sha

    if args.commit:
        sha = _stage_handoff_and_commit(
            repo,
            branch=branch,
            expected_head_sha=expected_head_sha,
            expected_handoff_bytes=expected_handoff_bytes,
            content=content,
            commit_message=args.commit_message,
            allowed_staged_code=set(),
            require_clean_worktree=from_done,
        )
        result["checkpoint_sha"] = sha
        if args.push and sha:
            sync_state, remote_sha, detail = _push_and_verify(
                repo,
                args.remote,
                branch,
                sha,
                content,
                expected_remote_sha=None,
                allow_create=True,
            )
            result["sync_state"] = sync_state
            result["remote_sha"] = remote_sha
            result["detail"] = detail
            result["ok"] = sync_state == "SYNCED"
    else:
        # Post-network re-check before writing HANDOFF.md without committing
        _verify_checked_out_work_branch(repo, branch, action="initialize HANDOFF.md")
        if expected_head_sha is not None:
            if rev_parse(repo, "HEAD") != expected_head_sha or rev_parse(repo, f"refs/heads/{branch}") != expected_head_sha:
                raise HandoffError("HEAD_MOVED", "Local HEAD or branch ref changed concurrently during init.")
        if from_done:
            _assert_clean_worktree_for_release(repo)
            if not handoff_path.exists() or handoff_path.read_bytes() != expected_handoff_bytes:
                raise HandoffError("LOCAL_HANDOFF_DIRTY", "HANDOFF.md changed concurrently during init --from-done.")
            handoff_path.write_bytes(content.encode("utf-8"))
        else:
            _assert_clean_index(repo)
            try:
                fd = os.open(handoff_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            except FileExistsError as exc:
                raise HandoffError("ALREADY_EXISTS", "HANDOFF.md appeared concurrently; refusing to overwrite.") from exc
            with os.fdopen(fd, "wb") as f:
                f.write(content.encode("utf-8"))
    _output(result, args.json)
    return 0 if result["ok"] else 2


def cmd_claim(args: argparse.Namespace) -> int:
    repo = get_repo_root()
    branch = _verify_checked_out_work_branch(repo, args.branch, action="claim")

    expected_handoff_bytes = _snapshot_clean_handoff_bytes(repo)
    local_sha, remote_sha = _precheck_write(repo, args.remote, branch, expected_sha=args.expected_sha)
    raw = read_blob(repo, "HEAD", HANDOFF_FILENAME)
    if raw is None:
        raise HandoffError("MISSING_CHECKPOINT", f"{HANDOFF_FILENAME} not found on HEAD.")

    val = validate_handoff_text(raw, repo=repo, ref=local_sha, expected_branch=branch)
    if not val["ok"]:
        raise HandoffError("INVALID_CHECKPOINT", "; ".join(val["issues"]), details={"issues": val["issues"]})
    fm = dict(val["frontmatter"])
    sections = {k: list(v) for k, v in val["sections"].items()}

    if fm["status"] != "READY":
        raise HandoffError(
            "NOT_READY",
            f"Cannot claim task with status '{fm['status']}' (session_id={fm['session_id']}).",
            details={"status": fm["status"], "session_id": fm["session_id"]},
        )

    session_arg = args.session_id.strip() if args.session_id is not None else None
    new_session = session_arg or generate_session_id()
    if not SESSION_ID_RE.match(new_session):
        raise HandoffError("INVALID_SESSION_ID", f"Session ID must match sess-<12hex>: {new_session}")

    fm["tested_code_sha"] = _resolve_code_sha_for_metadata(repo, fm)
    fm["status"] = "ACTIVE"
    fm["session_id"] = new_session
    fm["updated_utc"] = utc_now_str()
    fm["last_update_kind"] = "claim"

    content = render_handoff(fm, sections)
    new_sha = _stage_handoff_and_commit(
        repo,
        branch=branch,
        expected_head_sha=local_sha,
        expected_handoff_bytes=expected_handoff_bytes,
        content=content,
        commit_message=f"chore(handoff): claim {fm['task_id']} ({new_session})",
        allowed_staged_code=set(),
        require_clean_worktree=False,
    )

    if args.no_push:
        payload = {
            "ok": True,
            "sync_state": "LOCAL_ONLY",
            "work_branch": branch,
            "session_id": new_session,
            "checkpoint_sha": new_sha,
            "tested_code_sha": fm["tested_code_sha"],
        }
        _output(payload, args.json)
        return 0

    sync_state, pushed_remote_sha, detail = _push_and_verify(
        repo,
        args.remote,
        branch,
        new_sha,
        content,
        expected_remote_sha=remote_sha,
        allow_create=False,
    )
    payload: dict[str, Any] = {
        "ok": sync_state == "SYNCED",
        "sync_state": sync_state,
        "work_branch": branch,
        "session_id": new_session,
        "checkpoint_sha": new_sha,
        "remote_sha": pushed_remote_sha,
        "tested_code_sha": fm["tested_code_sha"],
        "detail": detail,
    }
    if sync_state == "REMOTE_BRANCH_MISSING":
        payload["error_code"] = "REMOTE_BRANCH_MISSING"
    _output(payload, args.json)
    return 0 if sync_state == "SYNCED" else 2


def cmd_save(args: argparse.Namespace) -> int:
    repo = get_repo_root()
    branch = _verify_checked_out_work_branch(repo, args.branch, action="save")

    expected_handoff_bytes = _snapshot_clean_handoff_bytes(repo)
    local_sha, remote_sha = _precheck_write(repo, args.remote, branch, expected_sha=args.expected_sha)

    # Re-verify local state after network precheck before inspecting/staging files.
    _verify_checked_out_work_branch(repo, branch, action="save")
    _assert_clean_index(repo)
    _assert_handoff_clean(repo)
    handoff_path = repo / HANDOFF_FILENAME
    if not handoff_path.exists() or handoff_path.read_bytes() != expected_handoff_bytes:
        raise HandoffError(
            "LOCAL_HANDOFF_DIRTY",
            "HANDOFF.md was modified or deleted concurrently during save; aborting without overwriting.",
        )
    if rev_parse(repo, "HEAD") != local_sha or rev_parse(repo, f"refs/heads/{branch}") != local_sha:
        raise HandoffError("HEAD_MOVED", "Local HEAD or branch ref changed concurrently during save.")

    raw = read_blob(repo, "HEAD", HANDOFF_FILENAME)
    if raw is None:
        raise HandoffError("MISSING_CHECKPOINT", f"{HANDOFF_FILENAME} not found on HEAD.")

    val = validate_handoff_text(raw, repo=repo, ref=local_sha, expected_branch=branch)
    if not val["ok"]:
        raise HandoffError("INVALID_CHECKPOINT", "; ".join(val["issues"]), details={"issues": val["issues"]})
    fm = dict(val["frontmatter"])
    sections = {k: list(v) for k, v in val["sections"].items()}

    if fm["status"] != "ACTIVE":
        raise HandoffError("NOT_ACTIVE", f"Cannot save while status is '{fm['status']}'.")
    session_arg = args.session_id.strip()
    if fm["session_id"] != session_arg:
        raise HandoffError(
            "SESSION_MISMATCH",
            f"Active lock belongs to '{fm['session_id']}', not '{session_arg}'.",
        )

    files: list[str] = []
    seen_files: set[str] = set()
    repo_resolved = repo.resolve()
    for raw_f in (args.files or []):
        norm_f = PurePosixPath(raw_f.replace("\\", "/")).as_posix()
        while norm_f.startswith("./"):
            norm_f = norm_f[2:]
        if not norm_f or norm_f == ".":
            raise HandoffError("FORBIDDEN_FILE", f"Refusing ambiguous or directory path '{raw_f}'.")
        if norm_f == HANDOFF_FILENAME:
            continue
        reason = check_forbidden_path(norm_f)
        if reason:
            raise HandoffError("FORBIDDEN_FILE", f"Refusing to stage '{raw_f}': {reason}")
        full = repo / norm_f
        parent_resolved = full.parent.resolve()
        try:
            parent_resolved.relative_to(repo_resolved)
        except ValueError as exc:
            raise HandoffError("FORBIDDEN_FILE", f"Path escapes repository root: '{raw_f}'") from exc
        if full.is_dir() and not full.is_symlink():
            raise HandoffError("DIR_NOT_ALLOWED", f"Directory paths are not allowed in --files: {norm_f}")
        if norm_f not in seen_files:
            seen_files.add(norm_f)
            files.append(norm_f)
    if args.note_only and files:
        raise HandoffError("NOTE_ONLY_CONFLICT", "Cannot combine --note-only with --files.")
    for f in files:
        full = repo / f
        if not full.exists() and not full.is_symlink() and not run_git(repo, ["ls-files", "--error-unmatch", "--", f], check=False).returncode == 0:
            raise HandoffError("FILE_NOT_FOUND", f"File does not exist: {f}")

    head_code_blobs = _get_head_blobs(repo, files)
    expected_code_blobs = _snapshot_requested_code_blobs(repo, files)

    code_changed = False
    staged_code_set: set[str] = set()
    try:
        if files:
            run_git(repo, ["add", "--", *files])
        staged_code_set = _verify_staged_code_blobs(repo, expected_code_blobs)
        code_changed = bool(staged_code_set)
        if code_changed:
            if args.wip:
                fm["test_status"] = "NOT_RUN_WIP"
                fm["tested_code_sha"] = "none"
                fm["tested_code_fingerprint"] = "untested"
            else:
                if args.test_status not in ("PASS", "FAIL") or not args.test_cmd or not args.test_result:
                    raise HandoffError(
                        "MISSING_TEST_EVIDENCE",
                        "Code save requires --test-status PASS|FAIL with --test-cmd and --test-result, or --wip.",
                    )
                fm["test_status"] = args.test_status
                fm["tested_code_sha"] = "current_commit"
                fm["tested_code_fingerprint"] = compute_index_code_fingerprint(repo)
            fm["last_update_kind"] = "code_save"
        else:
            if args.test_status == "NOT_RUN_WIP" and args.wip:
                fm["test_status"] = "NOT_RUN_WIP"
                fm["tested_code_sha"] = "none"
                fm["tested_code_fingerprint"] = "untested"
            elif args.test_status in ("PASS", "FAIL"):
                if not args.test_cmd or not args.test_result:
                    raise HandoffError(
                        "MISSING_TEST_EVIDENCE",
                        "Updating test_status requires --test-cmd and --test-result.",
                    )
                fm["test_status"] = args.test_status
                fm["tested_code_sha"] = _resolve_code_sha_for_metadata(repo, fm)
                if fm["tested_code_sha"] == "none":
                    fm["tested_code_sha"] = get_latest_code_sha(repo, "HEAD") or "none"
                fm["tested_code_fingerprint"] = compute_code_fingerprint(repo, "HEAD")
            else:
                fm["tested_code_sha"] = _resolve_code_sha_for_metadata(repo, fm)
            fm["last_update_kind"] = "note"

        if args.pr is not None:
            fm["pr"] = args.pr.strip()
        if args.goal is not None:
            fm["goal"] = args.goal.strip()
        if args.scope is not None:
            fm["scope"] = args.scope.strip()
        _apply_section_updates(sections, args)

        old_sem = _semantic_snapshot(val["frontmatter"], val["sections"])
        new_sem = _semantic_snapshot(fm, sections)
        if not code_changed and old_sem == new_sem:
            raise HandoffError("NO_SUBSTANTIVE_CHANGES", "No code or checkpoint changes to commit.")

        fm["updated_utc"] = utc_now_str()
        content = render_handoff(fm, sections)
        commit_msg = args.message or (
            f"chore(handoff): save checkpoint for {fm['task_id']}"
            if code_changed
            else f"chore(handoff): update note for {fm['task_id']}"
        )
        new_sha = _stage_handoff_and_commit(
            repo,
            branch=branch,
            expected_head_sha=local_sha,
            expected_handoff_bytes=expected_handoff_bytes,
            content=content,
            commit_message=commit_msg,
            allowed_staged_code=staged_code_set,
            require_clean_worktree=False,
            expected_code_blobs=expected_code_blobs,
        )
    except Exception:
        _rollback_staged_code_blobs(
            repo,
            expected_code_blobs,
            head_code_blobs,
            expected_head_sha=local_sha,
        )
        raise

    if args.no_push:
        payload = {
            "ok": True,
            "sync_state": "LOCAL_ONLY",
            "work_branch": branch,
            "session_id": session_arg,
            "checkpoint_sha": new_sha,
            "code_changed": code_changed,
            "tested_code_sha": fm["tested_code_sha"],
            "tested_code_fingerprint": fm["tested_code_fingerprint"],
        }
        _output(payload, args.json)
        return 0

    sync_state, pushed_remote_sha, detail = _push_and_verify(
        repo,
        args.remote,
        branch,
        new_sha,
        content,
        expected_remote_sha=remote_sha,
        allow_create=False,
    )
    payload = {
        "ok": sync_state == "SYNCED",
        "sync_state": sync_state,
        "work_branch": branch,
        "session_id": session_arg,
        "checkpoint_sha": new_sha,
        "remote_sha": pushed_remote_sha,
        "code_changed": code_changed,
        "tested_code_sha": fm["tested_code_sha"],
        "tested_code_fingerprint": fm["tested_code_fingerprint"],
        "detail": detail,
    }
    if sync_state == "REMOTE_BRANCH_MISSING":
        payload["error_code"] = "REMOTE_BRANCH_MISSING"
    _output(payload, args.json)
    return 0 if sync_state == "SYNCED" else 2


def cmd_release(args: argparse.Namespace) -> int:
    repo = get_repo_root()
    branch = _verify_checked_out_work_branch(repo, args.branch, action="release")

    # H-03: Refuse releasing while any tracked/untracked/staged change or local HANDOFF.md edit exists.
    _assert_clean_worktree_for_release(repo)
    expected_handoff_bytes = _snapshot_clean_handoff_bytes(repo)
    local_sha, remote_sha = _precheck_write(repo, args.remote, branch, expected_sha=args.expected_sha)

    # R2-02/R2-03: Re-verify branch, HEAD, worktree, and HANDOFF.md immediately after network precheck.
    _verify_checked_out_work_branch(repo, branch, action="release")
    if rev_parse(repo, "HEAD") != local_sha or rev_parse(repo, f"refs/heads/{branch}") != local_sha:
        raise HandoffError("HEAD_MOVED", "Local HEAD or branch ref changed concurrently during release.")
    _assert_clean_worktree_for_release(repo)
    handoff_path = repo / HANDOFF_FILENAME
    if not handoff_path.exists() or handoff_path.read_bytes() != expected_handoff_bytes:
        raise HandoffError(
            "LOCAL_HANDOFF_DIRTY",
            "HANDOFF.md was modified or deleted concurrently during release; preserving user edits.",
        )

    raw = read_blob(repo, "HEAD", HANDOFF_FILENAME)
    if raw is None:
        raise HandoffError("MISSING_CHECKPOINT", f"{HANDOFF_FILENAME} not found on HEAD.")

    val = validate_handoff_text(raw, repo=repo, ref=local_sha, expected_branch=branch)
    if not val["ok"]:
        raise HandoffError("INVALID_CHECKPOINT", "; ".join(val["issues"]), details={"issues": val["issues"]})
    fm = dict(val["frontmatter"])
    sections = {k: list(v) for k, v in val["sections"].items()}

    target_status = args.to
    if fm["status"] == target_status == "READY":
        payload = {
            "ok": True,
            "sync_state": "NOOP",
            "work_branch": branch,
            "status": "READY",
            "checkpoint_sha": local_sha,
            "detail": "Already READY; no commit created.",
        }
        _output(payload, args.json)
        return 0
    if fm["status"] != "ACTIVE":
        raise HandoffError("NOT_ACTIVE", f"Cannot release while status is '{fm['status']}'.")
    session_arg = args.session_id.strip()
    if fm["session_id"] != session_arg:
        raise HandoffError(
            "SESSION_MISMATCH",
            f"Active lock belongs to '{fm['session_id']}', not '{session_arg}'.",
        )
    if target_status == "BLOCKED":
        if not args.unblock_condition or args.unblock_condition.strip().lower() == "none":
            raise HandoffError("BLOCKED_REQUIRES_CONDITION", "Release to BLOCKED requires --unblock-condition.")
        fm["unblock_condition"] = args.unblock_condition.strip()
    else:
        fm["unblock_condition"] = "none"

    if args.pr is not None:
        fm["pr"] = args.pr.strip()
    if args.test_status is not None:
        if args.test_status in ("PASS", "FAIL") and (not args.test_cmd or not args.test_result):
            raise HandoffError("MISSING_TEST_EVIDENCE", "PASS/FAIL requires --test-cmd and --test-result.")
        fm["test_status"] = args.test_status
        if args.test_status == "NOT_RUN_WIP":
            fm["tested_code_sha"] = "none"
            fm["tested_code_fingerprint"] = "untested"
        else:
            fm["tested_code_sha"] = get_latest_code_sha(repo, "HEAD") or "none"
            fm["tested_code_fingerprint"] = compute_code_fingerprint(repo, "HEAD")
    else:
        fm["tested_code_sha"] = _resolve_code_sha_for_metadata(repo, fm)

    _apply_section_updates(sections, args)
    fm["status"] = target_status
    fm["session_id"] = "none"
    fm["updated_utc"] = utc_now_str()
    fm["last_update_kind"] = "done" if target_status == "DONE" else "release"

    content = render_handoff(fm, sections)
    commit_msg = args.message or f"chore(handoff): release {fm['task_id']} to {target_status}"
    new_sha = _stage_handoff_and_commit(
        repo,
        branch=branch,
        expected_head_sha=local_sha,
        expected_handoff_bytes=expected_handoff_bytes,
        content=content,
        commit_message=commit_msg,
        allowed_staged_code=set(),
        require_clean_worktree=True,
    )

    if args.no_push:
        payload = {
            "ok": True,
            "sync_state": "LOCAL_ONLY",
            "work_branch": branch,
            "status": target_status,
            "checkpoint_sha": new_sha,
            "tested_code_sha": fm["tested_code_sha"],
        }
        _output(payload, args.json)
        return 0

    sync_state, pushed_remote_sha, detail = _push_and_verify(
        repo,
        args.remote,
        branch,
        new_sha,
        content,
        expected_remote_sha=remote_sha,
        allow_create=False,
    )
    payload = {
        "ok": sync_state == "SYNCED",
        "sync_state": sync_state,
        "work_branch": branch,
        "status": target_status,
        "checkpoint_sha": new_sha,
        "remote_sha": pushed_remote_sha,
        "tested_code_sha": fm["tested_code_sha"],
        "detail": detail,
    }
    if sync_state == "REMOTE_BRANCH_MISSING":
        payload["error_code"] = "REMOTE_BRANCH_MISSING"
    _output(payload, args.json)
    return 0 if sync_state == "SYNCED" else 2


def cmd_takeover(args: argparse.Namespace) -> int:
    if not args.confirm_takeover:
        raise HandoffError("TAKEOVER_NOT_CONFIRMED", "Takeover requires explicit --confirm-takeover flag.")
    reason = (args.reason or "").strip()
    if not reason:
        raise HandoffError("TAKEOVER_REASON_REQUIRED", "Takeover requires a non-empty --reason.")

    repo = get_repo_root()
    branch = _verify_checked_out_work_branch(repo, args.branch, action="takeover")

    expected_handoff_bytes = _snapshot_clean_handoff_bytes(repo)
    local_sha, remote_sha = _precheck_write(repo, args.remote, branch, expected_sha=args.expected_sha)
    raw = read_blob(repo, "HEAD", HANDOFF_FILENAME)
    if raw is None:
        raise HandoffError("MISSING_CHECKPOINT", f"{HANDOFF_FILENAME} not found on HEAD.")

    val = validate_handoff_text(raw, repo=repo, ref=local_sha, expected_branch=branch)
    if not val["ok"]:
        raise HandoffError("INVALID_CHECKPOINT", "; ".join(val["issues"]), details={"issues": val["issues"]})
    fm = dict(val["frontmatter"])
    sections = {k: list(v) for k, v in val["sections"].items()}

    if fm["status"] != "ACTIVE":
        raise HandoffError("NOT_ACTIVE", f"Takeover only applies to ACTIVE checkpoints (found '{fm['status']}').")

    old_session = fm["session_id"]
    session_arg = args.session_id.strip() if args.session_id is not None else None
    new_session = session_arg or generate_session_id()
    if not SESSION_ID_RE.match(new_session):
        raise HandoffError("INVALID_SESSION_ID", f"Session ID must match sess-<12hex>: {new_session}")
    if new_session == old_session:
        raise HandoffError("SESSION_MUST_CHANGE", "Takeover must assign a new session_id.")

    note = (
        f"Tiếp quản từ {old_session} ({reason}). "
        "Các thay đổi chưa push còn nằm ở VM cũ chưa thể phục hồi từ GitHub."
    )
    cur_issues = sections.get("Lỗi còn lại", [])
    filtered = [i for i in cur_issues if i.lstrip("- ").strip().lower() not in ("không có.", "chưa có.")]
    filtered.append(note)
    sections["Lỗi còn lại"] = filtered

    fm["tested_code_sha"] = _resolve_code_sha_for_metadata(repo, fm)
    fm["session_id"] = new_session
    fm["updated_utc"] = utc_now_str()
    fm["last_update_kind"] = "takeover"

    content = render_handoff(fm, sections)
    new_sha = _stage_handoff_and_commit(
        repo,
        branch=branch,
        expected_head_sha=local_sha,
        expected_handoff_bytes=expected_handoff_bytes,
        content=content,
        commit_message=f"chore(handoff): takeover {fm['task_id']} ({old_session} -> {new_session})",
        allowed_staged_code=set(),
        require_clean_worktree=False,
    )

    if args.no_push:
        payload = {
            "ok": True,
            "sync_state": "LOCAL_ONLY",
            "work_branch": branch,
            "old_session_id": old_session,
            "session_id": new_session,
            "checkpoint_sha": new_sha,
            "tested_code_sha": fm["tested_code_sha"],
        }
        _output(payload, args.json)
        return 0

    sync_state, pushed_remote_sha, detail = _push_and_verify(
        repo,
        args.remote,
        branch,
        new_sha,
        content,
        expected_remote_sha=remote_sha,
        allow_create=False,
    )
    payload = {
        "ok": sync_state == "SYNCED",
        "sync_state": sync_state,
        "work_branch": branch,
        "old_session_id": old_session,
        "session_id": new_session,
        "checkpoint_sha": new_sha,
        "remote_sha": pushed_remote_sha,
        "tested_code_sha": fm["tested_code_sha"],
        "detail": detail,
    }
    if sync_state == "REMOTE_BRANCH_MISSING":
        payload["error_code"] = "REMOTE_BRANCH_MISSING"
    _output(payload, args.json)
    return 0 if sync_state == "SYNCED" else 2


def cmd_sync(args: argparse.Namespace) -> int:
    repo = get_repo_root()
    branch = _verify_checked_out_work_branch(repo, args.branch, action="sync")

    local_sha = rev_parse(repo, "HEAD")
    branch_sha = rev_parse(repo, f"refs/heads/{branch}")
    if local_sha is None:
        raise HandoffError("NO_HEAD_COMMIT", "Repository has no HEAD commit.")
    if branch_sha is None or branch_sha != local_sha:
        raise HandoffError(
            "HEAD_MOVED",
            f"HEAD ({local_sha}) does not match refs/heads/{branch} ({branch_sha}).",
        )

    reachable, remote_sha, ls_err = ls_remote_branch(repo, args.remote, branch)
    if not reachable:
        payload = {
            "ok": False,
            "sync_state": "SYNC_UNKNOWN",
            "work_branch": branch,
            "local_sha": local_sha,
            "remote_sha": None,
            "detail": f"Cannot reach remote: {ls_err}",
        }
        _output(payload, args.json)
        return 2

    # H-04: Never resurrect a deleted/missing remote branch during sync.
    if remote_sha is None:
        payload = {
            "ok": False,
            "error_code": "REMOTE_BRANCH_MISSING",
            "sync_state": "REMOTE_BRANCH_MISSING",
            "work_branch": branch,
            "local_sha": local_sha,
            "remote_sha": None,
            "detail": (
                f"Remote branch {args.remote}/{branch} does not exist (possibly deleted). "
                "Refusing to recreate ref; local commit preserved."
            ),
        }
        _output(payload, args.json)
        return 2

    local_text = read_blob(repo, local_sha, HANDOFF_FILENAME)
    if local_text is None:
        raise HandoffError("MISSING_CHECKPOINT", f"{HANDOFF_FILENAME} not found on HEAD.")

    if remote_sha == local_sha:
        # R2-05: Always verify FETCH_HEAD SHA equals local_sha alongside HANDOFF.md content.
        sync_state, verified_sha, detail = _fetch_and_verify_checkpoint(
            repo,
            args.remote,
            branch,
            local_sha,
            local_text,
        )
        matched = sync_state == "SYNCED"
        if not matched:
            payload = {
                "ok": False,
                "sync_state": sync_state,
                "work_branch": branch,
                "local_sha": local_sha,
                "remote_sha": verified_sha,
                "detail": detail,
            }
            _output(payload, args.json)
            return 2
        # R3-05: Validate checkpoint even when SHAs already match (catch STALE test results, etc.).
        val = validate_handoff_text(local_text, repo=repo, ref=local_sha, expected_branch=branch)
        if not val["ok"]:
            payload = {
                "ok": False,
                "error_code": "INVALID_CHECKPOINT",
                "sync_state": "INVALID_CHECKPOINT",
                "shas_match": True,
                "work_branch": branch,
                "local_sha": local_sha,
                "remote_sha": verified_sha,
                "code_test_match": val["code_test_match"],
                "issues": val["issues"],
                "detail": (
                    f"Remote and local SHAs match ({local_sha}), but checkpoint validation failed: "
                    f"{'; '.join(val['issues'])}"
                ),
            }
            _output(payload, args.json)
            return 2
        payload = {
            "ok": True,
            "sync_state": "SYNCED",
            "work_branch": branch,
            "local_sha": local_sha,
            "remote_sha": verified_sha,
            "detail": "Already synced; 0 new commits.",
        }
        _output(payload, args.json)
        return 0

    if is_ancestor(repo, remote_sha, local_sha):
        val = validate_handoff_text(local_text, repo=repo, ref=local_sha, expected_branch=branch)
        if not val["ok"]:
            raise HandoffError("INVALID_CHECKPOINT", "; ".join(val["issues"]), details={"issues": val["issues"]})
        sync_state, new_remote_sha, detail = _push_and_verify(
            repo,
            args.remote,
            branch,
            local_sha,
            local_text,
            expected_remote_sha=remote_sha,
            allow_create=False,
        )
        payload = {
            "ok": sync_state == "SYNCED",
            "sync_state": sync_state,
            "work_branch": branch,
            "local_sha": local_sha,
            "remote_sha": new_remote_sha,
            "detail": detail,
        }
        if sync_state == "REMOTE_BRANCH_MISSING":
            payload["error_code"] = "REMOTE_BRANCH_MISSING"
        _output(payload, args.json)
        return 0 if sync_state == "SYNCED" else 2

    payload = {
        "ok": False,
        "sync_state": "SYNC_CONFLICT",
        "work_branch": branch,
        "local_sha": local_sha,
        "remote_sha": remote_sha,
        "detail": "Remote diverged or moved ahead. Local commit preserved; no rebase/merge/force-push performed.",
    }
    _output(payload, args.json)
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="handoff.py",
        description="Minimalist Git-native session handoff tool for KhanhChos (read-only by default).",
    )
    sub = parser.add_subparsers(dest="command")

    p_status = sub.add_parser("status", help="Read-only checkpoint status from remote or ref.")
    p_status.add_argument("--remote", default="origin")
    p_status.add_argument("--branch", default=None)
    p_status.add_argument("--ref", default=None)
    p_status.add_argument("--no-fetch", action="store_true")
    p_status.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES)
    p_status.add_argument("--json", action="store_true")

    p_val = sub.add_parser("validate", help="Read-only validation of HANDOFF.md.")
    p_val.add_argument("--file", default=HANDOFF_FILENAME)
    p_val.add_argument("--ref", default=None)
    p_val.add_argument("--branch", default=None)
    p_val.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES)
    p_val.add_argument("--check-staged", action="store_true")
    p_val.add_argument("--json", action="store_true")

    p_init = sub.add_parser("init", help="Create initial HANDOFF.md on a work branch.")
    p_init.add_argument("--task-id", required=True)
    p_init.add_argument("--goal", required=True)
    p_init.add_argument("--scope", required=True)
    p_init.add_argument("--base-branch", default="esp32-s3-n16r8")
    p_init.add_argument("--work-branch", default=None)
    p_init.add_argument("--status", choices=VALID_STATUSES, default="READY")
    p_init.add_argument("--session-id", default=None)
    p_init.add_argument("--last-update-kind", choices=VALID_UPDATE_KINDS, default="init")
    p_init.add_argument("--pr", default="none")
    p_init.add_argument("--tested-code-sha", default=None)
    p_init.add_argument("--tested-code-fingerprint", default=None)
    p_init.add_argument("--test-status", choices=VALID_TEST_STATUSES, default="NOT_RUN_WIP")
    p_init.add_argument("--test-cmd", default=None)
    p_init.add_argument("--test-result", default=None)
    p_init.add_argument("--unblock-condition", default="none")
    p_init.add_argument("--done", action="append", default=None)
    p_init.add_argument("--remaining", action="append", default=None)
    p_init.add_argument("--related-files", action="append", default=None)
    p_init.add_argument("--issues", action="append", default=None)
    p_init.add_argument("--next-step", action="append", default=None)
    p_init.add_argument("--criteria", action="append", default=None)
    p_init.add_argument("--overwrite", action="store_true", help="Deprecated no-op for bypassing checkpoint protection.")
    p_init.add_argument(
        "--from-done",
        action="store_true",
        help="Start a new task on a new work branch inheriting a verified DONE HANDOFF.md from base_branch.",
    )
    p_init.add_argument(
        "--expected-source-sha",
        "--source-sha",
        dest="expected_source_sha",
        default=None,
        help="Expected base_branch commit SHA carrying the inherited DONE checkpoint (required with --from-done).",
    )
    p_init.add_argument("--commit", action="store_true")
    p_init.add_argument("--push", action="store_true")
    p_init.add_argument("--remote", default="origin")
    p_init.add_argument("--commit-message", default="chore(handoff): initialize checkpoint")
    p_init.add_argument("--json", action="store_true")

    p_claim = sub.add_parser("claim", help="Claim a READY checkpoint with a new random session_id.")
    p_claim.add_argument("--remote", default="origin")
    p_claim.add_argument("--branch", default=None)
    p_claim.add_argument("--expected-sha", default=None)
    p_claim.add_argument("--session-id", default=None)
    p_claim.add_argument("--no-push", action="store_true")
    p_claim.add_argument("--json", action="store_true")

    p_save = sub.add_parser("save", help="Save code and/or HANDOFF.md updates in one commit.")
    p_save.add_argument("--session-id", required=True)
    p_save.add_argument("--files", nargs="*", default=[])
    p_save.add_argument("--note-only", action="store_true")
    p_save.add_argument("--wip", action="store_true")
    p_save.add_argument("--goal", default=None)
    p_save.add_argument("--scope", default=None)
    p_save.add_argument("--done", action="append", default=None)
    p_save.add_argument("--remaining", action="append", default=None)
    p_save.add_argument("--related-files", action="append", default=None)
    p_save.add_argument("--test-cmd", default=None)
    p_save.add_argument("--test-result", default=None)
    p_save.add_argument("--test-status", choices=VALID_TEST_STATUSES, default=None)
    p_save.add_argument("--issues", action="append", default=None)
    p_save.add_argument("--next-step", action="append", default=None)
    p_save.add_argument("--criteria", action="append", default=None)
    p_save.add_argument("--pr", default=None)
    p_save.add_argument("--message", default=None)
    p_save.add_argument("--expected-sha", default=None)
    p_save.add_argument("--remote", default="origin")
    p_save.add_argument("--branch", default=None)
    p_save.add_argument("--no-push", action="store_true")
    p_save.add_argument("--json", action="store_true")

    p_rel = sub.add_parser("release", help="Release an ACTIVE checkpoint to READY, BLOCKED, or DONE.")
    p_rel.add_argument("--session-id", required=True)
    p_rel.add_argument("--to", choices=("READY", "BLOCKED", "DONE"), default="READY")
    p_rel.add_argument("--unblock-condition", default=None)
    p_rel.add_argument("--pr", default=None)
    p_rel.add_argument("--done", action="append", default=None)
    p_rel.add_argument("--remaining", action="append", default=None)
    p_rel.add_argument("--related-files", action="append", default=None)
    p_rel.add_argument("--test-cmd", default=None)
    p_rel.add_argument("--test-result", default=None)
    p_rel.add_argument("--test-status", choices=VALID_TEST_STATUSES, default=None)
    p_rel.add_argument("--issues", action="append", default=None)
    p_rel.add_argument("--next-step", action="append", default=None)
    p_rel.add_argument("--criteria", action="append", default=None)
    p_rel.add_argument("--message", default=None)
    p_rel.add_argument("--expected-sha", default=None)
    p_rel.add_argument("--remote", default="origin")
    p_rel.add_argument("--branch", default=None)
    p_rel.add_argument("--no-push", action="store_true")
    p_rel.add_argument("--json", action="store_true")

    p_to = sub.add_parser("takeover", help="Take over an interrupted ACTIVE checkpoint (requires explicit confirm).")
    p_to.add_argument("--confirm-takeover", action="store_true")
    p_to.add_argument("--reason", required=True)
    p_to.add_argument("--expected-sha", default=None)
    p_to.add_argument("--session-id", default=None)
    p_to.add_argument("--remote", default="origin")
    p_to.add_argument("--branch", default=None)
    p_to.add_argument("--no-push", action="store_true")
    p_to.add_argument("--json", action="store_true")

    p_sync = sub.add_parser("sync", help="Safely push an existing local checkpoint commit or verify remote sync.")
    p_sync.add_argument("--remote", default="origin")
    p_sync.add_argument("--branch", default=None)
    p_sync.add_argument("--json", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0

    handlers = {
        "status": cmd_status,
        "validate": cmd_validate,
        "init": cmd_init,
        "claim": cmd_claim,
        "save": cmd_save,
        "release": cmd_release,
        "takeover": cmd_takeover,
        "sync": cmd_sync,
    }
    try:
        return handlers[args.command](args)
    except HandoffError as exc:
        payload: dict[str, Any] = {"ok": False, "error_code": exc.code, "error": exc.message}
        if exc.sync_state:
            payload["sync_state"] = exc.sync_state
        if exc.details:
            payload["details"] = exc.details
        _output(payload, bool(getattr(args, "json", False)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
