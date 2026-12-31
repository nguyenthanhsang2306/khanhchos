"""Markdown section splitting, mixed-provenance partitioning, and KB chunk collection for build_knowledge_index."""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _bki_authority as _ba  # noqa: E402
import _common as C  # noqa: E402
import _evidence as E  # noqa: E402


def _has_non_heading_prose(lines: list[str]) -> bool:
    """Return True when section lines contain real prose beyond comments, blanks, and headings."""
    joined = _ba._HTML_COMMENT_STRIP_RE.sub("", "\n".join(lines))
    for ln in joined.splitlines():
        s = ln.strip()
        if s and not _ba._HEADING_SPLIT_RE.match(s):
            return True
    return False


def _is_directive_line(ln: str) -> bool:
    s = ln.strip()
    return bool(
        _ba._CHUNK_TYPE_DIRECTIVE_RE.fullmatch(s)
        or _ba._SOURCE_ROLE_DIRECTIVE_RE.fullmatch(s)
        or _ba._CONFLICT_STATUS_DIRECTIVE_RE.fullmatch(s)
    )


def _split_section_headers_and_content(sec_lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Split section into leading directives/heading, heading line(s), and content body lines."""
    lead_directives: list[str] = []
    heading_lines: list[str] = []
    content_lines: list[str] = []
    seen_heading = False
    for idx, ln in enumerate(sec_lines):
        if not seen_heading:
            if _ba._HEADING_SPLIT_RE.match(ln):
                heading_lines.append(ln)
                seen_heading = True
            elif _is_directive_line(ln):
                lead_directives.append(ln)
            elif not ln.strip():
                continue
            else:
                content_lines.extend(sec_lines[idx:])
                break
        else:
            if not content_lines and (_is_directive_line(ln) or not ln.strip()):
                if _is_directive_line(ln):
                    lead_directives.append(ln)
            else:
                content_lines.append(ln)
    return lead_directives, heading_lines, content_lines


def _split_blocks_with_fences(content_lines: list[str]) -> list[str]:
    blocks: list[str] = []
    cur: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for ln in content_lines:
        stripped = ln.lstrip()
        if fence_char is not None:
            cur.append(ln)
            if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$", stripped):
                fence_char = None
                fence_len = 0
            continue
        m_f = re.match(r"^ {0,3}(`{3,}|~{3,})", ln)
        if m_f:
            fence_char = m_f.group(1)[0]
            fence_len = len(m_f.group(1))
            cur.append(ln)
            continue
        if not ln.strip():
            if cur:
                blocks.append("\n".join(cur).strip())
                cur = []
        else:
            cur.append(ln)
    if cur:
        blocks.append("\n".join(cur).strip())
    return [b for b in blocks if b]


def _classify_unit_provenance(
    unit_text: str,
    valid_source_ids: set[str] | None,
    src_map: dict[str, dict[str, Any]],
) -> str:
    stripped = "\n".join(ln for ln in unit_text.splitlines() if not _is_directive_line(ln)).strip()
    clean = _ba._strip_non_citation_markdown(stripped).strip()
    if not clean:
        return "DIRECTIVE_ONLY"
    u_sids = _ba._extract_source_ids(stripped, valid_source_ids)
    u_unknown = _ba._extract_unknown_citation_ids(stripped, valid_source_ids)
    has_pri_tag = "[PRIMARY MATERIAL]" in clean
    has_sup_tag = "[SUPPLEMENTARY]" in clean

    if not src_map:
        has_sup_unk = any(_ba._SUPP_PREFIX_RE.match(u) for u in u_unknown)
        if (has_pri_tag and (has_sup_tag or has_sup_unk)) or ("[UNVERIFIED]" in clean):
            return "MIXED_UNCERTAIN"
        if has_sup_tag or has_sup_unk:
            return "SUPPLEMENTARY"
        if has_pri_tag:
            return "PRIMARY"
        return "UNATTRIBUTED"

    has_pri_cite = any(sid in src_map and E.is_valid_primary_source(src_map[sid]) for sid in u_sids)
    has_sup_cite = any(sid in src_map and str(src_map[sid].get("source_role") or "").startswith("SUPPLEMENTARY_") for sid in u_sids)
    has_unv_cite = bool(u_unknown) or any(
        (sid not in src_map)
        or (not E.is_valid_primary_source(src_map[sid]) and not str(src_map[sid].get("source_role") or "").startswith("SUPPLEMENTARY_"))
        for sid in u_sids
    )

    if (has_pri_cite and (has_sup_cite or has_unv_cite or has_sup_tag)) or (has_pri_tag and has_sup_tag) or has_unv_cite:
        return "MIXED_UNCERTAIN"
    if has_pri_cite and not has_sup_cite and not has_unv_cite and not has_sup_tag:
        return "PRIMARY"
    if has_sup_cite and not has_pri_cite and not has_unv_cite:
        return "SUPPLEMENTARY"
    if not u_sids and not has_pri_tag and not has_sup_tag:
        return "UNATTRIBUTED"
    return "MIXED_UNCERTAIN"


def _partition_mixed_section(
    sec_lines: list[str],
    *,
    valid_source_ids: set[str] | None,
    reg_res: dict[str, Any] | None,
    sec_role: str | None,
) -> tuple[str, list[tuple[str, str, str | None, list[str]]]]:
    """Attempt clean provenance separation of a markdown section."""
    lead_dirs, heading_lines, content_lines = _split_section_headers_and_content(sec_lines)
    full_body = "\n".join(sec_lines).strip()
    clean_full = _ba._strip_non_citation_markdown(full_body)
    src_map = reg_res.get("sources_by_id", {}) if reg_res else {}
    body_sids = _ba._extract_source_ids(full_body, valid_source_ids)
    body_unknown = _ba._extract_unknown_citation_ids(full_body, valid_source_ids)

    if reg_res is None:
        has_any_pri = "[PRIMARY MATERIAL]" in clean_full
        has_any_sup = (
            "[SUPPLEMENTARY]" in clean_full
            or any(_ba._SUPP_PREFIX_RE.match(u) for u in body_unknown)
            or bool(sec_role and sec_role.startswith("SUPPLEMENTARY_"))
        )
    else:
        has_any_pri = any(sid in src_map and E.is_valid_primary_source(src_map[sid]) for sid in body_sids) or ("[PRIMARY MATERIAL]" in clean_full)
        has_any_sup = (
            any(sid in src_map and not E.is_valid_primary_source(src_map[sid]) for sid in body_sids)
            or ("[SUPPLEMENTARY]" in clean_full)
            or bool(body_unknown)
        )
    if not (has_any_pri and has_any_sup):
        return "PURE", [("", full_body, sec_role, [])]

    blocks = _split_blocks_with_fences(content_lines)
    pri_units: list[str] = []
    sup_units: list[str] = []
    uncertain_units: list[str] = []
    unattributed_units: list[str] = []

    for blk in blocks:
        kind = _classify_unit_provenance(blk, valid_source_ids, src_map)
        if kind == "DIRECTIVE_ONLY":
            continue
        if kind == "PRIMARY":
            pri_units.append(blk)
        elif kind == "SUPPLEMENTARY":
            sup_units.append(blk)
        elif kind == "MIXED_UNCERTAIN":
            lines_blk = blk.splitlines()
            is_fenced = lines_blk and re.match(r"^ {0,3}(`{3,}|~{3,})", lines_blk[0])
            if len(lines_blk) > 1 and not is_fenced:
                for sub_ln in lines_blk:
                    sub_s = sub_ln.strip()
                    if not sub_s or _is_directive_line(sub_s):
                        continue
                    sub_kind = _classify_unit_provenance(sub_s, valid_source_ids, src_map)
                    if sub_kind == "PRIMARY":
                        pri_units.append(sub_s)
                    elif sub_kind == "SUPPLEMENTARY":
                        sup_units.append(sub_s)
                    elif sub_kind == "UNATTRIBUTED":
                        unattributed_units.append(sub_s)
                    else:
                        uncertain_units.append(sub_s)
            else:
                uncertain_units.append(blk)
        else:
            unattributed_units.append(blk)

    if pri_units and sup_units and not uncertain_units and not unattributed_units:
        kept_dirs = [d for d in lead_dirs if not _ba._SOURCE_ROLE_DIRECTIVE_RE.fullmatch(d.strip())]
        header_block = "\n".join(kept_dirs + heading_lines).strip()
        pri_body = ((header_block + "\n") if header_block else "") + "\n\n".join(pri_units)
        sup_body = ((header_block + "\n") if header_block else "") + "\n\n".join(sup_units)
        sup_warn: list[str] = []
        if sec_role == "PRIMARY_USER_MATERIAL":
            sup_warn.append("section-level PRIMARY_USER_MATERIAL directive withheld from separated supplementary sub-chunk")
        return "SEPARATED", [
            ("primary", pri_body.strip(), sec_role, []),
            ("supplementary", sup_body.strip(), None, sup_warn),
        ]

    if not pri_units and sup_units and not uncertain_units and not unattributed_units:
        return "PURE", [("", full_body, sec_role, [])]

    return "UNCERTAIN_MIXED", [("", full_body, sec_role, [])]


def _chunk_markdown(
    rel_path: str,
    text: str,
    *,
    valid_source_ids: set[str] | None,
    reg_res: dict[str, Any] | None,
    reg_present: bool = False,
    reg_valid: bool = True,
    claims_valid: bool | None = None,
) -> list[dict[str, Any]]:
    norm = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    lines = norm.split("\n")
    raw_sections: list[tuple[int, str, list[str]]] = []
    preamble_lines: list[str] = []
    cur_has_heading = False
    cur_level = 1
    cur_title = Path(rel_path).stem
    cur_lines: list[str] = []

    for ln in lines:
        m = _ba._HEADING_SPLIT_RE.match(ln)
        if m:
            if not cur_has_heading:
                preamble_lines = list(cur_lines)
                cur_has_heading = True
                cur_level = len(m.group(1))
                cur_title = m.group(2).strip()
                cur_lines = [ln]
            else:
                carry_reversed: list[str] = []
                while cur_lines and (not cur_lines[-1].strip() or _is_directive_line(cur_lines[-1])):
                    carry_reversed.append(cur_lines.pop())
                carry_lines = list(reversed(carry_reversed))
                if cur_lines:
                    raw_sections.append((cur_level, cur_title, cur_lines))
                cur_level = len(m.group(1))
                cur_title = m.group(2).strip()
                cur_lines = [x for x in carry_lines if x.strip()] + [ln]
        else:
            cur_lines.append(ln)
    if not cur_has_heading:
        if cur_lines:
            raw_sections.append((cur_level, cur_title, cur_lines))
    elif cur_lines:
        raw_sections.append((cur_level, cur_title, cur_lines))

    file_default_ctype: str | None = None
    file_default_role: str | None = None
    file_default_conflict: str | None = None
    file_h1_title: str = ""
    if preamble_lines:
        joined_pre = "\n".join(preamble_lines)
        m_top = _ba._CHUNK_TYPE_DIRECTIVE_RE.search(joined_pre)
        if m_top and m_top.group(1).lower() in _ba.CHUNK_TYPES:
            file_default_ctype = m_top.group(1).lower()
        m_sr = _ba._SOURCE_ROLE_DIRECTIVE_RE.search(joined_pre)
        if m_sr:
            file_default_role = m_sr.group(1).upper()
        m_cs = _ba._CONFLICT_STATUS_DIRECTIVE_RE.search(joined_pre)
        if m_cs:
            file_default_conflict = m_cs.group(1).upper()
    for lvl, title, sec_lines in raw_sections:
        if lvl == 1 and not file_h1_title and sec_lines and _ba._HEADING_SPLIT_RE.match(sec_lines[0]):
            file_h1_title = C.redact_sensitive_text(title)
        if lvl == 1 and not _has_non_heading_prose(sec_lines):
            joined_sec = "\n".join(sec_lines)
            if file_default_ctype is None:
                m_top = _ba._CHUNK_TYPE_DIRECTIVE_RE.search(joined_sec)
                if m_top and m_top.group(1).lower() in _ba.CHUNK_TYPES:
                    file_default_ctype = m_top.group(1).lower()
            if file_default_role is None:
                m_sr = _ba._SOURCE_ROLE_DIRECTIVE_RE.search(joined_sec)
                if m_sr:
                    file_default_role = m_sr.group(1).upper()
            if file_default_conflict is None:
                m_cs = _ba._CONFLICT_STATUS_DIRECTIVE_RE.search(joined_sec)
                if m_cs:
                    file_default_conflict = m_cs.group(1).upper()
        if lvl >= 2 or _has_non_heading_prose(sec_lines):
            break

    has_prose_sections = any(_has_non_heading_prose(sec_lines) for _, _, sec_lines in raw_sections)
    chunks: list[dict[str, Any]] = []
    seq = 0
    for lvl, cur_title, sec_lines in raw_sections:
        if has_prose_sections and not _has_non_heading_prose(sec_lines):
            if lvl == 1:
                file_h1_title = C.redact_sensitive_text(cur_title)
            continue
        body = "\n".join(sec_lines).strip()
        if not body:
            continue
        seq += 1
        title_red = C.redact_sensitive_text(cur_title)
        body_red_full = C.redact_sensitive_text(body)
        ctype, is_meta = _ba._classify_chunk_type(
            rel_path,
            title_red,
            body_red_full,
            default_chunk_type=file_default_ctype,
        )
        m_sec_sr = _ba._SOURCE_ROLE_DIRECTIVE_RE.search(body_red_full)
        sec_role = m_sec_sr.group(1).upper() if m_sec_sr else file_default_role
        m_sec_cs = _ba._CONFLICT_STATUS_DIRECTIVE_RE.search(body_red_full)
        sec_conflict = m_sec_cs.group(1).upper() if m_sec_cs else file_default_conflict

        part_status, part_items = _partition_mixed_section(
            sec_lines,
            valid_source_ids=valid_source_ids,
            reg_res=reg_res,
            sec_role=sec_role,
        )
        for sub_suffix, sub_body_raw, sub_explicit_role, sub_extra_warns in part_items:
            body_red = C.redact_sensitive_text(sub_body_raw)
            id_key = f"{rel_path}::{seq}::{title_red}::{sub_suffix}" if sub_suffix else f"{rel_path}::{seq}::{title_red}"
            chunk_id = C.sha256_bytes(id_key.encode("utf-8"))[:12]
            sids = _ba._extract_source_ids(body_red, valid_source_ids)
            unknown_cites = _ba._extract_unknown_citation_ids(body_red, valid_source_ids)
            posture = _ba._compute_chunk_posture(
                rel_path,
                ctype,
                is_meta,
                body_red,
                sids,
                reg_res,
                reg_present=reg_present,
                reg_valid=reg_valid,
                claims_valid=claims_valid,
            )
            auth = _ba._resolve_chunk_authority(
                rel_path,
                body_red,
                sids,
                posture,
                reg_res,
                explicit_role=sub_explicit_role,
                explicit_conflict=sec_conflict,
                extra_warnings=sub_extra_warns,
                unknown_cites=unknown_cites,
            )
            if part_status == "SEPARATED":
                prov_status = "SEPARATED_PRIMARY" if sub_suffix == "primary" else "SEPARATED_SUPPLEMENTARY"
            elif part_status == "UNCERTAIN_MIXED":
                prov_status = "UNCERTAIN_MIXED"
                if auth["source_role"] == "PRIMARY_USER_MATERIAL":
                    auth["source_role"] = "MIXED_PRIMARY_AND_SUPPLEMENTARY"
            else:
                prov_status = "PURE"
            h1_prefix = (file_h1_title + "\n") if (file_h1_title and file_h1_title != title_red) else ""
            full_searchable = h1_prefix + title_red + "\n" + body_red
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "rel_path": rel_path,
                    "section_title": title_red,
                    "chunk_type": ctype,
                    "is_metadata_only": is_meta,
                    "evidence_posture": posture,
                    "provenance_status": prov_status,
                    **auth,
                    "body": body_red,
                    "body_ascii": C.fold_vietnamese(full_searchable),
                    "identifiers": " ".join(_ba._extract_identifiers(full_searchable)),
                    "epistemic_tags": _ba._extract_tags(body_red),
                    "source_ids": sids,
                    "content_sha256": C.sha256_bytes(body_red.encode("utf-8")),
                }
            )
    return chunks


def _collect_kb_chunks_with_snapshot(
    kb_dir: Path, project_root: Path
) -> tuple[list[dict[str, Any]], dict[str, Any] | None, dict[str, Any]]:
    """Collect chunks and hash the EXACT same Markdown bytes atomically to prevent content/hash drift."""
    reg_present = os.path.lexists(kb_dir / "source-registry.json")
    reg_res, claims_res, load_errs = E.load_registry_and_claims(kb_dir, project_root=project_root)
    reg_valid = bool(reg_res is not None and reg_res.get("valid", False) and not load_errs)
    claims_valid = None if claims_res is None else bool(claims_res.get("valid", False))
    valid_sids = set(reg_res["sources_by_id"].keys()) if reg_res is not None else None
    chunks: list[dict[str, Any]] = []
    md_hashes: dict[str, str] = {}

    for cur_root, dirnames, filenames in os.walk(kb_dir, topdown=True, followlinks=False):
        wr = Path(cur_root)
        dirnames[:] = sorted(
            d for d in dirnames if d not in C.KB_RUNTIME_DIRS and d != "cache" and not C.is_reparse_point(wr / d)
        )
        for fn in sorted(filenames):
            fp = wr / fn
            if C.is_reparse_point(fp) or C.is_sensitive_filename(fn):
                continue
            rel = fp.relative_to(kb_dir).as_posix()
            if wr == kb_dir and (fn.lower() in _ba._SKIP_MD_NAMES or fn in C.KB_RUNTIME_FILES):
                continue
            if fp.suffix.lower() == ".md":
                raw_bytes = fp.read_bytes()
                md_hashes[rel] = C.sha256_bytes(raw_bytes).lower()
                chunks.extend(
                    _chunk_markdown(
                        rel,
                        raw_bytes.decode("utf-8", errors="replace"),
                        valid_source_ids=valid_sids,
                        reg_res=reg_res,
                        reg_present=reg_present,
                        reg_valid=reg_valid,
                        claims_valid=claims_valid,
                    )
                )
            elif fn == "source-registry.json":
                src_iter: list[dict[str, Any]] = []
                reg_ver_str = str(reg_res.get("schema_version") or "2.0.0") if reg_res else "2.0.0"
                if reg_res is not None:
                    src_map_norm = reg_res.get("sources_by_id", {})
                    src_iter = [src_map_norm[sid] for sid in sorted(src_map_norm)]
                else:
                    try:
                        reg = json.loads(fp.read_text(encoding="utf-8"))
                        reg_ver_str = str(reg.get("schema_version") or "2.0.0")
                        src_iter = [
                            E.normalize_source_record(s, reg_ver_str)
                            for s in reg.get("sources", [])
                            if isinstance(s, dict)
                        ]
                    except (OSError, json.JSONDecodeError):
                        src_iter = []
                work_map_norm = reg_res.get("work_groups", {}).get("source_to_work", {}) if reg_res else {}
                for ns in src_iter:
                    sid = C.redact_sensitive_text(str(ns.get("source_id", "SRC")))
                    srole = str(ns.get("source_role") or "UNVERIFIED")
                    if srole == "PRIMARY_USER_MATERIAL" and not E.is_valid_primary_source(ns):
                        srole = "UNVERIFIED"
                    sorig = str(ns.get("source_origin") or "UNKNOWN")
                    cstat = str(ns.get("conflict_status") or "NONE")
                    pri_ids_m = [sid] if E.is_valid_primary_source(ns) else []
                    linked_pri_ids_m: list[str] = []
                    if srole.startswith("SUPPLEMENTARY_"):
                        valid_m = set(src_map_norm) if reg_res is not None else None
                        explicit_pri_m = set(_ba._extract_source_link_ids(ns, fields=("primary_source_ids",), valid_ids=None))
                        for psid in _ba._extract_source_link_ids(ns, fields=("primary_source_ids", "conflict_with"), valid_ids=valid_m):
                            target_m = src_map_norm.get(psid) if reg_res is not None else None
                            if psid in explicit_pri_m or (target_m and E.is_valid_primary_source(target_m)):
                                if psid not in linked_pri_ids_m:
                                    linked_pri_ids_m.append(psid)
                        if valid_m is None:
                            for psid in sorted(explicit_pri_m):
                                if psid != sid and psid not in linked_pri_ids_m:
                                    linked_pri_ids_m.append(psid)
                    sup_ids_m = [sid] if srole.startswith("SUPPLEMENTARY_") else []
                    cwork = [work_map_norm.get(sid, str(ns.get("canonical_work_id") or sid))]
                    has_safe_m = E.is_safety_override_source(ns) or (ns.get("authority_scope") == "SAFETY_CONSTRAINT" and cstat != "NONE")
                    raw_body = (
                        f"{sid}: {ns.get('title', '')}\n"
                        f"Role: {srole} | Origin: {sorig} | Conflict: {cstat}\n"
                        f"Type: {ns.get('source_type', '')} | Status: {ns.get('verification_status', '')} | "
                        f"Extraction: {ns.get('extraction_status', '')} | Semantic: {ns.get('semantic_review_status', '')}\n"
                        f"Author/Publisher: {ns.get('author', '')} / {ns.get('publisher', '')} | Version: {ns.get('version', '')}\n"
                        f"Topics: {', '.join(str(t) for t in ns.get('relevant_topics', []))}\n"
                        f"URL/DOI: {ns.get('url', '')} {ns.get('doi', '')}\n"
                        f"Evidence: {ns.get('evidence_location', '')}\n"
                        f"Limitations: {ns.get('limitations', '')}"
                    ).strip()
                    body_red = C.redact_sensitive_text(raw_body)
                    chunk_id = C.sha256_bytes(f"source-registry::{sid}".encode("utf-8"))[:12]
                    chunks.append(
                        {
                            "chunk_id": chunk_id,
                            "rel_path": rel,
                            "section_title": f"Source {sid}",
                            "chunk_type": "source_metadata",
                            "is_metadata_only": True,
                            "evidence_posture": "METADATA",
                            "provenance_status": "PURE",
                            "source_role": srole,
                            "source_origin": sorig,
                            "primary_source_ids": pri_ids_m,
                            "linked_primary_source_ids": linked_pri_ids_m,
                            "supplementary_source_ids": sup_ids_m,
                            "conflict_status": cstat,
                            "has_safety_warning": has_safe_m,
                            "canonical_work_ids": cwork,
                            "role_directive_warning": "",
                            "body": body_red,
                            "body_ascii": C.fold_vietnamese(body_red),
                            "identifiers": " ".join(_ba._extract_identifiers(body_red) + [sid]),
                            "epistemic_tags": [],
                            "source_ids": [sid],
                            "content_sha256": C.sha256_bytes(body_red.encode("utf-8")),
                        }
                    )
    chunks.sort(key=lambda c: (c["rel_path"], c["chunk_id"]))
    claims_p = kb_dir / "claims.json"
    if not os.path.lexists(claims_p):
        claims_sha = "MISSING"
    elif C.is_reparse_point(claims_p) or not claims_p.is_file():
        claims_sha = "UNREADABLE"
    else:
        claims_sha = C.sha256_bytes(claims_p.read_bytes()).lower()
    return chunks, reg_res, {"markdown": md_hashes, "claims_json": claims_sha}


def _collect_kb_chunks(kb_dir: Path, project_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    chunks, reg_res, _ = _collect_kb_chunks_with_snapshot(kb_dir, project_root)
    return chunks, reg_res
