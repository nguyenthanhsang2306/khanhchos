"""Snapshot taking and three-way change diffing for detect_knowledge_changes."""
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
import git_privacy as GP  # noqa: E402
from _dkc_scan import (  # noqa: E402
    _assert_no_pending_tx,
    _build_case_map,
    _dkc_hook,
    _extract_source_rel_paths,
    _fs_key,
    _is_protected_kb_rel,
    _load_state,
    _new_tx_id,
    _norm_root_kb_dir,
    _scan_kb_files,
    _scan_skill_files,
    _scan_sources,
    _source_topic_map,
    _tx_lock,
    _validate_proposed_dir,
)
from _dkc_stale import (  # noqa: E402
    _discover_builder_skills,
    _find_stale_claims,
    _find_stale_supplementary_mappings,
)

def take_snapshot(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    explicit_skills: list[str] | None = None,
    *,
    adopt_new: bool = False,
    allow_unexcluded: bool = False,
) -> dict[str, Any]:
    kb_dir, _ = _norm_root_kb_dir(project_root, kb_rel, allow_missing=True)
    GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
    with _tx_lock(kb_dir, project_root):
        GP.assert_kb_write_allowed(project_root, kb_rel, allow_unexcluded=allow_unexcluded)
        _assert_no_pending_tx(kb_dir, project_root=project_root)
        managed = C.read_installed_skills_ledger(project_root)
        skills = _discover_builder_skills(project_root, managed, explicit_skills, adopt_new=adopt_new)
        gen_id = _new_tx_id()

        gen_state: dict[str, Any] = {}
        for sname in skills:
            sd = C.resolve_builder_skill_dir(project_root, sname, allow_missing=False)
            files = _scan_skill_files(sd)
            meta = {
                "generator": C.GENERATOR_ID,
                "generator_version": C.GENERATOR_VERSION,
                "skill_name": sname,
                "kb_dir": C.normalize_rel_posix(kb_dir, project_root),
                "generation_id": gen_id,
                "updated_utc": C.utc_now_iso(),
            }
            C.atomic_write_json(sd / C.BUILDER_META_FILENAME, meta, project_root=project_root)
            gen_state[sname] = {
                "files": files,
                "tree_sha256": C.tree_sha256(sd, exclude_names=frozenset({C.BUILDER_META_FILENAME})),
                "generation_id": gen_id,
            }

        state = {
            "schema_version": C.STATE_SCHEMA_VERSION,
            "project_root_tag": project_root.name,
            "generator": C.GENERATOR_ID,
            "generator_version": C.GENERATOR_VERSION,
            "generation_id": gen_id,
            "updated_utc": C.utc_now_iso(),
            "sources": _scan_sources(project_root),
            "kb_files": _scan_kb_files(kb_dir),
            "generated_skills": gen_state,
        }
        C.atomic_write_json(kb_dir / "state.json", state, project_root=project_root)
        return {"status": "OK", "generation_id": gen_id, "sources": len(state["sources"]), "kb_files": len(state["kb_files"]), "generated_skills": skills}


def _classify_three_way(
    oh: str | None,
    lh: str | None,
    ph: str | None,
    *,
    topic_impacted: bool,
    has_proposed_dir: bool,
) -> str:
    if oh is None:
        return "SAFE_TO_UPDATE" if lh is None else "USER_MODIFIED_PRESERVE"
    if lh == oh:
        return "SAFE_TO_UPDATE"
    # Live file differs from recorded baseline (user modified or deleted).
    if has_proposed_dir:
        if ph is not None and ph != oh:
            return "CONFLICT_USER_AND_SOURCE"
        return "USER_MODIFIED_PRESERVE"
    return "CONFLICT_USER_AND_SOURCE" if topic_impacted else "USER_MODIFIED_PRESERVE"


