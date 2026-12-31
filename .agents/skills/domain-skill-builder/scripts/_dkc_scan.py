"""Scanning, locking, case-mapping, and state loading helpers for detect_knowledge_changes."""
from __future__ import annotations

import json
import os
import re
import sys
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import functools
from pathlib import Path, PurePosixPath
import time
from typing import Any, Iterator

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402
import build_knowledge_index as BKI  # noqa: E402

_ACTIVE_FACADE_NS: ContextVar[dict[str, Any] | None] = ContextVar("_dkc_active_facade_ns", default=None)


def _bind_facade(fn: Any, facade_ns: dict[str, Any]) -> Any:
    @functools.wraps(fn)
    def _wrapped(*args: Any, **kwargs: Any) -> Any:
        tok = _ACTIVE_FACADE_NS.set(facade_ns)
        try:
            return fn(*args, **kwargs)
        finally:
            _ACTIVE_FACADE_NS.reset(tok)

    return _wrapped


def _dkc_hook(name: str, default: Any) -> Any:
    ns = _ACTIVE_FACADE_NS.get()
    if ns is not None:
        return ns.get(name, default)
    mod = sys.modules.get("detect_knowledge_changes")
    if mod is not None and hasattr(mod, name):
        return getattr(mod, name)
    return default


_TX_ID_RE = re.compile(r"^\d{8}T\d{6}-[a-f0-9]{8}$")
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_SKIP_KB_DIRS = C.KB_RUNTIME_DIRS
_SKIP_KB_FILES = C.KB_RUNTIME_FILES
_LOCK_FILENAMES = frozenset({".tx.lock", ".index.lock", ".research-state.lock", ".kb-lock.mutex"})
_JOURNAL_PHASES = frozenset({"staging", "swapping", "committed", "rolling_back", "rolled_back", "recovery_incomplete"})


def _strip_dot_slash(val: str) -> str:
    s = str(val).replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s


def _is_case_insensitive_fs() -> bool:
    return sys.platform == "win32"


def _fs_key(rel: str) -> str:
    norm = _strip_dot_slash(rel)
    return norm.lower() if _dkc_hook("_is_case_insensitive_fs", _is_case_insensitive_fs)() else norm


_PROTECTED_KB_PREFIX_NAMES = tuple(
    d + "/" for d in (_SKIP_KB_DIRS | frozenset({"backups", "_proposed", "conflicts", "reports", "extracts"}))
)


def _is_protected_kb_rel(rel: str) -> bool:
    fk = _fs_key(rel)
    skip_files = {_fs_key(f) for f in _SKIP_KB_FILES}
    if fk in skip_files:
        return True
    return any(fk.startswith(_fs_key(p)) for p in _PROTECTED_KB_PREFIX_NAMES)


def _build_case_map(items: list[str] | set[str], label: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in sorted(items):
        fk = _fs_key(raw)
        if fk in out and out[fk] != raw:
            raise ValueError(f"AMBIGUOUS_CANONICAL_PATH: {label} '{raw}' collides canonically with '{out[fk]}'")
        out[fk] = raw
    return out


def _safe_backups_dir(kb_dir: Path, project_root: Path | None = None) -> Path:
    bk_parent = kb_dir / "backups"
    stop_at = project_root if project_root is not None else kb_dir.parent
    if C.has_reparse_ancestor(bk_parent, stop_at=stop_at) or (os.path.lexists(bk_parent) and C.is_reparse_point(bk_parent)):
        raise ValueError("Unsafe symlink/reparse ancestor on .domain-kb/backups")
    return bk_parent


def _validate_proposed_dir(proposed_dir: Path) -> None:
    if C.is_reparse_point(proposed_dir) or not proposed_dir.is_dir():
        raise ValueError("Invalid or ReparsePoint proposed-dir")
    if C.has_reparse_ancestor(proposed_dir):
        raise ValueError("ReparsePoint ancestor refused for proposed-dir")


def _index_md_user_blocks_digest(kb_dir: Path) -> str | None:
    idx_p = kb_dir / "index.md"
    if not os.path.lexists(idx_p):
        return None
    if C.is_reparse_point(idx_p) or not idx_p.is_file():
        raise ValueError("Unsafe index.md reparse point or non-file")
    txt = idx_p.read_text(encoding="utf-8", errors="replace")
    default_notes_inner = "## User Notes (Preserved Across Rebuilds)\n\nAdd manual notes here."
    custom_notes: list[str] = []
    for blk in BKI._USER_NOTES_RE.findall(txt):
        inner = blk.replace("<!-- USER-NOTES:START -->", "").replace("<!-- USER-NOTES:END -->", "")
        inner_norm = inner.replace("\r\n", "\n").strip()
        if inner_norm and inner_norm != default_notes_inner:
            custom_notes.append(inner_norm)
    custom_maps: list[str] = []
    for blk in BKI._DOMAIN_MAPS_RE.findall(txt):
        inner = blk.replace("<!-- DOMAIN-MAPS:START -->", "").replace("<!-- DOMAIN-MAPS:END -->", "")
        inner_norm = inner.replace("\r\n", "\n").strip()
        if inner_norm:
            custom_maps.append(inner_norm)
    if not custom_notes and not custom_maps:
        return None
    payload = json.dumps({"notes": custom_notes, "maps": custom_maps}, ensure_ascii=False, sort_keys=True)
    return C.sha256_bytes(payload.encode("utf-8"))


def _new_tx_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]


