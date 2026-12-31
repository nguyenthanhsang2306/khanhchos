"""Read-only workspace inventory, multi-signal domain detection, privacy & prompt-injection scanner."""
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
import git_privacy as GP  # noqa: E402

CATEGORY_BY_EXT: dict[str, str] = {
    ".pdf": "pdf",
    ".doc": "office",
    ".docx": "office",
    ".ppt": "office",
    ".pptx": "office",
    ".xls": "spreadsheet",
    ".xlsx": "spreadsheet",
    ".csv": "spreadsheet",
    ".md": "markdown",
    ".txt": "text",
    ".html": "html",
    ".htm": "html",
    ".tex": "latex",
    ".bib": "latex",
    ".ipynb": "notebook",
    ".py": "code",
    ".js": "code",
    ".ts": "code",
    ".java": "code",
    ".kt": "code",
    ".c": "code",
    ".h": "code",
    ".cpp": "code",
    ".hpp": "code",
    ".rs": "code",
    ".go": "code",
    ".ps1": "code",
    ".sh": "code",
    ".v": "hdl",
    ".sv": "hdl",
    ".svh": "hdl",
    ".vhd": "hdl",
    ".vhdl": "hdl",
    ".xdc": "hardware_constraint",
    ".qsf": "hardware_constraint",
    ".sdc": "hardware_constraint",
    ".ioc": "hardware_config",
    ".sch": "schematic",
    ".kicad_sch": "schematic",
    ".json": "config",
    ".yaml": "config",
    ".yml": "config",
    ".toml": "config",
    ".ini": "config",
    ".cfg": "config",
    ".xml": "config",
    ".cmake": "build",
    ".do": "sim_script",
}

CONFIG_FILENAMES = frozenset(
    {
        "pyproject.toml",
        "requirements.txt",
        "package.json",
        "cmakelists.txt",
        "makefile",
        "platformio.ini",
        "sdkconfig",
        "sdkconfig.defaults",
        "partitions.csv",
        "run.do",
    }
)

TEXT_SCAN_EXTS = frozenset(
    {
        ".md", ".txt", ".tex", ".bib", ".html", ".htm", ".py", ".c", ".h", ".cpp", ".hpp",
        ".v", ".sv", ".svh", ".vhd", ".vhdl", ".do", ".xdc", ".qsf", ".sdc", ".ioc",
        ".cmake", ".toml", ".yaml", ".yml", ".json", ".ini", ".cfg",
    }
)
_HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$")
_VERSION_SUFFIX_RE = re.compile(r"(?:[._-]?(?:v\d+(?:\.\d+)*|rev\d+|r\d+|old|final|draft|backup|copy)|\s*\(\d+\))$", re.I)
_CHAPTER_ORDER_RE = re.compile(r"\b(?:ch(?:apter)?|lec(?:ture)?|week|bai|chuong|lab|module)[._-]?\s*0*(\d+)\b", re.I)
_OBJ_LINE_RE = re.compile(r"(?i)\b(?:clo\s*\d*|learning\s+objective|objective|prerequisite|muc\s+tieu|tien\s+quyet)\b")
_MD_LINK_DISCOVERY_RE = re.compile(r"\[[^\]]+\]\(([^)\r\n]+)\)")
_LATEX_INCLUDE_RE = re.compile(r"\\(?:input|include)\{([^}\r\n]+)\}")
_C_INCLUDE_RE = re.compile(r'^\s*#include\s+"([^"\r\n]+)"', re.M)
_PY_IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+([A-Za-z0-9_.]+)", re.M)

