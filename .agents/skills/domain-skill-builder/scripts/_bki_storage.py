"""SQLite FTS5 storage, atomic index build, checkpointing, and INDEX.md rendering for build_knowledge_index."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import uuid
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _bki_authority as _ba  # noqa: E402
import _bki_chunking as _bc  # noqa: E402
import _bki_query_expand as _bqe  # noqa: E402
import _common as C  # noqa: E402
import _evidence as E  # noqa: E402
import git_privacy as GP  # noqa: E402


def checkpoint_sqlite_if_exists(db_path: Path, project_root: Path | None = None) -> None:
    if not os.path.lexists(db_path):
        return
    if project_root is not None:
        C.safe_resolve_within(project_root, db_path, allow_missing=False, refuse_hardlink=True)
    elif C.is_reparse_point(db_path):
        raise ValueError("ReparsePoint SQLite DB refused")
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        mode = conn.execute("PRAGMA journal_mode").fetchone()
        if mode and str(mode[0]).lower() == "wal":
            row = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if not row or row[0] != 0 or row[1] != row[2]:
                raise RuntimeError(f"WAL checkpoint incomplete/busy: {row}")
            new_mode = conn.execute("PRAGMA journal_mode=DELETE").fetchone()
            if new_mode and str(new_mode[0]).lower() != "delete":
                raise RuntimeError(f"Failed to leave WAL mode: {new_mode}")
        conn.commit()
    finally:
        conn.close()


def backup_sqlite_safe(src_db: Path, dst_db: Path, project_root: Path) -> None:
    C.safe_resolve_within(project_root, src_db, allow_missing=False, refuse_hardlink=True)
    C.safe_resolve_within(project_root, dst_db, allow_missing=True, refuse_hardlink=True)
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    tmp_dst = dst_db.with_suffix(dst_db.suffix + ".tmp")
    C.safe_resolve_within(project_root, tmp_dst, allow_missing=True, refuse_hardlink=True)
    if tmp_dst.exists():
        tmp_dst.unlink()
    src_conn = sqlite3.connect(str(src_db), timeout=5.0)
    dst_conn = sqlite3.connect(str(tmp_dst), timeout=5.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.execute("PRAGMA journal_mode=DELETE")
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()
    os.replace(tmp_dst, dst_db)


def _remove_stale_sqlite(project_root: Path, kb_dir: Path) -> None:
    for fn in ("kb.sqlite", "kb.sqlite-wal", "kb.sqlite-shm"):
        cand = kb_dir / fn
        if os.path.lexists(cand):
            C.safe_resolve_within(project_root, cand, allow_missing=False, refuse_hardlink=True)
            cand.unlink()


def _build_sqlite(
    project_root: Path,
    db_path: Path,
    chunks: list[dict[str, Any]],
    index_gen_id: str,
    *,
    local_foundation_present: bool = False,
    index_json_sha256: str = "",
    indexed_source_hashes: dict[str, dict[str, Any]] | None = None,
    indexed_kb_artifacts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    C.safe_resolve_within(project_root, db_path, allow_missing=True, refuse_hardlink=True)
    tmp_db = db_path.parent / f".kb.sqlite.{uuid.uuid4().hex[:8]}.tmp"
    C.safe_resolve_within(project_root, tmp_db, allow_missing=True, refuse_hardlink=True)
    if tmp_db.exists():
        tmp_db.unlink()
    conn = sqlite3.connect(str(tmp_db))
    try:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.executescript(
            """
            CREATE TABLE kb_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chunk_id TEXT UNIQUE NOT NULL,
                rel_path TEXT NOT NULL,
                section_title TEXT NOT NULL,
                chunk_type TEXT NOT NULL,
                is_metadata_only INTEGER NOT NULL,
                evidence_posture TEXT NOT NULL,
                body TEXT NOT NULL,
                body_ascii TEXT NOT NULL,
                identifiers TEXT NOT NULL,
                epistemic_tags TEXT NOT NULL,
                source_ids TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                source_role TEXT NOT NULL,
                source_origin TEXT NOT NULL,
                primary_source_ids TEXT NOT NULL,
                linked_primary_source_ids TEXT NOT NULL,
                supplementary_source_ids TEXT NOT NULL,
                conflict_status TEXT NOT NULL,
                has_safety_warning INTEGER NOT NULL,
                canonical_work_ids TEXT NOT NULL,
                provenance_status TEXT NOT NULL,
                role_directive_warning TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE chunks_fts USING fts5(
                section_title,
                body,
                body_ascii,
                identifiers,
                content='chunks',
                content_rowid='id',
                tokenize='unicode61'
            );
            CREATE TRIGGER chunks_ai AFTER INSERT ON chunks BEGIN
                INSERT INTO chunks_fts(rowid, section_title, body, body_ascii, identifiers)
                VALUES (new.id, new.section_title, new.body, new.body_ascii, new.identifiers);
            END;
            CREATE TRIGGER chunks_ad AFTER DELETE ON chunks BEGIN
                INSERT INTO chunks_fts(chunks_fts, rowid, section_title, body, body_ascii, identifiers)
                VALUES('delete', old.id, old.section_title, old.body, old.body_ascii, old.identifiers);
            END;
            CREATE TRIGGER chunks_au AFTER UPDATE ON chunks BEGIN
                INSERT INTO chunks_fts(chunks_fts, rowid, section_title, body, body_ascii, identifiers)
                VALUES('delete', old.id, old.section_title, old.body, old.body_ascii, old.identifiers);
                INSERT INTO chunks_fts(rowid, section_title, body, body_ascii, identifiers)
                VALUES (new.id, new.section_title, new.body, new.body_ascii, new.identifiers);
            END;
            """
        )
        with conn:
            conn.execute("INSERT INTO kb_meta(key, value) VALUES ('index_generation_id', ?)", (index_gen_id,))
            conn.execute("INSERT INTO kb_meta(key, value) VALUES ('index_schema_version', ?)", (_ba.INDEX_SCHEMA_VERSION,))
            conn.execute(
                "INSERT INTO kb_meta(key, value) VALUES ('local_foundation_present', ?)",
                ("1" if local_foundation_present else "0",),
            )
            if index_json_sha256:
                conn.execute("INSERT INTO kb_meta(key, value) VALUES ('index_json_sha256', ?)", (index_json_sha256,))
            if indexed_source_hashes is not None:
                conn.execute(
                    "INSERT INTO kb_meta(key, value) VALUES ('indexed_source_hashes', ?)",
                    (json.dumps(indexed_source_hashes, ensure_ascii=False, sort_keys=True),),
                )
            if indexed_kb_artifacts is not None:
                conn.execute(
                    "INSERT INTO kb_meta(key, value) VALUES ('indexed_kb_artifacts', ?)",
                    (json.dumps(indexed_kb_artifacts, ensure_ascii=False, sort_keys=True),),
                )
            conn.executemany(
                """
                INSERT INTO chunks(
                    chunk_id, rel_path, section_title, chunk_type, is_metadata_only, evidence_posture,
                    body, body_ascii, identifiers, epistemic_tags, source_ids, content_sha256,
                    source_role, source_origin, primary_source_ids, linked_primary_source_ids,
                    supplementary_source_ids, conflict_status, has_safety_warning, canonical_work_ids,
                    provenance_status, role_directive_warning
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c["chunk_id"],
                        c["rel_path"],
                        c["section_title"],
                        c["chunk_type"],
                        1 if c["is_metadata_only"] else 0,
                        c["evidence_posture"],
                        c["body"],
                        c["body_ascii"],
                        c["identifiers"],
                        json.dumps(c["epistemic_tags"], ensure_ascii=False),
                        json.dumps(c["source_ids"], ensure_ascii=False),
                        c["content_sha256"],
                        c.get("source_role", "UNVERIFIED"),
                        c.get("source_origin", "UNKNOWN"),
                        json.dumps(c.get("primary_source_ids", []), ensure_ascii=False),
                        json.dumps(c.get("linked_primary_source_ids", []), ensure_ascii=False),
                        json.dumps(c.get("supplementary_source_ids", []), ensure_ascii=False),
                        c.get("conflict_status", "NONE"),
                        1 if c.get("has_safety_warning") else 0,
                        json.dumps(c.get("canonical_work_ids", []), ensure_ascii=False),
                        c.get("provenance_status", "PURE"),
                        c.get("role_directive_warning", ""),
                    )
                    for c in chunks
                ],
            )
            conn.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES('integrity-check', 1)")
        c_cnt = int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
    except Exception:
        conn.close()
        if tmp_db.exists():
            tmp_db.unlink()
        raise
    else:
        conn.close()
    os.replace(tmp_db, db_path)
    return {"sqlite_chunks": c_cnt, "fts_integrity": "OK"}