def _pid_is_alive(pid: int) -> bool:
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


def _try_reclaim_stale_lock(lock_path: Path, *, corrupt_grace_seconds: float = 2.0) -> bool:
    """Return True if a dead or aged-corrupt lockfile was safely removed under OS kb_mutex."""
    def _reclaim_inner() -> bool:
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
        if pid is not None and _dkc_hook("_pid_is_alive", _pid_is_alive)(pid):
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

    if lock_path.parent.is_dir() and not C.is_reparse_point(lock_path.parent):
        with C.kb_mutex(lock_path.parent):
            return _reclaim_inner()
    return _reclaim_inner()


@contextmanager
def _tx_lock(kb_dir: Path, project_root: Path, *, allow_stale_reclaim: bool = False) -> Iterator[None]:
    """Exclusive lockfile with per-acquire owner token and OS kb_mutex protection against reclaim/release races."""
    kb_dir.mkdir(parents=True, exist_ok=True)
    lock_path = C.safe_resolve_within(project_root, kb_dir / ".tx.lock", allow_missing=True, refuse_hardlink=True)
    fd: int | None = None
    acquired = False
    owner_token = uuid.uuid4().hex
    try:
        with C.kb_mutex(kb_dir, project_root):
            for attempt in range(2):
                try:
                    fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    os.write(fd, f"{os.getpid()}:{owner_token}:{C.utc_now_iso()}\n".encode("utf-8"))
                    os.close(fd)
                    fd = None
                    acquired = True
                    break
                except FileExistsError as exc:
                    if allow_stale_reclaim and attempt == 0 and _dkc_hook("_try_reclaim_stale_lock", _try_reclaim_stale_lock)(lock_path):
                        continue
                    raise RuntimeError("Concurrent transaction lock held (.domain-kb/.tx.lock)") from exc
        yield
    finally:
        if fd is not None:
            os.close(fd)
        if acquired:
            with C.kb_mutex(kb_dir, project_root):
                C.release_owned_lock(lock_path, owner_token)


def _assert_no_pending_tx(kb_dir: Path, *, project_root: Path | None = None, ignore_tx_id: str | None = None) -> None:
    bk_parent = _safe_backups_dir(kb_dir, project_root=project_root)
    if not bk_parent.is_dir():
        return
    for child in sorted(bk_parent.iterdir()):
        if not child.is_dir() or C.is_reparse_point(child) or not _TX_ID_RE.match(child.name):
            continue
        if ignore_tx_id is not None and child.name == ignore_tx_id:
            continue
        jp = child / "journal.json"
        if C.has_reparse_ancestor(jp, stop_at=bk_parent) or not jp.is_file() or C.is_reparse_point(jp):
            continue
        j = json.loads(jp.read_text(encoding="utf-8"))
        if j.get("phase") in ("staging", "swapping", "rolling_back", "recovery_incomplete"):
            raise RuntimeError(f"Pending or incomplete transaction '{child.name}' (phase={j.get('phase')}); run recover first")


def _conflict_diff_name(scope: str, rel: str, tx_id: str) -> str:
    safe_scope = re.sub(r"[^A-Za-z0-9_-]", "_", scope)
    safe_rel = re.sub(r"[^A-Za-z0-9_.-]", "_", rel.replace("/", "__"))
    digest8 = C.sha256_bytes(f"{scope}::{rel}".encode("utf-8"))[:8]
    return f"{safe_scope}__{safe_rel}__{digest8}__{tx_id}.conflict.diff"


def _scan_sources(project_root: Path) -> dict[str, dict[str, Any]]:
    sources: dict[str, dict[str, Any]] = {}
    for cur_root, dirnames, filenames in os.walk(project_root, topdown=True, followlinks=False):
        wr = Path(cur_root)
        dirnames[:] = sorted(
            d for d in dirnames if d not in C.DEFAULT_EXCLUDED_DIRS and not C.is_reparse_point(wr / d)
        )
        for fn in sorted(filenames):
            fp = wr / fn
            if C.is_reparse_point(fp) or C.is_sensitive_filename(fn):
                continue
            rel = C.normalize_rel_posix(fp, project_root)
            try:
                st = fp.stat()
                sources[rel] = {
                    "sha256": C.sha256_file(fp),
                    "size": int(st.st_size),
                    "mtime_epoch": int(st.st_mtime),
                }
            except OSError:
                continue
    return sources