_DOMAIN_SIGNAL_SPECS: list[dict[str, Any]] = [
    # FPGA / Digital Logic RTL
    {"id": "SIG_HDL_EXT", "domain": "fpga-rtl", "type": "extension", "exts": {".v", ".sv", ".svh", ".vhd", ".vhdl", ".xdc", ".qsf", ".sdc", ".do"}, "weight": 4.0},
    {"id": "SIG_HDL_SYNTAX", "domain": "fpga-rtl", "type": "regex", "pattern": re.compile(r"\b(?:systemverilog|verilog|vhdl|always_ff|always_comb|modelsim|vivado|quartus|fpga|testbench|k-map|karnaugh|boolean algebra|quine-mccluskey|clock skew|setup time|hold time)\b", re.I), "weight": 2.5},
    {"id": "SIG_SEQ_DET_FSM", "domain": "fpga-rtl", "type": "regex", "pattern": re.compile(r"\bsequence\s+detection\b", re.I), "requires_any": re.compile(r"\b(?:fsm|moore|mealy|verilog|systemverilog|vhdl|flip-?flop|state\s+machine|rtl)\b", re.I), "weight": 3.0},
    # Course
    {"id": "SIG_COURSE_TERMS", "domain": "course", "type": "regex", "pattern": re.compile(r"(?:\bsyllabus\b|đề cương|\bde cuong\b|\blecture\b|bài giảng|\bbai giang\b|\bassignment\b|\bmidterm\b|\bfinal exam\b|\bcourse learning outcomes?\b|\bclos?\b)", re.I), "negative_regex": re.compile(r"\bclock\b", re.I), "weight": 3.0, "strict_word": True},
    # Research / PEFT / CL
    {"id": "SIG_RESEARCH_CL", "domain": "research", "type": "regex", "pattern": re.compile(r"\b(?:continual learning|class-incremental|catastrophic forgetting|backward transfer|bwt|fwt|ablation|peft|benchmark|baseline|arxiv|research question|hypothesis)\b", re.I), "weight": 2.5},
    {"id": "SIG_LORA_ML", "domain": "research", "type": "regex_cs", "pattern": re.compile(r"\bLoRA\b"), "requires_any": re.compile(r"\b(?:transformer|fine-?tuning|adapter|rank|llm|vit|peft|continual|pytorch|weights?)\b", re.I), "weight": 3.5},
    {"id": "SIG_BIB_EXT", "domain": "research", "type": "extension", "exts": {".bib"}, "weight": 2.5},
    # ML / AI
    {"id": "SIG_ML_FRAMEWORK", "domain": "ml-ai", "type": "regex", "pattern": re.compile(r"\b(?:pytorch|torch|tensorflow|scikit-learn|huggingface|transformers|onnx|train\.py|machine learning|deep learning)\b", re.I), "weight": 3.0},
    # Computer Vision (requires true CV signals; bare "detection" has 0 weight!)
    {"id": "SIG_CV_STRONG", "domain": "computer-vision", "type": "regex", "pattern": re.compile(r"\b(?:opencv|cv2|computer vision|yolo|object detection|face detection|image segmentation|semantic segmentation|torchvision|coco|mAP|iou|dice)\b", re.I), "weight": 3.5},
    {"id": "SIG_VIT_CS", "domain": "computer-vision", "type": "regex_cs", "pattern": re.compile(r"\b(?:ViT|CLIP|SAM)\b"), "requires_any": re.compile(r"\b(?:vision|image|patch|backbone|transformer|segmentation|detection|clip|sam)\b", re.I), "weight": 2.5},
    # ESP32
    {"id": "SIG_ESP32_CORE", "domain": "esp32", "type": "regex", "pattern": re.compile(r"\b(?:esp32(?:-s[23]|-c[36])?|esp-idf|sdkconfig|ov2640|ov5640|lcd_cam|esp_camera|psram|spiram|gdma)\b", re.I), "weight": 3.5},
    {"id": "SIG_ESP32_FILES", "domain": "esp32", "type": "filename", "names": {"sdkconfig", "sdkconfig.defaults", "partitions.csv"}, "weight": 3.5},
    # STM32
    {"id": "SIG_STM32_CORE", "domain": "stm32", "type": "regex", "pattern": re.compile(r"\b(?:stm32[fghluhw]?[0-9]*|cubemx|hal_uart|hal_dma|hal_spi|hal_i2c|user code begin|arm-none-eabi|cmsis)\b", re.I), "weight": 3.5},
    {"id": "SIG_STM32_IOC", "domain": "stm32", "type": "extension", "exts": {".ioc"}, "weight": 4.0},
    {"id": "SIG_FAULT_DET_STM32", "domain": "stm32", "type": "regex", "pattern": re.compile(r"\bfault\s+detection\b", re.I), "requires_any": re.compile(r"\b(?:stm32|cortex-m|motor|can|adc|hal_)\b", re.I), "weight": 2.0},
    # Embedded RTOS (decoupled from STM32)
    {"id": "SIG_EMBEDDED_RTOS", "domain": "embedded-rtos", "type": "regex", "pattern": re.compile(r"\b(?:freertos|zephyr|rtos|xTaskCreate|vTaskDelay|configMAX_SYSCALL_INTERRUPT_PRIORITY)\b", re.I), "weight": 2.5},
    # Wireless / RF (case-sensitive LoRa + RF cues)
    {"id": "SIG_WIRELESS_LORA", "domain": "wireless-rf", "type": "regex_cs", "pattern": re.compile(r"\bLoRa\b"), "requires_any": re.compile(r"\b(?:sx127[68]|sx126[28]|antenna|mhz|ghz|lorawan|rssi|snr|link\s+budget|rf|transceiver)\b", re.I), "weight": 3.5},
    {"id": "SIG_WIRELESS_RF", "domain": "wireless-rf", "type": "regex", "pattern": re.compile(r"\b(?:sx127[68]|sx126[28]|lorawan|link\s+budget|rf\s+transceiver|ble\s+gatt)\b", re.I), "weight": 3.0},
    # Software
    {"id": "SIG_SW_MANIFEST", "domain": "software", "type": "filename", "names": {"pyproject.toml", "package.json", "requirements.txt", "setup.py", "cargo.toml", "go.mod"}, "weight": 3.0},
    {"id": "SIG_SW_CODE", "domain": "software", "type": "regex", "pattern": re.compile(r"\b(?:fastapi|flask|django|pytest|unittest|express|react|typescript|api\s+contract)\b", re.I), "weight": 2.5},
]


