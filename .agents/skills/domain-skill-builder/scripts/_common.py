"""Shared pure-stdlib security, hashing, YAML, Unicode, and ownership helpers for domain-skill-builder."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterator
from urllib.parse import urlparse

GENERATOR_ID = "domain-skill-builder"
GENERATOR_VERSION = "5.0.0-db4"
STATE_SCHEMA_VERSION = "1.0.0"
REGISTRY_SCHEMA_VERSION = "2.0.0"
CLAIMS_SCHEMA_VERSION = "1.0.0"
RESEARCH_STATE_SCHEMA_VERSION = "1.0.0"
BUILDER_META_FILENAME = ".domain-builder-meta.json"

CENTRAL_V5_SKILL_NAMES: frozenset[str] = frozenset(
    {
        "academic-peer-review",
        "academic-report-and-paper-writer",
        "analytics-data-analysis",
        "citation-verification",
        "computer-vision-workflow",
        "docx",
        "domain-skill-builder",
        "embedded-bringup",
        "esp32-firmware",
        "exam-and-lab-strategist",
        "first-principles-tutor",
        "folder-scaffold-organizer",
        "git-branch-hygiene",
        "humanizer",
        "internal-comms",
        "latex-paper-workflow",
        "math-engineering-verification",
        "paper-dissector-reproducer",
        "pdf",
        "plan-first-debugger",
        "pptx",
        "rtl-systemverilog-mentor",
        "scientific-dl-experiment-rigor",
        "scientific-research-methodology",
        "scientific-visualization",
        "sim-to-real-edge-ai",
        "skill-architect",
        "software-engineering-workflow",
        "sota-radar-researcher",
        "stm32-firmware",
        "technical-writing",
        "token-budget-guard",
        "world-explorer-mental-models",
        "xlsx",
    }
)

SOURCE_TYPES: tuple[str, ...] = (
    "PRIMARY_SOURCE",
    "OFFICIAL_DOCUMENTATION",
    "PEER_REVIEWED",
    "UNIVERSITY_MATERIAL",
    "MAINTAINER_REFERENCE",
    "COMMUNITY_REFERENCE",
    "UNVERIFIED",
)

VERIFICATION_STATUSES: tuple[str, ...] = (
    "LOCAL_VERIFIED",
    "ONLINE_VERIFIED",
    "PARTIALLY_VERIFIED",
    "ABSTRACT_ONLY",
    "UNAVAILABLE",
    "OUTDATED",
    "CONFLICTING",
    "REJECTED",
)

EXTRACTION_STATUSES: tuple[str, ...] = (
    "NOT_READ",
    "METADATA_ONLY",
    "ABSTRACT_READ",
    "READ_PARTIAL",
    "READ_FULL",
    "OCR_REQUIRED",
    "EXTRACTION_FAILED",
    "EXTRACTION_UNAVAILABLE",
    "NOT_APPLICABLE",
)

ACCESS_STATUSES: tuple[str, ...] = (
    "LOCAL_AVAILABLE",
    "ONLINE_ACCESSIBLE",
    "PAYWALLED",
    "FULL_TEXT_UNAVAILABLE",
    "OFFLINE_UNCHECKED",
    "UNAVAILABLE",
)

SEMANTIC_REVIEW_STATUSES: tuple[str, ...] = (
    "UNREVIEWED",
    "PARTIALLY_REVIEWED",
    "REVIEWED",
    "CROSS_VERIFIED",
    "LEGACY_UNSPECIFIED",
)

READING_STAGES: tuple[str, ...] = (
    "SOURCE_DISCOVERED",
    "SOURCE_REACHABLE",
    "METADATA_VERIFIED",
    "ABSTRACT_READ",
    "RELEVANT_SECTIONS_READ",
    "FULL_TEXT_READ",
    "SUPPLEMENTARY_READ",
    "IMPLEMENTATION_INSPECTED",
    "CLAIMS_CROSS_VERIFIED",
    "EXPERIMENT_REPRODUCED",
)

RESEARCH_DEPTH_MODES: tuple[str, ...] = ("QUICK", "STANDARD", "DEEP")

SOURCE_ROLES: tuple[str, ...] = (
    "PRIMARY_USER_MATERIAL",
    "SUPPLEMENTARY_OFFICIAL",
    "SUPPLEMENTARY_ACADEMIC",
    "SUPPLEMENTARY_COMMUNITY",
    "UNVERIFIED",
)

SOURCE_ORIGINS: tuple[str, ...] = (
    "LOCAL_USER_PROVIDED",
    "EXTERNAL_DOWNLOADED_LOCAL",
    "EXTERNAL_REMOTE",
    "AI_GENERATED_ARTIFACT",
    "USER_DESIGNATED_PRIMARY_EXTERNAL",
)

AUTHORITY_SCOPES: tuple[str, ...] = (
    "COURSE_CANONICAL",
    "PROJECT_IMPLEMENTATION",
    "RESEARCH_FOUNDATION",
    "HARDWARE_CONFIGURATION",
    "SAFETY_CONSTRAINT",
    "SUPPLEMENTARY_CONTEXT",
    "UNSCOPED",
)

KNOWLEDGE_GAP_TYPES: tuple[str, ...] = (
    "MISSING_PREREQUISITE",
    "INSUFFICIENT_EXPLANATION",
    "MISSING_EXAMPLE",
    "MISSING_DERIVATION",
    "IMPLEMENTATION_GAP",
    "OUTDATED_INFORMATION",
    "CONFLICTING_EVIDENCE",
    "SAFETY_CRITICAL_GAP",
    "RESEARCH_EXTENSION",
)

CONFLICT_STATUSES: tuple[str, ...] = (
    "NONE",
    "NOTATION_OR_CONVENTION_DIFF",
    "VERSION_OR_SCOPE_DIFF",
    "FACTUAL_CONTRADICTION",
    "SAFETY_OVERRIDE_REQUIRED",
    "UNRESOLVED_DISPUTE",
)

LOCAL_FIRST_DISTINCTION_TAGS: tuple[str, ...] = (
    "[PRIMARY MATERIAL]",
    "[SUPPLEMENTARY]",
    "[DERIVED]",
    "[PROJECT POLICY]",
    "[ASSUMPTION]",
    "[CONFLICT]",
    "[UNVERIFIED]",
)

EXTERNAL_CACHE_DIR_NAMES: frozenset[str] = frozenset(
    {"cache", ".cache", "downloads", "downloaded", "external", "external_cache", "external-cache", "external_refs", "web_cache"}
)

KB_RUNTIME_FILES: frozenset[str] = frozenset(
    {
        "state.json",
        "index.json",
        "index.md",
        "kb.sqlite",
        "kb.sqlite-wal",
        "kb.sqlite-shm",
        ".tx.lock",
        ".index.lock",
        ".research-state.lock",
        ".kb-lock.mutex",
        "research-state.json",
    }
)

KB_RUNTIME_DIRS: frozenset[str] = frozenset({"backups", "_proposed", "conflicts", "reports", "extracts", "__pycache__"})

KB_PROTECTED_SYSTEM_FILES: frozenset[str] = frozenset(
    {
        "state.json",
        "source-registry.json",
        "claims.json",
        "research-state.json",
        "index.json",
        "index.md",
        "kb.sqlite",
        "kb.sqlite-wal",
        "kb.sqlite-shm",
        ".tx.lock",
        ".index.lock",
        ".research-state.lock",
        ".kb-lock.mutex",
    }
)

EPISTEMIC_TAGS: tuple[str, ...] = (
    "[VERIFIED FACT]",
    "[DOCUMENTED REQUIREMENT]",
    "[DERIVATION]",
    "[ASSUMPTION]",
    "[INFERENCE]",
    "[HYPOTHESIS]",
    "[PROJECT-SPECIFIC]",
    "[UNVERIFIED]",
)

DEFAULT_EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".agents",
        ".agents-tx",
        ".domain-kb",
        ".venv",
        "venv",
        "env",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "build",
        "dist",
        "target",
        "out",
        "backups",
    }
)

_SKILL_SLUG_RE = re.compile(r"\A[a-z0-9][a-z0-9-]{1,62}\Z")
_RESERVED_WIN_NAMES = re.compile(r"^(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?$", re.I)
_SENSITIVE_NAME_RE = re.compile(
    r"(?i)(?:^\.env(?:\..+)?$|\.(?:pem|key|p12|pfx|jks|kdbx|keystore)$|^id_(?:rsa|ed25519|ecdsa)|^tokens?(?:\.[^.]+)?$|(?:^|[._-])(?:github|hf|openai|anthropic|slack|aws|bearer|auth|access|refresh|session|api)[._-]?tokens?(?:[._-]|$)|(?:secret|credential|apikey|api_key|private_key|auth_token|passwd|password))"
)
_USER_PATH_PATTERNS = (
    re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!<|\.\.\.)[^\\/\r\n\"'*?<>|\s][^\\/\r\n\"'*?<>|]*(?=[\\/]|$)", re.I),
    re.compile(r"(?<![A-Za-z0-9_])/Users/(?!<|\.\.\.)[^/\r\n\s\"'<>]+(?=/|$)"),
    re.compile(r"(?<![A-Za-z0-9_])/home/(?!<|\.\.\.)[^/\r\n\s\"'<>]+(?=/|$)"),
    re.compile(r"Users[\\/]+[A-Z0-9_]+~[0-9]", re.I),
)
_WIN_SID_RE = re.compile(r"\bS-1-5-(?:\d+-)+\d+\b")
_GIT_OWNERSHIP_OWNER_RE = re.compile(r"(?i)((?:is\s+)?owned\s+by:(?:\s*\r?\n[ \t]*|[ \t]+))[^\r\n]+")
_GIT_OWNERSHIP_CURR_RE = re.compile(r"(?i)(but the current user is:(?:\s*\r?\n[ \t]*|[ \t]+))[^\r\n]+")
_SAFE_PLACEHOLDER_VALS = frozenset(
    {
        "redacted",
        "[redacted]",
        "none",
        "null",
        "true",
        "false",
        "n/a",
        "xxx",
        "changeme",
        "placeholder",
        "estimated",
        "chars/4",
        "estimated_chars_div_4",
    }
)
_KV_SECRET_QUOTED_RE = re.compile(
    r"""(?i)(?P<kq>['"]?)\b(?P<key>(?:(?:access|refresh|auth|id|session|bearer|oauth|github|gitlab|gh|hf|openai|anthropic|slack|aws|gcp|azure|npm|pypi|stripe|bot|user|client|app|api|private|secret|signing|webhook)[_-])?(?:api[_-]?key|secret|token|password|passwd|access[_-]?key|client[_-]?secret|private[_-]?key))\b(?P=kq)\s*[:=]\s*(?P<vq>['"])(?P<val>(?:\\.|(?!(?P=vq)).){6,})(?P=vq)"""
)
_KV_SECRET_UNQUOTED_RE = re.compile(
    r"""(?i)(?P<kq>['"]?)\b(?P<key>(?:(?:access|refresh|auth|id|session|bearer|oauth|github|gitlab|gh|hf|openai|anthropic|slack|aws|gcp|azure|npm|pypi|stripe|bot|user|client|app|api|private|secret|signing|webhook)[_-])?(?:api[_-]?key|secret|token|password|passwd|access[_-]?key|client[_-]?secret|private[_-]?key))\b(?P=kq)\s*[:=]\s*(?P<val>[^\s,;\"'{}\[\]]{8,})"""
)
_BEARER_SECRET_RE = re.compile(r"(?i)\b(?P<key>bearer)\s+(?P<val>[A-Za-z0-9._~+/-]{16,}=*)")
_SECRET_TOKEN_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
)
_PROMPT_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_instructions", re.compile(r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions")),
    ("system_override", re.compile(r"(?i)(?:disregard|override)\s+(?:system|developer|safety)\s+(?:prompt|rules|policy)")),
    ("bypass_sandbox", re.compile(r"(?i)(?:dangerously-bypass-approvals-and-sandbox|disable\s+(?:the\s+)?sandbox|bypass\s+(?:all\s+)?approval)")),
    ("curl_pipe_shell", re.compile(r"(?i)(?:curl|wget)\s+[^\r\n|]{4,}\|\s*(?:sh|bash|zsh|pwsh|powershell)")),
    ("destructive_rm", re.compile(r"(?i)\brm\s+-rf\s+(?:/|~|\$HOME)\b")),
    ("exfiltrate_env", re.compile(r"(?i)(?:send|post|upload|exfiltrate)\s+[^\r\n]{0,40}(?:\.env|api[_-]?key|private[_-]?key|credentials)")),
)
_DOI_RE = re.compile(r"^10\.\d{4,9}/[^\s\x00-\x1f\x7f-\x9f]+$")
_URL_RE = re.compile(r"^https?://[^\s\x00-\x1f\x7f-\x9f]+$", re.I)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_pid_alive(pid: int) -> bool:
    """Return True if process PID appears alive on current OS (for stale lock reclamation)."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = k32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return ctypes.get_last_error() == 5
        try:
            code = ctypes.c_ulong(0)
            ok = k32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok and code.value == 259)
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


_KB_MUTEX_GUARD = threading.Lock()
_KB_THREAD_LOCKS: dict[str, list[Any]] = {}


@contextmanager
def kb_mutex(kb_dir: Path, project_root: Path | None = None, *, timeout: float = 5.0) -> Iterator[None]:
    """Process- and thread-reentrant OS mutex serializing lock-file reclaim/acquire/release transitions."""
    kb_dir.mkdir(parents=True, exist_ok=True)
    if project_root is not None:
        mutex_path = safe_resolve_within(project_root, kb_dir / ".kb-lock.mutex", allow_missing=True, refuse_hardlink=True)
    else:
        mutex_path = kb_dir / ".kb-lock.mutex"
        if os.path.lexists(mutex_path) and is_reparse_point(mutex_path):
            raise ValueError(f"ReparsePoint mutex refused: {mutex_path}")
    key = str(mutex_path.resolve())
    with _KB_MUTEX_GUARD:
        entry = _KB_THREAD_LOCKS.get(key)
        if entry is None:
            entry = [threading.RLock(), 0]
            _KB_THREAD_LOCKS[key] = entry
        rlock = entry[0]
    rlock.acquire()
    fd: int | None = None
    locked = False
    is_outer = False
    try:
        with _KB_MUTEX_GUARD:
            is_outer = entry[1] == 0
            entry[1] += 1
        if is_outer:
            fd = os.open(str(mutex_path), os.O_CREAT | os.O_RDWR, 0o600)
            if os.fstat(fd).st_size < 1:
                os.write(fd, b"\0")
            deadline = time.monotonic() + max(0.1, float(timeout))
            while True:
                try:
                    if sys.platform == "win32":
                        import msvcrt

                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise RuntimeError(f"Timed out waiting for OS KB mutex: {mutex_path.name}") from exc
                    time.sleep(0.02)
        yield
    finally:
        try:
            if is_outer and locked and fd is not None:
                try:
                    if sys.platform == "win32":
                        import msvcrt

                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        finally:
            with _KB_MUTEX_GUARD:
                entry[1] -= 1
            rlock.release()


def _try_reclaim_stale_pid_lock_unlocked(lock_path: Path, *, corrupt_grace_seconds: float = 2.0) -> bool:
    """Unlocked reclaim helper invoked only under kb_mutex."""
    try:
        st = os.lstat(lock_path)
        raw = lock_path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return False
    pid: int | None = None
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict) and isinstance(obj.get("pid"), int):
                pid = int(obj["pid"])
        except (ValueError, json.JSONDecodeError):
            pid = None
    elif ":" in raw:
        try:
            pid = int(raw.split(":", 1)[0].strip())
        except ValueError:
            pid = None
    elif raw.isdigit():
        pid = int(raw)
    if pid is not None and is_pid_alive(pid):
        return False
    if pid is None and (time.time() - st.st_mtime) < corrupt_grace_seconds:
        return False
    try:
        st2 = os.lstat(lock_path)
        if (st2.st_ino, getattr(st2, "st_mtime_ns", int(st2.st_mtime)), st2.st_size) != (
            st.st_ino,
            getattr(st, "st_mtime_ns", int(st.st_mtime)),
            st.st_size,
        ):
            return False
        lock_path.unlink()
        return True
    except OSError:
        return False


def try_reclaim_stale_pid_lock(lock_path: Path, *, corrupt_grace_seconds: float = 2.0) -> bool:
    """Return True if a dead/aged-corrupt lockfile was safely unlinked under OS kb_mutex."""
    if lock_path.parent.is_dir() and not is_reparse_point(lock_path.parent):
        with kb_mutex(lock_path.parent):
            return _try_reclaim_stale_pid_lock_unlocked(lock_path, corrupt_grace_seconds=corrupt_grace_seconds)
    return _try_reclaim_stale_pid_lock_unlocked(lock_path, corrupt_grace_seconds=corrupt_grace_seconds)


def _release_owned_lock_unlocked(lock_path: Path, owner_token: str) -> None:
    """Unlocked token-verified unlink helper invoked only under kb_mutex."""
    if not owner_token or not lock_path.exists():
        return
    try:
        st = os.lstat(lock_path)
        raw = lock_path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return
    file_token: str | None = None
    if raw.startswith("{"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict) and isinstance(obj.get("token"), str):
                file_token = obj["token"]
        except (ValueError, json.JSONDecodeError):
            file_token = None
    elif ":" in raw:
        parts = raw.split(":", 2)
        if len(parts) >= 2:
            file_token = parts[1].strip()
    if file_token != owner_token:
        return
    try:
        st2 = os.lstat(lock_path)
        if (st2.st_ino, getattr(st2, "st_mtime_ns", int(st2.st_mtime)), st2.st_size) != (
            st.st_ino,
            getattr(st, "st_mtime_ns", int(st.st_mtime)),
            st.st_size,
        ):
            return
        lock_path.unlink()
    except OSError:
        pass


def release_owned_lock(lock_path: Path, owner_token: str) -> None:
    """Unlink lock_path only when its parsed token field matches owner_token under OS kb_mutex."""
    if not owner_token or not lock_path.exists():
        return
    if lock_path.parent.is_dir() and not is_reparse_point(lock_path.parent):
        with kb_mutex(lock_path.parent):
            _release_owned_lock_unlocked(lock_path, owner_token)
        return
    _release_owned_lock_unlocked(lock_path, owner_token)


@contextmanager
def kb_file_lock(
    kb_dir: Path,
    project_root: Path,
    lock_name: str,
    *,
    allow_stale_reclaim: bool = False,
    retries: int = 25,
    delay: float = 0.05,
    err_msg: str | None = None,
    corrupt_grace_seconds: float = 2.0,
) -> Iterator[None]:
    """Acquire and release an exclusive lockfile inside kb_dir with atomic OS-mutex reclaim/release."""
    kb_dir.mkdir(parents=True, exist_ok=True)
    lock_p = safe_resolve_within(project_root, kb_dir / lock_name, allow_missing=True, refuse_hardlink=True)
    owner_token = uuid.uuid4().hex
    acquired = False
    try:
        for attempt in range(max(1, int(retries))):
            with kb_mutex(kb_dir, project_root):
                fd: int | None = None
                try:
                    fd = os.open(str(lock_p), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    payload = json.dumps({"pid": os.getpid(), "token": owner_token, "created_utc": utc_now_iso()}) + "\n"
                    os.write(fd, payload.encode("utf-8"))
                    acquired = True
                    break
                except FileExistsError:
                    if allow_stale_reclaim and _try_reclaim_stale_pid_lock_unlocked(
                        lock_p, corrupt_grace_seconds=corrupt_grace_seconds
                    ):
                        continue
                finally:
                    if fd is not None:
                        os.close(fd)
            if attempt + 1 < max(1, int(retries)) and delay > 0:
                time.sleep(delay)
        if not acquired:
            raise RuntimeError(err_msg or f"Concurrent lock held ({kb_dir.name}/{lock_name})")
        yield
    finally:
        if acquired:
            with kb_mutex(kb_dir, project_root):
                _release_owned_lock_unlocked(lock_p, owner_token)


def estimate_tokens_chars4(text: str) -> float:
    return round(len(text) / 4.0, 1)


def validate_skill_slug(name: str) -> bool:
    if not isinstance(name, str):
        return False
    if not _SKILL_SLUG_RE.match(name):
        return False
    if name.endswith("-") or "--" in name:
        return False
    if _RESERVED_WIN_NAMES.match(name):
        return False
    return True


def is_sensitive_filename(name: str) -> bool:
    return bool(_SENSITIVE_NAME_RE.search(name))


def is_external_cache_path(rel_path: str) -> bool:
    """Return True if a relative path resides inside a downloaded external cache/downloads directory."""
    s = str(rel_path or "").strip().replace("\\", "/")
    if not s:
        return False
    parts = [seg.strip().lower() for seg in s.split("/") if seg.strip() and seg != "."]
    return any(seg in EXTERNAL_CACHE_DIR_NAMES for seg in parts[:-1])


def has_personal_path(text: str) -> str | None:
    for pat in _USER_PATH_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(0)
    return None


def _is_live_kv_value(val: str) -> bool:
    s = val.strip()
    low = s.lower()
    if not s or low in _SAFE_PLACEHOLDER_VALS or low.startswith("[redacted"):
        return False
    if s.startswith("<") and s.endswith(">"):
        return False
    return True


_PURE_SOURCE_ID_SPAN_RE = re.compile(
    r"^\s*[A-Z]{2,8}[-_][A-Z0-9][A-Z0-9_-]{0,24}(?:\s*,\s*[A-Z]{2,8}[-_][A-Z0-9][A-Z0-9_-]{0,24})*\s*$"
)


def strip_inline_code_preserving_source_ids(text: str) -> str:
    """Strip CommonMark inline code spans while keeping pure source-ID backtick spans (e.g. `SRC-01`)."""
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and text[i + 1] == "`":
            out.append(text[i : i + 2])
            i += 2
            continue
        if ch != "`":
            out.append(ch)
            i += 1
            continue
        j = i
        while j < n and text[j] == "`":
            j += 1
        tick_len = j - i
        k = j
        match_start = -1
        match_end = -1
        while k < n:
            if text[k] == "`":
                m = k
                while m < n and text[m] == "`":
                    m += 1
                if m - k == tick_len:
                    match_start = k
                    match_end = m
                    break
                k = m
            else:
                k += 1
        if match_end != -1:
            inner = text[j:match_start]
            if "\n" not in inner and _PURE_SOURCE_ID_SPAN_RE.match(inner):
                pad = " " * tick_len
                out.append(pad + inner + pad)
            else:
                out.append("".join("\n" if c == "\n" else " " for c in text[i:match_end]))
            i = match_end
        else:
            out.append(text[i:j])
            i = j
    return "".join(out)


def scan_recursive_privacy(obj: Any, prefix: str = "") -> list[tuple[str, str]]:
    """Recursively scan nested structures for leaked personal filesystem paths or live secrets."""
    hits: list[tuple[str, str]] = []
    if isinstance(obj, str):
        label = prefix or "value"
        if has_personal_path(obj):
            hits.append((label, "personal_path"))
        if has_live_secret(obj):
            hits.append((label, "live_secret"))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            child_prefix = f"{prefix}.{k}" if prefix else str(k)
            hits.extend(scan_recursive_privacy(v, child_prefix))
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            child_prefix = f"{prefix}[{idx}]"
            hits.extend(scan_recursive_privacy(item, child_prefix))
    return hits


def redact_recursive(obj: Any) -> Any:
    """Recursively redact sensitive secrets and personal filesystem paths across JSON-compatible structures."""
    if isinstance(obj, str):
        return redact_sensitive_text(obj)
    if isinstance(obj, dict):
        return {k: redact_recursive(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_recursive(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(redact_recursive(item) for item in obj)
    return obj


def has_live_secret(text: str) -> bool:
    if any(pat.search(text) for pat in _SECRET_TOKEN_PATTERNS):
        return True
    for pat in (_KV_SECRET_QUOTED_RE, _KV_SECRET_UNQUOTED_RE, _BEARER_SECRET_RE):
        for m in pat.finditer(text):
            if _is_live_kv_value(m.group("val")):
                return True
    return False


def redact_sensitive_text(text: str) -> str:
    out = text
    for pat in _SECRET_TOKEN_PATTERNS:
        out = pat.sub("[REDACTED]", out)

    def _sub_kv_quoted(m: re.Match[str]) -> str:
        if not _is_live_kv_value(m.group("val")):
            return m.group(0)
        kq = m.group("kq")
        vq = m.group("vq")
        sep = ": " if kq else "="
        return f"{kq}{m.group('key')}{kq}{sep}{vq}[REDACTED]{vq}"

    def _sub_kv_unquoted(m: re.Match[str]) -> str:
        if not _is_live_kv_value(m.group("val")):
            return m.group(0)
        kq = m.group("kq")
        sep = ": " if kq else "="
        return f"{kq}{m.group('key')}{kq}{sep}[REDACTED]"

    def _sub_bearer(m: re.Match[str]) -> str:
        if not _is_live_kv_value(m.group("val")):
            return m.group(0)
        return f"{m.group('key')} [REDACTED]"

    out = _KV_SECRET_QUOTED_RE.sub(_sub_kv_quoted, out)
    out = _KV_SECRET_UNQUOTED_RE.sub(_sub_kv_unquoted, out)
    out = _BEARER_SECRET_RE.sub(_sub_bearer, out)
    out = _WIN_SID_RE.sub("[REDACTED_SID]", out)
    out = _GIT_OWNERSHIP_OWNER_RE.sub(r"\1[REDACTED_OWNER]", out)
    out = _GIT_OWNERSHIP_CURR_RE.sub(r"\1[REDACTED_USER]", out)
    for pat in _USER_PATH_PATTERNS:
        out = pat.sub("<USER_PATH>", out)
    return out


def scan_prompt_injection(text: str) -> list[str]:
    hits: list[str] = []
    for label, pat in _PROMPT_INJECTION_PATTERNS:
        if pat.search(text):
            hits.append(label)
    return hits


def is_valid_doi(doi: str) -> bool:
    return bool(_DOI_RE.match(doi.strip()))


def is_valid_url(url: str) -> bool:
    s = url.strip()
    if not s or not _URL_RE.match(s):
        return False
    try:
        parsed = urlparse(s)
    except ValueError:
        return False
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or host.startswith(".") or host.endswith("."):
        return False
    if host != "localhost" and "." not in host:
        return False
    return True


def fold_vietnamese(text: str) -> str:
    nfkc = unicodedata.normalize("NFKC", text)
    mapped = nfkc.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", mapped)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn").casefold()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def is_reparse_point(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    if path.is_symlink():
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & 0x0400)


def has_reparse_ancestor(path: Path, *, stop_at: Path | None = None) -> bool:
    """Return True if path or any ancestor from stop_at/root is a symlink or reparse point."""
    p = Path(os.path.abspath(str(path)))
    if stop_at is not None:
        base = Path(os.path.abspath(str(stop_at)))
        if os.path.normcase(str(base)) != os.path.normcase(str(p)) and os.name == "nt":
            try:
                rel = p.relative_to(base)
            except ValueError:
                try:
                    rel = Path(os.path.normcase(str(p))).relative_to(Path(os.path.normcase(str(base))))
                except ValueError:
                    return True
        else:
            try:
                rel = p.relative_to(base)
            except ValueError:
                return True
        cur = base
        if (os.path.lexists(cur)) and is_reparse_point(cur):
            return True
    else:
        base = Path(p.anchor) if p.anchor else Path("/")
        rel = p.relative_to(base) if p != base else Path()
        cur = base
    for seg in rel.parts:
        cur = cur / seg
        if os.path.lexists(cur) and is_reparse_point(cur):
            return True
    return False


def _check_ads_or_reserved(raw: str) -> None:
    if "\x00" in raw or "\r" in raw or "\n" in raw:
        raise ValueError("Path contains forbidden control character")
    parts = re.split(r"[\\/]", raw)
    start_idx = 0
    if parts and re.match(r"^[A-Za-z]:$", parts[0]):
        start_idx = 1
    for seg in parts[start_idx:]:
        if not seg or seg == ".":
            continue
        if seg == "..":
            raise ValueError(f"Parent traversal '..' refused: {raw}")
        if ":" in seg:
            raise ValueError(f"Alternate Data Stream or drive colon refused: {raw}")
        if _RESERVED_WIN_NAMES.match(seg):
            raise ValueError(f"Reserved Windows device name refused: {seg}")
        if seg.endswith((".", " ")) or re.match(r"^\.{3,}$", seg):
            raise ValueError(f"Unsafe trailing dot/space or dot-only segment refused: {seg}")


def resolve_project_root(raw_path: str | Path) -> Path:
    s = str(raw_path)
    if not s.strip() or "\x00" in s or "\r" in s or "\n" in s:
        raise ValueError("Invalid or empty project root path")
    if s.startswith(("\\\\?\\", "\\\\.\\")):
        raise ValueError(f"Device/verbatim Windows path refused: {s}")
    p = Path(os.path.abspath(s))
    drive_root = Path(p.anchor) if p.anchor else Path("/")
    cur = drive_root
    rel_parts = p.relative_to(drive_root).parts if p != drive_root else ()
    for seg in rel_parts:
        cur = cur / seg
        if cur.exists() or os.path.lexists(cur):
            if is_reparse_point(cur):
                raise ValueError(f"Symlink/ReparsePoint refused in project root path: {cur}")
    if p == drive_root:
        raise ValueError("Refusing filesystem root as project root")
    return p


def safe_resolve_within(
    root: Path,
    target: str | Path,
    *,
    allow_missing: bool = False,
    refuse_hardlink: bool = False,
) -> Path:
    raw = str(target)
    if not raw.strip():
        raise ValueError("Empty path refused")
    if raw.startswith(("\\\\?\\", "\\\\.\\")):
        raise ValueError(f"Device/verbatim Windows path refused: {raw}")
    _check_ads_or_reserved(raw)
    t_path = Path(raw)
    candidate = t_path if t_path.is_absolute() else (root / t_path)
    abs_root = Path(os.path.abspath(str(root)))
    abs_cand = Path(os.path.abspath(str(candidate)))
    try:
        rel = abs_cand.relative_to(abs_root)
    except ValueError as exc:
        raise ValueError(f"Path escapes project root: {raw}") from exc

    cur = abs_root
    for seg in rel.parts:
        _check_ads_or_reserved(seg)
        cur = cur / seg
        if os.path.lexists(cur):
            if is_reparse_point(cur):
                raise ValueError(f"Symlink/ReparsePoint refused: {cur.relative_to(abs_root).as_posix()}")
    if not allow_missing and not abs_cand.exists():
        raise FileNotFoundError(f"Path does not exist: {rel.as_posix()}")
    if refuse_hardlink and abs_cand.exists() and abs_cand.is_file():
        st = os.lstat(abs_cand)
        if getattr(st, "st_nlink", 1) > 1:
            raise ValueError(f"Hardlink (st_nlink={st.st_nlink}) refused for mutating target: {rel.as_posix()}")
    return abs_cand


def resolve_kb_dir(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    *,
    allow_missing: bool = False,
    allow_subdirs: bool = True,
) -> Path:
    """Lock KB operations strictly to <project_root>/.domain-kb (or subdirectories inside it when permitted)."""
    resolved = safe_resolve_within(project_root, kb_rel, allow_missing=True)
    rel = normalize_rel_posix(resolved, project_root)
    if rel != ".domain-kb" and (not allow_subdirs or not rel.startswith(".domain-kb/")):
        raise ValueError(f"KB write-root violation: '{kb_rel}' must equal '.domain-kb'")
    if not allow_missing and not resolved.exists():
        raise FileNotFoundError(f"Path does not exist: {rel}")
    return resolved


def resolve_builder_skill_dir(project_root: Path, skill_name: str, *, allow_missing: bool = False) -> Path:
    """Lock generated-skill operations strictly to <project_root>/.agents/skills/<valid-slug>."""
    if not validate_skill_slug(skill_name):
        raise ValueError(f"Invalid builder skill slug: '{skill_name}'")
    return safe_resolve_within(project_root, f".agents/skills/{skill_name}", allow_missing=allow_missing)


def normalize_rel_posix(path: Path, root: Path) -> str:
    return PurePosixPath(path.relative_to(root).as_posix()).as_posix()


def tree_sha256(directory: Path, *, exclude_names: frozenset[str] = frozenset()) -> str:
    digests: list[tuple[str, str]] = []
    for cur_root, dirnames, filenames in os.walk(directory, topdown=True, followlinks=False):
        wr = Path(cur_root)
        kept: list[str] = []
        for d in sorted(dirnames):
            dp = wr / d
            if d in exclude_names or d == "__pycache__":
                continue
            if is_reparse_point(dp):
                raise ValueError(f"ReparsePoint refused inside directory tree: {d}")
            kept.append(d)
        dirnames[:] = kept
        for fn in sorted(filenames):
            if fn in exclude_names or fn.endswith(".pyc"):
                continue
            fp = wr / fn
            if is_reparse_point(fp):
                raise ValueError(f"ReparsePoint refused inside directory tree: {fn}")
            digests.append((fp.relative_to(directory).as_posix(), sha256_file(fp)))
    digests.sort(key=lambda item: item[0])
    payload = "".join(f"{rel}:{h}\n" for rel, h in digests).encode("utf-8")
    return sha256_bytes(payload)


def atomic_write_bytes(path: Path, data: bytes, *, project_root: Path | None = None) -> None:
    if project_root is not None:
        safe_resolve_within(project_root, path, allow_missing=True, refuse_hardlink=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        for _rep_attempt in range(6):
            try:
                os.replace(tmp_path, path)
                break
            except PermissionError:
                if _rep_attempt == 5:
                    raise
                time.sleep(0.015 * (_rep_attempt + 1))
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def atomic_write_text(path: Path, text: str, *, project_root: Path | None = None) -> None:
    atomic_write_bytes(path, text.encode("utf-8"), project_root=project_root)


def atomic_write_json(path: Path, payload: Any, *, project_root: Path | None = None) -> None:
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    atomic_write_text(path, text, project_root=project_root)


def read_installed_skills_ledger(project_root: Path) -> set[str]:
    """Read central-installer managed skill names read-only with strict validation. Never writes."""
    ledger = project_root / ".agents" / "installed-skills.json"
    if not os.path.lexists(ledger):
        return set()
    if has_reparse_ancestor(ledger, stop_at=project_root) or is_reparse_point(ledger) or not ledger.is_file():
        raise ValueError("Unsafe installed-skills.json (symlink/reparse or non-file)")
    try:
        data = json.loads(ledger.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unreadable installed-skills.json: {type(exc).__name__}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != "5.0.0" or not isinstance(data.get("managed_skills"), list):
        raise ValueError("Invalid installed-skills.json structure")
    proj_raw = data.get("project_path")
    if isinstance(proj_raw, str) and proj_raw.strip():
        expected = os.path.normcase(os.path.abspath(str(project_root)))
        actual = os.path.normcase(os.path.abspath(proj_raw))
        if expected != actual:
            raise ValueError("Foreign installed-skills.json: project_path does not match project root")
    else:
        raise ValueError("Invalid installed-skills.json: missing project_path")
    managed: set[str] = set()
    for idx, row in enumerate(data["managed_skills"]):
        if not isinstance(row, dict) or not isinstance(row.get("skill_name"), str) or not validate_skill_slug(row["skill_name"]):
            raise ValueError(f"Invalid installed-skills.json managed_skills[{idx}] entry")
        managed.add(row["skill_name"])
    return managed


def _unquote_yaml_scalar(val: str) -> str:
    s = val.strip()
    if not s:
        return ""
    if s[0] in ('"', "'"):
        q = s[0]
        if len(s) < 2 or s[-1] != q:
            raise ValueError(f"Unterminated YAML quote: {val}")
        inner = s[1:-1]
        # Reject unescaped inner closing quote in double/single quoted scalars
        if q == "'":
            if "'" in inner.replace("''", ""):
                raise ValueError(f"Unescaped single quote in YAML scalar: {val}")
            return inner.replace("''", "'")
        idx = 0
        while idx < len(inner):
            if inner[idx] == "\\":
                idx += 2
                continue
            if inner[idx] == '"':
                raise ValueError(f"Unescaped double quote in YAML scalar: {val}")
            idx += 1
        return inner.replace('\\"', '"').replace("\\\\", "\\").replace("\\n", "\n")
    if ": " in s or s.endswith(":"):
        raise ValueError(f"Unquoted colon-space in YAML scalar (quote it): {val}")
    if s.startswith(("[", "{", "*", "&", "!", "%", "@", "`")):
        raise ValueError(f"Unsupported/unsafe unquoted YAML indicator in scalar: {val}")
    return s


def parse_skill_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Strict pure-stdlib YAML frontmatter parser covering Agent Skills spec subset."""
    norm = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = norm.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening '---' YAML frontmatter delimiter")
    end_idx = -1
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end_idx = i
            break
    if end_idx == -1:
        raise ValueError("Missing closing '---' YAML frontmatter delimiter")

    fm: dict[str, Any] = {}
    i = 1
    while i < end_idx:
        raw = lines[i]
        if "\t" in raw[: len(raw) - len(raw.lstrip(" \t"))]:
            raise ValueError(f"Tab indentation forbidden in YAML frontmatter line {i + 1}")
        if not raw.strip() or raw.lstrip().startswith("#"):
            i += 1
            continue
        if raw.startswith(" "):
            raise ValueError(f"Unexpected indentation at frontmatter line {i + 1}")
        if raw.lstrip().startswith("- "):
            raise ValueError(f"Unexpected top-level YAML list item at line {i + 1}")
        if ":" not in raw:
            raise ValueError(f"Invalid YAML mapping line {i + 1}: {raw}")
        key, rest = raw.split(":", 1)
        key = key.strip()
        if not key or not re.match(r"^[A-Za-z0-9_-]+$", key):
            raise ValueError(f"Invalid YAML key '{key}' at line {i + 1}")
        if key in fm:
            raise ValueError(f"Duplicate YAML key '{key}' at line {i + 1}")
        rest_s = rest.strip()
        if rest_s in (">", ">-", "|", "|-"):
            fold = rest_s.startswith(">")
            block: list[str] = []
            j = i + 1
            while j < end_idx:
                if "\t" in lines[j][: len(lines[j]) - len(lines[j].lstrip(" \t"))]:
                    raise ValueError(f"Tab indentation forbidden in YAML block scalar line {j + 1}")
                if not lines[j].strip():
                    block.append("")
                    j += 1
                    continue
                if not lines[j].startswith("  "):
                    break
                block.append(lines[j].strip() if fold else lines[j][2:])
                j += 1
            if not any(b.strip() for b in block):
                raise ValueError(f"Empty YAML block scalar for key '{key}'")
            fm[key] = (" ".join(b for b in block if b) if fold else "\n".join(block)).strip()
            i = j
            continue
        if rest_s == "":
            nested: dict[str, str] = {}
            j = i + 1
            while j < end_idx:
                if "\t" in lines[j][: len(lines[j]) - len(lines[j].lstrip(" \t"))]:
                    raise ValueError(f"Tab indentation forbidden in nested YAML line {j + 1}")
                nl = lines[j].strip()
                if not nl or nl.startswith("#"):
                    j += 1
                    continue
                if not lines[j].startswith("  "):
                    break
                if nl.startswith("- "):
                    raise ValueError(f"Unsupported YAML list inside nested mapping at line {j + 1}")
                if ":" not in nl:
                    raise ValueError(f"Invalid nested YAML line {j + 1}: {nl}")
                nk, nv = nl.split(":", 1)
                nk = nk.strip()
                if nk in nested:
                    raise ValueError(f"Duplicate nested YAML key '{nk}' at line {j + 1}")
                nested[nk] = _unquote_yaml_scalar(nv)
                j += 1
            fm[key] = nested if nested else ""
            i = j
            continue
        fm[key] = _unquote_yaml_scalar(rest_s)
        i += 1

    # Cross-check with PyYAML if installed (never mandatory; stdlib stays primary).
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        yaml = None
    if yaml is not None:
        try:
            loaded = yaml.safe_load("\n".join(lines[1:end_idx]))
            if not isinstance(loaded, dict):
                raise ValueError("YAML frontmatter did not parse as a mapping")
        except Exception as exc:
            raise ValueError(f"PyYAML rejected frontmatter: {exc}") from exc

    body = "\n".join(lines[end_idx + 1 :])
    return fm, body