def _render_index_md(chunks: list[dict[str, Any]], backend: str, existing_md: str) -> str:
    notes_match = _ba._USER_NOTES_RE.search(existing_md) if existing_md else None
    user_notes = notes_match.group(1) if notes_match else (
        "<!-- USER-NOTES:START -->\n## User Notes (Preserved Across Rebuilds)\n\n"
        "Add manual notes here.\n<!-- USER-NOTES:END -->"
    )
    maps_match = _ba._DOMAIN_MAPS_RE.search(existing_md) if existing_md else None
    domain_maps = maps_match.group(1) if maps_match else ""

    by_file: dict[str, list[dict[str, Any]]] = {}
    for c in chunks:
        by_file.setdefault(c["rel_path"], []).append(c)

    lines = [
        "# Domain Knowledge Index",
        "",
        f"- **Updated (UTC):** `{C.utc_now_iso()}`",
        f"- **Index Schema:** `{_ba.INDEX_SCHEMA_VERSION}` | **Retrieval Backend:** `{backend}`",
        f"- **Indexed Chunks:** `{len(chunks)}` across `{len(by_file)}` file(s)",
        "",
        "## Indexed Sections",
        "",
        "| File | Chunks | Types | Source Roles | Source IDs | Epistemic Tags |",
        "|---|---:|---|---|---|---|",
    ]
    for rel in sorted(by_file):
        items = by_file[rel]
        ctypes = sorted({it["chunk_type"] for it in items})
        roles = sorted({it.get("source_role", "UNVERIFIED") for it in items})
        sids = sorted({s for it in items for s in it["source_ids"]})
        tags = sorted({t for it in items for t in it["epistemic_tags"]})
        lines.append(f"| `{rel}` | {len(items)} | {', '.join(ctypes)} | {', '.join(roles)} | {', '.join(sids) or '—'} | {', '.join(tags) or '—'} |")
    if domain_maps:
        lines.extend(["", domain_maps])
    lines.extend(
        [
            "",
            "## Retrieval Commands",
            "",
            "```text",
            'python -B ./scripts/build_knowledge_index.py search --project-root . --query "<term>" --limit 5 --format compact',
            'python -B ./scripts/build_knowledge_index.py fetch --project-root . --chunk-id "<id>" --format compact',
            "```",
            "",
            user_notes,
            "",
        ]
    )
    return "\n".join(lines)