def _extract_bounded_metadata(fp: Path, ext: str, max_read_bytes: int) -> dict[str, Any]:
    """Extract strictly bounded metadata for workspace inventory; never claim semantic reading (R1-07)."""
    meta: dict[str, Any] = {}
    if ext == ".pdf":
        info = C.read_pdf_metadata_optional(fp)
        toc_txt = " ".join(str(t) for t in (info.get("toc_preview") or []))
        if toc_txt:
            toc_inj = C.scan_prompt_injection(toc_txt)
            if toc_inj:
                prev_inj = list(info.get("prompt_injection_warnings") or [])
                info["prompt_injection_warnings"] = sorted(set(prev_inj) | set(toc_inj))
            info["toc_preview"] = [C.redact_sensitive_text(str(t)) for t in (info.get("toc_preview") or [])]
        info["semantic_review_status"] = "UNREVIEWED"
        return info
    if ext in (".docx", ".pptx", ".xlsx"):
        info = C.read_ooxml_summary(fp, ext)
        oox_txt = str(info.get("text_preview") or "")
        if oox_txt:
            oox_inj = C.scan_prompt_injection(oox_txt)
            if oox_inj:
                prev_inj = list(info.get("prompt_injection_warnings") or [])
                info["prompt_injection_warnings"] = sorted(set(prev_inj) | set(oox_inj))
            info["text_preview"] = C.redact_sensitive_text(oox_txt)
        info["semantic_review_status"] = "UNREVIEWED"
        return info
    if ext == ".ipynb":
        try:
            with fp.open("rb") as fh:
                raw = fh.read(max_read_bytes)
            nb = json.loads(raw.decode("utf-8", errors="replace"))
            cells = nb.get("cells", []) if isinstance(nb, dict) else []
            cell_sources: list[str] = []
            for cell in cells[:100]:
                if isinstance(cell, dict):
                    src = cell.get("source", [])
                    cell_sources.append("".join(src) if isinstance(src, list) else str(src))
            sample_raw = "\n".join(cell_sources)[:8192]
            nb_inj = C.scan_prompt_injection(sample_raw)
            if nb_inj:
                meta["prompt_injection_warnings"] = nb_inj
            meta["extraction_status"] = "METADATA_ONLY"
            meta["semantic_review_status"] = "UNREVIEWED"
            meta["cell_count"] = len(cells)
            meta["signal_sample"] = C.redact_sensitive_text(sample_raw)
            return meta
        except Exception:
            return {"extraction_status": "EXTRACTION_FAILED", "semantic_review_status": "UNREVIEWED", "reason": "invalid_or_truncated_ipynb"}
    if ext in TEXT_SCAN_EXTS or fp.name.lower() in CONFIG_FILENAMES:
        try:
            with fp.open("rb") as fh:
                data = fh.read(max_read_bytes)
            txt = data.decode("utf-8", errors="replace")
            inj = C.scan_prompt_injection(txt)
            if inj:
                meta["prompt_injection_warnings"] = inj
            if ext == ".md":
                headings = []
                for ln in txt.splitlines()[:200]:
                    m = _HEADING_RE.match(ln.strip())
                    if m:
                        headings.append(C.redact_sensitive_text(m.group(1).strip())[:100])
                    if len(headings) >= 8:
                        break
                if headings:
                    meta["headings"] = headings
            meta["extraction_status"] = "METADATA_ONLY"
            meta["semantic_review_status"] = "UNREVIEWED"
            meta["truncated_preview"] = fp.stat().st_size > max_read_bytes
            meta["signal_sample"] = txt[:16384]
        except OSError:
            meta["extraction_status"] = "EXTRACTION_FAILED"
            meta["semantic_review_status"] = "UNREVIEWED"
    return meta


