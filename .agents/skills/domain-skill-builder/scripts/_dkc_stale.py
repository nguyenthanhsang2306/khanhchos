"""Stale supplementary-mapping, stale claim, and skill discovery helpers for detect_knowledge_changes."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402
from _dkc_scan import (  # noqa: E402
    _infer_registry_role,
    _strip_dot_slash,
)

def _find_stale_supplementary_mappings(
    kb_dir: Path,
    changed_local_paths: set[str],
    added_local_paths: set[str],
    live_sources: dict[str, dict[str, Any]],
    *,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Detect supplementary sources/claims invalidated by changed or new primary local materials."""
    reg_path = kb_dir / "source-registry.json"
    claims_path = kb_dir / "claims.json"
    stop_at = project_root or kb_dir.parent
    if (
        not os.path.lexists(reg_path)
        or C.is_reparse_point(reg_path)
        or C.has_reparse_ancestor(reg_path, stop_at=stop_at)
        or not reg_path.is_file()
    ):
        return {
            "primary_sources_changed": [],
            "stale_supplementary_mappings": [],
            "reassess_supplementary_sources": [],
        }
    if project_root is not None:
        reg_path = C.safe_resolve_within(project_root, reg_path, allow_missing=True)
    try:
        reg_data = json.loads(reg_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {
            "primary_sources_changed": [],
            "stale_supplementary_mappings": [],
            "reassess_supplementary_sources": [],
        }
    reg_schema_version = str(reg_data.get("schema_version") or "2.0.0") if isinstance(reg_data, dict) else "2.0.0"
    sources = reg_data.get("sources") if isinstance(reg_data, dict) else []
    if not isinstance(sources, list):
        sources = []

    claims: list[dict[str, Any]] = []
    if (
        os.path.lexists(claims_path)
        and not C.is_reparse_point(claims_path)
        and not C.has_reparse_ancestor(claims_path, stop_at=stop_at)
        and claims_path.is_file()
    ):
        try:
            cp = C.safe_resolve_within(project_root, claims_path, allow_missing=True) if project_root is not None else claims_path
            cdata = json.loads(cp.read_text(encoding="utf-8", errors="replace"))
            if isinstance(cdata, dict) and isinstance(cdata.get("claims"), list):
                claims = [c for c in cdata["claims"] if isinstance(c, dict)]
        except Exception:
            claims = []

    live_norm: dict[str, str] = {}
    for k, v in (live_sources or {}).items():
        nk = _strip_dot_slash(str(k).strip())
        if isinstance(v, dict):
            live_norm[nk] = str(v.get("sha256") or v.get("content_hash") or "")
        elif isinstance(v, str):
            live_norm[nk] = v

    changed_primary_ids: set[str] = set()
    changed_primary_topics: set[str] = set()
    primary_sources_changed: list[dict[str, Any]] = []
    supplementary_sources: list[dict[str, Any]] = []

    for src in sources:
        if not isinstance(src, dict):
            continue
        sid = str(src.get("source_id") or "").strip()
        role = _infer_registry_role(src, reg_schema_version)
        loc = _strip_dot_slash(str(src.get("local_path") or "").strip())
        if role == "PRIMARY_USER_MATERIAL":
            reg_hash = str(src.get("content_hash") or "").strip()
            live_hash = live_norm.get(loc, "") if loc else ""
            is_changed = False
            reason = ""
            if loc and loc in changed_local_paths:
                is_changed = True
                reason = "changed_or_deleted_in_diff"
            elif loc and loc in live_norm and reg_hash and live_hash and live_hash != reg_hash:
                is_changed = True
                reason = "content_hash_diverged_from_registry"
            elif loc and live_norm and loc not in live_norm:
                is_changed = True
                reason = "primary_file_missing_on_disk"
            if is_changed:
                changed_primary_ids.add(sid)
                for t in list(src.get("relevant_topics") or []) + list(src.get("topics") or []):
                    ts = C.fold_vietnamese(str(t)).strip()
                    if ts:
                        changed_primary_topics.add(ts)
                primary_sources_changed.append({
                    "source_id": sid,
                    "local_path": loc,
                    "reason": reason,
                })
        elif role.startswith("SUPPLEMENTARY_"):
            supplementary_sources.append(src)

    stale_supplementary_mappings: list[dict[str, Any]] = []
    stale_sid_set: set[str] = set()
    for ss in supplementary_sources:
        sid = str(ss.get("source_id") or "").strip()
        linked_pids = {str(x).strip() for x in (ss.get("primary_source_ids") or []) if str(x).strip()}
        linked_topics = {
            C.fold_vietnamese(str(x)).strip()
            for x in (list(ss.get("supported_local_topics") or []) + list(ss.get("relevant_topics") or []) + list(ss.get("topics") or []))
            if str(x).strip()
        }
        hit_pids = sorted(linked_pids & changed_primary_ids)
        hit_topics = sorted(t for t in linked_topics if E._topic_overlaps(t, changed_primary_topics))

        affected_claims: list[str] = []
        for clm in claims:
            cid = str(clm.get("claim_id") or "").strip()
            ev_sids = {
                str(ev.get("source_id") or "").strip()
                for ev in (clm.get("evidence") or [])
                if isinstance(ev, dict)
            }
            clm_sup_sids = {str(x).strip() for x in (clm.get("supplementary_source_ids") or []) if str(x).strip()} | ev_sids
            clm_pri_sids = {str(x).strip() for x in (clm.get("primary_source_ids") or []) if str(x).strip()}
            clm_topics = {C.fold_vietnamese(str(x)).strip() for x in (clm.get("supported_local_topics") or []) if str(x).strip()}
            if sid in clm_sup_sids and (
                (clm_pri_sids & changed_primary_ids)
                or any(E._topic_overlaps(ct, changed_primary_topics) for ct in clm_topics)
                or bool(hit_pids)
                or bool(hit_topics)
            ):
                if cid:
                    affected_claims.append(cid)

        if hit_pids or hit_topics or affected_claims:
            stale_sid_set.add(sid)
            stale_supplementary_mappings.append({
                "source_id": sid,
                "source_role": _infer_registry_role(ss, reg_schema_version),
                "affected_primary_source_ids": hit_pids,
                "affected_local_topics": hit_topics,
                "affected_claim_ids": sorted(set(affected_claims)),
                "reason": "linked primary material changed; supplementary mapping invalidated pending re-verification",
            })

    added_local_non_cache = sorted(
        p for p in added_local_paths if not C.is_external_cache_path(p)
    )
    reassess_supplementary_sources: list[dict[str, Any]] = []
    if added_local_non_cache or changed_primary_ids:
        for ss in supplementary_sources:
            sid = str(ss.get("source_id") or "").strip()
            reasons: list[str] = []
            if sid in stale_sid_set:
                reasons.append("linked_primary_changed")
            if added_local_non_cache:
                reasons.append("new_local_document_added")
            if reasons:
                reassess_supplementary_sources.append({
                    "source_id": sid,
                    "source_role": _infer_registry_role(ss, reg_schema_version),
                    "added_local_paths": added_local_non_cache,
                    "reasons": reasons,
                })

    return {
        "primary_sources_changed": primary_sources_changed,
        "stale_supplementary_mappings": stale_supplementary_mappings,
        "reassess_supplementary_sources": reassess_supplementary_sources,
    }


def _find_stale_claims(
    kb_dir: Path,
    live_sources: dict[str, dict[str, Any]],
    *,
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Detect claims whose cited source hashes/files diverge from registry or live local files (R1-16, R2-14)."""
    reg_path = kb_dir / "source-registry.json"
    claims_path = kb_dir / "claims.json"
    stop_at = project_root or kb_dir.parent
    if not os.path.lexists(reg_path) or not os.path.lexists(claims_path):
        return []
    if (
        C.is_reparse_point(reg_path)
        or C.is_reparse_point(claims_path)
        or C.has_reparse_ancestor(reg_path, stop_at=stop_at)
        or C.has_reparse_ancestor(claims_path, stop_at=stop_at)
        or not reg_path.is_file()
        or not claims_path.is_file()
    ):
        return []
    try:
        rp = C.safe_resolve_within(project_root, reg_path, allow_missing=True) if project_root is not None else reg_path
        cp = C.safe_resolve_within(project_root, claims_path, allow_missing=True) if project_root is not None else claims_path
        reg = json.loads(rp.read_text(encoding="utf-8"))
        claims_data = json.loads(cp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [{"claim_id": "__SCHEMA__", "source_id": "*", "reason": "corrupt_registry_or_claims"}]
    if not isinstance(reg, dict) or not isinstance(claims_data, dict):
        return [{"claim_id": "__SCHEMA__", "source_id": "*", "reason": "corrupt_registry_or_claims"}]
    src_by_id = {s.get("source_id"): s for s in reg.get("sources", []) if isinstance(s, dict) and s.get("source_id")}
    stale: list[dict[str, Any]] = []
    for clm in claims_data.get("claims", []):
        if not isinstance(clm, dict):
            continue
        cid = str(clm.get("claim_id") or "")
        ev_rows: list[tuple[str, str]] = []
        for ev in clm.get("evidence", []):
            if isinstance(ev, dict):
                ev_rows.append((str(ev.get("source_id") or ""), str(ev.get("source_content_hash") or "").lower()))
        if not ev_rows:
            for sid_raw in clm.get("source_ids", []):
                ev_rows.append((str(sid_raw or ""), ""))
        for sid, ev_h in ev_rows:
            src = src_by_id.get(sid)
            if not src:
                stale.append({"claim_id": cid, "source_id": sid, "reason": "missing_source"})
                continue
            reg_h = str(src.get("content_hash") or "").lower()
            lpath = _strip_dot_slash(str(src.get("local_path") or ""))
            if lpath:
                live_info = live_sources.get(lpath)
                if live_info is None:
                    stale.append({"claim_id": cid, "source_id": sid, "reason": "missing_local_file"})
                    continue
                live_h = str(live_info.get("sha256") or "").lower()
            else:
                live_h = reg_h
            if ev_h and ((reg_h and ev_h != reg_h) or (live_h and ev_h != live_h)):
                stale.append({"claim_id": cid, "source_id": sid, "reason": "source_hash_changed"})
            elif not ev_h and lpath and reg_h and live_h != reg_h:
                stale.append({"claim_id": cid, "source_id": sid, "reason": "source_hash_changed"})
    return stale


def _discover_builder_skills(
    project_root: Path,
    managed_skills: set[str],
    explicit: list[str] | None,
    *,
    adopt_new: bool = False,
) -> list[str]:
    skills_dir = project_root / ".agents" / "skills"
    if not skills_dir.is_dir():
        if explicit is not None and any(s.strip() for s in explicit):
            raise ValueError("Skills directory missing (.agents/skills) for requested explicit skills")
        return []
    central_low = {n.lower() for n in C.CENTRAL_V5_SKILL_NAMES}
    managed_low = {n.lower() for n in managed_skills}
    if explicit is not None:
        picked: list[str] = []
        for s in explicit:
            name = s.strip()
            if not name:
                continue
            if name.lower() in managed_low or name.lower() in central_low:
                raise ValueError(f"UNMANAGED_REFUSED: cannot claim central/managed skill '{name}'")
            sd = C.resolve_builder_skill_dir(project_root, name, allow_missing=False)
            if not sd.is_dir():
                raise ValueError(f"Skill directory missing: {name}")
            meta_p = sd / C.BUILDER_META_FILENAME
            if not meta_p.is_file():
                if not adopt_new:
                    raise ValueError(
                        f"UNMANAGED_REFUSED: '{name}' lacks {C.BUILDER_META_FILENAME}; pass --adopt-new to claim brand-new generated skills"
                    )
            else:
                if C.is_reparse_point(meta_p):
                    raise ValueError(f"ReparsePoint metadata refused for '{name}'")
                m = json.loads(meta_p.read_text(encoding="utf-8"))
                if m.get("generator") != C.GENERATOR_ID or m.get("skill_name") != name:
                    raise ValueError(f"UNMANAGED_REFUSED: foreign ownership metadata in '{name}'")
            picked.append(name)
        return sorted(set(picked))
    owned: list[str] = []
    for child in sorted(skills_dir.iterdir()):
        if C.is_reparse_point(child) or not child.is_dir():
            continue
        if child.name.lower() in managed_low or child.name.lower() in central_low:
            continue
        meta_p = child / C.BUILDER_META_FILENAME
        if meta_p.is_file() and not C.is_reparse_point(meta_p):
            try:
                m = json.loads(meta_p.read_text(encoding="utf-8"))
                if m.get("generator") == C.GENERATOR_ID and m.get("skill_name") == child.name:
                    owned.append(child.name)
            except (OSError, json.JSONDecodeError):
                continue
    return owned
