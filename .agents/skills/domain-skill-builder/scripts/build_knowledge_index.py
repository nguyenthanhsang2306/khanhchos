"""Build & query local KB index (SQLite FTS5 + JSON fallback) with intent-aware pre-LIMIT ranking."""
from __future__ import annotations

import argparse
import json
import os  # noqa: F401
import re  # noqa: F401
import sqlite3  # noqa: F401
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402, F401
import git_privacy as GP  # noqa: E402, F401
from _bki_authority import (  # noqa: E402, F401
    _bind_facade,
    _bki_hook,
    CHUNK_TYPES,
    INDEX_SCHEMA_VERSION,
    QUERY_INTENTS,
    SEARCH_SCOPES,
    _CHUNK_PRIORITY_BY_INTENT,
    _CHUNK_TYPE_DIRECTIVE_RE,
    _CONFLICT_SEVERITY,
    _CONFLICT_STATUS_DIRECTIVE_RE,
    _DOI_IN_TEXT_RE,
    _DOMAIN_MAPS_RE,
    _EXAMPLE_ID_STRIP_RE,
    _FENCED_BLOCK_STRIP_RE,
    _HEADING_SPLIT_RE,
    _HTML_COMMENT_STRIP_RE,
    _IDENT_TOKEN_RE,
    _PLACEHOLDER_STRIP_RE,
    _POSTURE_BONUS,
    _ROLE_BONUS,
    _ROLE_PRIVILEGE,
    _SKIP_MD_NAMES,
    _SOURCE_ID_FIND_RE,
    _SOURCE_ROLE_DIRECTIVE_RE,
    _SUPP_PREFIX_RE,
    _UNKNOWN_CITE_ID_RE,
    _URL_IN_TEXT_RE,
    _USER_NOTES_RE,
    _WORD_RE,
    _classify_chunk_type,
    _compute_chunk_posture,
    _extract_identifiers,
    _extract_source_ids,
    _extract_tags,
    _extract_unknown_citation_ids,
    _parse_semver,
    _resolve_chunk_authority,
    _strip_non_citation_markdown,
    detect_query_intent,
    fts5_available,
)
from _bki_chunking import (  # noqa: E402, F401
    _chunk_markdown,
    _classify_unit_provenance,
    _collect_kb_chunks,
    _has_non_heading_prose,
    _is_directive_line,
    _partition_mixed_section,
    _split_blocks_with_fences,
    _split_section_headers_and_content,
)
from _bki_fetch import (  # noqa: E402, F401
    _sqlite_row_to_chunk,
    _verify_chunk_metadata_against_body,
    fetch_chunk,
)
from _bki_live_state import (  # noqa: E402, F401
    _check_live_source_state,
    _detect_chunk_live_source_drift,
    _direct_chunk_source_ids,
    _filter_candidates_by_scope,
    _filter_fresh_candidates,
    _is_chunk_in_scope,
    _load_live_registry_only,
    _reconcile_historical_chunk_posture,
    _verify_chunk_live_authority,
)
from _bki_ranking import (  # noqa: E402, F401
    _CITATION_META_WORDS,
    _QUERY_STOPWORDS,
    _WARNING_BOUNDARY_RE,
    _collect_conflicts_and_safety,
    _compute_answerability,
    _deduplicate_supplementary_candidates,
    _escape_fts5_terms,
    _exact_ident_match,
    _extract_safety_warnings,
    _finalize_search_response,
    _has_special_ident,
    _json_or_list,
    _make_snippet,
    _match_special_token_items,
    _min_or_quorum,
    _rank_candidates,
    _row_to_candidate,
    _strip_intent_boilerplate_words,
)
from _bki_search import (  # noqa: E402, F401
    _read_index_json_header_meta,
    search_index,
)
from _bki_storage import (  # noqa: E402, F401
    _build_sqlite,
    _index_lock,
    _remove_stale_sqlite,
    _render_index_md,
    backup_sqlite_safe,
    build_index,
    checkpoint_sqlite_if_exists,
)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(allow_abbrev=False, description="SQLite FTS5 + JSON fallback KB indexer/retriever.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_b = sub.add_parser("build")
    p_b.add_argument("--project-root", required=True)
    p_b.add_argument("--kb-dir", default=".domain-kb")
    p_b.add_argument("--force-fallback", action="store_true")
    p_b.add_argument("--allow-unexcluded-kb", action="store_true")

    p_s = sub.add_parser("search")
    p_s.add_argument("--project-root", required=True)
    p_s.add_argument("--query", required=True)
    p_s.add_argument("--kb-dir", default=".domain-kb")
    p_s.add_argument("--limit", type=int, default=5)
    p_s.add_argument("--intent", choices=QUERY_INTENTS)
    p_s.add_argument("--scope", choices=SEARCH_SCOPES, default="local_first")
    p_s.add_argument("--force-fallback", action="store_true")
    p_s.add_argument("--format", choices=("json", "compact"), default="json")

    p_f = sub.add_parser("fetch")
    p_f.add_argument("--project-root", required=True)
    p_f.add_argument("--chunk-id", required=True)
    p_f.add_argument("--kb-dir", default=".domain-kb")
    p_f.add_argument("--expected-generation")
    p_f.add_argument("--expected-sha256")
    p_f.add_argument("--scope", choices=SEARCH_SCOPES)
    p_f.add_argument("--format", choices=("json", "compact"), default="json")

    args = parser.parse_args(argv)
    try:
        root = C.resolve_project_root(args.project_root)
        if args.cmd == "build":
            res = build_index(root, args.kb_dir, force_fallback=args.force_fallback, allow_unexcluded=args.allow_unexcluded_kb)
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        if args.cmd == "search":
            res = search_index(root, args.query, args.kb_dir, limit=max(1, args.limit), intent=args.intent, scope=args.scope, force_fallback=args.force_fallback)
            if args.format == "compact":
                lines = [
                    f"KB_SEARCH backend={res['backend']} intent={res['intent']} scope={res.get('scope', 'local_first')} "
                    f"answerability={res['answerability']} local_foundation={res.get('local_foundation_present')} "
                    f"gen={res.get('index_generation_id', '')} count={res['count']} mixed={res.get('mixed_result_count', 0)} stale={res.get('excluded_stale_count', 0)} query={res['query']}"
                ]
                if res.get("primary_limitation_note"):
                    lines.append(f"NOTE: {res['primary_limitation_note']}")
                for sw in res.get("safety_warnings", []):
                    lines.append(f"SAFETY_WARNING: [{sw['chunk_id']}] {sw['conflict_status']} | {sw['warning']}")
                for ac in res.get("active_conflicts", []):
                    lines.append(f"CONFLICT: [{ac['chunk_id']}] {ac['conflict_status']} ({','.join(ac['source_ids'])}) {ac['rel_path']}")
                for r in res["results"]:
                    lines.append(
                        f"- [{r['chunk_id']}] {r['rel_path']} :: {r['section_title']} "
                        f"[{r['chunk_type']}/{r.get('source_role', 'UNVERIFIED')}/{r['evidence_posture']}] ({r['match_mode']}, {r['score']}) | {r['snippet']}"
                    )
                print("\n".join(lines))
            else:
                print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        res = fetch_chunk(
            root,
            args.chunk_id,
            args.kb_dir,
            expected_generation=args.expected_generation,
            expected_sha256=args.expected_sha256,
            scope=args.scope,
        )
        if args.format == "compact" and res["status"] == "FOUND":
            c = res["chunk"]
            out_lines: list[str] = []
            for sw in res.get("safety_warnings", []):
                out_lines.append(f"SAFETY_WARNING: [{sw['chunk_id']}] {sw['conflict_status']} | {sw['warning']}")
            for ac in res.get("active_conflicts", []):
                out_lines.append(f"CONFLICT: [{ac['chunk_id']}] {ac['conflict_status']} ({','.join(ac['source_ids'])}) {ac['rel_path']}")
            out_lines.append(
                f"KB_FETCH [{c['chunk_id']}] [{c.get('chunk_type', 'concept')}/{c.get('source_role', 'UNVERIFIED')}/{c.get('evidence_posture', 'LOCAL_NOTE')}] {c['rel_path']} :: {c['section_title']}\n{c['body']}"
            )
            print("\n".join(out_lines))
        else:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["status"] == "FOUND" else 1
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


_FACADE_NS = globals()
for _exp_name in ("build_index", "search_index", "fetch_chunk", "main"):
    _FACADE_NS[_exp_name] = _bind_facade(_FACADE_NS[_exp_name], _FACADE_NS)


if __name__ == "__main__":
    raise SystemExit(main())