def _parse_platformio_platforms(txt: str) -> list[str]:
    hits: list[str] = []
    for m in re.finditer(r"(?im)^\s*platform\s*=\s*([^\s;#]+)", txt):
        val = m.group(1).lower()
        if "espressif32" in val:
            hits.append("esp32")
        elif "ststm32" in val:
            hits.append("stm32")
    return hits


def _detect_domains_and_mode(files: list[dict[str, Any]], file_samples: list[tuple[dict[str, Any], str]]) -> dict[str, Any]:
    """Per-file weighted multi-signal domain classification (CG-03, R1-21)."""
    scores: dict[str, float] = {}
    matched_signals: list[dict[str, Any]] = []
    conflicting_signals: list[dict[str, Any]] = []
    missing_information: list[str] = []

    def add_score(domain: str, weight: float, rule_id: str, signal_type: str, rel_path: str) -> None:
        scores[domain] = round(scores.get(domain, 0.0) + weight, 2)
        if len(matched_signals) < 60:
            matched_signals.append(
                {"rule_id": rule_id, "domain": domain, "signal_type": signal_type, "weight": weight, "rel_path": rel_path}
            )

    # First evaluate manifests/extensions/paths across ALL discovered files (even beyond text-sample limits!)
    for f in files:
        rel = f["rel_path"]
        fn_low = Path(rel).name.lower()
        ext = Path(rel).suffix.lower()
        for spec in _DOMAIN_SIGNAL_SPECS:
            if spec["type"] == "extension" and ext in spec["exts"]:
                add_score(spec["domain"], spec["weight"], spec["id"], "extension", rel)
            elif spec["type"] == "filename" and fn_low in spec["names"]:
                add_score(spec["domain"], spec["weight"], spec["id"], "manifest", rel)
        # Path-level course cues (e.g., assignment1.md, syllabus.pdf)
        if re.search(r"(?:\bsyllabus\b|lecture|assignment|bai_giang|de_cuong|lab_)", rel, re.I):
            add_score("course", 2.0, "SIG_COURSE_PATH", "path", rel)

    # Next evaluate per-file text samples independently (prevents cross-file keyword bleed!)
    for f, sample in file_samples:
        rel = f["rel_path"]
        fn_low = Path(rel).name.lower()
        if not sample:
            continue
        # Special manifest inspection for platformio.ini (never assume ESP32!)
        if fn_low == "platformio.ini":
            for dom in _parse_platformio_platforms(sample):
                add_score(dom, 4.0, "SIG_PIO_PLATFORM", "manifest_content", rel)

        per_file_seen: set[str] = set()
        for spec in _DOMAIN_SIGNAL_SPECS:
            stype = spec["type"]
            if stype not in ("regex", "regex_cs"):
                continue
            sid = spec["id"]
            if sid in per_file_seen:
                continue
            pat: re.Pattern[str] = spec["pattern"]
            # Special course CLO guard: standalone "clo" is case/word bound and must NOT match "clock"
            if sid == "SIG_COURSE_TERMS":
                clean_sample = re.sub(r"\bclock\w*\b", " ", sample, flags=re.I)
                m = pat.search(clean_sample)
                if m and m.group(0).lower() == "clo":
                    # Only treat bare "clo" as course if uppercase CLO or accompanied by course words
                    if not re.search(r"\bCLO\d*\b", clean_sample) and not re.search(r"\b(?:course|syllabus|outcome|rubric|môn|học phần)\b", clean_sample, re.I):
                        m = None
            else:
                m = pat.search(sample)
            if not m:
                continue
            req = spec.get("requires_any")
            if req is not None and not req.search(sample):
                continue
            # Negative signal suppression: sequence detection in HDL context does not trigger CV
            if sid == "SIG_CV_STRONG" and re.search(r"\bsequence\s+detection\b", sample, re.I) and re.search(r"\b(?:fsm|verilog|systemverilog|vhdl|moore|mealy|rtl)\b", sample, re.I):
                if not re.search(r"\b(?:opencv|yolo|object detection|face detection)\b", sample, re.I):
                    conflicting_signals.append({"rule_id": sid, "suppressed_domain": "computer-vision", "reason": "HDL sequence detection context", "rel_path": rel})
                    continue
            per_file_seen.add(sid)
            add_score(spec["domain"], spec["weight"], sid, "content", rel)

        # Detect bare ambiguous LoRa / lora without RF or ML context
        if re.search(r"\blora\b", sample, re.I) and "SIG_LORA_ML" not in per_file_seen and "SIG_WIRELESS_LORA" not in per_file_seen:
            conflicting_signals.append({"rule_id": "SIG_AMBIG_LORA", "suppressed_domain": "ambiguous", "reason": "Bare 'lora' without RF or ML/PEFT context", "rel_path": rel})
            missing_information.append(f"Clarify whether 'LoRa' in {rel} refers to wireless RF (SX127x) or ML LoRA adapter.")

    # Threshold domains
    detected_domains = sorted(dom for dom, sc in scores.items() if sc >= 2.0)
    if not files:
        detected_domains = ["empty-workspace"]
        scores["empty-workspace"] = 1.0

    # Derive operating modes A..J
    modes: set[str] = set()
    if "course" in detected_domains:
        modes.add("B")
    if "research" in detected_domains or "ml-ai" in detected_domains:
        modes.add("C")
    if "software" in detected_domains or (any(f["category"] in ("code", "build") for f in files) and not ({"esp32", "stm32", "fpga-rtl"} & set(detected_domains)) and "ml-ai" not in detected_domains):
        if "software" in detected_domains or any(Path(f["rel_path"]).name.lower() in {"pyproject.toml", "package.json", "requirements.txt"} for f in files):
            modes.add("D")
    if {"esp32", "stm32", "fpga-rtl", "wireless-rf", "embedded-rtos"} & set(detected_domains):
        modes.add("E")
    if any(f["category"] in ("pdf", "office") for f in files) and "course" not in detected_domains:
        modes.add("F")
    if not files:
        modes.add("A")
    if len({"esp32", "stm32", "fpga-rtl"} & set(detected_domains)) >= 1 and len({"ml-ai", "computer-vision"} & set(detected_domains)) >= 1:
        modes.add("J")
    if not modes:
        modes.add("A")

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    primary_domain = ranked[0][0] if ranked and ranked[0][1] >= 2.0 else ("empty-workspace" if not files else "AMBIGUOUS")
    secondary_domains = [d for d, sc in ranked[1:] if sc >= 2.0]

    if not files:
        confidence = "LOW"
    elif conflicting_signals and primary_domain == "AMBIGUOUS":
        confidence = "AMBIGUOUS"
    elif ranked and ranked[0][1] >= 4.0 and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= 1.5 or "J" in modes):
        confidence = "HIGH"
    elif ranked and ranked[0][1] >= 2.0:
        confidence = "MEDIUM"
    else:
        confidence = "AMBIGUOUS"
        if not missing_information:
            missing_information.append("Insufficient domain signals; inspect user goal or manifest/datasheet explicitly.")

    return {
        "detected_domains": detected_domains,
        "recommended_modes": sorted(modes),
        "selected_modes": sorted(modes),
        "primary_domain": primary_domain,
        "secondary_domains": secondary_domains,
        "confidence": confidence,
        "domain_scores": scores,
        "matched_signals": matched_signals,
        "conflicting_signals": conflicting_signals,
        "missing_information": missing_information,
    }


