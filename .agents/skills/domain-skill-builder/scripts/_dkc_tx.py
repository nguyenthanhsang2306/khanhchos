"""Backup creation, staging, conflict diffs, and transactional apply_update for detect_knowledge_changes."""
from __future__ import annotations

import difflib
import json
import os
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
    _SKIP_KB_DIRS,
    _assert_no_pending_tx,
    _build_case_map,
    _conflict_diff_name,
    _copy_dir_validated,
    _dkc_hook,
    _fs_key,
    _index_md_user_blocks_digest,
    _is_protected_kb_rel,
    _load_state,
    _new_tx_id,
    _norm_root_kb_dir,
    _resolve_kb_rel_strict,
    _scan_kb_files,
    _scan_skill_files,
    _scan_sources,
    _tx_lock,
    _validate_proposed_dir,
    _validate_rel_key,
)
from _dkc_diff import _diff_changes_internal  # noqa: E402
from _dkc_rollback import _rollback_tx_unlocked  # noqa: E402

def _create_backup_unlocked(
    kb_dir: Path,
    project_root: Path,
    state: dict[str, Any],
    managed: set[str],
    *,
    for_tx: bool = False,
) -> dict[str, Any]:
    db_path = kb_dir / "kb.sqlite"
    if db_path.is_file():
        BKI.checkpoint_sqlite_if_exists(db_path, project_root=project_root)

    tx_id = _new_tx_id()
    kb_rel_norm = C.normalize_rel_posix(kb_dir, project_root)
    bk_root = C.resolve_kb_dir(project_root, f"{kb_rel_norm}/backups/{tx_id}", allow_missing=True)
    if bk_root.exists():
        raise RuntimeError(f"Backup tx_id collision: {tx_id}")
    bk_root.mkdir(parents=True, exist_ok=True)

    kb_before_files = _copy_dir_validated(
        kb_dir,
        bk_root / "kb",
        project_root,
        exclude_dirs=_SKIP_KB_DIRS,
        use_sqlite_backup=True,
    )
    rs_bk = bk_root / "kb" / "research-state.json"
    if rs_bk.is_file():
        rs_bk.unlink()
        kb_before_files.pop("research-state.json", None)
    kb_hash = C.tree_sha256(bk_root / "kb")

    managed_low = {n.lower() for n in managed}
    central_low = {n.lower() for n in C.CENTRAL_V5_SKILL_NAMES}
    backed_skills: dict[str, dict[str, Any]] = {}
    for sname in sorted(state["generated_skills"]):
        if sname.lower() in managed_low or sname.lower() in central_low:
            continue
        sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
        if sd.is_dir() and not C.is_reparse_point(sd):
            fhashes = _copy_dir_validated(sd, bk_root / "skills" / sname, project_root)
            backed_skills[sname] = {
                "tree_sha256": C.tree_sha256(bk_root / "skills" / sname),
                "files": fhashes,
            }

    kb_after_init: dict[str, str] = {}
    after_skills_init: dict[str, dict[str, Any]] = {}
    if not for_tx:
        # Standalone backup MUST record live post-backup hashes so rollback refuses post-backup user edits (R2-02).
        kb_after_init = _scan_kb_files(kb_dir)
        state_p = kb_dir / "state.json"
        if state_p.is_file() and not C.is_reparse_point(state_p):
            kb_after_init["state.json"] = C.sha256_file(state_p)
        for sname, sinfo in backed_skills.items():
            sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
            if sd.is_dir() and not C.is_reparse_point(sd):
                after_skills_init[sname] = {
                    "tree_sha256": C.tree_sha256(sd),
                    "files": _scan_skill_files(sd),
                }

    journal = {
        "schema_version": "2.0.0",
        "tx_id": tx_id,
        "tx_type": "apply_update" if for_tx else "backup",
        "phase": "staging" if for_tx else "committed",
        "project_root_tag": project_root.name,
        "generation_id": state["generation_id"],
        "created_utc": C.utc_now_iso(),
        "kb_tree_sha256": kb_hash,
        "kb_before_files": kb_before_files,
        "kb_after_files": kb_after_init,
        "index_md_user_blocks_sha256": (_index_md_user_blocks_digest(kb_dir) if not for_tx else None),
        "kb_created_files": [],
        "kb_touched_files": [],
        "kb_written_hashes": {},
        "backed_skills": backed_skills,
        "after_skills": after_skills_init,
        "created_skills": [],
        "touched_skills": {},
    }
    C.atomic_write_json(bk_root / "journal.json", journal, project_root=project_root)
    return {"status": "OK", "tx_id": tx_id, "kb_tree_sha256": kb_hash, "backed_skills": sorted(backed_skills)}


