"""Source drift detection, three-way merge diff, snapshot, backup, transactional apply, and rollback for .domain-kb."""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterator

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402
import build_knowledge_index as BKI  # noqa: E402
import git_privacy as GP  # noqa: E402
from _dkc_scan import (  # noqa: E402
    _bind_facade,
    _dkc_hook,
    _TX_ID_RE,
    _SHA256_RE,
    _SKIP_KB_DIRS,
    _SKIP_KB_FILES,
    _LOCK_FILENAMES,
    _JOURNAL_PHASES,
    _strip_dot_slash,
    _is_case_insensitive_fs,
    _fs_key,
    _PROTECTED_KB_PREFIX_NAMES,
    _is_protected_kb_rel,
    _build_case_map,
    _safe_backups_dir,
    _validate_proposed_dir,
    _index_md_user_blocks_digest,
    _new_tx_id,
    _pid_is_alive,
    _try_reclaim_stale_lock,
    _tx_lock,
    _assert_no_pending_tx,
    _conflict_diff_name,
    _scan_sources,
    _scan_kb_files,
    _scan_skill_files,
    _validate_rel_key,
    _resolve_kb_rel_strict,
    _norm_root_kb_dir,
    _load_state,
    _source_topic_map,
    _extract_source_rel_paths,
    _infer_registry_role,
    _copy_dir_validated,
)
from _dkc_stale import (  # noqa: E402
    _find_stale_supplementary_mappings,
    _find_stale_claims,
    _discover_builder_skills,
)
from _dkc_diff import (  # noqa: E402
    take_snapshot,
    _classify_three_way,
    _diff_changes_internal,
    diff_changes,
)
from _dkc_rollback import (  # noqa: E402
    _validate_journal,
    _rollback_tx_unlocked,
    inspect_pending_tx,
    rollback_tx,
    recover_interrupted,
)
from _dkc_tx import (  # noqa: E402
    _create_backup_unlocked,
    create_backup,
    _write_conflict_diff,
    _stage_proposed_tree,
    apply_update,
)

def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Three-way incremental updater & backup manager for domain-skill-builder.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_snap = sub.add_parser("snapshot")
    p_snap.add_argument("--project-root", required=True)
    p_snap.add_argument("--kb-dir", default=".domain-kb")
    p_snap.add_argument("--skills", help="Comma-separated builder-owned skill names.")
    p_snap.add_argument("--adopt-new", action="store_true", help="Explicitly claim brand-new generated skill folders lacking metadata.")

    p_diff = sub.add_parser("diff")
    p_diff.add_argument("--project-root", required=True)
    p_diff.add_argument("--kb-dir", default=".domain-kb")
    p_diff.add_argument("--proposed-dir", help="Optional proposed update dir (containing skills/ and/or kb/).")
    p_diff.add_argument("--format", choices=("json", "compact"), default="json")

    p_bk = sub.add_parser("backup")
    p_bk.add_argument("--project-root", required=True)
    p_bk.add_argument("--kb-dir", default=".domain-kb")

    p_ap = sub.add_parser("apply-update")
    p_ap.add_argument("--project-root", required=True)
    p_ap.add_argument("--proposed-dir", required=True)
    p_ap.add_argument("--kb-dir", default=".domain-kb")
    p_ap.add_argument("--dry-run", action="store_true")

    p_rb = sub.add_parser("rollback")
    p_rb.add_argument("--project-root", required=True)
    p_rb.add_argument("--tx-id", required=True)
    p_rb.add_argument("--kb-dir", default=".domain-kb")
    p_rb.add_argument("--force", action="store_true", help="Explicitly overwrite post-commit changes when restoring a backup.")

    p_rec = sub.add_parser("recover")
    p_rec.add_argument("--project-root", required=True)
    p_rec.add_argument("--kb-dir", default=".domain-kb")
    p_rec.add_argument("--no-break-stale-lock", action="store_true", help="Do not reclaim a dead-PID .tx.lock file.")

    args = parser.parse_args(argv)
    try:
        root = C.resolve_project_root(args.project_root)
        if args.cmd == "snapshot":
            ex = args.skills.split(",") if args.skills else None
            res = take_snapshot(root, args.kb_dir, ex, adopt_new=args.adopt_new)
        elif args.cmd == "diff":
            prop = Path(os.path.abspath(args.proposed_dir)) if args.proposed_dir else None
            res = diff_changes(root, args.kb_dir, proposed_dir=prop)
            if args.format == "compact":
                lines = [
                    f"KB_DIFF gen={res['generation_id']} has_changes={res['has_changes']}",
                    f"SOURCES added={len(res['sources']['added'])} modified={len(res['sources']['modified'])} stale={len(res['sources']['deleted_stale'])}",
                    f"LOCAL_FIRST_DIFF primary_changed={len(res.get('primary_sources_changed', []))} stale_supp={len(res.get('stale_supplementary_mappings', []))} reassess_supp={len(res.get('reassess_supplementary_sources', []))}",
                    f"TOPICS_IMPACTED={','.join(res['impacted_topics']) or 'none'} DRIFTS={','.join(res['generation_drifts']) or 'none'}",
                ]
                for sn, fmap in res["skill_files"].items():
                    non_safe = [f"{k}={v}" for k, v in fmap.items() if v != "SAFE_TO_UPDATE"]
                    if non_safe:
                        lines.append(f"SKILL {sn}: {', '.join(non_safe)}")
                kb_non_safe = [f"{k}={v}" for k, v in res["kb_files"].items() if v != "SAFE_TO_UPDATE"]
                if kb_non_safe:
                    lines.append(f"KB: {', '.join(kb_non_safe[:15])}")
                print("\n".join(lines))
                return 0
        elif args.cmd == "backup":
            res = create_backup(root, args.kb_dir)
        elif args.cmd == "apply-update":
            prop = Path(os.path.abspath(args.proposed_dir))
            if C.is_reparse_point(prop):
                raise ValueError("ReparsePoint proposed-dir refused")
            res = apply_update(root, prop, args.kb_dir, dry_run=args.dry_run)
        elif args.cmd == "rollback":
            res = rollback_tx(root, args.tx_id, args.kb_dir, force=args.force)
        else:
            res = recover_interrupted(root, args.kb_dir, break_stale_lock=not args.no_break_stale_lock)
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 1 if res.get("recovery_incomplete") else 0
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


_FACADE_NS = globals()
for _exp_name in (
    "_fs_key",
    "_is_protected_kb_rel",
    "_build_case_map",
    "_scan_sources",
    "_scan_kb_files",
    "_scan_skill_files",
    "take_snapshot",
    "_diff_changes_internal",
    "diff_changes",
    "_create_backup_unlocked",
    "create_backup",
    "apply_update",
    "_rollback_tx_unlocked",
    "inspect_pending_tx",
    "rollback_tx",
    "recover_interrupted",
    "main",
):
    _FACADE_NS[_exp_name] = _bind_facade(_FACADE_NS[_exp_name], _FACADE_NS)


if __name__ == "__main__":
    raise SystemExit(main())