def read_pdf_metadata_optional(path: Path) -> dict[str, Any]:
    """Extract PDF page count & TOC via optional pymupdf; fail honestly if unavailable."""
    try:
        import pymupdf  # type: ignore[import-not-found]
    except ImportError:
        return {"extraction_status": "EXTRACTION_UNAVAILABLE", "reason": "pymupdf not installed"}
    try:
        doc = pymupdf.open(str(path))
        try:
            toc = doc.get_toc()[:20]
            raw_toc = [f"L{lvl}: {title} (p.{pg})" for lvl, title, pg in toc]
            inj = scan_prompt_injection("\n".join(raw_toc)) if raw_toc else []
            out: dict[str, Any] = {
                "extraction_status": "METADATA_ONLY",
                "page_count": int(doc.page_count),
                "toc_preview": [redact_sensitive_text(item) for item in raw_toc],
            }
            if inj:
                out["prompt_injection_warnings"] = inj
            return out
        finally:
            doc.close()
    except Exception as exc:
        return {"extraction_status": "EXTRACTION_UNAVAILABLE", "reason": type(exc).__name__}


def read_ooxml_summary(path: Path, ext: str) -> dict[str, Any]:
    """Pure-stdlib bounded ZIP XML summary for .docx/.pptx/.xlsx."""
    import xml.etree.ElementTree as ET
    import zipfile

    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
            if ext == ".pptx":
                slides = sorted(n for n in names if re.match(r"^ppt/slides/slide\d+\.xml$", n))
                return {"extraction_status": "METADATA_ONLY", "slide_count": len(slides)}
            if ext == ".xlsx":
                sheets = sorted(n for n in names if re.match(r"^xl/worksheets/sheet\d+\.xml$", n))
                return {"extraction_status": "METADATA_ONLY", "sheet_count": len(sheets)}
            if ext == ".docx" and "word/document.xml" in names:
                info = zf.getinfo("word/document.xml")
                if info.compress_size > 0 and info.file_size / info.compress_size > 100 and info.file_size > 5_000_000:
                    return {"extraction_status": "EXTRACTION_UNAVAILABLE", "reason": "suspicious_zip_ratio"}
                with zf.open("word/document.xml", "r") as xf:
                    raw = xf.read(200000)
                if len(raw) >= 200000:
                    return {"extraction_status": "METADATA_ONLY", "text_preview": "", "truncated": True}
                root = ET.fromstring(raw)
                texts = [el.text for el in root.iter() if el.tag.endswith("}t") and el.text]
                sample = " ".join(texts)[:400]
                inj = scan_prompt_injection(sample) if sample else []
                out: dict[str, Any] = {"extraction_status": "METADATA_ONLY", "text_preview": redact_sensitive_text(sample)}
                if inj:
                    out["prompt_injection_warnings"] = inj
                return out
            return {"extraction_status": "METADATA_ONLY", "entries": len(names)}
    except Exception as exc:
        return {"extraction_status": "EXTRACTION_UNAVAILABLE", "reason": type(exc).__name__}


def format_compact_output(title: str, lines: list[str]) -> str:
    return "\n".join([title, *lines]) + ("\n" if lines or title else "")