def _diff_changes_internal(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    *,
    proposed_dir: Path | None = None,
) -> tuple[dict[str, Any], dict[str, str], dict[str, dict[str, str]]]:
    if proposed_dir is not None:
        _validate_proposed_dir(proposed_dir)
    kb_dir, _ = _norm_root_kb_dir(project_root, kb_rel, allow_missing=False)
    state = _load_state(kb_dir, project_root)
    managed = C.read_installed_skills_ledger(project_root)
    live_sources = _scan_sources(project_root)
    old_sources = state["sources"]

    added = sorted(k for k in live_sources if k not in old_sources)
    deleted = sorted(k for k in old_sources if k not in live_sources)
    modified = sorted(k for k in live_sources if k in old_sources and live_sources[k]["sha256"] != old_sources[k]["sha256"])

    src_topics = _source_topic_map(kb_dir, project_root=project_root)
    changed_sources = sorted(set(added + deleted + modified))
    impacted_topics: set[str] = set()
    for cs in changed_sources:
        for t in src_topics.get(cs, []):
            impacted_topics.add(t)

    live_kb = _scan_kb_files(kb_dir)
    old_kb = state["kb_files"]
    kb_changed = sorted(k for k in set(live_kb) | set(old_kb) if live_kb.get(k) != old_kb.get(k))
    impacted_kb = sorted(
        {
            rel
            for rel in live_kb
            if any(C.fold_vietnamese(t) in C.fold_vietnamese(rel) for t in impacted_topics)
        }
    )

    has_prop = proposed_dir is not None
    kb_case_map = _build_case_map(set(live_kb) | set(old_kb), "kb_files")
    prop_kb_root = (proposed_dir / "kb") if proposed_dir else None
    prop_kb_hashes: dict[str, str] = {}
    if prop_kb_root and os.path.lexists(prop_kb_root):
        if C.is_reparse_point(prop_kb_root) or not prop_kb_root.is_dir():
            raise ValueError("Unsafe or invalid proposed kb/ directory")
        seen_kb_keys: dict[str, str] = {}
        for pf in sorted(prop_kb_root.rglob("*")):
            if C.is_reparse_point(pf) or C.has_reparse_ancestor(pf, stop_at=prop_kb_root):
                raise ValueError(f"ReparsePoint refused inside proposed/kb: {pf.name}")
            if pf.is_file():
                rel = pf.relative_to(prop_kb_root).as_posix()
                if _is_protected_kb_rel(rel):
                    continue
                fk = _fs_key(rel)
                if fk in seen_kb_keys:
                    raise ValueError(f"CASE_COLLISION_REFUSED: proposed/kb '{rel}' collides with '{seen_kb_keys[fk]}'")
                seen_kb_keys[fk] = rel
                canon_rel = kb_case_map.get(fk, rel)
                prop_kb_hashes[canon_rel] = C.sha256_file(pf)

    all_kb_rels = set(live_kb) | set(old_kb) | set(prop_kb_hashes)
    kb_file_statuses: dict[str, str] = {}
    for rel in sorted(all_kb_rels):
        oh = old_kb.get(rel)
        lh = live_kb.get(rel)
        ph = prop_kb_hashes.get(rel)
        t_imp = any(C.fold_vietnamese(t) in C.fold_vietnamese(rel) for t in impacted_topics)
        kb_file_statuses[rel] = _classify_three_way(oh, lh, ph, topic_impacted=t_imp, has_proposed_dir=has_prop)

    skill_file_statuses: dict[str, dict[str, str]] = {}
    live_skill_hashes_by_name: dict[str, dict[str, str]] = {}
    generation_drifts: list[str] = []
    unmanaged_refused: list[str] = []

    managed_low = {n.lower() for n in managed}
    central_low = {n.lower() for n in C.CENTRAL_V5_SKILL_NAMES}
    skills_root_live = project_root / ".agents" / "skills"
    live_skill_names: list[str] = []
    if skills_root_live.is_dir() and not C.is_reparse_point(skills_root_live):
        live_skill_names = sorted(d.name for d in skills_root_live.iterdir() if d.is_dir() and not C.is_reparse_point(d))
    skill_slug_case_map = _build_case_map(set(state["generated_skills"]) | set(live_skill_names), "skill_names")

    prop_skills_root = (proposed_dir / "skills") if proposed_dir else None
    prop_skill_dirs: dict[str, Path] = {}
    if prop_skills_root and os.path.lexists(prop_skills_root):
        if C.is_reparse_point(prop_skills_root) or not prop_skills_root.is_dir():
            raise ValueError("Unsafe or invalid proposed skills/ directory")
        seen_prop_skills: dict[str, str] = {}
        for sd_prop in sorted(prop_skills_root.iterdir()):
            if C.is_reparse_point(sd_prop):
                raise ValueError(f"ReparsePoint refused inside proposed/skills: {sd_prop.name}")
            if sd_prop.is_dir():
                sfk = _fs_key(sd_prop.name)
                if sfk in seen_prop_skills:
                    raise ValueError(f"CASE_COLLISION_REFUSED: proposed/skills '{sd_prop.name}' collides with '{seen_prop_skills[sfk]}'")
                seen_prop_skills[sfk] = sd_prop.name
                canon_sname = skill_slug_case_map.get(sfk, sd_prop.name)
                prop_skill_dirs[canon_sname] = sd_prop

    def _collect_prop_skill_hashes(prop_sd: Path | None, case_map: dict[str, str]) -> dict[str, str]:
        out_h: dict[str, str] = {}
        if prop_sd is None or not prop_sd.is_dir():
            return out_h
        seen_srels: dict[str, str] = {}
        for pf in sorted(prop_sd.rglob("*")):
            if C.is_reparse_point(pf) or C.has_reparse_ancestor(pf, stop_at=prop_sd):
                raise ValueError(f"ReparsePoint refused inside proposed skill: {pf.name}")
            if pf.is_file() and pf.name != C.BUILDER_META_FILENAME:
                srel = pf.relative_to(prop_sd).as_posix()
                fk = _fs_key(srel)
                if fk in seen_srels:
                    raise ValueError(f"CASE_COLLISION_REFUSED: proposed skill file '{srel}' collides with '{seen_srels[fk]}'")
                seen_srels[fk] = srel
                out_h[case_map.get(fk, srel)] = C.sha256_file(pf)
        return out_h

    for sname, srec in sorted(state["generated_skills"].items()):
        if sname.lower() in managed_low or sname.lower() in central_low:
            unmanaged_refused.append(sname)
            continue
        sd = project_root / ".agents" / "skills" / sname
        prop_skill_dir = prop_skill_dirs.get(sname)
        if not sd.is_dir() or C.is_reparse_point(sd):
            old_files_del: dict[str, str] = srec.get("files", {})
            del_case_map = _build_case_map(set(old_files_del), f"skill.{sname}.deleted")
            prop_s_hashes = _collect_prop_skill_hashes(prop_skill_dir, del_case_map)
            all_del_rels = set(old_files_del) | set(prop_s_hashes)
            live_skill_hashes_by_name[sname] = {}
            if all_del_rels and not sd.exists():
                fmap_del: dict[str, str] = {}
                for rel in sorted(all_del_rels):
                    oh = old_files_del.get(rel)
                    ph = prop_s_hashes.get(rel)
                    t_imp = any(C.fold_vietnamese(t) in C.fold_vietnamese(f"{sname}/{rel}") for t in impacted_topics)
                    fmap_del[rel] = _classify_three_way(oh, None, ph, topic_impacted=t_imp, has_proposed_dir=has_prop)
                skill_file_statuses[sname] = fmap_del
            else:
                skill_file_statuses[sname] = {"__DIR__": "MISSING_OR_UNSAFE"}
            continue
        meta_p = sd / C.BUILDER_META_FILENAME
        if meta_p.is_file() and not C.is_reparse_point(meta_p):
            try:
                m = json.loads(meta_p.read_text(encoding="utf-8"))
                if m.get("generation_id") != state["generation_id"]:
                    generation_drifts.append(f"{sname}:{m.get('generation_id')}!={state['generation_id']}")
            except (OSError, json.JSONDecodeError):
                generation_drifts.append(f"{sname}:CORRUPT_META")
        else:
            generation_drifts.append(f"{sname}:MISSING_META")

        live_files = _scan_skill_files(sd)
        live_skill_hashes_by_name[sname] = live_files
        old_files: dict[str, str] = srec.get("files", {})
        srel_case_map = _build_case_map(set(live_files) | set(old_files), f"skill.{sname}")
        prop_s_hashes = _collect_prop_skill_hashes(prop_skill_dir, srel_case_map)
        all_rels = set(live_files) | set(old_files) | set(prop_s_hashes)

        fmap: dict[str, str] = {}
        for rel in sorted(all_rels):
            oh = old_files.get(rel)
            lh = live_files.get(rel)
            ph = prop_s_hashes.get(rel)
            t_imp = any(C.fold_vietnamese(t) in C.fold_vietnamese(f"{sname}/{rel}") for t in impacted_topics)
            fmap[rel] = _classify_three_way(oh, lh, ph, topic_impacted=t_imp, has_proposed_dir=has_prop)
        skill_file_statuses[sname] = fmap

    for prop_sname in sorted(prop_skill_dirs):
        if prop_sname in state["generated_skills"]:
            continue
        if prop_sname.lower() in managed_low or prop_sname.lower() in central_low or prop_sname in live_skill_names:
            if prop_sname not in unmanaged_refused:
                unmanaged_refused.append(prop_sname)

    skill_non_safe = any(st != "SAFE_TO_UPDATE" for fmap in skill_file_statuses.values() for st in fmap.values())
    kb_non_safe = any(st != "SAFE_TO_UPDATE" for st in kb_file_statuses.values())
    stale_claims = _find_stale_claims(kb_dir, live_sources, project_root=project_root)
    changed_local_paths = _extract_source_rel_paths(modified) | _extract_source_rel_paths(deleted)
    added_local_paths = _extract_source_rel_paths(added)
    sup_impact = _find_stale_supplementary_mappings(
        kb_dir, changed_local_paths, added_local_paths, live_sources, project_root=project_root
    )
    primary_sources_changed = sup_impact["primary_sources_changed"]
    stale_supplementary_mappings = sup_impact["stale_supplementary_mappings"]
    reassess_supplementary_sources = sup_impact["reassess_supplementary_sources"]
    diff_out = {
        "generation_id": state["generation_id"],
        "sources": {"added": added, "modified": modified, "deleted_stale": deleted},
        "impacted_topics": sorted(impacted_topics),
        "impacted_kb_files": impacted_kb,
        "stale_claims": stale_claims,
        "primary_sources_changed": primary_sources_changed,
        "stale_supplementary_mappings": stale_supplementary_mappings,
        "reassess_supplementary_sources": reassess_supplementary_sources,
        "kb_files_changed": kb_changed,
        "kb_files": kb_file_statuses,
        "generation_drifts": generation_drifts,
        "unmanaged_refused": unmanaged_refused,
        "skill_files": skill_file_statuses,
        "has_changes": bool(
            added
            or modified
            or deleted
            or kb_changed
            or kb_non_safe
            or skill_non_safe
            or generation_drifts
            or stale_claims
            or primary_sources_changed
            or stale_supplementary_mappings
            or reassess_supplementary_sources
        ),
    }
    return diff_out, live_kb, live_skill_hashes_by_name


def diff_changes(
    project_root: Path,
    kb_rel: str = ".domain-kb",
    *,
    proposed_dir: Path | None = None,
) -> dict[str, Any]:
    diff_out, _, _ = _dkc_hook("_diff_changes_internal", _diff_changes_internal)(project_root, kb_rel, proposed_dir=proposed_dir)
    return diff_out