def _index_lock(kb_dir: Path, project_root: Path):
    return C.kb_file_lock(
        kb_dir,
        project_root,
        ".index.lock",
        allow_stale_reclaim=True,
        retries=25,
        delay=0.05,
        err_msg="Concurrent index build lock held (.domain-kb/.index.lock)",
    )


def build_index(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    *,
    force_fallback: bool = False,
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=True, allow_subdirs=False)
    kb_dir.mkdir(parents=True, exist_ok=True)
    with C.kb_file_lock(
        kb_dir,
        project_root,
        ".tx.lock",
        allow_stale_reclaim=True,
        retries=25,
        delay=0.05,
        err_msg="Concurrent transaction lock held (.domain-kb/.tx.lock)",
    ), _index_lock(kb_dir, project_root):
        chunks: list[dict[str, Any]] = []
        reg_res: dict[str, Any] | None = None
        indexed_kb_artifacts: dict[str, Any] = {}
        for _attempt in range(3):
            chunks, reg_res, indexed_kb_artifacts = _bc._collect_kb_chunks_with_snapshot(kb_dir, project_root)
            if not _bqe.detect_kb_artifact_drift(kb_dir, indexed_kb_artifacts):
                break
        else:
            raise RuntimeError("INDEX_BUILD_CONCURRENT_DRIFT: KB markdown or claims.json changed during build")
        fts_ok = _ba.fts5_available()
        use_fts5 = (not force_fallback) and fts_ok
        backend = "sqlite-fts5" if use_fts5 else "json-fallback"
        index_gen_id = uuid.uuid4().hex[:16]
        local_foundation_present = bool(
            (reg_res and any(E.is_valid_primary_source(s) for s in reg_res["sources_by_id"].values()))
            or any(c.get("source_role") == "PRIMARY_USER_MATERIAL" for c in chunks)
        )
        build_warnings = sorted({str(c.get("role_directive_warning") or "") for c in chunks if str(c.get("role_directive_warning") or "").strip()})
        indexed_source_hashes: dict[str, dict[str, Any]] = {}
        if reg_res is not None:
            elig_map = reg_res.get("eligibility_by_id", {})
            for sid, src in sorted(reg_res["sources_by_id"].items()):
                elig = elig_map.get(sid) or {}
                indexed_source_hashes[str(sid)] = {
                    "content_hash": str(src.get("content_hash") or "").strip().lower(),
                    "local_path": str(src.get("local_path") or "").strip(),
                    "verification_status": str(src.get("verification_status") or ""),
                    "publication_stage": str(src.get("publication_stage") or "PUBLISHED").upper(),
                    "semantic_review_status": str(src.get("semantic_review_status") or ""),
                    "historical_use_only": bool(src.get("historical_use_only", False)),
                    "eligibility_tier": str(elig.get("tier") or ""),
                    "substantive_eligible": bool(elig.get("substantive_eligible", False)),
                    "effective_depth": str(elig.get("effective_depth") or ""),
                    "conflict_status": str(src.get("conflict_status") or "NONE"),
                    "conflict_with": list(src.get("conflict_with") or []),
                    "primary_source_ids": list(src.get("primary_source_ids") or []),
                    "authority_scope": str(src.get("authority_scope") or "UNSCOPED"),
                    "safety_critical": bool(E.is_safety_override_source(src)),
                }
        if _bqe.detect_kb_artifact_drift(kb_dir, indexed_kb_artifacts):
            raise RuntimeError("INDEX_BUILD_CONCURRENT_DRIFT: KB markdown or claims.json changed before index publish")
        index_payload = {
            "schema_version": _ba.INDEX_SCHEMA_VERSION,
            "index_generation_id": index_gen_id,
            "updated_utc": C.utc_now_iso(),
            "backend": backend,
            "fts5_available": fts_ok,
            "local_foundation_present": local_foundation_present,
            "warning_count": len(build_warnings),
            "warnings": build_warnings,
            "chunk_count": len(chunks),
            "indexed_source_hashes": indexed_source_hashes,
            "indexed_kb_artifacts": indexed_kb_artifacts,
            "chunks": chunks,
        }
        idx_bytes = (json.dumps(index_payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        idx_sha = C.sha256_bytes(idx_bytes)
        C.atomic_write_bytes(kb_dir / "index.json", idx_bytes, project_root=project_root)

        db_path = kb_dir / "kb.sqlite"
        sqlite_stats: dict[str, Any] = {}
        if use_fts5:
            sqlite_stats = _build_sqlite(
                project_root,
                db_path,
                chunks,
                index_gen_id,
                local_foundation_present=local_foundation_present,
                index_json_sha256=idx_sha,
                indexed_source_hashes=indexed_source_hashes,
                indexed_kb_artifacts=indexed_kb_artifacts,
            )
        else:
            _remove_stale_sqlite(project_root, kb_dir)

        idx_md_path = kb_dir / "index.md"
        existing_md = idx_md_path.read_text(encoding="utf-8", errors="replace") if idx_md_path.is_file() else ""
        C.atomic_write_text(idx_md_path, _render_index_md(chunks, backend, existing_md), project_root=project_root)

        return {
            "status": "OK",
            "schema_version": _ba.INDEX_SCHEMA_VERSION,
            "backend": backend,
            "index_generation_id": index_gen_id,
            "chunk_count": len(chunks),
            "warning_count": len(build_warnings),
            "warnings": build_warnings,
            "kb_dir": C.normalize_rel_posix(kb_dir, project_root),
            **sqlite_stats,
        }
