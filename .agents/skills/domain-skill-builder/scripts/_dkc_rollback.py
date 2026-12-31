"""Transaction journal validation, rollback, and crash recovery for detect_knowledge_changes."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import build_knowledge_index as BKI  # noqa: E402
import git_privacy as GP  # noqa: E402
from _dkc_scan import (  # noqa: E402
    _JOURNAL_PHASES,
    _LOCK_FILENAMES,
    _TX_ID_RE,
    _assert_no_pending_tx,
    _dkc_hook,
    _index_md_user_blocks_digest,
    _norm_root_kb_dir,
    _resolve_kb_rel_strict,
    _safe_backups_dir,
    _tx_lock,
    _validate_rel_key,
)


def _sqlite_logical_sig(db_path: Path) -> tuple[bool, tuple[tuple[str, str], ...], tuple[tuple[str, int], ...]]:
    """Return read-only logical SQLite signature (ok, sorted kb_meta items, sorted table row counts)."""
    if not db_path.is_file() or C.is_reparse_point(db_path):
        return False, (), ()
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=5.0)
        qc = conn.execute("PRAGMA quick_check").fetchone()
        if not qc or str(qc[0]).lower() != "ok":
            return False, (), ()
        tables = [
            str(row[0])
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        meta_rows: list[tuple[str, str]] = []
        if "kb_meta" in tables:
            meta_rows = [
                (str(r[0]), str(r[1]))
                for r in conn.execute("SELECT key, value FROM kb_meta ORDER BY key").fetchall()
            ]
        counts: list[tuple[str, int]] = []
        for tbl in tables:
            escaped = '"' + tbl.replace('"', '""') + '"'
            cnt = int(conn.execute(f"SELECT COUNT(*) FROM {escaped}").fetchone()[0])
            counts.append((tbl, cnt))
        return True, tuple(meta_rows), tuple(counts)
    except (sqlite3.Error, OSError):
        return False, (), ()
    finally:
        if conn is not None:
            conn.close()


def _is_kb_entry_matched(rel: str, dst: Path, bk_f: Path, before_h: str) -> bool:
    if not dst.is_file():
        return False
    if C.sha256_file(dst) == before_h:
        return True
    if rel == "kb.sqlite" and bk_f.is_file():
        sig_dst = _sqlite_logical_sig(dst)
        return bool(sig_dst[0] and sig_dst == _sqlite_logical_sig(bk_f))
    return False


def _validate_journal(journal: Any, tx_id: str, project_root: Path, managed: set[str]) -> None:
    if not isinstance(journal, dict):
        raise ValueError("Corrupted backup journal")
    if journal.get("tx_id") != tx_id or journal.get("project_root_tag") != project_root.name:
        raise ValueError("Foreign or mismatched backup journal refused")
    ph = journal.get("phase")
    if ph not in _JOURNAL_PHASES:
        raise ValueError(f"Invalid journal phase: {ph!r}")
    if ph == "rolled_back":
        raise ValueError(f"Transaction already rolled back: {tx_id}")
    if "rollback_force" in journal:
        if type(journal["rollback_force"]) is not bool:
            raise ValueError(f"Corrupted journal field 'rollback_force' (expected bool, got {type(journal['rollback_force']).__name__})")
        if ph in ("staging", "swapping") and journal["rollback_force"] is True:
            raise ValueError(f"Invalid rollback_force=True in phase '{ph}'")
    if "recovery_origin" in journal:
        origin = journal["recovery_origin"]
        if origin not in ("swapping", "committed_rollback"):
            raise ValueError(f"Invalid journal recovery_origin: {origin!r}")
        if ph in ("staging", "swapping") and origin != "swapping":
            raise ValueError(f"Invalid recovery_origin={origin!r} in phase '{ph}'")
    central_low = {n.lower() for n in C.CENTRAL_V5_SKILL_NAMES}
    managed_low = {n.lower() for n in managed}
    all_skill_names = (
        list(journal.get("backed_skills", {}).keys())
        + list(journal.get("after_skills", {}).keys())
        + list(journal.get("created_skills", []))
        + list(journal.get("touched_skills", {}).keys())
    )
    for sname in all_skill_names:
        if not C.validate_skill_slug(sname) or sname.lower() in central_low or sname.lower() in managed_low:
            raise ValueError(f"Unsafe or central/managed skill entry in journal: '{sname}'")
    for label in ("kb_before_files", "kb_after_files", "kb_written_hashes"):
        mapping = journal.get(label, {})
        if not isinstance(mapping, dict):
            raise ValueError(f"Corrupted journal field '{label}'")
        for rel in mapping:
            _validate_rel_key(rel, f"journal.{label}")
    for label in ("kb_created_files", "kb_touched_files"):
        lst = journal.get(label, [])
        if not isinstance(lst, list):
            raise ValueError(f"Corrupted journal field '{label}'")
        for rel in lst:
            _validate_rel_key(rel, f"journal.{label}")
    for sk_label in ("backed_skills", "after_skills"):
        sk_map = journal.get(sk_label, {})
        if not isinstance(sk_map, dict):
            raise ValueError(f"Corrupted journal field '{sk_label}'")
        for sname, sinfo in sk_map.items():
            if isinstance(sinfo, dict):
                for rel in sinfo.get("files", {}):
                    _validate_rel_key(rel, f"journal.{sk_label}.{sname}.files")
    for sname, tinfo in journal.get("touched_skills", {}).items():
        if not isinstance(tinfo, dict):
            raise ValueError(f"Corrupted journal touched_skills['{sname}']")
        for rel in tinfo.get("written_files", {}):
            _validate_rel_key(rel, f"journal.touched_skills.{sname}.written_files")


def _rollback_tx_unlocked(
    project_root: Path,
    kb_dir: Path,
    tx_id: str,
    *,
    allow_swapping: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """Preflight ALL backup/live hashes before mutating anything; swapping rollback is strictly journal-scoped (R2-01, R2-02, R2-05)."""
    if not _TX_ID_RE.match(tx_id):
        raise ValueError(f"Invalid tx_id: {tx_id}")
    kb_rel_norm = C.normalize_rel_posix(kb_dir, project_root)
    bk_root = C.resolve_kb_dir(project_root, f"{kb_rel_norm}/backups/{tx_id}", allow_missing=False)
    journal_path = bk_root / "journal.json"
    if not journal_path.is_file() or C.is_reparse_point(journal_path):
        raise ValueError("Missing or unsafe backup journal.json")
    journal = json.loads(journal_path.read_text(encoding="utf-8"))
    managed = C.read_installed_skills_ledger(project_root)
    _validate_journal(journal, tx_id, project_root, managed)
    phase = journal["phase"]
    if phase in ("swapping", "staging", "rolling_back", "recovery_incomplete") and not allow_swapping:
        raise ValueError(f"Transaction '{tx_id}' is in phase '{phase}'; use recover command")

    # Staging phase performed ZERO live writes — mark rolled_back without touching any live file!
    if phase == "staging":
        journal["phase"] = "rolled_back"
        C.atomic_write_json(journal_path, journal, project_root=project_root)
        return {"status": "ROLLED_BACK", "tx_id": tx_id, "recovery_incomplete": False, "restored_skills": [], "removed_created_skills": [], "skipped_concurrent_edits": []}

    # 1. PREFLIGHT backup integrity (ZERO mutations yet!).
    bk_kb = bk_root / "kb"
    if not bk_kb.is_dir() or C.is_reparse_point(bk_kb):
        raise ValueError("Backup missing kb/ directory")
    if C.tree_sha256(bk_kb) != journal.get("kb_tree_sha256"):
        raise ValueError("Backup kb/ SHA-256 verification failed")

    backed_skills = journal.get("backed_skills", {})
    for sname, sinfo in sorted(backed_skills.items()):
        bk_s = bk_root / "skills" / sname
        expected_hash = sinfo["tree_sha256"] if isinstance(sinfo, dict) else sinfo
        if not bk_s.is_dir() or C.is_reparse_point(bk_s) or C.tree_sha256(bk_s) != expected_hash:
            raise ValueError(f"Backup skill '{sname}' SHA-256 mismatch")

    skipped_concurrent: list[str] = []
    removed_created: list[str] = []
    restored_skills: list[str] = []

    def _rec_skipped(label: str) -> None:
        if label not in skipped_concurrent:
            skipped_concurrent.append(label)

    def _scan_raw_skill_files(base: Path) -> dict[str, str]:
        out: dict[str, str] = {}
        if not base.is_dir():
            return out
        for cur_root, dirnames, filenames in os.walk(base, topdown=True, followlinks=False):
            wr = Path(cur_root)
            dirnames[:] = sorted(d for d in dirnames if d != "__pycache__" and not C.is_reparse_point(wr / d))
            for fn in sorted(filenames):
                if fn.endswith(".pyc") or fn in _LOCK_FILENAMES:
                    continue
                fp = wr / fn
                if not C.is_reparse_point(fp):
                    out[fp.relative_to(base).as_posix()] = C.sha256_file(fp)
        return out

    origin = (
        "committed_rollback"
        if (phase in ("committed", "rolling_back") or (phase == "recovery_incomplete" and journal.get("recovery_origin") == "committed_rollback"))
        else "swapping"
    )
    rb_force = bool(force) if phase == "committed" else (origin == "committed_rollback" and journal.get("rollback_force") is True)

    if phase == "committed":
        # 2. PREFLIGHT post-commit live modifications before transitioning to rolling_back unless explicit --force (R2-02, R1-28).
        if not rb_force:
            for rel, after_h in journal.get("kb_after_files", {}).items():
                live_f = _resolve_kb_rel_strict(project_root, kb_dir, rel, "rollback.kb_after_files")
                cur_h = C.sha256_file(live_f) if live_f.is_file() else None
                if cur_h != after_h:
                    raise ValueError(f"POST_COMMIT_MODIFIED: KB file '{rel}' changed after tx {tx_id}; refusing destructive rollback")
            if "index_md_user_blocks_sha256" in journal:
                cur_idx_blocks = _index_md_user_blocks_digest(kb_dir)
                if cur_idx_blocks != journal["index_md_user_blocks_sha256"]:
                    raise ValueError(
                        f"POST_COMMIT_MODIFIED: KB index.md user blocks (USER-NOTES / DOMAIN-MAPS) changed after tx {tx_id}; refusing destructive rollback"
                    )
            for sname, ainfo in journal.get("after_skills", {}).items():
                sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
                if not sd.is_dir() or C.tree_sha256(sd) != ainfo["tree_sha256"]:
                    raise ValueError(f"POST_COMMIT_MODIFIED: skill '{sname}' changed after tx {tx_id}; refusing destructive rollback")

        journal["phase"] = "rolling_back"
        journal["recovery_origin"] = "committed_rollback"
        journal["rollback_force"] = bool(rb_force)
        C.atomic_write_json(journal_path, journal, project_root=project_root)

    # 3. Unified per-target live-reverified KB & skill restoration (R3-01, R3-02, R3-03).
    kb_before = journal.get("kb_before_files", {})
    kb_written = journal.get("kb_written_hashes", {})
    kb_after = journal.get("kb_after_files", {})
    kb_created_set = set(journal.get("kb_created_files", []))
    kb_targets = (
        sorted(set(kb_before) | kb_created_set | set(kb_after) | set(journal.get("kb_touched_files", [])))
        if origin == "committed_rollback"
        else sorted(set(journal.get("kb_touched_files", [])) | kb_created_set)
    )
    for rel in kb_targets:
        dst = _resolve_kb_rel_strict(project_root, kb_dir, rel, "rollback.kb")
        if rel in kb_created_set:
            if not dst.exists():
                continue
            cur_h = C.sha256_file(dst) if dst.is_file() else None
            allowed_del = {h for h in (kb_written.get(rel), kb_after.get(rel) if origin == "committed_rollback" else None) if h}
            if rb_force or (cur_h is not None and cur_h in allowed_del):
                dst.unlink()
            else:
                _rec_skipped(f"{kb_rel_norm}/{rel}")
            continue

        bk_f = _resolve_kb_rel_strict(project_root, bk_kb, rel, "rollback.bk")
        before_h = kb_before.get(rel)
        cur_h = C.sha256_file(dst) if dst.is_file() else None
        if before_h is not None and _is_kb_entry_matched(rel, dst, bk_f, before_h):
            continue
        if not bk_f.is_file():
            if before_h is not None:
                _rec_skipped(f"{kb_rel_norm}/{rel}")
            continue
        allowed_live = {h for h in (kb_written.get(rel), kb_after.get(rel) if origin == "committed_rollback" else None) if h}
        can_restore = (
            rb_force
            or (cur_h is not None and cur_h in allowed_live)
            or (origin == "committed_rollback" and ((rel == "kb.sqlite" and rel not in kb_after) or (not dst.exists() and rel in kb_before)))
        )
        if can_restore:
            if rel == "kb.sqlite":
                BKI.backup_sqlite_safe(bk_f, dst, project_root)
            else:
                C.atomic_write_bytes(dst, bk_f.read_bytes(), project_root=project_root)
        else:
            _rec_skipped(f"{kb_rel_norm}/{rel}")

    touched_skills = journal.get("touched_skills", {})
    created_skill_set = set(journal.get("created_skills", [])) | {
        sn for sn, ti in touched_skills.items() if isinstance(ti, dict) and ti.get("created")
    }
    for sname in sorted(created_skill_set):
        sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
        if not sd.exists():
            continue
        tinfo = touched_skills.get(sname) or {}
        written_map = dict(tinfo.get("written_files", {}))
        meta_hash = tinfo.get("meta_hash")
        has_extra = False
        safe_files: list[tuple[Path, str, str]] = []
        for cur_root, dirnames, filenames in os.walk(sd, topdown=True, followlinks=False):
            wr = Path(cur_root)
            for d in dirnames:
                if C.is_reparse_point(wr / d):
                    has_extra = True
            dirnames[:] = sorted(d for d in dirnames if not C.is_reparse_point(wr / d))
            for fn in sorted(filenames):
                fp = wr / fn
                srel = fp.relative_to(sd).as_posix()
                if C.is_reparse_point(fp):
                    has_extra = True
                    continue
                cur_h = C.sha256_file(fp)
                is_owned_meta = False
                if srel == C.BUILDER_META_FILENAME:
                    if meta_hash:
                        is_owned_meta = cur_h == meta_hash
                    else:
                        try:
                            mj = json.loads(fp.read_text(encoding="utf-8"))
                            is_owned_meta = mj.get("generator") == C.GENERATOR_ID and mj.get("skill_name") == sname
                        except (OSError, json.JSONDecodeError):
                            is_owned_meta = False
                if rb_force or is_owned_meta or (written_map.get(srel) == cur_h):
                    safe_files.append((fp, srel, cur_h))
                else:
                    has_extra = True
                    _rec_skipped(f".agents/skills/{sname}/{srel}")
        if rb_force:
            shutil.rmtree(sd)
            removed_created.append(sname)
        elif not has_extra:
            blocked_live = False
            for fp, _srel, snap_h in safe_files:
                if fp.exists() and C.sha256_file(fp) == snap_h:
                    fp.unlink()
                elif fp.exists():
                    blocked_live = True
                    _rec_skipped(f".agents/skills/{sname}")
            if not blocked_live and not any(p.is_file() for p in sd.rglob("*")):
                shutil.rmtree(sd)
                removed_created.append(sname)
            else:
                _rec_skipped(f".agents/skills/{sname}")
        else:
            _rec_skipped(f".agents/skills/{sname}")

    existing_skills = sorted((set(backed_skills) | set(touched_skills)) - created_skill_set)
    for sname in existing_skills:
        sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
        bk_s = bk_root / "skills" / sname
        sinfo = backed_skills.get(sname) or {}
        before_files = dict(sinfo.get("files", {})) if isinstance(sinfo, dict) and sinfo.get("files") else _scan_raw_skill_files(bk_s)
        tinfo = touched_skills.get(sname) or {}
        written_files = dict(tinfo.get("written_files", {}))
        created_skill_files = set(tinfo.get("created_files", []))
        after_files = dict((journal.get("after_skills", {}).get(sname) or {}).get("files", {}))
        if not sd.exists():
            if origin == "committed_rollback" and sname in backed_skills and bk_s.is_dir():
                sd.mkdir(parents=True, exist_ok=True)
            else:
                if sname in backed_skills or before_files or written_files:
                    _rec_skipped(f".agents/skills/{sname}")
                continue
        changed_any = False
        for srel in sorted(created_skill_files - set(before_files)):
            dst_f = C.safe_resolve_within(project_root, sd / srel, allow_missing=True, refuse_hardlink=True)
            if not dst_f.is_file():
                continue
            cur_h = C.sha256_file(dst_f)
            allowed_del = {h for h in (written_files.get(srel), after_files.get(srel) if origin == "committed_rollback" else None) if h}
            if rb_force or cur_h in allowed_del:
                dst_f.unlink()
                changed_any = True
            else:
                _rec_skipped(f".agents/skills/{sname}/{srel}")
        for srel, bh in sorted(before_files.items()):
            dst_f = C.safe_resolve_within(project_root, sd / srel, allow_missing=True, refuse_hardlink=True)
            bk_f = bk_s / srel
            if not bk_f.is_file() or C.sha256_file(bk_f) != bh:
                _rec_skipped(f".agents/skills/{sname}/{srel}")
                continue
            cur_h = C.sha256_file(dst_f) if dst_f.is_file() else None
            if cur_h == bh:
                continue
            allowed_live = {h for h in (written_files.get(srel), after_files.get(srel) if origin == "committed_rollback" else None) if h}
            if srel == C.BUILDER_META_FILENAME and tinfo.get("meta_hash"):
                allowed_live.add(str(tinfo["meta_hash"]))
            can_restore = (
                rb_force
                or (cur_h is not None and cur_h in allowed_live)
                or (origin == "committed_rollback" and not dst_f.exists())
            )
            if can_restore:
                C.atomic_write_bytes(dst_f, bk_f.read_bytes(), project_root=project_root)
                changed_any = True
            else:
                _rec_skipped(f".agents/skills/{sname}/{srel}")
        if changed_any:
            restored_skills.append(sname)

    # 4. Unconditional postcondition verification across BOTH committed_rollback and swapping (R3-01, R3-02).
    if origin == "committed_rollback":
        for rel, before_h in sorted(kb_before.items()):
            if rel in kb_created_set:
                continue
            dst = _resolve_kb_rel_strict(project_root, kb_dir, rel, "rollback.post.kb_before")
            bk_f = _resolve_kb_rel_strict(project_root, bk_kb, rel, "rollback.post.kb_bk")
            if not _is_kb_entry_matched(rel, dst, bk_f, before_h):
                _rec_skipped(f"{kb_rel_norm}/{rel}")
        for rel in sorted(kb_created_set):
            fp = _resolve_kb_rel_strict(project_root, kb_dir, rel, "rollback.post.kb_created")
            if fp.exists():
                _rec_skipped(f"{kb_rel_norm}/{rel}")
        for sname in sorted(created_skill_set):
            if C.resolve_builder_skill_dir(project_root, sname, allow_missing=True).exists():
                _rec_skipped(f".agents/skills/{sname}")
        for sname, sinfo in sorted(backed_skills.items()):
            dst_s = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
            bk_s = bk_root / "skills" / sname
            expected_hash = sinfo["tree_sha256"] if isinstance(sinfo, dict) else sinfo
            bfiles = dict(sinfo.get("files", {})) if isinstance(sinfo, dict) and sinfo.get("files") else _scan_raw_skill_files(bk_s)
            if not dst_s.is_dir() or C.tree_sha256(dst_s) != expected_hash:
                _rec_skipped(f".agents/skills/{sname}")
                continue
            for srel, bh in sorted(bfiles.items()):
                fp = dst_s / srel
                if not fp.is_file() or C.sha256_file(fp) != bh:
                    _rec_skipped(f".agents/skills/{sname}/{srel}")
    else:
        for rel in sorted(journal.get("kb_touched_files", [])):
            if rel in kb_created_set:
                continue
            before_h = kb_before.get(rel)
            if before_h is not None:
                dst = _resolve_kb_rel_strict(project_root, kb_dir, rel, "rollback.post.swapping_kb")
                bk_f = _resolve_kb_rel_strict(project_root, bk_kb, rel, "rollback.post.swapping_bk")
                if not _is_kb_entry_matched(rel, dst, bk_f, before_h):
                    _rec_skipped(f"{kb_rel_norm}/{rel}")
        for rel in sorted(kb_created_set):
            fp = _resolve_kb_rel_strict(project_root, kb_dir, rel, "rollback.post.swapping_created")
            if fp.exists():
                _rec_skipped(f"{kb_rel_norm}/{rel}")
        for sname, tinfo in sorted(touched_skills.items()):
            if not isinstance(tinfo, dict):
                continue
            sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
            if tinfo.get("created"):
                if sd.exists():
                    _rec_skipped(f".agents/skills/{sname}")
                continue
            bk_s = bk_root / "skills" / sname
            sinfo = backed_skills.get(sname) or {}
            bfiles = dict(sinfo.get("files", {})) if isinstance(sinfo, dict) and sinfo.get("files") else _scan_raw_skill_files(bk_s)
            if (bfiles or tinfo.get("written_files")) and not sd.is_dir():
                _rec_skipped(f".agents/skills/{sname}")
                continue
            for srel in sorted(set(tinfo.get("created_files", [])) - set(bfiles)):
                if (sd / srel).exists():
                    _rec_skipped(f".agents/skills/{sname}/{srel}")
            for srel in sorted(tinfo.get("written_files", {})):
                if srel in bfiles:
                    fp = sd / srel
                    if not fp.is_file() or C.sha256_file(fp) != bfiles[srel]:
                        _rec_skipped(f".agents/skills/{sname}/{srel}")
            if tinfo.get("meta_written") and C.BUILDER_META_FILENAME in bfiles:
                mp = sd / C.BUILDER_META_FILENAME
                if not mp.is_file() or C.sha256_file(mp) != bfiles[C.BUILDER_META_FILENAME]:
                    _rec_skipped(f".agents/skills/{sname}/{C.BUILDER_META_FILENAME}")

    incomplete = bool(skipped_concurrent)
    journal["recovery_origin"] = origin
    journal["phase"] = "recovery_incomplete" if incomplete else "rolled_back"
    C.atomic_write_json(journal_path, journal, project_root=project_root)
    return {
        "status": "RECOVERY_INCOMPLETE" if incomplete else "ROLLED_BACK",
        "tx_id": tx_id,
        "recovery_incomplete": incomplete,
        "restored_skills": restored_skills,
        "removed_created_skills": removed_created,
        "skipped_concurrent_edits": skipped_concurrent,
    }


def inspect_pending_tx(project_root: Path, kb_rel: str = ".domain-kb") -> dict[str, Any]:
    """Read-only inspection of pending or incomplete transactions without lock or privacy-bypass side effects."""
    kb_dir, _ = _norm_root_kb_dir(project_root, kb_rel, allow_missing=True)
    bk_parent = _safe_backups_dir(kb_dir, project_root=project_root)
    if not bk_parent.is_dir():
        return {"status": "NO_PENDING", "pending": []}
    pending: list[dict[str, str]] = []
    for child in sorted(bk_parent.iterdir()):
        if not child.is_dir() or C.is_reparse_point(child) or not _TX_ID_RE.match(child.name):
            continue
        jp = child / "journal.json"
        if C.has_reparse_ancestor(jp, stop_at=bk_parent) or not jp.is_file() or C.is_reparse_point(jp):
            continue
        j = json.loads(jp.read_text(encoding="utf-8"))
        ph = str(j.get("phase") or "")
        if ph in ("staging", "swapping", "rolling_back", "recovery_incomplete"):
            pending.append({"tx_id": child.name, "phase": ph})
    return {"status": "PENDING" if pending else "NO_PENDING", "pending": pending}


def rollback_tx(
    project_root: Path,
    tx_id: str,
    kb_rel: str = ".domain-kb",
    *,
    force: bool = False,
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    kb_dir, _ = _norm_root_kb_dir(project_root, kb_rel, allow_missing=False)
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    with _tx_lock(kb_dir, project_root), C.kb_file_lock(
        kb_dir,
        project_root,
        ".index.lock",
        allow_stale_reclaim=True,
        retries=25,
        delay=0.05,
        err_msg="Concurrent index build lock held (.domain-kb/.index.lock)",
    ):
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        _assert_no_pending_tx(kb_dir, project_root=project_root, ignore_tx_id=tx_id)
        return _dkc_hook("_rollback_tx_unlocked", _rollback_tx_unlocked)(project_root, kb_dir, tx_id, allow_swapping=False, force=force)


def recover_interrupted(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    *,
    break_stale_lock: bool = True,
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    kb_dir, _ = _norm_root_kb_dir(project_root, kb_rel, allow_missing=False)
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    with _tx_lock(kb_dir, project_root, allow_stale_reclaim=break_stale_lock), C.kb_file_lock(
        kb_dir,
        project_root,
        ".index.lock",
        allow_stale_reclaim=True,
        retries=25,
        delay=0.05,
        err_msg="Concurrent index build lock held (.domain-kb/.index.lock)",
    ):
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        bk_parent = _safe_backups_dir(kb_dir, project_root=project_root)
        if not bk_parent.is_dir():
            return {"status": "NO_PENDING", "recovery_incomplete": False, "recovered": [], "incomplete": []}
        recovered: list[str] = []
        incomplete_txs: list[str] = []
        for child in sorted(bk_parent.iterdir()):
            if not child.is_dir() or C.is_reparse_point(child) or not _TX_ID_RE.match(child.name):
                continue
            jp = child / "journal.json"
            if C.has_reparse_ancestor(jp, stop_at=bk_parent) or not jp.is_file() or C.is_reparse_point(jp):
                continue
            j = json.loads(jp.read_text(encoding="utf-8"))
            if j.get("phase") in ("staging", "swapping", "rolling_back", "recovery_incomplete"):
                rb = _dkc_hook("_rollback_tx_unlocked", _rollback_tx_unlocked)(project_root, kb_dir, child.name, allow_swapping=True)
                if rb.get("recovery_incomplete"):
                    incomplete_txs.append(child.name)
                else:
                    recovered.append(child.name)
        if incomplete_txs:
            status = "RECOVERY_INCOMPLETE"
        elif recovered:
            status = "RECOVERED"
        else:
            status = "NO_PENDING"
        return {"status": status, "recovery_incomplete": bool(incomplete_txs), "recovered": recovered, "incomplete": incomplete_txs}
