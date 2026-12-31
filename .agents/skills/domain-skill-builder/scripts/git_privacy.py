"""Project-local Git privacy inspection, exclusion management, and fail-closed write guards."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common as C  # noqa: E402

_GIT_ENV_OVERRIDES: tuple[str, ...] = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")
_UNSAFE_PREFIX_RE = re.compile(r"[\[\]*?\\\r\n]")
_COMPARISON_CI = sys.platform == "win32"


def _same_path(a: Path, b: Path) -> bool:
    """Reject reparse ancestors FIRST, then compare canonical physical paths (normalizing Win 8.3 names)."""
    if C.has_reparse_ancestor(a) or C.has_reparse_ancestor(b):
        return False
    na = os.path.realpath(os.path.abspath(str(a)))
    nb = os.path.realpath(os.path.abspath(str(b)))
    if _COMPARISON_CI:
        return os.path.normcase(na) == os.path.normcase(nb)
    return na == nb


def _is_within(child: Path, parent: Path) -> bool:
    if C.has_reparse_ancestor(child) or C.has_reparse_ancestor(parent):
        return False
    na = os.path.realpath(os.path.abspath(str(child)))
    nb = os.path.realpath(os.path.abspath(str(parent)))
    if _COMPARISON_CI:
        na, nb = os.path.normcase(na), os.path.normcase(nb)
    try:
        Path(na).relative_to(Path(nb))
        return True
    except ValueError:
        return False


def _has_dot_git_ancestor(start: Path) -> Path | None:
    cur = start
    while True:
        cand = cur / ".git"
        if os.path.lexists(cand):
            return cand
        if cur.parent == cur:
            return None
        cur = cur.parent


def _run_git(cwd: Path, *args: str, input_bytes: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=str(cwd),
        input=input_bytes,
        capture_output=True,
        timeout=15,
        check=False,
    )


def _decode_nul_paths(raw: bytes) -> list[str]:
    if not raw:
        return []
    return [chunk.decode("utf-8", errors="replace") for chunk in raw.split(b"\x00") if chunk]


def _resolve_linked_worktree(top: Path, dot_git: Path) -> tuple[Path | None, str | None]:
    if C.is_reparse_point(dot_git):
        return None, f"ReparsePoint refused on .git pointer: {dot_git.name}"
    try:
        pointer = dot_git.read_text(encoding="utf-8", errors="replace").strip()
    except OSError as exc:
        return None, f"Unreadable .git pointer: {type(exc).__name__}"
    if not pointer.startswith("gitdir: "):
        return None, "Invalid .git pointer syntax"
    raw_admin = pointer[len("gitdir: "):].strip()
    try:
        admin = Path(os.path.abspath(os.path.join(str(top), raw_admin)))
        # Ensure all ancestor directories are physical
        C.resolve_project_root(admin)
        if C.has_reparse_ancestor(admin):
            return None, "ReparsePoint refused in linked gitdir"
    except Exception as exc:
        return None, f"Unsafe linked gitdir target: {C.redact_sensitive_text(str(exc))}"

    cp = _run_git(top, "rev-parse", "--git-common-dir")
    if cp.returncode != 0:
        return None, "Unable to resolve --git-common-dir for linked worktree"
    raw_common = cp.stdout.decode("utf-8", errors="replace").strip()
    common = Path(os.path.abspath(os.path.join(str(top), raw_common)))
    if C.has_reparse_ancestor(common) or not common.is_dir():
        return None, "Unsafe or missing Git common directory"

    if not _same_path(admin.parent, common / "worktrees"):
        return None, "Unrecognized linked Git metadata (submodule or separate gitdir)"
    backlink = admin / "gitdir"
    if not backlink.is_file() or C.is_reparse_point(backlink):
        return None, "Missing worktree backlink gitdir file"
    back_raw = backlink.read_text(encoding="utf-8", errors="replace").strip()
    back_resolved = Path(os.path.abspath(os.path.join(str(admin), back_raw)))
    if C.has_reparse_ancestor(back_resolved) or not _same_path(back_resolved, dot_git):
        return None, "Git worktree backlink mismatch"
    return common, None


def _probe_tracked_and_staged(top: Path, rel_targets: list[str]) -> tuple[list[str], list[str], str | None]:
    tracked: list[str] = []
    staged: list[str] = []
    pathspecs = [f":(literal){rt}" for rt in rel_targets]

    p_ls = _run_git(top, "ls-files", "-z", "--", *pathspecs)
    if p_ls.returncode != 0:
        return [], [], "git ls-files failed"
    tracked.extend(_decode_nul_paths(p_ls.stdout))

    # Detect staged additions/modifications/deletions/renames even on an unborn HEAD
    p_head = _run_git(top, "rev-parse", "--verify", "HEAD")
    if p_head.returncode == 0:
        p_diff = _run_git(top, "diff", "--cached", "--name-only", "-z", "--", *pathspecs)
        if p_diff.returncode != 0:
            return tracked, [], "git diff --cached failed"
        staged.extend(_decode_nul_paths(p_diff.stdout))
    else:
        p_stage = _run_git(top, "ls-files", "--stage", "-z", "--", *pathspecs)
        if p_stage.returncode != 0:
            return tracked, [], "git ls-files --stage failed"
        for line in _decode_nul_paths(p_stage.stdout):
            if "\t" in line:
                staged.append(line.split("\t", 1)[1])
            else:
                staged.append(line)

    return sorted(set(tracked)), sorted(set(staged)), None


def _check_ignore_targets(top: Path, targets: list[str]) -> tuple[bool, list[str], bool, str | None]:
    """Use batched git check-ignore --stdin -z for truth; -v only on unignored targets for negation diagnostics."""
    clean_targets = [t for t in targets if t]
    if not clean_targets:
        return True, [], False, None
    payload = ("\x00".join(clean_targets) + "\x00").encode("utf-8")
    p_q = _run_git(top, "check-ignore", "--no-index", "--stdin", "-z", input_bytes=payload)
    if p_q.returncode not in (0, 1):
        raw_err = p_q.stderr.decode("utf-8", errors="replace") if isinstance(p_q.stderr, bytes) else str(p_q.stderr or "")
        err_msg = C.redact_sensitive_text(raw_err.strip())
        return False, clean_targets, False, err_msg or f"git check-ignore failed (exit={p_q.returncode})"
    ignored_set = set(_decode_nul_paths(p_q.stdout)) if p_q.returncode == 0 else set()
    unignored = [tgt for tgt in clean_targets if tgt not in ignored_set]
    negated = False
    if unignored:
        un_payload = ("\x00".join(unignored) + "\x00").encode("utf-8")
        p_v = _run_git(top, "check-ignore", "--no-index", "-v", "--stdin", "-z", input_bytes=un_payload)
        if p_v.returncode in (0, 1) and isinstance(p_v.stdout, bytes) and p_v.stdout:
            parts = p_v.stdout.split(b"\x00")
            for idx in range(0, len(parts) - 3, 4):
                pat_part = parts[idx + 2].decode("utf-8", errors="replace")
                if pat_part.startswith("!") or ":!" in pat_part:
                    negated = True
                    break
    return len(unignored) == 0, unignored, negated, None


def _is_builder_scoped_skill_path(
    git_rel: str,
    prefix: str,
    abs_root: Path,
    managed_low: set[str],
    central_low: set[str],
) -> bool:
    """Return True if a tracked/staged .agents/skills path belongs to builder output rather than central skills (R2-15)."""
    sk_prefix = f"{prefix}.agents/skills/"
    norm = str(git_rel).replace("\\", "/")
    if norm == f"{prefix}.agents/skills":
        return True
    if not norm.startswith(sk_prefix):
        return False
    rest = norm[len(sk_prefix) :]
    slug = rest.split("/", 1)[0]
    if not slug:
        return True
    has_builder_meta = (abs_root / ".agents" / "skills" / slug / C.BUILDER_META_FILENAME).is_file()
    if (slug.lower() in managed_low or slug.lower() in central_low) and not has_builder_meta:
        return False
    return True


def inspect_git_privacy(project_root: Path, kb_rel: str = ".domain-kb") -> dict[str, Any]:
    """Inspect Git state, tracked/staged KB & builder-skill paths, exclude rules, and effective ignore coverage."""
    abs_root = Path(os.path.abspath(str(project_root)))
    kb_resolved = C.resolve_kb_dir(abs_root, kb_rel, allow_missing=True, allow_subdirs=False)
    kb_clean = C.normalize_rel_posix(kb_resolved, abs_root)
    env_hits = [k for k in _GIT_ENV_OVERRIDES if os.environ.get(k)]
    ancestor_git = _has_dot_git_ancestor(abs_root)

    base_report: dict[str, Any] = {
        "schema_version": "1.0.0",
        "is_git_repo": False,
        "domain_kb_excluded": None,
        "status": "NOT_A_REPOSITORY",
        "safe_to_write_kb": True,
        "tracked_kb_files": [],
        "staged_kb_files": [],
        "tracked_skill_files": [],
        "staged_skill_files": [],
        "git_root": None,
        "common_git_dir": None,
        "exclude_path": None,
        "prefix": "",
        "required_rules": [f"/{kb_clean}/", "/.agents/", "/.agents-tx/"],
        "missing_rules": [],
        "linked_worktree": False,
        "is_nested_subdir": False,
        "effective_ignored": None,
        "unignored_probes": [],
        "env_overrides": env_hits,
        "warnings": [],
        "errors": [],
    }

    if C.has_reparse_ancestor(abs_root):
        base_report["is_git_repo"] = ancestor_git is not None
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("Symlink/ReparsePoint refused in project root path")
        return base_report

    if env_hits:
        base_report["is_git_repo"] = ancestor_git is not None
        base_report["status"] = "ENV_OVERRIDE"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append(f"Git directory environment overrides active: {', '.join(env_hits)}")
        return base_report

    if shutil.which("git") is None:
        if ancestor_git is not None:
            base_report["is_git_repo"] = True
            base_report["status"] = "GIT_UNAVAILABLE"
            base_report["safe_to_write_kb"] = False
            base_report["errors"].append("git executable unavailable while .git metadata exists")
        else:
            base_report["status"] = "GIT_UNAVAILABLE"
            base_report["safe_to_write_kb"] = True
            base_report["warnings"].append("git executable unavailable; cannot inspect repository")
        return base_report

    probe = abs_root
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    p_wt = _run_git(probe, "rev-parse", "--is-inside-work-tree")
    stderr_wt = C.redact_sensitive_text(p_wt.stderr.decode("utf-8", errors="replace").strip())
    stderr_wt_low = stderr_wt.lower()
    if p_wt.returncode != 0:
        if p_wt.returncode == 128 and "not a git repository" in stderr_wt_low and ancestor_git is None:
            return base_report
        base_report["is_git_repo"] = ancestor_git is not None
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append(f"Git probe failed (exit={p_wt.returncode}): {stderr_wt or 'unknown error'}")
        return base_report

    if p_wt.stdout.decode("utf-8", errors="replace").strip().lower() != "true":
        base_report["status"] = "GIT_ERROR" if ancestor_git is not None else "NOT_A_REPOSITORY"
        base_report["safe_to_write_kb"] = ancestor_git is None
        return base_report

    p_top = _run_git(probe, "rev-parse", "--show-toplevel")
    if p_top.returncode != 0:
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("Unable to resolve git --show-toplevel")
        return base_report

    top_lexical = Path(os.path.abspath(p_top.stdout.decode("utf-8", errors="replace").strip()))
    if C.has_reparse_ancestor(top_lexical):
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("Symlink/ReparsePoint refused in git toplevel")
        return base_report
    top = Path(os.path.realpath(str(top_lexical)))
    abs_real_root = Path(os.path.realpath(str(abs_root)))
    if not _is_within(abs_real_root, top):
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("Project root escapes git toplevel")
        return base_report

    dot_git = top / ".git"
    if C.is_reparse_point(dot_git):
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("ReparsePoint refused on .git")
        return base_report

    linked = False
    common_dir = dot_git
    if dot_git.is_file():
        linked = True
        c_res, l_err = _resolve_linked_worktree(top, dot_git)
        if l_err or c_res is None:
            base_report["is_git_repo"] = True
            base_report["linked_worktree"] = True
            base_report["status"] = "GIT_ERROR"
            base_report["safe_to_write_kb"] = False
            base_report["errors"].append(C.redact_sensitive_text(l_err or "Invalid linked worktree"))
            return base_report
        common_dir = c_res
    elif not dot_git.is_dir():
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("Missing .git directory")
        return base_report

    info_dir = common_dir / "info"
    expected_exclude = info_dir / "exclude"
    if C.has_reparse_ancestor(common_dir) or C.has_reparse_ancestor(expected_exclude, stop_at=common_dir):
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("Symlink/ReparsePoint refused inside Git metadata info/exclude")
        return base_report

    p_ex = _run_git(top, "rev-parse", "--git-path", "info/exclude")
    if p_ex.returncode != 0:
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("Unable to resolve --git-path info/exclude")
        return base_report

    exclude_path = Path(os.path.abspath(os.path.join(str(top), p_ex.stdout.decode("utf-8", errors="replace").strip())))
    if C.has_reparse_ancestor(exclude_path) or not _same_path(exclude_path, expected_exclude):
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("External or symlinked info/exclude refused")
        return base_report
    if os.path.lexists(exclude_path):
        try:
            if not exclude_path.is_file() or getattr(os.lstat(exclude_path), "st_nlink", 1) > 1:
                base_report["is_git_repo"] = True
                base_report["status"] = "GIT_ERROR"
                base_report["safe_to_write_kb"] = False
                base_report["errors"].append("Non-regular or hardlinked info/exclude refused")
                return base_report
        except OSError as exc:
            base_report["is_git_repo"] = True
            base_report["status"] = "GIT_ERROR"
            base_report["safe_to_write_kb"] = False
            base_report["errors"].append(C.redact_sensitive_text(f"Unreadable info/exclude: {exc}"))
            return base_report

    rel_sub = Path(os.path.relpath(str(abs_real_root), str(top))).as_posix()
    prefix = "" if rel_sub == "." else (rel_sub.strip("/") + "/")
    is_nested = bool(prefix)
    if prefix and _UNSAFE_PREFIX_RE.search(prefix):
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append("Unsafe glob/control character in relative project prefix")
        return base_report

    required_rules = [f"/{prefix}{kb_clean}/", f"/{prefix}.agents/", f"/{prefix}.agents-tx/"]
    existing_lines: list[str] = []
    if exclude_path.is_file():
        existing_lines = [ln.strip() for ln in exclude_path.read_text(encoding="utf-8", errors="replace").splitlines()]
    missing_rules = [r for r in required_rules if r not in existing_lines]

    # Check tracked & staged private KB paths and builder-scoped generated skills (R2-15)
    tracked, staged, probe_err = _probe_tracked_and_staged(top, [f"{prefix}{kb_clean}", f"{prefix}{kb_clean}/"])
    if probe_err:
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append(C.redact_sensitive_text(probe_err))
        return base_report

    managed_low: set[str] = set()
    try:
        managed_low = {s.lower() for s in C.read_installed_skills_ledger(abs_root)}
    except ValueError:
        managed_low = set()
    central_low = {s.lower() for s in C.CENTRAL_V5_SKILL_NAMES}
    raw_tracked_sk, raw_staged_sk, sk_probe_err = _probe_tracked_and_staged(
        top, [f"{prefix}.agents/skills", f"{prefix}.agents/skills/"]
    )
    if sk_probe_err:
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append(C.redact_sensitive_text(sk_probe_err))
        return base_report
    tracked_skills = [
        p for p in raw_tracked_sk if _is_builder_scoped_skill_path(p, prefix, abs_root, managed_low, central_low)
    ]
    staged_skills = [
        p for p in raw_staged_sk if _is_builder_scoped_skill_path(p, prefix, abs_root, managed_low, central_low)
    ]

    # Check effective ignore via batched git check-ignore --stdin -z across canonical & existing probes (R2-02, R1-32)
    kb_probes = [
        f"{prefix}{kb_clean}/__privacy_probe__",
        f"{prefix}{kb_clean}/state.json",
        f"{prefix}{kb_clean}/source-registry.json",
        f"{prefix}{kb_clean}/claims.json",
        f"{prefix}{kb_clean}/research-state.json",
        f"{prefix}{kb_clean}/index.json",
        f"{prefix}{kb_clean}/kb.sqlite",
        f"{prefix}{kb_clean}/conflicts.md",
        f"{prefix}{kb_clean}/topics/__privacy_probe__.md",
    ]
    if kb_resolved.is_dir() and not C.is_reparse_point(kb_resolved):
        existing_kb_probes = [
            f"{prefix}{kb_clean}/{p.name}"
            for p in sorted(kb_resolved.iterdir())
            if p.is_file() and not C.is_reparse_point(p)
        ][:50]
        kb_probes = list(dict.fromkeys(kb_probes + existing_kb_probes))
    skill_probes = [
        f"{prefix}.agents/__privacy_probe__",
        f"{prefix}.agents/skills/__privacy_probe__.md",
        f"{prefix}.agents/skills/__privacy_probe__/SKILL.md",
        f"{prefix}.agents-tx/__privacy_probe__",
    ]
    skills_root = abs_root / ".agents" / "skills"
    if skills_root.is_dir() and not C.is_reparse_point(skills_root):
        existing_skill_probes = [
            f"{prefix}.agents/skills/{sd.name}/SKILL.md"
            for sd in sorted(skills_root.iterdir())
            if sd.is_dir() and not C.is_reparse_point(sd) and (sd / C.BUILDER_META_FILENAME).is_file() and (sd / "SKILL.md").is_file()
        ][:25]
        skill_probes = list(dict.fromkeys(skill_probes + existing_skill_probes))
    all_probes = list(dict.fromkeys(kb_probes + skill_probes))
    all_ignored, all_unignored, all_negated, ci_err = _check_ignore_targets(top, all_probes)
    if ci_err:
        base_report["is_git_repo"] = True
        base_report["status"] = "GIT_ERROR"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append(ci_err)
        return base_report
    kb_probe_set = set(kb_probes)
    kb_unignored = [p for p in all_unignored if p in kb_probe_set]
    kb_ignored = len(kb_unignored) == 0
    kb_negated = bool(all_negated and kb_unignored)

    effective_ignored = kb_ignored and all_ignored
    has_kb_rule_in_exclude = f"/{prefix}{kb_clean}/" in existing_lines
    has_all_rules_in_exclude = not missing_rules
    negated = (not kb_ignored and (has_kb_rule_in_exclude or kb_negated)) or (
        not all_ignored and (has_all_rules_in_exclude or all_negated)
    )

    base_report.update(
        {
            "is_git_repo": True,
            "git_root": top.name,
            "common_git_dir": common_dir.name,
            "exclude_path": exclude_path.relative_to(common_dir.parent).as_posix() if _is_within(exclude_path, common_dir.parent) else "info/exclude",
            "prefix": prefix,
            "required_rules": required_rules,
            "missing_rules": missing_rules,
            "linked_worktree": linked,
            "is_nested_subdir": is_nested,
            "tracked_kb_files": tracked,
            "staged_kb_files": staged,
            "tracked_skill_files": tracked_skills,
            "staged_skill_files": staged_skills,
            "effective_ignored": effective_ignored,
            "unignored_probes": all_unignored,
            "domain_kb_excluded": bool(kb_ignored and not tracked and not staged),
            "_abs_top": str(top),
            "_abs_exclude": str(exclude_path),
            "_abs_common_dir": str(common_dir),
        }
    )

    if tracked or staged or tracked_skills or staged_skills:
        base_report["status"] = "TRACKED_PRIVATE_KNOWLEDGE"
        base_report["safe_to_write_kb"] = False
        parts_tr: list[str] = []
        if tracked or staged:
            parts_tr.append(".domain-kb/")
        if tracked_skills or staged_skills:
            parts_tr.append("builder .agents/skills/")
        base_report["errors"].append(
            f"TRACKED_PRIVATE_KNOWLEDGE: {' and '.join(parts_tr)} contains tracked or staged files in Git index; "
            "refusing to write additional private KB/skill data until user untracks them."
        )
    elif negated:
        base_report["status"] = "NEGATED_BY_GITIGNORE"
        base_report["safe_to_write_kb"] = False
        base_report["errors"].append(
            "NEGATED_BY_GITIGNORE: .domain-kb/ or managed paths are un-ignored by a negation rule (check .gitignore)."
        )
    elif linked and missing_rules and not effective_ignored:
        base_report["status"] = "LINKED_WORKTREE_OPT_IN_REQUIRED"
        base_report["safe_to_write_kb"] = False
        base_report["warnings"].append("Linked worktree detected; pass --allow-shared-git-exclude to update shared info/exclude.")
    elif is_nested and missing_rules and not effective_ignored:
        base_report["status"] = "PARENT_REPO_OPT_IN_REQUIRED"
        base_report["safe_to_write_kb"] = False
        base_report["warnings"].append("Nested project inside parent Git repo; pass --allow-parent-git-exclude to update parent info/exclude.")
    elif not effective_ignored or missing_rules:
        base_report["status"] = "UNPROTECTED"
        base_report["safe_to_write_kb"] = False
        base_report["warnings"].append("Git repository lacks effective exclusion for .domain-kb/ in .git/info/exclude.")
    else:
        base_report["status"] = "PROTECTED"
        base_report["safe_to_write_kb"] = True

    return base_report


def _public_view(rep: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in rep.items() if not k.startswith("_")}


@contextmanager
def _exclude_lock(common_dir: Path) -> Iterator[None]:
    if C.has_reparse_ancestor(common_dir):
        raise ValueError("Refusing reparse point in Git common directory")
    info_dir = common_dir / "info"
    if C.has_reparse_ancestor(info_dir, stop_at=common_dir):
        raise ValueError("Refusing symlink/reparse Git info directory")
    info_dir.mkdir(parents=True, exist_ok=True)
    if C.has_reparse_ancestor(info_dir, stop_at=common_dir):
        raise ValueError("Refusing symlink/reparse Git info directory after mkdir")
    lock_p = info_dir / ".domain-skill-builder-exclude.lock"
    if C.is_reparse_point(lock_p):
        raise ValueError("Refusing symlink/reparse Git exclude lockfile")
    fd: int | None = None
    acquired = False
    try:
        for _ in range(20):
            try:
                fd = os.open(str(lock_p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                acquired = True
                break
            except FileExistsError:
                time.sleep(0.05)
        if not acquired or fd is None:
            raise RuntimeError("Could not acquire Git exclude lock")
        os.write(fd, f"{os.getpid()}\n".encode("utf-8"))
        os.close(fd)
        fd = None
        yield
    finally:
        if fd is not None:
            os.close(fd)
        if acquired and lock_p.exists():
            try:
                lock_p.unlink()
            except OSError:
                pass


def preview_git_exclude(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    *,
    allow_parent: bool = False,
    allow_shared: bool = False,
) -> dict[str, Any]:
    rep = inspect_git_privacy(project_root, kb_rel)
    plan = {
        "action": "PREVIEW",
        "status": rep["status"],
        "would_modify": False,
        "rules_to_append": [],
        "inspection": _public_view(rep),
    }
    if not rep["is_git_repo"]:
        return plan
    if rep["status"] in ("ENV_OVERRIDE", "GIT_ERROR", "GIT_UNAVAILABLE", "TRACKED_PRIVATE_KNOWLEDGE"):
        return plan
    if rep["linked_worktree"] and not allow_shared:
        return plan
    if rep["is_nested_subdir"] and not allow_parent:
        return plan
    if rep["missing_rules"]:
        plan["would_modify"] = True
        plan["rules_to_append"] = list(rep["missing_rules"])
    return plan


def apply_git_exclude(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    *,
    allow_parent: bool = False,
    allow_shared: bool = False,
) -> dict[str, Any]:
    rep = inspect_git_privacy(project_root, kb_rel)
    if not rep["is_git_repo"]:
        return {"status": rep["status"], "modified": False, "added_rules": [], "inspection": _public_view(rep)}
    if rep["status"] in ("ENV_OVERRIDE", "GIT_ERROR", "GIT_UNAVAILABLE", "TRACKED_PRIVATE_KNOWLEDGE"):
        return {"status": rep["status"], "modified": False, "added_rules": [], "inspection": _public_view(rep)}
    if rep["linked_worktree"] and not allow_shared:
        return {"status": "LINKED_WORKTREE_OPT_IN_REQUIRED", "modified": False, "added_rules": [], "inspection": _public_view(rep)}
    if rep["is_nested_subdir"] and not allow_parent:
        return {"status": "PARENT_REPO_OPT_IN_REQUIRED", "modified": False, "added_rules": [], "inspection": _public_view(rep)}

    common_dir = Path(rep["_abs_common_dir"])
    exclude_path = Path(rep["_abs_exclude"])
    added: list[str] = []

    with _exclude_lock(common_dir):
        info_dir = common_dir / "info"
        expected_exclude = info_dir / "exclude"
        if (
            C.has_reparse_ancestor(common_dir)
            or C.has_reparse_ancestor(expected_exclude, stop_at=common_dir)
            or not _same_path(exclude_path, expected_exclude)
        ):
            raise ValueError("Refusing external or symlink/reparse info/exclude")
        existing = ""
        if exclude_path.is_file():
            existing = exclude_path.read_text(encoding="utf-8", errors="replace")
        existing_lines = [ln.strip() for ln in existing.splitlines()]
        to_add = [r for r in rep["required_rules"] if r not in existing_lines]
        if to_add:
            exclude_path.parent.mkdir(parents=True, exist_ok=True)
            prefix_nl = "" if (not existing or existing.endswith("\n")) else "\n"
            new_text = existing + prefix_nl + "\n".join(to_add) + "\n"
            C.atomic_write_text(exclude_path, new_text, project_root=info_dir)
            added = to_add

    post = inspect_git_privacy(project_root, kb_rel)
    if post["status"] in ("GIT_ERROR", "ENV_OVERRIDE", "GIT_UNAVAILABLE", "TRACKED_PRIVATE_KNOWLEDGE", "NEGATED_BY_GITIGNORE"):
        status = post["status"]
    elif not post["safe_to_write_kb"]:
        status = post["status"]
    elif added:
        status = "APPLIED"
    else:
        status = "UNCHANGED"
    return {"status": status, "modified": bool(added), "added_rules": added, "inspection": _public_view(post)}


def verify_git_exclude(project_root: Path, kb_rel: str = ".domain-kb") -> dict[str, Any]:
    rep = inspect_git_privacy(project_root, kb_rel)
    return _public_view(rep)


def assert_kb_write_allowed(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    *,
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    """Fail-closed write gate executed BEFORE any KB mkdir, lockfile, temp file, SQLite open, or write."""
    rep = inspect_git_privacy(project_root, kb_rel)
    st = rep["status"]
    if st == "TRACKED_PRIVATE_KNOWLEDGE":
        raise RuntimeError(
            "TRACKED_PRIVATE_KNOWLEDGE: .domain-kb/ or builder .agents/skills/ contains tracked or staged files in Git; "
            "refusing to write private knowledge into tracked location."
        )
    if st in ("GIT_ERROR", "ENV_OVERRIDE"):
        raise RuntimeError(f"GIT_PRIVACY_BLOCKED ({st}): {'; '.join(rep['errors']) or 'indeterminate Git state'}")
    if st == "GIT_UNAVAILABLE" and rep["is_git_repo"]:
        raise RuntimeError("GIT_PRIVACY_BLOCKED (GIT_UNAVAILABLE): git binary missing while .git directory exists")
    if st == "NEGATED_BY_GITIGNORE":
        raise RuntimeError("GIT_PRIVACY_BLOCKED (NEGATED_BY_GITIGNORE): .gitignore negates .domain-kb/ ignore rule")
    if st in ("UNPROTECTED", "PARENT_REPO_OPT_IN_REQUIRED", "LINKED_WORKTREE_OPT_IN_REQUIRED") and not allow_unexcluded:
        raise RuntimeError(
            f"GIT_PRIVACY_BLOCKED ({st}): run git_privacy.py apply (with --allow-parent-git-exclude / --allow-shared-git-exclude if needed) before writing .domain-kb/"
        )
    return _public_view(rep)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Project-local Git isolation helper for domain-skill-builder.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("inspect", "preview", "apply", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--project-root", required=True)
        p.add_argument("--kb-dir", default=".domain-kb")
        if name in ("preview", "apply"):
            p.add_argument("--allow-parent-git-exclude", action="store_true")
            p.add_argument("--allow-shared-git-exclude", action="store_true")
        p.add_argument("--format", choices=("json", "compact"), default="json")

    args = parser.parse_args(argv)
    try:
        root = C.resolve_project_root(args.project_root)
        if args.cmd == "inspect":
            res = _public_view(inspect_git_privacy(root, args.kb_dir))
            ok = res["safe_to_write_kb"] or not res["is_git_repo"]
        elif args.cmd == "preview":
            res = preview_git_exclude(root, args.kb_dir, allow_parent=args.allow_parent_git_exclude, allow_shared=args.allow_shared_git_exclude)
            ok = True
        elif args.cmd == "apply":
            res = apply_git_exclude(root, args.kb_dir, allow_parent=args.allow_parent_git_exclude, allow_shared=args.allow_shared_git_exclude)
            ok = res["inspection"]["safe_to_write_kb"] or not res["inspection"]["is_git_repo"]
        else:
            res = verify_git_exclude(root, args.kb_dir)
            ok = res["safe_to_write_kb"] or not res["is_git_repo"]
    except Exception as exc:
        print(f"ERROR: {C.redact_sensitive_text(str(exc))}", file=sys.stderr)
        return 2

    if args.format == "compact":
        ins = res.get("inspection", res)
        print(
            f"GIT_PRIVACY cmd={args.cmd} status={res.get('status', ins.get('status'))} "
            f"repo={ins.get('is_git_repo')} safe_kb={ins.get('safe_to_write_kb')} "
            f"excluded={ins.get('domain_kb_excluded')} missing={len(ins.get('missing_rules', []))}"
        )
    else:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