def _build_local_discovery(
    inventory: list[dict[str, Any]],
    file_samples: list[tuple[dict[str, Any], str]],
) -> dict[str, Any]:
    """Build Phase A local discovery inventory, duplicates, relationships, objectives, and conflict cues."""
    doc_inv: list[dict[str, Any]] = []
    by_hash: dict[str, list[str]] = {}
    by_stem_family: dict[str, list[str]] = {}
    primary_cnt = 0
    ext_cache_cnt = 0
    sdkconfig_files: list[str] = []
    doc_rels: list[dict[str, str]] = []
    chapters_objs: list[dict[str, str]] = []
    ordered_seq: list[tuple[int, str]] = []

    for f in inventory:
        rel = f["rel_path"]
        cat = f["category"]
        is_ext_cache = C.is_external_cache_path(rel)
        if is_ext_cache:
            ext_cache_cnt += 1
            origin = "EXTERNAL_DOWNLOADED_LOCAL"
            rel_low = rel.lower()
            if cat == "pdf" or "paper" in rel_low or "arxiv" in rel_low:
                role = "SUPPLEMENTARY_ACADEMIC"
            elif "datasheet" in rel_low or "trm" in rel_low or "spec" in rel_low or "official" in rel_low:
                role = "SUPPLEMENTARY_OFFICIAL"
            else:
                role = "SUPPLEMENTARY_COMMUNITY"
        else:
            primary_cnt += 1
            origin = "LOCAL_USER_PROVIDED"
            role = "PRIMARY_USER_MATERIAL"
        doc_inv.append(
            {
                "rel_path": rel,
                "category": cat,
                "inferred_source_origin": origin,
                "inferred_source_role": role,
            }
        )
        by_hash.setdefault(f["sha256"], []).append(rel)
        p_rel = Path(rel)
        norm_stem = _VERSION_SUFFIX_RE.sub("", p_rel.stem.lower()).strip("._- ")
        fam_key = f"{p_rel.parent.as_posix()}/{norm_stem}{p_rel.suffix.lower()}"
        by_stem_family.setdefault(fam_key, []).append(rel)
        if p_rel.name.lower().startswith("sdkconfig"):
            sdkconfig_files.append(rel)
        m_ord = _CHAPTER_ORDER_RE.search(p_rel.stem)
        if m_ord:
            ordered_seq.append((int(m_ord.group(1)), rel))
        for hd in f.get("meta", {}).get("headings", [])[:5]:
            if len(chapters_objs) < 40:
                chapters_objs.append({"rel_path": rel, "kind": "heading", "text": C.redact_sensitive_text(str(hd))[:120]})

    exact_dups = [sorted(paths) for paths in by_hash.values() if len(paths) >= 2]
    ver_fams = [sorted(paths) for paths in by_stem_family.values() if len(paths) >= 2]
    potential_conflicts: list[dict[str, Any]] = []
    if len(sdkconfig_files) >= 2:
        potential_conflicts.append({"kind": "multiple_sdkconfig_variants", "files": sorted(sdkconfig_files)})
    for fam in ver_fams:
        potential_conflicts.append({"kind": "version_family_candidates", "files": fam})

    for f, sample in file_samples:
        rel = f["rel_path"]
        for m in _MD_LINK_DISCOVERY_RE.finditer(sample):
            tgt = m.group(1).strip()
            if not tgt.startswith(("http://", "https://", "#")) and len(doc_rels) < 60:
                doc_rels.append({"from": rel, "kind": "markdown_link", "target": C.redact_sensitive_text(tgt)[:120]})
        for m in _LATEX_INCLUDE_RE.finditer(sample):
            if len(doc_rels) < 60:
                doc_rels.append({"from": rel, "kind": "latex_include", "target": C.redact_sensitive_text(m.group(1).strip())[:120]})
        for m in _C_INCLUDE_RE.finditer(sample):
            if len(doc_rels) < 60:
                doc_rels.append({"from": rel, "kind": "c_include", "target": C.redact_sensitive_text(m.group(1).strip())[:120]})
        for m in _PY_IMPORT_RE.finditer(sample):
            if len(doc_rels) < 60:
                doc_rels.append({"from": rel, "kind": "python_import", "target": m.group(1).strip()[:120]})
        for ln in sample.splitlines()[:120]:
            if _OBJ_LINE_RE.search(ln) and len(chapters_objs) < 40:
                chapters_objs.append({"rel_path": rel, "kind": "objective_or_prereq", "text": C.redact_sensitive_text(ln.strip())[:140]})

    ordered_seq.sort(key=lambda item: (item[0], item[1]))
    for idx in range(len(ordered_seq) - 1):
        if len(doc_rels) < 60:
            doc_rels.append({"from": ordered_seq[idx][1], "kind": "sequence_order", "target": ordered_seq[idx + 1][1]})

    return {
        "has_primary_materials": primary_cnt > 0,
        "primary_material_count": primary_cnt,
        "external_cache_count": ext_cache_cnt,
        "local_document_inventory": doc_inv,
        "duplicate_versions": {
            "exact_sha256_duplicates": exact_dups,
            "version_family_candidates": ver_fams,
        },
        "document_relationships": doc_rels,
        "detected_chapters_and_objectives": chapters_objs,
        "potential_conflicts": potential_conflicts,
    }