def create_backup(project_root: Path, kb_rel: str = ".domain-kb", *, allow_unexcluded: bool = False) -> dict[str, Any]:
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
        _assert_no_pending_tx(kb_dir, project_root=project_root)
        state = _load_state(kb_dir, project_root)
        managed = C.read_installed_skills_ledger(project_root)
        return _dkc_hook("_create_backup_unlocked", _create_backup_unlocked)(kb_dir, project_root, state, managed)


def _write_conflict_diff(conflict_path: Path, live_text: str, proposed_text: str, rel_label: str, project_root: Path) -> None:
    diff_lines = list(
        difflib.unified_diff(
            live_text.splitlines(True),
            proposed_text.splitlines(True),
            fromfile=f"live/{rel_label}",
            tofile=f"proposed/{rel_label}",
        )
    )
    C.atomic_write_text(conflict_path, "".join(diff_lines), project_root=project_root)


def _stage_proposed_tree(proposed_dir: Path, root_subdir: str) -> dict[str, bytes]:
    base = proposed_dir / root_subdir
    out: dict[str, bytes] = {}
    if not os.path.lexists(base):
        return out
    if C.is_reparse_point(base) or not base.is_dir():
        raise ValueError(f"ReparsePoint or invalid directory refused inside proposed/{root_subdir}")
    seen_keys: dict[str, str] = {}
    for cur_root, dirnames, filenames in os.walk(base, topdown=True, followlinks=False):
        wr = Path(cur_root)
        bad_dirs = [d for d in dirnames if d != "__pycache__" and C.is_reparse_point(wr / d)]
        if bad_dirs:
            raise ValueError(f"ReparsePoint directory refused inside proposed-dir: {bad_dirs[0]}")
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for fn in sorted(filenames):
            if fn.endswith(".pyc"):
                continue
            fp = wr / fn
            if C.is_reparse_point(fp):
                raise ValueError(f"ReparsePoint refused inside proposed-dir: {fp.name}")
            rel = fp.relative_to(base).as_posix()
            fk = _fs_key(rel)
            if fk in seen_keys:
                raise ValueError(f"CASE_COLLISION_REFUSED: proposed/{root_subdir} '{rel}' collides with '{seen_keys[fk]}'")
            seen_keys[fk] = rel
            out[rel] = fp.read_bytes()
    return out