def _scan_kb_files(kb_dir: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not kb_dir.is_dir():
        return out
    fk = _dkc_hook("_fs_key", _fs_key)
    skip_dirs_k = {fk(d) for d in _SKIP_KB_DIRS}
    skip_files_k = {fk(f) for f in _SKIP_KB_FILES}
    for cur_root, dirnames, filenames in os.walk(kb_dir, topdown=True, followlinks=False):
        wr = Path(cur_root)
        dirnames[:] = sorted(d for d in dirnames if fk(d) not in skip_dirs_k and not C.is_reparse_point(wr / d))
        for fn in sorted(filenames):
            fp = wr / fn
            if C.is_reparse_point(fp):
                continue
            if wr == kb_dir and fk(fn) in skip_files_k:
                continue
            out[fp.relative_to(kb_dir).as_posix()] = C.sha256_file(fp)
    return out


def _scan_skill_files(skill_dir: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for cur_root, dirnames, filenames in os.walk(skill_dir, topdown=True, followlinks=False):
        wr = Path(cur_root)
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__" and not C.is_reparse_point(wr / d))
        for fn in sorted(filenames):
            if fn.endswith(".pyc") or fn == C.BUILDER_META_FILENAME:
                continue
            fp = wr / fn
            if C.is_reparse_point(fp):
                raise ValueError(f"ReparsePoint refused inside skill {skill_dir.name}: {fn}")
            out[fp.relative_to(skill_dir).as_posix()] = C.sha256_file(fp)
    return out


def _validate_rel_key(rel: str, label: str) -> None:
    if not isinstance(rel, str) or not rel or "\\" in rel or ":" in rel or rel.startswith("/"):
        raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: invalid relative path in {label}: {rel!r}")
    if PurePosixPath(rel).is_absolute() or Path(rel).is_absolute():
        raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: absolute path refused in {label}: {rel!r}")
    parts = rel.split("/")
    for seg in parts:
        if not seg or seg in (".", "..") or C._RESERVED_WIN_NAMES.match(seg) or seg.endswith((".", " ")):
            raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: unsafe segment '{seg}' in {label}: {rel!r}")


def _resolve_kb_rel_strict(project_root: Path, kb_dir: Path, rel: str, label: str) -> Path:
    """Guarantee relative path stays strictly inside canonical kb_dir/.domain-kb/ (R2-01, R2-07)."""
    _validate_rel_key(rel, label)
    resolved = C.safe_resolve_within(kb_dir, rel, allow_missing=True, refuse_hardlink=True)
    return C.resolve_kb_dir(project_root, resolved, allow_missing=True, allow_subdirs=True)


def _norm_root_kb_dir(project_root: Path, kb_rel: str = ".domain-kb", *, allow_missing: bool = False) -> tuple[Path, str]:
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=allow_missing, allow_subdirs=False)
    return kb_dir, C.normalize_rel_posix(kb_dir, project_root)


def _load_state(kb_dir: Path, project_root: Path) -> dict[str, Any]:
    sp = kb_dir / "state.json"
    if not os.path.lexists(sp):
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: missing .domain-kb/state.json (run snapshot first)")
    if C.is_reparse_point(sp) or not sp.is_file():
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: unsafe state.json")
    try:
        data = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: invalid JSON ({type(exc).__name__})") from exc
    req = ("schema_version", "generator", "generation_id", "sources", "kb_files", "generated_skills")
    if not isinstance(data, dict) or any(k not in data for k in req):
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: missing required state keys")
    if data.get("schema_version") != C.STATE_SCHEMA_VERSION or data.get("generator") != C.GENERATOR_ID:
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: foreign generator or schema_version")
    if not isinstance(data.get("generation_id"), str) or not _TX_ID_RE.match(data["generation_id"]):
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: invalid generation_id")
    if data.get("project_root_tag") != project_root.name:
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: project_root_tag mismatch (foreign state)")

    # Deep nested schema validation (R2-03).
    if not isinstance(data["sources"], dict):
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: sources must be object")
    for rel, meta in data["sources"].items():
        _validate_rel_key(rel, "sources")
        if (
            not isinstance(meta, dict)
            or not isinstance(meta.get("sha256"), str)
            or not _SHA256_RE.match(meta["sha256"])
            or type(meta.get("size")) is not int
            or type(meta.get("mtime_epoch")) is not int
        ):
            raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: invalid source record '{rel}'")

    if not isinstance(data["kb_files"], dict):
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: kb_files must be object")
    for rel, digest in data["kb_files"].items():
        _validate_rel_key(rel, "kb_files")
        if not isinstance(digest, str) or not _SHA256_RE.match(digest):
            raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: invalid kb_files hash '{rel}'")

    if not isinstance(data["generated_skills"], dict):
        raise ValueError("REFUSE_CORRUPT_OR_FOREIGN_STATE: generated_skills must be object")
    for sname, srec in data["generated_skills"].items():
        if not C.validate_skill_slug(sname) or not isinstance(srec, dict):
            raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: invalid skill record '{sname}'")
        if not isinstance(srec.get("files"), dict) or not isinstance(srec.get("tree_sha256"), str) or not _SHA256_RE.match(srec["tree_sha256"]):
            raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: malformed generated_skills['{sname}']")
        for rel, digest in srec["files"].items():
            _validate_rel_key(rel, f"generated_skills.{sname}.files")
            if not isinstance(digest, str) or not _SHA256_RE.match(digest):
                raise ValueError(f"REFUSE_CORRUPT_OR_FOREIGN_STATE: invalid skill file hash '{sname}/{rel}'")

    return data


def _source_topic_map(kb_dir: Path, project_root: Path | None = None) -> dict[str, list[str]]:
    reg_path = kb_dir / "source-registry.json"
    mapping: dict[str, list[str]] = {}
    stop_at = project_root or kb_dir.parent
    if not os.path.lexists(reg_path) or C.is_reparse_point(reg_path) or C.has_reparse_ancestor(reg_path, stop_at=stop_at):
        return mapping
    if project_root is not None:
        reg_path = C.safe_resolve_within(project_root, reg_path, allow_missing=True)
    if not reg_path.is_file():
        return mapping
    try:
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        for s in reg.get("sources", []):
            if isinstance(s, dict) and s.get("local_path"):
                rel = _strip_dot_slash(str(s["local_path"]))
                topics_raw = list(s.get("relevant_topics") or []) + list(s.get("topics") or [])
                merged = set(mapping.get(rel, [])) | {str(t) for t in topics_raw if str(t).strip()}
                mapping[rel] = sorted(merged)
    except (OSError, json.JSONDecodeError):
        pass
    return mapping


def _extract_source_rel_paths(items: list[Any]) -> set[str]:
    paths: set[str] = set()
    for item in items:
        if isinstance(item, str):
            val = item
        elif isinstance(item, dict):
            val = str(item.get("rel_path") or item.get("path") or item.get("local_path") or "")
        else:
            val = ""
        norm = _strip_dot_slash(val.strip())
        if norm:
            paths.add(norm)
    return paths


def _infer_registry_role(src: dict[str, Any], schema_version: str = "2.0.0") -> str:
    norm = E.normalize_source_record(src, schema_version)
    role = str(norm.get("source_role") or "UNVERIFIED")
    if role == "PRIMARY_USER_MATERIAL" and not E.is_valid_primary_source(norm):
        return "UNVERIFIED"
    return role


def _copy_dir_validated(
    src: Path,
    dst: Path,
    project_root: Path,
    *,
    exclude_dirs: frozenset[str] = frozenset(),
    use_sqlite_backup: bool = False,
) -> dict[str, str]:
    """Copy directory safely with per-file containment validation and SQLite Backup API (R2-01, R2-06)."""
    C.safe_resolve_within(project_root, dst, allow_missing=True, refuse_hardlink=True)
    dst.mkdir(parents=True, exist_ok=True)
    copied_hashes: dict[str, str] = {}
    for cur_root, dirnames, filenames in os.walk(src, topdown=True, followlinks=False):
        wr = Path(cur_root)
        rel_dir = wr.relative_to(src)
        dirnames[:] = sorted(d for d in dirnames if d not in exclude_dirs and d != "__pycache__" and not C.is_reparse_point(wr / d))
        for fn in sorted(filenames):
            if fn.endswith(".pyc") or fn in _LOCK_FILENAMES:
                continue
            fp = wr / fn
            if C.is_reparse_point(fp):
                raise ValueError(f"ReparsePoint refused during copy: {fp.name}")
            rel = (rel_dir / fn).as_posix() if str(rel_dir) != "." else fn
            target_f = C.safe_resolve_within(project_root, dst / rel, allow_missing=True, refuse_hardlink=True)
            if use_sqlite_backup and fn == "kb.sqlite" and str(rel_dir) == ".":
                BKI.backup_sqlite_safe(fp, target_f, project_root)
            else:
                C.atomic_write_bytes(target_f, fp.read_bytes(), project_root=project_root)
            copied_hashes[rel] = C.sha256_file(target_f)
    return copied_hashes
