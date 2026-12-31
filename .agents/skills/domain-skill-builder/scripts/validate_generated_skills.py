"""Validate project-local generated skills with canonical _evidence.py eligibility and readiness checks."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402

_PLACEHOLDER_PATTERNS = (
    re.compile(r"\{\{[^}]+\}\}"),
    re.compile(r"<(?:SUBJECT|PROJECT|REPLACE_ME|DOMAIN|TOPIC|course-name|domain-name|CITE-VERIFIED-SOURCE-ID)>", re.I),
    re.compile(r"\bTODO_FILL\b"),
    re.compile(r"\bTBD_PLACEHOLDER\b"),
)
_HARDCODED_REPO_RE = re.compile(r"[A-Za-z]:[\\/]+newversion(?:[\\/]|$)", re.I)
_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\r\n]+)\)")
_REF_DEF_RE = re.compile(r"^ {0,3}\[([^\]]+)\]:[ \t]*(<[^>\n]*>|[^\s]+)")
_REF_USE_RE = re.compile(r"!?\[([^\[\]]*)\]\[([^\[\]]*)\]")
_FILE_SCHEME = "file:" + "///"
_HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
_EXAMPLE_ID_RE = re.compile(r"(?i)\b(?:e\.g\.|example|for\s+example|sample)\s*[:=,]?\s*(?:[`'\"(\[]\s*)?[A-Z0-9][A-Z0-9_-]{1,31}\b")
_AUTHORITY_TAG_RE = re.compile(
    r"\[(?:PRIMARY MATERIAL|SUPPLEMENTARY|DERIVED|PROJECT POLICY|ASSUMPTION|CONFLICT|UNVERIFIED)\]"
)
_FACTUAL_EPISTEMIC_TAG_RE = re.compile(r"\[(?:VERIFIED FACT|DOCUMENTED REQUIREMENT)\]")
_FORMAT_INSTRUCTION_CUE_RE = re.compile(
    r"(?i)\b(?:distinguish|label|labels|tag|tags|tagged|mark|annotate|prefix|format|classify|separate|"
    r"never\s+(?:use|apply|tag|label|mark)|do\s+not\s+(?:use|apply|tag|label|mark)|avoid|prefer|require|"
    r"format\s+example|example\s+format|sample\s+format|template|syntax|e\.g\.)\b|"
    r"(?:phân\s+biệt|gắn\s+nhãn|đánh\s+dấu|định\s+dạng|không\s+dùng|tránh\s+dùng|ví\s+dụ\s+định\s+dạng)"
)
_TAG_NOUN_AFTER_RE = re.compile(r"^\s*(?:tags?|labels?|markers?|badges?|prefix(?:es)?|sections?|nhãn)\b", re.I)
_PLACEHOLDER_TOKEN_RE = re.compile(r"<[A-Za-z0-9_ -]{2,40}>|\{\{[^}]+\}\}")

_WORD_STOP = frozenset(
    {
        "use", "when", "for", "and", "the", "with", "not", "this", "that", "from", "into", "your",
        "are", "can", "will", "should", "must", "only", "also", "any", "all", "such", "about",
        "using", "used", "other", "than", "then", "have", "has", "been", "being", "their", "them",
        "skill", "project", "local", "domain", "knowledge", "base",
    }
)
_REQUIRED_SECTION_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("scope_boundaries", ("scope", "boundar", "does not own", "not for")),
    ("workflow", ("workflow", "procedure", "step", "process")),
    ("knowledge_retrieval", ("retrieval", ".domain-kb", "source-registry", "build_knowledge_index")),
    ("verification_epistemic", ("verif", "epistemic", "evidence", "verified fact", "datasheet verified")),
    ("missing_evidence", ("missing", "unavailable", "offline", "conflict", "unverified")),
)


def _trigger_tokens(desc: str) -> set[str]:
    low = C.fold_vietnamese(desc)
    low = re.split(r"\bnot for\b", low, maxsplit=1)[0]
    toks = re.findall(r"[a-z0-9]{3,}", low)
    return {t for t in toks if t not in _WORD_STOP}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def _check_target(raw_target: str, md_path: Path, line_no: int, project_root: Path, errors: list[str]) -> None:
    target = raw_target.strip().strip("<>").split()[0] if raw_target.strip() else ""
    if not target:
        errors.append(f"{md_path.name}:L{line_no}: empty link destination")
        return
    if target.startswith(("http://", "https://", "mailto:", "tel:", "#")):
        return
    if target.lower().startswith(_FILE_SCHEME):
        errors.append(f"{md_path.name}:L{line_no}: forbidden local file URI link")
        return
    rel_part = target.split("#", 1)[0].split("?", 1)[0]
    if not rel_part:
        return
    try:
        resolved = C.safe_resolve_within(project_root, (md_path.parent / rel_part), allow_missing=True)
    except ValueError as exc:
        errors.append(f"{md_path.name}:L{line_no}: unsafe link '{target}' ({exc})")
        return
    if not resolved.exists():
        errors.append(f"{md_path.name}:L{line_no}: broken relative link '{target}'")


def _check_markdown_links_and_fences(md_path: Path, project_root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    text = md_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    fence_char: str | None = None
    fence_len = 0
    ref_defs: dict[str, str] = {}
    body_lines: list[tuple[int, str]] = []

    for idx, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if fence_char is not None:
            if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$", stripped):
                fence_char = None
                fence_len = 0
            continue
        m_f = _FENCE_RE.match(line)
        if m_f:
            fence_char = m_f.group(1)[0]
            fence_len = len(m_f.group(1))
            continue
        if line.startswith(("    ", "\t")):
            continue
        m_ref = _REF_DEF_RE.match(line)
        if m_ref:
            ref_defs[m_ref.group(1).strip().lower()] = m_ref.group(2)
            continue
        body_lines.append((idx, line))

    if fence_char is not None:
        errors.append(f"{md_path.name}: unbalanced code fence ({fence_char * fence_len})")

    for idx, line in body_lines:
        no_code = re.sub(r"`[^`]*`", "", line)
        for lm in _LINK_RE.finditer(no_code):
            _check_target(lm.group(1), md_path, idx, project_root, errors)
        for rm in _REF_USE_RE.finditer(no_code):
            key = (rm.group(2) or rm.group(1)).strip().lower()
            if key in ref_defs:
                _check_target(ref_defs[key], md_path, idx, project_root, errors)

    return errors, warnings


def _strip_non_citation_contexts(text: str) -> str:
    """Strip HTML comments and explicit template example snippets so they cannot satisfy citations (R1-05)."""
    no_comments = _HTML_COMMENT_RE.sub(" ", text)
    return _EXAMPLE_ID_RE.sub(" ", no_comments)


def _has_source_id_token(sid: str, text: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9_-]){re.escape(sid)}(?![A-Za-z0-9_-])", text))


def _strip_inline_code_spans(text: str) -> str:
    """Replace CommonMark inline backtick code spans except pure source-ID citations (R2-08)."""
    return C.strip_inline_code_preserving_source_ids(text)


_UNKNOWN_CITE_ID_RE = re.compile(
    r"(?<![A-Za-z0-9_-])("
    r"(?:SRC|EXT|REF|DOC|PAPER|BOOK|DUP|SUP|URL|WEB|SLIDE|LEC|TRM|DS)[-_][A-Z0-9][A-Z0-9_-]{0,24}"
    r")(?![A-Za-z0-9_-])"
)
_NO_SPLIT_ABBREVS = frozenset(
    {
        "eg", "ie", "e.g", "i.e", "vs", "etc", "sec", "fig", "eq", "ch", "p", "pp",
        "no", "ref", "al", "dr", "mr", "ms", "vol", "rev", "ver", "approx", "max", "min",
    }
)


def _split_factual_sentences(text: str) -> list[str]:
    """Split prose into sentence segments on `. ! ?` boundaries while preserving decimals, abbreviations, and ellipses."""
    n = len(text)
    sentences: list[str] = []
    start = 0
    i = 0
    while i < n:
        ch = text[i]
        if ch in ".!?" and i + 1 < n and text[i + 1].isspace():
            is_ellipsis = (i > 0 and text[i - 1] == ".") or (i + 1 < n and text[i + 1] == ".")
            if not is_ellipsis:
                word_m = re.search(r"([A-Za-z0-9_.-]+)$", text[:i])
                last_tok = word_m.group(1).lower() if word_m else ""
                if ch == "." and last_tok in _NO_SPLIT_ABBREVS:
                    i += 1
                    continue
                k = i + 1
                while k < n and text[k].isspace():
                    k += 1
                if k < n and (text[k].isupper() or text[k].isdigit() or text[k] in "([\"'`"):
                    seg = text[start : i + 1].strip()
                    if seg:
                        sentences.append(seg)
                    start = k
                    i = k
                    continue
        i += 1
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences if sentences else ([text.strip()] if text.strip() else [])


def _strip_yaml_frontmatter_preserve_lines(raw_text: str) -> str:
    norm = raw_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = norm.split("\n")
    if not lines or lines[0].strip() != "---":
        return norm
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            return "\n".join([""] * (idx + 1) + lines[idx + 1 :])
    return norm


def _extract_statement_units(text: str) -> list[tuple[int, str]]:
    """Extract logical non-code statement units [(start_line_1based, text)] skipping HTML comments and code blocks."""
    cleaned = _HTML_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    lines = cleaned.splitlines()
    units: list[tuple[int, str]] = []
    cur_lines: list[str] = []
    cur_start = 1
    fence_char: str | None = None
    fence_len = 0

    def flush() -> None:
        nonlocal cur_lines
        if cur_lines:
            joined = " ".join(ln.strip() for ln in cur_lines if ln.strip()).strip()
            if joined:
                units.append((cur_start, joined))
            cur_lines = []

    for idx, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if fence_char is not None:
            if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$", stripped):
                fence_char = None
                fence_len = 0
            continue
        m_f = _FENCE_RE.match(line)
        if m_f:
            flush()
            fence_char = m_f.group(1)[0]
            fence_len = len(m_f.group(1))
            continue
        if not cur_lines and line.startswith(("    ", "\t")):
            continue
        if not stripped:
            flush()
            continue
        is_new_block = bool(
            re.match(r"^#{1,6}\s+", stripped)
            or re.match(r"^(?:[-*+]\s+|\d+\.\s+)", stripped)
            or stripped.startswith("|")
            or _AUTHORITY_TAG_RE.match(stripped)
        )
        if is_new_block:
            flush()
            cur_start = idx
            cur_lines = [stripped]
        else:
            if not cur_lines:
                cur_start = idx
            cur_lines.append(stripped)
    flush()
    return units


def _is_formatting_or_example_primary_mention(
    span_text: str,
    full_unit_no_code: str,
    tag_pos_in_unit: int,
    *,
    all_source_ids: set[str],
) -> bool:
    """Return True ONLY for formatting rules, tag taxonomies, or placeholder template examples (not factual claims)."""
    has_factual_ep = bool(_FACTUAL_EPISTEMIC_TAG_RE.search(span_text))
    has_placeholders = bool(_PLACEHOLDER_TOKEN_RE.search(span_text))
    cited_any_sid = any(_has_source_id_token(sid, _strip_non_citation_contexts(span_text)) for sid in all_source_ids)

    if has_factual_ep and not has_placeholders:
        return False
    if cited_any_sid and not has_placeholders:
        return False

    after = full_unit_no_code[tag_pos_in_unit + len("[PRIMARY MATERIAL]") :]
    before = full_unit_no_code[:tag_pos_in_unit]
    clause_before = re.split(r"[.!?\n]", before)[-1]

    if (
        not has_factual_ep
        and not cited_any_sid
        and re.match(
            r"^(?:[-*+]\s+|\d+\.\s+)?(?:format\s+example|example\s+format|sample\s+format|template(?:\s+example)?|syntax|ví\s+dụ\s+định\s+dạng)\s*:",
            full_unit_no_code.strip(),
            re.I,
        )
        and (has_placeholders or _TAG_NOUN_AFTER_RE.match(after) or "e.g." in full_unit_no_code.lower() or "example" in full_unit_no_code.lower())
    ):
        return True
    if re.match(r"^\[PRIMARY MATERIAL\]\s*(?:`|<|[A-Za-z0-9_-]*<)", span_text.strip()) and has_placeholders and not cited_any_sid and not has_factual_ep:
        return True
    if has_placeholders and not cited_any_sid and not has_factual_ep:
        return True

    # Parenthetical section/template label like "1. Nội dung theo tài liệu của bạn ([PRIMARY MATERIAL])"
    if re.search(r"\(\s*$", before) and re.match(r"^\s*\)", after) and not cited_any_sid:
        return True
    # Tag-list / taxonomy enumeration like "[PRIMARY MATERIAL], [SUPPLEMENTARY], [DERIVED]"
    if re.match(r"^\s*(?:[,/|]|vs\.?|and|or|và|hoặc)\s*(?:`?\s*)?\[(?:SUPPLEMENTARY|DERIVED|PROJECT POLICY|ASSUMPTION|CONFLICT|UNVERIFIED)\]", after, re.I):
        return True
    if re.search(r"\[(?:SUPPLEMENTARY|DERIVED|PROJECT POLICY|ASSUMPTION|CONFLICT|UNVERIFIED)\]\s*(?:[,/|]|vs\.?|and|or|và|hoặc)\s*$", before, re.I):
        return True
    if _TAG_NOUN_AFTER_RE.match(after) and not cited_any_sid:
        return True
    if _FORMAT_INSTRUCTION_CUE_RE.search(clause_before) and not cited_any_sid:
        # Check if followed by a real claim or just meta-explanation of tag usage
        if re.match(r"^\s*(?:for\b|to\b|when\b|only\b|tag|label|section|on\b|in\b|from\b|instead\b|cho\b|khi\b|$)", after, re.I):
            return True
        if _FORMAT_INSTRUCTION_CUE_RE.search(clause_before) and ("e.g." in clause_before.lower() or "example" in clause_before.lower() or "template" in clause_before.lower()):
            return True
    return False


def _validate_primary_material_statements(
    md_docs: list[tuple[str, str]],
    reg_res: dict[str, Any],
) -> list[str]:
    """Validate individual [PRIMARY MATERIAL] factual statements across SKILL.md and references/."""
    errs: list[str] = []
    sources_by_id = reg_res.get("sources_by_id", {})
    subs_ids = set(reg_res.get("substantive_verified_source_ids") or [])
    all_primary_ids = sorted(sid for sid, s in sources_by_id.items() if s.get("source_role") == "PRIMARY_USER_MATERIAL")
    valid_primary_ids = sorted(
        sid
        for sid in all_primary_ids
        if sid in subs_ids and E.is_valid_primary_source(sources_by_id[sid])
    )
    non_primary_ids = sorted(sid for sid in sources_by_id if sid not in set(all_primary_ids))
    all_source_ids = set(sources_by_id.keys())

    for rel_label, text in md_docs:
        for line_no, unit in _extract_statement_units(text):
            unit_no_code = _strip_inline_code_spans(unit)
            if "[PRIMARY MATERIAL]" not in unit_no_code:
                continue

            tag_matches = list(_AUTHORITY_TAG_RE.finditer(unit_no_code))
            if not tag_matches:
                continue

            for idx, m_tag in enumerate(tag_matches):
                if m_tag.group(0) != "[PRIMARY MATERIAL]":
                    continue
                span_start = m_tag.start()
                span_end = tag_matches[idx + 1].start() if idx + 1 < len(tag_matches) else len(unit_no_code)
                full_span = unit_no_code[span_start:span_end].strip()
                sub_spans = [s.strip() for s in re.split(r"(?=(?:\[VERIFIED FACT\]|\[DOCUMENTED REQUIREMENT\]))", full_span) if s.strip()]
                if len(sub_spans) >= 2 and re.fullmatch(r"\[PRIMARY MATERIAL\](?:[\s:,-]*)", sub_spans[0]):
                    sub_spans = [f"{sub_spans[0]} {sub_spans[1]}".strip(), *sub_spans[2:]]
                if not sub_spans:
                    sub_spans = [full_span]

                for sub_i, raw_span in enumerate(sub_spans):
                    is_single = (sub_i == 0 and len(sub_spans) == 1)
                    span_text = raw_span if raw_span.startswith("[PRIMARY MATERIAL]") else f"[PRIMARY MATERIAL] {raw_span}"
                    if _is_formatting_or_example_primary_mention(
                        span_text,
                        unit_no_code if is_single else span_text,
                        span_start if is_single else 0,
                        all_source_ids=all_source_ids,
                    ):
                        continue

                    sent_list = _split_factual_sentences(span_text)
                    for s_idx, sent in enumerate(sent_list):
                        if s_idx > 0 and len(re.findall(r"[A-Za-z0-9_]{2,}", sent)) < 2:
                            continue
                        cite_span = _strip_non_citation_contexts(sent)
                        cited_valid_pri = [sid for sid in valid_primary_ids if _has_source_id_token(sid, cite_span)]
                        cited_inelig_pri = [
                            sid
                            for sid in all_primary_ids
                            if sid not in set(valid_primary_ids) and _has_source_id_token(sid, cite_span)
                        ]
                        cited_non_pri = [sid for sid in non_primary_ids if _has_source_id_token(sid, cite_span)]
                        cited_unknown = sorted(set(_UNKNOWN_CITE_ID_RE.findall(cite_span)) - all_source_ids)

                        if not all_primary_ids:
                            errs.append(
                                f"{rel_label}:L{line_no}: [PRIMARY MATERIAL] statement invalid while source-registry.json has 0 PRIMARY_USER_MATERIAL sources"
                            )
                        elif cited_unknown:
                            errs.append(
                                f"{rel_label}:L{line_no}: [PRIMARY MATERIAL] statement cites unknown source ID(s) ({', '.join(cited_unknown)})"
                            )
                        elif cited_non_pri and not cited_valid_pri:
                            errs.append(
                                f"{rel_label}:L{line_no}: [PRIMARY MATERIAL] statement cites non-primary source(s) ({', '.join(cited_non_pri)})"
                            )
                        elif cited_non_pri and cited_valid_pri:
                            errs.append(
                                f"{rel_label}:L{line_no}: [PRIMARY MATERIAL] statement mixes non-primary source(s) ({', '.join(cited_non_pri)}) under primary tag"
                            )
                        elif cited_inelig_pri and not cited_valid_pri:
                            errs.append(
                                f"{rel_label}:L{line_no}: [PRIMARY MATERIAL] statement cites only ineligible/unreviewed primary source(s) ({', '.join(cited_inelig_pri)})"
                            )
                        elif not cited_valid_pri:
                            errs.append(
                                f"{rel_label}:L{line_no}: [PRIMARY MATERIAL] statement lacks a direct citation to an eligible PRIMARY_USER_MATERIAL source"
                            )
    return errs


def _load_kb_context(project_root: Path, kb_rel: str) -> dict[str, Any]:
    kb_dir = C.resolve_kb_dir(project_root, kb_rel, allow_missing=True, allow_subdirs=False)
    terms: set[str] = set()
    gen_id: str | None = None
    tracked_skills: list[str] = []

    reg_res, claims_res, load_errors = E.load_registry_and_claims(kb_dir, project_root=project_root)
    reg_present = os.path.lexists(kb_dir / "source-registry.json")
    topics_present = (
        ((kb_dir / "topics").is_dir() and any((kb_dir / "topics").rglob("*.md")))
        or os.path.lexists(kb_dir / "conflicts.md")
    )
    kb_evidence_expected = reg_present or os.path.lexists(kb_dir / "claims.json") or topics_present
    if kb_evidence_expected and not reg_present:
        load_errors.append("Missing .domain-kb/source-registry.json for evidence-backed KB/skill")
    if reg_res is not None and not reg_res.get("valid", False):
        load_errors.extend(f"source-registry.json: {e}" for e in reg_res.get("errors", []))
    if claims_res is not None and not claims_res.get("valid", False):
        load_errors.extend(f"claims.json: {e}" for e in claims_res.get("errors", []))

    if reg_res is not None:
        for s in reg_res["sources_by_id"].values():
            for t in s.get("relevant_topics", []):
                if isinstance(t, str) and len(t) >= 3:
                    terms.add(C.fold_vietnamese(t))
            title = str(s.get("title", ""))
            for w in re.findall(r"[A-Za-z0-9_-]{4,}", title):
                fw = C.fold_vietnamese(w)
                if fw not in _WORD_STOP:
                    terms.add(fw)

    state_path = kb_dir / "state.json"
    if state_path.is_file() and not C.is_reparse_point(state_path):
        try:
            st = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(st, dict):
                if isinstance(st.get("generation_id"), str):
                    gen_id = st["generation_id"]
                gs = st.get("generated_skills")
                if isinstance(gs, dict):
                    tracked_skills = sorted(k for k in gs if isinstance(k, str))
        except (OSError, json.JSONDecodeError):
            load_errors.append("Corrupt .domain-kb/state.json")

    return {
        "kb_dir": kb_dir,
        "reg_present": reg_present,
        "reg_res": reg_res,
        "claims_res": claims_res,
        "load_errors": load_errors,
        "terms": terms,
        "gen_id": gen_id,
        "tracked_skills": tracked_skills,
    }


def validate_one_skill(
    skill_dir: Path,
    project_root: Path,
    *,
    managed_skills: set[str],
    other_triggers: dict[str, set[str]],
    kb_ctx: dict[str, Any],
    max_skill_tokens: int,
) -> dict[str, Any]:
    name = skill_dir.name
    errors: list[str] = []
    warnings: list[str] = []
    if not C.validate_skill_slug(name):
        errors.append(f"Invalid skill folder slug: '{name}'")

    central_low = {n.lower() for n in C.CENTRAL_V5_SKILL_NAMES}
    managed_low = {n.lower() for n in managed_skills}
    if name.lower() in central_low:
        errors.append(f"Collision: '{name}' matches a central library skill name")
    if name.lower() in managed_low:
        errors.append(f"Collision: '{name}' is managed by central installer (.agents/installed-skills.json)")
    if not name.startswith("domain-"):
        warnings.append(f"Naming recommendation: prefer 'domain-<topic>-<role>' namespace instead of '{name}'")

    kb_gen_id = kb_ctx["gen_id"]
    meta_path = skill_dir / C.BUILDER_META_FILENAME
    if meta_path.is_file() and not C.is_reparse_point(meta_path):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("generator") != C.GENERATOR_ID:
                errors.append("Invalid .domain-builder-meta.json generator field")
            if meta.get("skill_name") != name:
                errors.append("Mismatch between .domain-builder-meta.json skill_name and folder name")
            if kb_gen_id and meta.get("generation_id") and meta.get("generation_id") != kb_gen_id:
                warnings.append(
                    f"DRIFT_GENERATION_ID: skill generation_id={meta.get('generation_id')} != .domain-kb/state.json generation_id={kb_gen_id}"
                )
        except (OSError, json.JSONDecodeError):
            errors.append("Corrupted .domain-builder-meta.json")
    else:
        warnings.append("Missing .domain-builder-meta.json ownership metadata")

    for cur_root, dirnames, filenames in os.walk(skill_dir, topdown=True, followlinks=False):
        wr = Path(cur_root)
        for d in list(dirnames):
            dp = wr / d
            if C.is_reparse_point(dp):
                errors.append(f"ReparsePoint/symlink refused: {d}")
                dirnames.remove(d)
            elif d == "__pycache__":
                errors.append(f"Python cache directory forbidden: {dp.relative_to(skill_dir).as_posix()}")
        for fn in filenames:
            fp = wr / fn
            if C.is_reparse_point(fp):
                errors.append(f"ReparsePoint/symlink refused: {fn}")
            elif fn.endswith(".pyc"):
                errors.append(f"Bytecode file forbidden: {fn}")

    sm = skill_dir / "SKILL.md"
    if not sm.is_file() or C.is_reparse_point(sm):
        errors.append("Missing or unsafe SKILL.md")
        return {"skill_name": name, "valid": False, "errors": errors, "warnings": warnings}

    raw_text = sm.read_text(encoding="utf-8", errors="replace")
    try:
        fm, body = C.parse_skill_frontmatter(raw_text)
    except ValueError as exc:
        errors.append(f"YAML frontmatter error: {exc}")
        return {"skill_name": name, "valid": False, "errors": errors, "warnings": warnings}

    fm_name = str(fm.get("name", ""))
    desc = str(fm.get("description", ""))
    if fm_name != name:
        errors.append(f"Frontmatter name '{fm_name}' != directory name '{name}'")
    desc_words = len(desc.split())
    if not desc or desc_words < 10:
        errors.append(f"Description too short ({desc_words} words); need clear positive trigger and negative boundary")
    elif desc_words > 100:
        warnings.append(f"Description verbose ({desc_words} words); target 20-85 words")
    if len(desc) > 1024:
        errors.append(f"Description exceeds 1024 chars ({len(desc)})")
    if "not for" not in desc.lower() and "do not use" not in desc.lower():
        warnings.append("Description lacks explicit negative boundary ('Not for ...')")

    body_stripped = body.strip()
    if len(body_stripped) < 150:
        errors.append(f"SKILL.md body empty or too short ({len(body_stripped)} chars; min 150)")

    est_tokens = C.estimate_tokens_chars4(body)
    if est_tokens > max_skill_tokens:
        errors.append(f"SKILL.md body exceeds budget: {est_tokens} estimated tokens (max {max_skill_tokens})")

    body_low = body.lower()
    lf_tags_low = [t.lower() for t in getattr(C, "LOCAL_FIRST_DISTINCTION_TAGS", ())]
    for label, keywords in _REQUIRED_SECTION_GROUPS:
        has_kw = any(kw in body_low for kw in keywords)
        if not has_kw and "epistemic" in label.lower():
            has_kw = any(tag in body_low for tag in lf_tags_low)
        if not has_kw:
            if label == "workflow":
                errors.append("Required section/rule missing from SKILL.md body: workflow")
            else:
                warnings.append(f"Recommended section/rule missing: {label}")

    all_md = [sm]
    refs_dir = skill_dir / "references"
    if refs_dir.is_dir() and not C.is_reparse_point(refs_dir):
        all_md.extend(sorted(p for p in refs_dir.rglob("*.md") if not C.is_reparse_point(p)))

    substantive_parts: list[str] = [body]
    for mp in all_md:
        txt = mp.read_text(encoding="utf-8", errors="replace")
        if mp != sm:
            substantive_parts.append(txt)
        le, lw = _check_markdown_links_and_fences(mp, project_root)
        errors.extend(le)
        warnings.extend(lw)
        for pat in _PLACEHOLDER_PATTERNS:
            m = pat.search(txt)
            if m:
                errors.append(f"{mp.name}: unfilled template placeholder '{m.group(0)}'")
        pp = C.has_personal_path(txt)
        if pp:
            errors.append(f"{mp.name}: personal filesystem path leaked (<redacted>)")
        if _HARDCODED_REPO_RE.search(txt):
            errors.append(f"{mp.name}: hardcoded central library path detected")
        inj = C.scan_prompt_injection(txt)
        if inj:
            errors.append(f"{mp.name}: suspicious prompt-injection pattern copied into skill: {', '.join(inj)}")
        if C.has_live_secret(txt):
            errors.append(f"{mp.name}: possible live secret/credential detected")

    substantive_raw = "\n".join(substantive_parts)
    substantive_cite_text = _strip_non_citation_contexts(C.strip_inline_code_preserving_source_ids(substantive_raw))
    substantive_fold = C.fold_vietnamese(substantive_raw)

    # Canonical evidence & citation gate (CG-02, R1-05, R1-09, R2-10)
    reg_res = kb_ctx["reg_res"]
    claims_res = kb_ctx["claims_res"]
    evidence_errors: list[str] = list(kb_ctx["load_errors"])
    if kb_ctx["reg_present"] and reg_res is not None:
        subs_ids = reg_res["substantive_verified_source_ids"]
        all_ids = sorted(reg_res["sources_by_id"].keys())
        ineligible_ids = [sid for sid in all_ids if sid not in subs_ids]
        if not subs_ids:
            cited_inelig = [sid for sid in ineligible_ids if _has_source_id_token(sid, substantive_cite_text)]
            status_summary = ", ".join(f"{k}:{v}" for k, v in sorted(reg_res["status_counts"].items())) or "empty"
            if cited_inelig:
                evidence_errors.append(
                    f"Missing verified citation: source registry has 0 substantive verified sources ({status_summary}); "
                    f"cited only unverified/unavailable/rejected/ineligible source(s) ({', '.join(cited_inelig)})"
                )
            else:
                evidence_errors.append(
                    f"Missing verified citation: source registry has 0 substantive verified sources ({status_summary})"
                )
        else:
            cited_verified = [sid for sid in subs_ids if _has_source_id_token(sid, substantive_cite_text)]
            if not cited_verified:
                cited_bad = [sid for sid in ineligible_ids if _has_source_id_token(sid, substantive_cite_text)]
                if cited_bad:
                    evidence_errors.append(
                        f"Missing verified citation: only unverified/unavailable/rejected/ineligible source(s) cited ({', '.join(cited_bad)})"
                    )
                else:
                    evidence_errors.append(
                        "Missing verified citation: no substantive verified source_id from .domain-kb/source-registry.json cited in SKILL.md body or references/"
                    )
        if claims_res is None:
            warnings.append("claims.json absent: claim_grounding=NOT_ASSESSED (readiness capped at READY_WITH_LIMITATIONS)")
        elif claims_res.get("supported_claim_count", 0) == 0:
            evidence_errors.append("claims.json contains zero supported substantive/policy claims")

    skill_md_texts = [body]
    md_docs_for_primary_check: list[tuple[str, str]] = [("SKILL.md", _strip_yaml_frontmatter_preserve_lines(raw_text))]
    for extra_md in sorted(skill_dir.rglob("*.md")):
        if extra_md == sm or C.is_reparse_point(extra_md) or C.has_reparse_ancestor(extra_md, stop_at=skill_dir):
            continue
        try:
            extra_txt = extra_md.read_text(encoding="utf-8", errors="replace")
            skill_md_texts.append(extra_txt)
            md_docs_for_primary_check.append((extra_md.relative_to(skill_dir).as_posix(), extra_txt))
        except Exception:
            pass
    combined_skill_text = "\n".join(skill_md_texts)
    evidence_errors.extend(_validate_primary_material_statements(md_docs_for_primary_check, reg_res or {}))
    if reg_res is not None:
        primary_ids = list(reg_res.get("primary_source_ids") or [])
        supp_ids = list(reg_res.get("supplementary_source_ids") or [])
        if primary_ids and supp_ids and "[PRIMARY MATERIAL]" not in combined_skill_text and "[SUPPLEMENTARY]" not in combined_skill_text:
            warnings.append(
                "Both primary and supplementary sources exist in source-registry.json, but generated skill lacks [PRIMARY MATERIAL] / [SUPPLEMENTARY] distinction tags."
            )
        if reg_res.get("conflict_records") and "[CONFLICT]" not in combined_skill_text:
            warnings.append(
                "Conflicts recorded in source-registry.json, but generated skill lacks [CONFLICT] distinction tag."
            )

    kb_terms = kb_ctx["terms"]
    if kb_terms:
        matched_terms = [t for t in kb_terms if t in substantive_fold]
        if len(matched_terms) < min(2, len(kb_terms)):
            errors.append("Domain-specificity check failed: skill body/references appear too generic relative to .domain-kb/")

    my_toks = _trigger_tokens(desc)
    overlaps: list[str] = []
    for other_name, o_toks in other_triggers.items():
        if other_name == name:
            continue
        score = _jaccard(my_toks, o_toks)
        if score >= 0.45:
            overlaps.append(f"{other_name} ({score:.2f})")
    if overlaps:
        warnings.append(f"High trigger-token overlap: {', '.join(overlaps)}")

    structural_valid = len(errors) == 0
    evidence_eligible = len(evidence_errors) == 0
    all_errors = errors + evidence_errors
    return {
        "skill_name": name,
        "valid": structural_valid and evidence_eligible,
        "structural_valid": structural_valid,
        "evidence_eligible": evidence_eligible,
        "description_words": desc_words,
        "tier1_est_tokens_chars4": C.estimate_tokens_chars4(f"name: {fm_name}\ndescription: {desc}"),
        "tier2_est_tokens_chars4": est_tokens,
        "structural_errors": errors,
        "evidence_errors": evidence_errors,
        "errors": all_errors,
        "warnings": warnings,
    }


def validate_project_skills(
    project_root: Path,
    *,
    skill_filter: str | None = None,
    kb_rel: str = ".domain-kb",
    max_skill_tokens: int = 1300,
) -> dict[str, Any]:
    managed = C.read_installed_skills_ledger(project_root)
    kb_ctx = _load_kb_context(project_root, kb_rel)
    tracked_skills = kb_ctx["tracked_skills"]
    reg_res = kb_ctx["reg_res"]
    claims_res = kb_ctx["claims_res"]
    skills_dir = project_root / ".agents" / "skills"

    def _finish(valid: bool, checked: int, results: list[dict[str, Any]], warnings: list[str]) -> dict[str, Any]:
        struct_ok = all(r.get("structural_valid", r.get("valid", False)) for r in results) if results else (valid and not kb_ctx["load_errors"])
        evid_ok = (all(r.get("evidence_eligible", r.get("valid", False)) for r in results) if results else valid) and not kb_ctx["load_errors"]
        if reg_res is not None:
            dims, readiness = E.evaluate_dimensions_and_readiness(
                reg_res,
                claims_res,
                skill_validation_valid=valid,
                checked_skills=checked,
                project_root_checked=True,
            )
        else:
            dims = {
                "structural_validity": "PASS" if struct_ok else "FAIL",
                "source_accessibility": "UNKNOWN",
                "source_authenticity": "UNKNOWN",
                "extraction_depth": "NOT_ASSESSED",
                "evidence_sufficiency": "NOT_ASSESSED" if not kb_ctx["load_errors"] else "INSUFFICIENT",
                "claim_grounding": "NOT_ASSESSED",
                "conflict_status": "NOT_ASSESSED",
                "freshness": "UNKNOWN",
                "knowledge_quality": "FAIL" if not valid else ("NOT_ASSESSED" if checked == 0 else "PARTIAL"),
                "readiness": "NOT_READY" if not valid else ("NOT_ASSESSED" if checked == 0 else "READY_WITH_LIMITATIONS"),
            }
            readiness = dims["readiness"]
        return {
            "valid": valid,
            "structural_valid": struct_ok,
            "evidence_eligible": evid_ok,
            "checked": checked,
            "token_metric_basis": "ESTIMATED_CHARS_DIV_4",
            "warnings": warnings,
            "results": results,
            "dimensions": dims,
            "readiness": readiness,
            "mechanical_checks_scope": E.MECHANICAL_CHECKS_SCOPE,
            "semantic_entailment_note": E.SEMANTIC_ENTAILMENT_NOTE,
        }

    agents_dir = project_root / ".agents"
    if C.is_reparse_point(agents_dir) or C.has_reparse_ancestor(skills_dir, stop_at=project_root):
        raise ValueError("Refusing symlink/reparse .agents/skills directory")
    if not skills_dir.is_dir():
        if skill_filter:
            return _finish(
                False,
                0,
                [{"skill_name": skill_filter, "valid": False, "errors": [f"Requested skill not found: {skill_filter}"], "warnings": []}],
                [],
            )
        if tracked_skills:
            return _finish(
                False,
                0,
                [
                    {
                        "skill_name": "__STATE__",
                        "valid": False,
                        "errors": [f"Missing .agents/skills directory while state.json tracks: {', '.join(tracked_skills)}"],
                        "warnings": [],
                    }
                ],
                [],
            )
        return _finish(True, 0, [], ["No .agents/skills directory present"])
    if C.is_reparse_point(skills_dir):
        raise ValueError("Refusing symlink/reparse .agents/skills directory")

    other_triggers: dict[str, set[str]] = {}
    candidate_dirs: list[Path] = []
    unclaimed_dirs: list[str] = []
    central_low = {n.lower() for n in C.CENTRAL_V5_SKILL_NAMES}

    for child in sorted(skills_dir.iterdir()):
        if C.is_reparse_point(child) or not child.is_dir():
            continue
        sm = child / "SKILL.md"
        if sm.is_file() and not C.is_reparse_point(sm):
            try:
                fm, _ = C.parse_skill_frontmatter(sm.read_text(encoding="utf-8", errors="replace"))
                other_triggers[child.name] = _trigger_tokens(str(fm.get("description", "")))
            except ValueError:
                pass
        if skill_filter:
            if child.name == skill_filter:
                candidate_dirs.append(child)
        else:
            if child.name not in managed and (child / C.BUILDER_META_FILENAME).is_file():
                candidate_dirs.append(child)
            elif child.name not in managed and child.name.lower() not in central_low:
                unclaimed_dirs.append(child.name)

    if skill_filter and not candidate_dirs:
        return _finish(
            False,
            0,
            [{"skill_name": skill_filter, "valid": False, "errors": [f"Requested skill not found: {skill_filter}"], "warnings": []}],
            [],
        )

    if not skill_filter and not candidate_dirs and tracked_skills:
        return _finish(
            False,
            0,
            [
                {
                    "skill_name": "__STATE__",
                    "valid": False,
                    "errors": [f"No builder-owned skills found while state.json tracks: {', '.join(tracked_skills)}"],
                    "warnings": [],
                }
            ],
            [],
        )

    results = [
        validate_one_skill(
            sd,
            project_root,
            managed_skills=managed,
            other_triggers=other_triggers,
            kb_ctx=kb_ctx,
            max_skill_tokens=max_skill_tokens,
        )
        for sd in candidate_dirs
    ]
    if not skill_filter and tracked_skills:
        present_names = {r["skill_name"] for r in results}
        missing_tracked = sorted(set(tracked_skills) - present_names)
        if missing_tracked:
            results.append(
                {
                    "skill_name": "__STATE__",
                    "valid": False,
                    "structural_valid": False,
                    "evidence_eligible": False,
                    "errors": [f"Missing builder-owned tracked skill(s) from .agents/skills: {', '.join(missing_tracked)}"],
                    "warnings": [],
                }
            )
    top_warnings: list[str] = []
    if not skill_filter and not results and unclaimed_dirs:
        top_warnings.append(
            f"No builder-owned skills validated (0); unclaimed directories present: {', '.join(unclaimed_dirs)} (run snapshot --adopt-new or pass --skill)"
        )
    all_valid = all(r["valid"] for r in results) and not kb_ctx["load_errors"]
    return _finish(all_valid, len(results), results, top_warnings)


def _to_compact(report: dict[str, Any]) -> str:
    lines = [
        f"SKILL_VALIDATION valid={report['valid']} readiness={report.get('readiness', 'UNKNOWN')} "
        f"checked={report['checked']} basis={report.get('token_metric_basis', 'ESTIMATED_CHARS_DIV_4')}",
        f"DIMENSIONS={json.dumps(report.get('dimensions', {}), sort_keys=True)}",
    ]
    for w in report.get("warnings", []):
        lines.append(f"WARN: {w}")
    for r in report["results"]:
        lines.append(
            f"- {r['skill_name']}: valid={r['valid']} t1~{r.get('tier1_est_tokens_chars4', 0)}t t2~{r.get('tier2_est_tokens_chars4', 0)}t errs={len(r['errors'])} warns={len(r['warnings'])}"
        )
        for e in r["errors"]:
            lines.append(f"  ERR: {e}")
        for w in r["warnings"]:
            lines.append(f"  WARN: {w}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Validate project-local skills generated by domain-skill-builder.")
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--skill", help="Validate one specific skill directory name (including collision checks).")
    parser.add_argument("--kb-dir", default=".domain-kb")
    parser.add_argument("--max-skill-tokens", type=int, default=1300)
    parser.add_argument("--format", choices=("json", "compact"), default="json")
    args = parser.parse_args(argv)

    try:
        root = C.resolve_project_root(args.project_root)
        rep = validate_project_skills(root, skill_filter=args.skill, kb_rel=args.kb_dir, max_skill_tokens=args.max_skill_tokens)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.format == "compact":
        print(_to_compact(rep), end="")
    else:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    return 0 if rep["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