def apply_update(
    project_root: Path,
    proposed_dir: Path,
    kb_rel: str = ".domain-kb",
    *,
    dry_run: bool = False,
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    kb_dir, kb_rel_norm = _norm_root_kb_dir(project_root, kb_rel, allow_missing=False)
    _validate_proposed_dir(proposed_dir)
    if not dry_run:
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)

    def _plan(state: dict[str, Any], managed: set[str]) -> dict[str, Any]:
        diff, classified_live_kb, classified_live_skills = _dkc_hook("_diff_changes_internal", _diff_changes_internal)(
            project_root, kb_rel, proposed_dir=proposed_dir
        )
        # Refuse update on generation drift (R2-03).
        if diff["generation_drifts"]:
            raise ValueError(f"DRIFT_GENERATION_ID: reconcile drift before apply-update: {', '.join(diff['generation_drifts'])}")
        # Stage all proposed payloads ONCE into memory (R2-05).
        prop_skills_bytes = _stage_proposed_tree(proposed_dir, "skills")
        prop_kb_bytes = _stage_proposed_tree(proposed_dir, "kb")
        central_low = {n.lower() for n in C.CENTRAL_V5_SKILL_NAMES}
        managed_low = {n.lower() for n in managed}
        skills_root_live = project_root / ".agents" / "skills"
        live_skill_names: list[str] = []
        if skills_root_live.is_dir() and not C.is_reparse_point(skills_root_live):
            live_skill_names = sorted(d.name for d in skills_root_live.iterdir() if d.is_dir() and not C.is_reparse_point(d))
        skill_slug_case_map = _build_case_map(set(state["generated_skills"]) | set(live_skill_names), "plan.skills")
        gen_skill_keys = {_fs_key(k) for k in state["generated_skills"]}
        live_kb_scan = _scan_kb_files(kb_dir)
        kb_case_map = _build_case_map(set(state["kb_files"]) | set(live_kb_scan) | set(diff["kb_files"]), "plan.kb")

        planned_skill_writes: list[tuple[str, str, bytes, str | None]] = []
        planned_skill_conflicts: list[tuple[str, str, bytes]] = []
        planned_kb_writes: list[tuple[str, bytes, str | None]] = []
        planned_kb_conflicts: list[tuple[str, bytes]] = []
        created_skills: set[str] = set()
        actions: list[dict[str, str]] = []
        conflicts: list[str] = []
        preserved: list[str] = []
        updated: list[str] = []

        # Partition proposed skill payloads by canonical skill slug.
        by_skill: dict[str, dict[str, bytes]] = {}
        seen_prop_slugs: dict[str, str] = {}
        for rel, data in sorted(prop_skills_bytes.items()):
            parts = rel.split("/", 1)
            if len(parts) != 2:
                continue
            raw_sname, srel = parts
            if srel == C.BUILDER_META_FILENAME:
                continue
            sfk = _fs_key(raw_sname)
            if sfk in seen_prop_slugs and seen_prop_slugs[sfk] != raw_sname:
                raise ValueError(f"CASE_COLLISION_REFUSED: proposed skill '{raw_sname}' collides with '{seen_prop_slugs[sfk]}'")
            seen_prop_slugs[sfk] = raw_sname
            canon_sname = skill_slug_case_map.get(sfk, raw_sname)
            by_skill.setdefault(canon_sname, {})[srel] = data

        for sname, raw_file_map in sorted(by_skill.items()):
            if sname.lower() in managed_low or sname.lower() in central_low:
                raise ValueError(f"UNMANAGED_REFUSED: proposed update collides with central/managed skill '{sname}'")
            dest_skill = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
            if dest_skill.exists() and _fs_key(sname) not in gen_skill_keys:
                raise ValueError(f"UNMANAGED_REFUSED: existing skill '{sname}' is not owned by domain-skill-builder")
            skill_deleted_by_user = (_fs_key(sname) in gen_skill_keys) and (not dest_skill.exists())
            if not dest_skill.exists() and not skill_deleted_by_user:
                created_skills.add(sname)
            srel_case_map = _build_case_map(
                set(state["generated_skills"].get(sname, {}).get("files", {}))
                | set(_scan_skill_files(dest_skill) if dest_skill.is_dir() else {}),
                f"plan.skill.{sname}",
            )
            fstatuses = diff["skill_files"].get(sname, {})
            cls_skill_hashes = classified_live_skills.get(sname, {})
            for raw_srel, data in sorted(raw_file_map.items()):
                srel = srel_case_map.get(_fs_key(raw_srel), raw_srel)
                _validate_rel_key(srel, f"proposed.skills.{sname}")
                dst = C.safe_resolve_within(project_root, dest_skill / srel, allow_missing=True, refuse_hardlink=True)
                pre_hash = cls_skill_hashes.get(srel)
                cur_disk = C.sha256_file(dst) if dst.is_file() else None
                if cur_disk != pre_hash:
                    raise RuntimeError(f"CONCURRENT_MODIFICATION detected on skill file during planning: {sname}/{srel}")
                st = fstatuses.get(srel, "USER_MODIFIED_PRESERVE" if skill_deleted_by_user else "SAFE_TO_UPDATE")
                if skill_deleted_by_user and st == "SAFE_TO_UPDATE":
                    st = "USER_MODIFIED_PRESERVE"
                target_label = f".agents/skills/{sname}/{srel}"
                actions.append({"target": target_label, "classification": st})
                if st == "USER_MODIFIED_PRESERVE":
                    preserved.append(target_label)
                elif st == "CONFLICT_USER_AND_SOURCE":
                    conflicts.append(target_label)
                    planned_skill_conflicts.append((sname, srel, data))
                else:
                    updated.append(target_label)
                    planned_skill_writes.append((sname, srel, data, pre_hash))

        # Three-way preservation on canonicalized & protected KB files (R2-04, R3-10, R1-26, R2-12, R2-13).
        for raw_krel, data in sorted(prop_kb_bytes.items()):
            krel = kb_case_map.get(_fs_key(raw_krel), raw_krel)
            if _is_protected_kb_rel(krel):
                continue
            _validate_rel_key(krel, "proposed.kb")
            dst = C.safe_resolve_within(project_root, kb_dir / krel, allow_missing=True, refuse_hardlink=True)
            pre_hash = classified_live_kb.get(krel)
            cur_disk = C.sha256_file(dst) if dst.is_file() else None
            if cur_disk != pre_hash:
                raise RuntimeError(f"CONCURRENT_MODIFICATION detected on KB file during planning: {krel}")
            st = diff["kb_files"].get(krel, "SAFE_TO_UPDATE")
            target_label = f"{C.normalize_rel_posix(kb_dir, project_root)}/{krel}"
            actions.append({"target": target_label, "classification": st})
            if st == "USER_MODIFIED_PRESERVE":
                preserved.append(target_label)
            elif st == "CONFLICT_USER_AND_SOURCE":
                conflicts.append(target_label)
                planned_kb_conflicts.append((krel, data))
            else:
                updated.append(target_label)
                planned_kb_writes.append((krel, data, pre_hash))

        return {
            "diff": diff,
            "actions": actions,
            "updated": updated,
            "preserved": preserved,
            "conflicts": conflicts,
            "created_skills": sorted(created_skills),
            "skill_writes": planned_skill_writes,
            "skill_conflicts": planned_skill_conflicts,
            "kb_writes": planned_kb_writes,
            "kb_conflicts": planned_kb_conflicts,
        }

    if dry_run:
        state = _load_state(kb_dir, project_root)
        managed = C.read_installed_skills_ledger(project_root)
        plan = _plan(state, managed)
        return {
            "status": "DRY_RUN",
            "updated": plan["updated"],
            "preserved": plan["preserved"],
            "conflicts": plan["conflicts"],
            "actions": plan["actions"],
        }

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
        _assert_no_pending_tx(kb_dir, project_root=project_root)
        state = _load_state(kb_dir, project_root)
        managed = C.read_installed_skills_ledger(project_root)
        plan = _plan(state, managed)

        bk = _dkc_hook("_create_backup_unlocked", _create_backup_unlocked)(kb_dir, project_root, state, managed, for_tx=True)
        tx_id = bk["tx_id"]
        bk_root = C.resolve_kb_dir(project_root, f"{kb_rel_norm}/backups/{tx_id}", allow_missing=False)
        journal_path = bk_root / "journal.json"
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        managed_low = {n.lower() for n in managed}
        central_low = {n.lower() for n in C.CENTRAL_V5_SKILL_NAMES}

        try:
            # Recheck live hashes BEFORE flipping phase to 'swapping' (R2-05: 0 writes on concurrent edit!).
            for krel, _data, pre_hash in plan["kb_writes"]:
                dst = _resolve_kb_rel_strict(project_root, kb_dir, krel, "plan.kb_writes")
                cur = C.sha256_file(dst) if dst.is_file() else None
                if cur != pre_hash:
                    raise RuntimeError(f"CONCURRENT_MODIFICATION detected on KB file: {krel}")
            for sname, srel, _data, pre_hash in plan["skill_writes"]:
                dst = C.safe_resolve_within(project_root, C.resolve_builder_skill_dir(project_root, sname, allow_missing=True) / srel, allow_missing=True, refuse_hardlink=True)
                cur = C.sha256_file(dst) if dst.is_file() else None
                if cur != pre_hash:
                    raise RuntimeError(f"CONCURRENT_MODIFICATION detected on skill file: {sname}/{srel}")

            journal["phase"] = "swapping"
            C.atomic_write_json(journal_path, journal, project_root=project_root)

            new_gen_id = _new_tx_id()
            conflict_dir = C.resolve_kb_dir(project_root, f"{kb_rel_norm}/conflicts", allow_missing=True)

            # Write-ahead journaled KB writes & conflicts (re-verify pre_hash before AND after journal write, R1-27, R2-13)
            kb_written_byte_hashes: dict[str, str] = {}
            for krel, data, pre_hash in plan["kb_writes"]:
                dst = _resolve_kb_rel_strict(project_root, kb_dir, krel, "apply.kb_writes")
                cur = C.sha256_file(dst) if dst.is_file() else None
                if cur != pre_hash:
                    raise RuntimeError(f"CONCURRENT_MODIFICATION detected on KB file: {krel}")
                data_hash = C.sha256_bytes(data)
                if krel not in journal["kb_touched_files"]:
                    journal["kb_touched_files"].append(krel)
                if pre_hash is None and krel not in journal["kb_created_files"]:
                    journal["kb_created_files"].append(krel)
                journal["kb_written_hashes"][krel] = data_hash
                C.atomic_write_json(journal_path, journal, project_root=project_root)
                cur_post_j = C.sha256_file(dst) if dst.is_file() else None
                if cur_post_j != pre_hash:
                    raise RuntimeError(f"CONCURRENT_MODIFICATION detected after journal on KB file: {krel}")
                C.atomic_write_bytes(dst, data, project_root=project_root)
                kb_written_byte_hashes[krel] = data_hash
            for krel, data in plan["kb_conflicts"]:
                dst = _resolve_kb_rel_strict(project_root, kb_dir, krel, "apply.kb_conflicts")
                live_txt = dst.read_text(encoding="utf-8", errors="replace") if dst.is_file() else ""
                prop_txt = data.decode("utf-8", errors="replace")
                diff_p = conflict_dir / _conflict_diff_name("kb", krel, tx_id)
                _write_conflict_diff(diff_p, live_txt, prop_txt, f"kb/{krel}", project_root)

            # Write-ahead journaled skill writes & conflicts (re-verify pre_hash before AND after journal write, R1-27, R2-13)
            touched_skills = sorted(
                {s for s, _, _, _ in plan["skill_writes"]} | {s for s, _, _ in plan["skill_conflicts"]}
            )
            written_skill_hashes: dict[str, dict[str, str]] = {}
            for sname, srel, data, pre_hash in plan["skill_writes"]:
                if sname.lower() in managed_low or sname.lower() in central_low:
                    raise ValueError(f"UNMANAGED_REFUSED: cannot write central/managed skill '{sname}'")
                sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
                sd.mkdir(parents=True, exist_ok=True)
                dst = C.safe_resolve_within(project_root, sd / srel, allow_missing=True, refuse_hardlink=True)
                cur = C.sha256_file(dst) if dst.is_file() else None
                if cur != pre_hash:
                    raise RuntimeError(f"CONCURRENT_MODIFICATION detected on skill file: {sname}/{srel}")
                data_hash = C.sha256_bytes(data)
                srec_j = journal["touched_skills"].setdefault(
                    sname,
                    {"created": sname in plan["created_skills"], "created_files": [], "written_files": {}, "meta_written": False, "meta_hash": None},
                )
                if sname in plan["created_skills"] and sname not in journal["created_skills"]:
                    journal["created_skills"].append(sname)
                if pre_hash is None and srel not in srec_j.setdefault("created_files", []):
                    srec_j["created_files"].append(srel)
                srec_j["written_files"][srel] = data_hash
                C.atomic_write_json(journal_path, journal, project_root=project_root)
                cur_post_j = C.sha256_file(dst) if dst.is_file() else None
                if cur_post_j != pre_hash:
                    raise RuntimeError(f"CONCURRENT_MODIFICATION detected after journal on skill file: {sname}/{srel}")
                C.atomic_write_bytes(dst, data, project_root=project_root)
                written_skill_hashes.setdefault(sname, {})[srel] = data_hash
            for sname, srel, data in plan["skill_conflicts"]:
                sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
                dst = sd / srel
                live_txt = dst.read_text(encoding="utf-8", errors="replace") if dst.is_file() else ""
                prop_txt = data.decode("utf-8", errors="replace")
                diff_p = conflict_dir / _conflict_diff_name(sname, srel, tx_id)
                _write_conflict_diff(diff_p, live_txt, prop_txt, f"{sname}/{srel}", project_root)

            # Never touch metadata of skills that moved into managed/central ownership (R2-03).
            for sname in sorted(set(state["generated_skills"]) | set(touched_skills)):
                if sname.lower() in managed_low or sname.lower() in central_low:
                    continue
                sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
                if not sd.is_dir():
                    continue
                srec_j = journal["touched_skills"].setdefault(
                    sname,
                    {"created": sname in plan["created_skills"], "written_files": {}, "meta_written": False, "meta_hash": None},
                )
                meta = {
                    "generator": C.GENERATOR_ID,
                    "generator_version": C.GENERATOR_VERSION,
                    "skill_name": sname,
                    "kb_dir": C.normalize_rel_posix(kb_dir, project_root),
                    "generation_id": new_gen_id,
                    "updated_utc": C.utc_now_iso(),
                }
                meta_bytes = (json.dumps(meta, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
                srec_j["meta_written"] = True
                srec_j["meta_hash"] = C.sha256_bytes(meta_bytes)
                C.atomic_write_json(journal_path, journal, project_root=project_root)
                meta_p = sd / C.BUILDER_META_FILENAME
                C.atomic_write_bytes(meta_p, meta_bytes, project_root=project_root)

            # Update baselines from staged payload hashes (R2-04, R1-27):
            new_kb_baseline = dict(state["kb_files"])
            for krel, bhash in kb_written_byte_hashes.items():
                new_kb_baseline[krel] = bhash

            new_gen_state: dict[str, Any] = {}
            after_skills_meta: dict[str, dict[str, Any]] = {}
            for sname in sorted(set(state["generated_skills"]) | set(touched_skills)):
                if sname.lower() in managed_low or sname.lower() in central_low:
                    continue
                sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=True)
                if not sd.is_dir():
                    if sname in state["generated_skills"]:
                        new_gen_state[sname] = state["generated_skills"][sname]
                    continue
                prev_files = dict(state["generated_skills"].get(sname, {}).get("files", {}))
                for srel, shash in written_skill_hashes.get(sname, {}).items():
                    prev_files[srel] = shash
                new_gen_state[sname] = {
                    "files": prev_files,
                    "tree_sha256": C.tree_sha256(sd, exclude_names=frozenset({C.BUILDER_META_FILENAME})),
                    "generation_id": new_gen_id,
                }
                after_skills_meta[sname] = {
                    "tree_sha256": C.tree_sha256(sd),
                    "files": _scan_skill_files(sd),
                }

            if "state.json" not in journal["kb_touched_files"]:
                journal["kb_touched_files"].append("state.json")
            C.atomic_write_json(journal_path, journal, project_root=project_root)

            new_state = {
                "schema_version": C.STATE_SCHEMA_VERSION,
                "project_root_tag": project_root.name,
                "generator": C.GENERATOR_ID,
                "generator_version": C.GENERATOR_VERSION,
                "generation_id": new_gen_id,
                "updated_utc": C.utc_now_iso(),
                "sources": _scan_sources(project_root),
                "kb_files": new_kb_baseline,
                "generated_skills": new_gen_state,
            }
            state_bytes = (json.dumps(new_state, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
            journal["kb_written_hashes"]["state.json"] = C.sha256_bytes(state_bytes)
            C.atomic_write_json(journal_path, journal, project_root=project_root)
            C.atomic_write_bytes(kb_dir / "state.json", state_bytes, project_root=project_root)

            kb_after_files = _scan_kb_files(kb_dir)
            kb_after_files["state.json"] = C.sha256_file(kb_dir / "state.json")
            journal["phase"] = "committed"
            journal["new_generation_id"] = new_gen_id
            journal["kb_after_files"] = kb_after_files
            journal["after_skills"] = after_skills_meta
            journal["index_md_user_blocks_sha256"] = _index_md_user_blocks_digest(kb_dir)
            C.atomic_write_json(journal_path, journal, project_root=project_root)
        except Exception:
            _dkc_hook("_rollback_tx_unlocked", _rollback_tx_unlocked)(project_root, kb_dir, tx_id, allow_swapping=True)
            raise

    return {"status": "COMMITTED", "tx_id": tx_id, "updated": plan["updated"], "preserved": plan["preserved"], "conflicts": plan["conflicts"]}