def _priority_key(fp: Path, cat: str) -> tuple[int, str]:
    fn = fp.name.lower()
    if fn in CONFIG_FILENAMES or cat in ("build", "hardware_config", "hardware_constraint", "hdl"):
        return (0, fn)
    if cat in ("code", "notebook", "latex"):
        return (1, fn)
    if cat in ("markdown", "pdf", "office", "html"):
        return (2, fn)
    return (3, fn)


def inspect_workspace(
    project_root: Path,
    *,
    max_files: int = 500,
    max_read_bytes: int = 65536,
    max_total_bytes: int = 2_097_152,
) -> dict[str, Any]:
    if not project_root.is_dir():
        raise FileNotFoundError(f"Project root directory not found: {project_root.name}")

    candidate_paths: list[tuple[Path, str, str]] = []
    skipped_sensitive: list[str] = []
    skipped_reparse: list[str] = []
    truncated = False

    for cur_root, dirnames, filenames in os.walk(project_root, topdown=True, followlinks=False):
        wr = Path(cur_root)
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            dp = wr / d
            if d in C.DEFAULT_EXCLUDED_DIRS:
                continue
            if C.is_reparse_point(dp):
                skipped_reparse.append(C.normalize_rel_posix(dp, project_root))
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fn in sorted(filenames):
            fp = wr / fn
            rel = C.normalize_rel_posix(fp, project_root)
            if C.is_reparse_point(fp):
                skipped_reparse.append(rel)
                continue
            if C.is_sensitive_filename(fn):
                skipped_sensitive.append(C.redact_sensitive_text(rel))
                continue
            ext = fp.suffix.lower()
            cat = "config" if fn.lower() in CONFIG_FILENAMES else CATEGORY_BY_EXT.get(ext, "other")
            candidate_paths.append((fp, rel, cat))

    # Prioritize manifests, configs, and HDL ahead of bulk text files so manifest #41+ is never truncated (R1-21)
    candidate_paths.sort(key=lambda item: (_priority_key(item[0], item[2]), item[1]))
    if len(candidate_paths) > max_files:
        candidate_paths = candidate_paths[:max_files]
        truncated = True

    inventory: list[dict[str, Any]] = []
    injection_warnings: list[dict[str, Any]] = []
    category_counts: dict[str, int] = {}
    file_samples: list[tuple[dict[str, Any], str]] = []
    bytes_read_total = 0

    for fp, rel, cat in candidate_paths:
        ext = fp.suffix.lower()
        category_counts[cat] = category_counts.get(cat, 0) + 1
        try:
            size = fp.stat().st_size
            digest = C.sha256_file(fp)
        except OSError:
            continue

        remaining = max(0, max_total_bytes - bytes_read_total)
        if remaining >= 512:
            per_file_cap = min(max_read_bytes, remaining)
            meta = _extract_bounded_metadata(fp, ext, per_file_cap)
            bytes_read_total += min(size, per_file_cap)
        else:
            meta = {"extraction_status": "NOT_READ", "semantic_review_status": "UNREVIEWED", "budget_truncated": True}

        sample = meta.pop("signal_sample", "")
        if "prompt_injection_warnings" in meta:
            injection_warnings.append({"rel_path": C.redact_sensitive_text(rel), "patterns": meta["prompt_injection_warnings"]})
        entry: dict[str, Any] = {
            "rel_path": C.redact_sensitive_text(rel),
            "category": cat,
            "size_bytes": int(size),
            "sha256": digest,
        }
        if meta:
            entry["meta"] = meta
        inventory.append(entry)
        if sample:
            file_samples.append((entry, sample))

    managed_skills: list[str] = []
    ledger_error: str | None = None
    try:
        managed_skills = sorted(C.read_installed_skills_ledger(project_root))
    except ValueError as exc:
        ledger_error = str(exc)

    existing_skills: list[dict[str, Any]] = []
    agents_dir = project_root / ".agents"
    skills_dir = agents_dir / "skills"
    if C.is_reparse_point(agents_dir) or C.has_reparse_ancestor(skills_dir, stop_at=project_root):
        skipped_reparse.append(".agents/skills")
    elif skills_dir.is_dir() and not C.is_reparse_point(skills_dir):
        for child in sorted(skills_dir.iterdir()):
            if C.is_reparse_point(child):
                skipped_reparse.append(f".agents/skills/{child.name}")
                continue
            if not child.is_dir():
                continue
            managed_low = {m.lower() for m in managed_skills}
            if child.name.lower() in managed_low:
                owner = "central-managed"
            elif (child / C.BUILDER_META_FILENAME).is_file():
                owner = "domain-skill-builder"
            else:
                owner = "unmanaged"
            existing_skills.append({"name": child.name, "owner": owner})

    kb_dir = project_root / ".domain-kb"
    kb_state = {
        "exists": kb_dir.is_dir(),
        "has_source_registry": (kb_dir / "source-registry.json").is_file(),
        "has_claims_json": (kb_dir / "claims.json").is_file(),
        "has_research_state": (kb_dir / "research-state.json").is_file(),
        "has_state_json": (kb_dir / "state.json").is_file(),
        "has_sqlite_index": (kb_dir / "kb.sqlite").is_file(),
        "has_json_index": (kb_dir / "index.json").is_file(),
    }

    git_priv = GP.inspect_git_privacy(project_root)
    git_public = {k: v for k, v in git_priv.items() if not k.startswith("_")}
    det = _detect_domains_and_mode(inventory, file_samples)
    local_discovery = _build_local_discovery(inventory, file_samples)

    return {
        "schema_version": "2.0.0",
        "project_label": project_root.name,
        "file_count": len(inventory),
        "truncated": truncated,
        "category_counts": category_counts,
        **det,
        "local_discovery": local_discovery,
        "existing_skills": existing_skills,
        "managed_skills": managed_skills,
        "ledger_error": ledger_error,
        "kb_state": kb_state,
        "git_status": git_public,
        "budget_usage": {"files_inspected": len(inventory), "bytes_read_total": bytes_read_total, "max_total_bytes": max_total_bytes},
        "skipped_sensitive_files": skipped_sensitive,
        "skipped_reparse_points": skipped_reparse,
        "prompt_injection_warnings": injection_warnings,
        "files": inventory,
    }


def _to_compact(report: dict[str, Any]) -> str:
    lines = [
        f"INSPECT project={report['project_label']} files={report['file_count']} truncated={report['truncated']}",
        f"PRIMARY={report['primary_domain']} CONF={report['confidence']} DOMAINS={','.join(report['detected_domains'])} MODES={','.join(report['recommended_modes'])}",
        f"CATEGORIES={json.dumps(report['category_counts'], sort_keys=True)}",
        f"KB exists={report['kb_state']['exists']} registry={report['kb_state']['has_source_registry']} claims={report['kb_state']['has_claims_json']} state={report['kb_state']['has_state_json']}",
        f"SKILLS existing={len(report['existing_skills'])} managed={len(report['managed_skills'])}",
        (
            f"LOCAL_DISCOVERY primary={report.get('local_discovery', {}).get('primary_material_count', 0)} "
            f"external_cache={report.get('local_discovery', {}).get('external_cache_count', 0)} "
            f"dup_groups={len(report.get('local_discovery', {}).get('duplicate_versions', {}).get('exact_sha256_duplicates', []))} "
            f"conflicts={len(report.get('local_discovery', {}).get('potential_conflicts', []))}"
        ),
        f"GIT status={report['git_status']['status']} repo={report['git_status']['is_git_repo']} domain_kb_excluded={report['git_status']['domain_kb_excluded']} safe_kb={report['git_status']['safe_to_write_kb']}",
    ]
    if report["conflicting_signals"]:
        lines.append(f"CONFLICTING_SIGNALS={len(report['conflicting_signals'])}")
    if report["skipped_sensitive_files"]:
        lines.append(f"SKIPPED_SENSITIVE={','.join(report['skipped_sensitive_files'][:10])}")
    if report["skipped_reparse_points"]:
        lines.append(f"SKIPPED_REPARSE={','.join(report['skipped_reparse_points'][:10])}")
    if report["prompt_injection_warnings"]:
        items = [f"{w['rel_path']}:{','.join(w['patterns'])}" for w in report["prompt_injection_warnings"][:10]]
        lines.append(f"PROMPT_INJECTION_WARNINGS={'; '.join(items)}")
    if report["ledger_error"]:
        lines.append(f"LEDGER_ERROR={report['ledger_error']}")
    for f in report["files"][:30]:
        ex = f.get("meta", {}).get("extraction_status", "")
        lines.append(f"- {f['rel_path']} [{f['category']}] {f['size_bytes']}B {f['sha256'][:12]} {ex}".rstrip())
    if len(report["files"]) > 30:
        lines.append(f"... ({len(report['files']) - 30} more files; use --format json for full inventory)")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Read-only workspace inventory for domain-skill-builder.")
    parser.add_argument("--project-root", required=True, help="Target project directory path.")
    parser.add_argument("--max-files", type=int, default=500)
    parser.add_argument("--max-read-bytes", type=int, default=65536)
    parser.add_argument("--max-total-bytes", type=int, default=2_097_152)
    parser.add_argument("--format", choices=("json", "compact"), default="json")
    parser.add_argument("--output", help="Optional path strictly inside .domain-kb/reports/.")
    args = parser.parse_args(argv)

    try:
        root = C.resolve_project_root(args.project_root)
        report = inspect_workspace(
            root,
            max_files=max(1, args.max_files),
            max_read_bytes=max(1024, args.max_read_bytes),
            max_total_bytes=max(4096, args.max_total_bytes),
        )
        if args.output:
            out_path = C.safe_resolve_within(root, args.output, allow_missing=True, refuse_hardlink=True)
            rel_out = C.normalize_rel_posix(out_path, root)
            if not rel_out.startswith(".domain-kb/"):
                raise ValueError("--output must stay inside .domain-kb/")
            leaf = out_path.name.lower()
            parts = rel_out.split("/")
            if leaf in C.KB_PROTECTED_SYSTEM_FILES or (len(parts) >= 2 and parts[1] in ("backups", "conflicts", "_proposed")):
                raise ValueError(f"--output refused on protected system path: {rel_out}")
            if not rel_out.startswith(".domain-kb/reports/"):
                raise ValueError("--output must target .domain-kb/reports/<name>.json")
            GP.assert_kb_write_allowed(root)
            C.atomic_write_json(out_path, report, project_root=root)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.format == "compact":
        print(_to_compact(report), end="")
    else:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
