"""Bounded pure-stdlib (+ optional PyMuPDF) document extractor with honest reading-depth evidence."""
from __future__ import annotations

import argparse
import html.parser
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _common as C  # noqa: E402
import git_privacy as GP  # noqa: E402

_MD_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
_TEX_SECTION_RE = re.compile(r"\\(section|subsection|subsubsection|chapter)\*?\{([^}]{1,120})\}")
_TEXTLESS_PAGE_CHAR_THRESHOLD = 20

CODE_EXTS: frozenset[str] = frozenset(
    {
        ".py", ".c", ".h", ".cpp", ".hpp", ".cc", ".hh", ".v", ".sv", ".svh", ".vhd", ".vhdl",
        ".js", ".ts", ".rs", ".go", ".java", ".kt", ".ps1", ".sh", ".cmake",
        ".xdc", ".sdc", ".qsf", ".ioc", ".ini", ".toml", ".yaml", ".yml", ".json", ".csv", ".tsv",
    }
)


class _VisibleHTMLParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self.headings: list[str] = []
        self._in_heading = False
        self._cur_heading: list[str] = []
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg"):
            self._skip_depth += 1
        elif t in ("h1", "h2", "h3", "h4"):
            self._in_heading = True
            self._cur_heading = []
        elif t in ("p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "pre", "code", "section"):
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript", "svg") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif t in ("h1", "h2", "h3", "h4") and self._in_heading:
            self._in_heading = False
            hd = " ".join("".join(self._cur_heading).split())
            if hd:
                self.headings.append(hd[:120])
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_heading:
            self._cur_heading.append(data)
        self.chunks.append(data)


def parse_page_spec(spec: str | None, total_pages: int) -> list[int]:
    if not spec or not spec.strip():
        return list(range(1, total_pages + 1))
    picked: set[int] = set()
    for part in spec.split(","):
        p = part.strip()
        if not p:
            continue
        if "-" in p:
            a_s, b_s = p.split("-", 1)
            a, b = int(a_s.strip()), int(b_s.strip())
            if a < 1 or b < a:
                raise ValueError(f"Invalid page range '{p}'")
            for pg in range(a, min(b, total_pages) + 1):
                picked.add(pg)
        else:
            pg = int(p)
            if 1 <= pg <= total_pages:
                picked.add(pg)
    return sorted(picked)


def _extract_abstract_from_text(text: str) -> str:
    m = re.search(r"(?is)(?:^|\n)\s*(?:#+\s*)?abstract\b[:.\s]*\n*(.{40,3500}?)(?=\n\s*(?:#+\s+|\d+\.?\s+introduction\b|1\s+introduction\b|keywords\b|index terms\b))", text)
    if m:
        return m.group(1).strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 40]
    return "\n\n".join(paras[:2])[:2500]


def _filter_section_text(text: str, section_query: str) -> tuple[str, list[str]]:
    q_low = C.fold_vietnamese(section_query.strip())
    lines = text.splitlines()
    matched_sections: list[str] = []
    out_lines: list[str] = []
    capturing = False
    cur_level = 99
    for ln in lines:
        m = _MD_HEADING_RE.match(ln)
        if m:
            lvl = len(m.group(1))
            title = m.group(2).strip()
            if q_low in C.fold_vietnamese(title):
                capturing = True
                cur_level = lvl
                matched_sections.append(title)
                out_lines.append(ln)
                continue
            elif capturing and lvl <= cur_level:
                capturing = False
        if capturing:
            out_lines.append(ln)
    if out_lines:
        return "\n".join(out_lines), matched_sections
    # Fallback line window match
    hits: list[str] = []
    for idx, ln in enumerate(lines):
        if q_low in C.fold_vietnamese(ln):
            lo = max(0, idx - 2)
            hi = min(len(lines), idx + 15)
            hits.extend(lines[lo:hi])
            hits.append("---")
    return "\n".join(hits), ([f"match:{section_query}"] if hits else [])


def _extract_pdf(
    path: Path,
    *,
    mode: str,
    pages_spec: str | None,
    section_query: str | None,
    max_chars: int,
    max_pages: int,
) -> dict[str, Any]:
    tesseract_ok = shutil.which("tesseract") is not None
    try:
        import pymupdf  # type: ignore[import-not-found]
    except ImportError:
        return {
            "machine_extraction_status": "EXTRACTION_UNAVAILABLE",
            "extraction_method": "pymupdf-missing",
            "coverage_unit": "page",
            "total_units": 0,
            "units_extracted": 0,
            "total_pages": 0,
            "pages_read": [],
            "pages_inspected": 0,
            "pages_with_text": 0,
            "pages_without_text": 0,
            "ocr_needed_pages": [],
            "tesseract_available": tesseract_ok,
            "sections_read": [],
            "toc": [],
            "coverage_ratio": 0.0,
            "truncated": False,
            "text": "",
            "error": "pymupdf is not installed",
        }

    try:
        doc = pymupdf.open(str(path))
    except Exception as exc:
        return {
            "machine_extraction_status": "EXTRACTION_FAILED",
            "extraction_method": "pymupdf",
            "coverage_unit": "page",
            "total_units": 0,
            "units_extracted": 0,
            "total_pages": 0,
            "pages_read": [],
            "pages_inspected": 0,
            "pages_with_text": 0,
            "pages_without_text": 0,
            "ocr_needed_pages": [],
            "tesseract_available": tesseract_ok,
            "sections_read": [],
            "toc": [],
            "coverage_ratio": 0.0,
            "truncated": False,
            "text": "",
            "error": f"{type(exc).__name__}: {exc}",
        }

    try:
        total_pages = int(doc.page_count)
        toc = [f"L{lvl}: {title} (p.{pg})" for lvl, title, pg in doc.get_toc()[:50]]
        if mode == "toc":
            # Probe up to 5 pages for OCR check even in TOC mode
            probe_pages = list(range(1, min(total_pages, 5) + 1))
            ocr_pages = []
            with_text = 0
            for pg in probe_pages:
                nws = len("".join(doc.load_page(pg - 1).get_text("text").split()))
                if nws < _TEXTLESS_PAGE_CHAR_THRESHOLD:
                    ocr_pages.append(pg)
                else:
                    with_text += 1
            status = "OCR_REQUIRED" if (total_pages > 0 and with_text == 0) else "METADATA_ONLY"
            return {
                "machine_extraction_status": status,
                "extraction_method": "pymupdf-toc",
                "coverage_unit": "page",
                "total_units": total_pages,
                "units_extracted": 0,
                "total_pages": total_pages,
                "pages_read": [],
                "pages_inspected": len(probe_pages),
                "pages_with_text": with_text,
                "pages_without_text": len(ocr_pages),
                "ocr_needed_pages": ocr_pages,
                "tesseract_available": tesseract_ok,
                "sections_read": [],
                "toc": toc,
                "coverage_ratio": 0.0,
                "truncated": False,
                "text": "\n".join(toc),
                "error": None,
            }

        target_pages = parse_page_spec(pages_spec, total_pages)
        if mode == "abstract":
            target_pages = target_pages[:3]
        if len(target_pages) > max_pages:
            target_pages = target_pages[:max_pages]
            page_budget_cut = True
        else:
            page_budget_cut = False

        pages_read: list[int] = []
        partial_pages: list[int] = []
        pages_with_text = 0
        pages_inspected_actual = 0
        ocr_needed_pages: list[int] = []
        parts: list[str] = []
        cur_chars = 0
        char_truncated = False

        for pg in target_pages:
            raw_pg = doc.load_page(pg - 1).get_text("text") or ""
            pages_inspected_actual += 1
            non_ws = len("".join(raw_pg.split()))
            if non_ws < _TEXTLESS_PAGE_CHAR_THRESHOLD:
                ocr_needed_pages.append(pg)
            else:
                pages_with_text += 1
            block = f"\n[Page {pg}]\n{raw_pg.strip()}\n"
            if cur_chars + len(block) > max_chars:
                rem = max_chars - cur_chars
                if rem > 40 and non_ws >= _TEXTLESS_PAGE_CHAR_THRESHOLD:
                    parts.append(block[:rem])
                    partial_pages.append(pg)
                char_truncated = True
                break
            if non_ws >= _TEXTLESS_PAGE_CHAR_THRESHOLD:
                pages_read.append(pg)
                parts.append(block)
                cur_chars += len(block)

        joined = "\n".join(parts).strip()
        sec_err: str | None = None
        if mode == "abstract":
            joined = _extract_abstract_from_text(joined)
            sec_hits = [t for t in toc[:5]] if joined.strip() else []
        elif mode == "section" and section_query:
            joined, sec_hits = _filter_section_text(joined, section_query)
            if not sec_hits or not joined.strip():
                sec_err = f"Requested section not found: {section_query}"
        else:
            pr_set = set(pages_read)
            sec_hits = []
            for t in toc[:30]:
                m_pg = re.search(r"\(p\.(\d+)\)\s*$", t)
                if m_pg and int(m_pg.group(1)) in pr_set:
                    sec_hits.append(t)

        inspected = pages_inspected_actual
        without_text = len(ocr_needed_pages)
        truncated = bool(page_budget_cut or char_truncated or partial_pages or (total_pages > 0 and len(pages_read) < total_pages))

        if total_pages == 0:
            status = "EXTRACTION_FAILED"
        elif pages_with_text == 0 or (inspected > 0 and without_text / float(inspected) >= 0.5):
            # Per-page OCR check (R1-12): cover page + scanned body MUST report OCR_REQUIRED!
            status = "OCR_REQUIRED"
        elif sec_err:
            status = "METADATA_ONLY"
            pages_read = []
        elif mode == "abstract":
            status = "ABSTRACT_READ" if joined.strip() else "METADATA_ONLY"
        elif without_text > 0 or truncated or mode in ("pages", "section"):
            status = "READ_PARTIAL"
        elif len(pages_read) == total_pages:
            status = "READ_FULL"
        else:
            status = "READ_PARTIAL"

        cov = round(len(pages_read) / float(total_pages), 4) if total_pages > 0 else 0.0
        return {
            "machine_extraction_status": status,
            "extraction_method": "pymupdf",
            "coverage_unit": "page",
            "total_units": total_pages,
            "units_extracted": len(pages_read),
            "total_pages": total_pages,
            "pages_read": pages_read,
            "pages_partially_read": partial_pages,
            "pages_requested": len(target_pages),
            "pages_inspected": inspected,
            "pages_with_text": pages_with_text,
            "pages_without_text": without_text,
            "ocr_needed_pages": ocr_needed_pages,
            "tesseract_available": tesseract_ok,
            "sections_read": sec_hits if status in ("READ_FULL", "READ_PARTIAL", "ABSTRACT_READ") else [],
            "toc": toc,
            "coverage_ratio": cov,
            "truncated": truncated,
            "text": joined,
            "error": sec_err,
        }
    finally:
        doc.close()


def _extract_ooxml(
    path: Path,
    ext: str,
    *,
    mode: str,
    section_query: str | None,
    max_chars: int,
    max_archive_entries: int,
    max_uncompressed_bytes: int,
    max_xml_bytes: int,
) -> dict[str, Any]:
    unit_name = "slide" if ext == ".pptx" else ("sheet" if ext == ".xlsx" else "section")
    try:
        with zipfile.ZipFile(path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > max_archive_entries:
                return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": f"zip-xml-{ext[1:]}", "coverage_unit": unit_name, "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": "archive entry count exceeded limit"}
            total_uncomp = sum(i.file_size for i in infos)
            if total_uncomp > max_uncompressed_bytes:
                return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": f"zip-xml-{ext[1:]}", "coverage_unit": unit_name, "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": "uncompressed archive size exceeded limit"}
            for i in infos:
                if i.compress_size > 0 and (i.file_size / i.compress_size) > 100 and i.file_size > 2_000_000:
                    return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": f"zip-xml-{ext[1:]}", "coverage_unit": unit_name, "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": "suspicious zip compression ratio"}

            names = {i.filename: i for i in infos}
            texts: list[str] = []
            sections: list[str] = []
            total_units = 0
            extracted_units = 0
            truncated = False

            if ext == ".docx":
                if "word/document.xml" not in names:
                    raise ValueError("Missing word/document.xml")
                info = names["word/document.xml"]
                if info.file_size > max_xml_bytes:
                    return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": "zip-xml-docx", "coverage_unit": "paragraph", "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": "word/document.xml exceeds max_xml_bytes"}
                raw = zf.read("word/document.xml")
                root = ET.fromstring(raw)
                paras: list[str] = []
                for p in root.iter():
                    if p.tag.endswith("}p"):
                        runs = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
                        line = "".join(runs).strip()
                        if line:
                            paras.append(line)
                total_units = len(paras)
                joined = "\n".join(paras)
                if len(joined) > max_chars:
                    joined = joined[:max_chars]
                    truncated = True
                extracted_units = len(joined.splitlines()) if truncated else total_units
                sections = [p[:80] for p in paras[:10]]
                texts = [joined]
            elif ext == ".pptx":
                slides = sorted(
                    [n for n in names if re.match(r"^ppt/slides/slide\d+\.xml$", n)],
                    key=lambda s: int(re.search(r"(\d+)", s).group(1)),  # type: ignore[union-attr]
                )
                total_units = len(slides)
                cur = 0
                for sname in slides:
                    if names[sname].file_size > max_xml_bytes:
                        truncated = True
                        break
                    root = ET.fromstring(zf.read(sname))
                    vals = [t.text for t in root.iter() if t.tag.endswith("}t") and t.text]
                    blk = f"[{sname}]\n" + " ".join(vals)
                    if cur + len(blk) > max_chars:
                        truncated = True
                        break
                    texts.append(blk)
                    sections.append(sname)
                    cur += len(blk)
                    extracted_units += 1
            elif ext == ".xlsx":
                shared_strings: list[str] = []
                shared_strings_truncated = False
                if "xl/sharedStrings.xml" in names:
                    if names["xl/sharedStrings.xml"].file_size > max_xml_bytes:
                        shared_strings_truncated = True
                        truncated = True
                    else:
                        ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                        for si in ss_root.iter():
                            if si.tag.endswith("}si"):
                                shared_strings.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))
                sheets = sorted(n for n in names if re.match(r"^xl/worksheets/sheet\d+\.xml$", n))
                total_units = len(sheets)
                cur = 0
                for sh in sheets:
                    if names[sh].file_size > max_xml_bytes:
                        truncated = True
                        break
                    sh_root = ET.fromstring(zf.read(sh))
                    cells: list[str] = []
                    for c_el in sh_root.iter():
                        if c_el.tag.endswith("}c"):
                            ctype = c_el.attrib.get("t", "")
                            v_el = next((ch for ch in c_el if ch.tag.endswith("}v")), None)
                            f_el = next((ch for ch in c_el if ch.tag.endswith("}f")), None)
                            is_el = next((ch for ch in c_el if ch.tag.endswith("}is")), None)
                            val: str | None = None
                            if ctype == "inlineStr" and is_el is not None:
                                val = "".join(t.text or "" for t in is_el.iter() if t.tag.endswith("}t"))
                            elif v_el is not None and v_el.text is not None:
                                val = v_el.text
                                if ctype == "s":
                                    if shared_strings_truncated or not val.isdigit() or int(val) >= len(shared_strings):
                                        val = f"[UNRESOLVED_SHARED_STRING:{val}]"
                                        truncated = True
                                    else:
                                        val = shared_strings[int(val)]
                                elif ctype == "b":
                                    val = "TRUE" if val == "1" else "FALSE"
                            elif f_el is not None and f_el.text:
                                val = f"={f_el.text}[UNCACHED_FORMULA]"
                                truncated = True
                            if val is not None:
                                cells.append(val)
                            if len(cells) >= 1000:
                                truncated = True
                                break
                    blk = f"[{sh}]\n" + " | ".join(cells)
                    if cur + len(blk) > max_chars:
                        truncated = True
                        break
                    texts.append(blk)
                    sections.append(sh)
                    cur += len(blk)
                    extracted_units += 1

            joined_all = "\n\n".join(texts).strip()
            if total_units == 0:
                return {
                    "machine_extraction_status": "EXTRACTION_FAILED",
                    "extraction_method": f"zip-xml-{ext[1:]}",
                    "coverage_unit": unit_name,
                    "total_units": 0,
                    "units_extracted": 0,
                    "sections_read": [],
                    "toc": [],
                    "coverage_ratio": 0.0,
                    "truncated": False,
                    "text": "",
                    "error": f"Empty {ext[1:]} document (0 {unit_name}s)",
                }
            if mode == "toc":
                return {
                    "machine_extraction_status": "METADATA_ONLY",
                    "extraction_method": f"zip-xml-{ext[1:]}",
                    "coverage_unit": unit_name,
                    "total_units": total_units,
                    "units_extracted": 0,
                    "sections_read": [],
                    "toc": sections,
                    "coverage_ratio": 0.0,
                    "truncated": False,
                    "text": "\n".join(sections),
                    "error": None,
                }
            sec_err: str | None = None
            all_toc = list(sections)
            if mode == "section" and section_query:
                joined_all, sections = _filter_section_text(joined_all, section_query)
                if not sections or not joined_all.strip():
                    sec_err = f"Requested section not found: {section_query}"
                    status = "METADATA_ONLY"
                    extracted_units = 0
                    cov = 0.0
                else:
                    status = "READ_PARTIAL"
                    cov = round(extracted_units / float(total_units), 4)
            else:
                status = "READ_PARTIAL" if truncated else "READ_FULL"
                cov = round(extracted_units / float(total_units), 4)
            return {
                "machine_extraction_status": status,
                "extraction_method": f"zip-xml-{ext[1:]}",
                "coverage_unit": unit_name,
                "total_units": total_units,
                "units_extracted": extracted_units,
                "sections_read": sections if status != "METADATA_ONLY" else [],
                "toc": all_toc,
                "coverage_ratio": cov,
                "truncated": truncated,
                "text": joined_all,
                "error": sec_err,
            }
    except Exception as exc:
        return {
            "machine_extraction_status": "EXTRACTION_FAILED",
            "extraction_method": f"zip-xml-{ext[1:]}",
            "coverage_unit": unit_name,
            "total_units": 0,
            "units_extracted": 0,
            "sections_read": [],
            "toc": [],
            "coverage_ratio": 0.0,
            "truncated": False,
            "text": "",
            "error": f"{type(exc).__name__}: {exc}",
        }


def _extract_ipynb(path: Path, *, mode: str, section_query: str | None, max_chars: int) -> dict[str, Any]:
    try:
        st_size = path.stat().st_size
        if st_size > 5_000_000:
            return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": "ipynb-json", "coverage_unit": "cell", "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": "notebook exceeds 5MB limit"}
        raw = path.read_bytes()
        nb = json.loads(raw.decode("utf-8", errors="replace"))
        cells = nb.get("cells", []) if isinstance(nb, dict) else []
        if not isinstance(cells, list):
            raise ValueError("Invalid cells array")
        total_cells = len(cells)
        if total_cells == 0:
            return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": "ipynb-json", "coverage_unit": "cell", "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": "notebook contains 0 cells"}
        out_parts: list[str] = []
        headings: list[str] = []
        cur = 0
        extracted = 0
        truncated = False
        for idx, cell in enumerate(cells[:500]):
            if not isinstance(cell, dict):
                continue
            ctype = str(cell.get("cell_type") or "code")
            src = cell.get("source") or []
            src_txt = "".join(src) if isinstance(src, list) else str(src)
            if ctype == "markdown":
                for ln in src_txt.splitlines():
                    m = _MD_HEADING_RE.match(ln)
                    if m:
                        headings.append(m.group(2).strip()[:100])
            blk = f"[Cell {idx + 1} ({ctype})]\n{src_txt.rstrip()}"
            if cur + len(blk) > max_chars:
                truncated = True
                break
            out_parts.append(blk)
            cur += len(blk)
            extracted += 1
        if total_cells > 500:
            truncated = True
        joined = "\n\n".join(out_parts)
        if mode == "toc":
            return {"machine_extraction_status": "METADATA_ONLY", "extraction_method": "ipynb-json", "coverage_unit": "cell", "total_units": total_cells, "units_extracted": 0, "sections_read": [], "toc": headings, "coverage_ratio": 0.0, "truncated": False, "text": "\n".join(headings), "error": None}
        all_headings = list(headings)
        sec_err: str | None = None
        if mode == "section" and section_query:
            joined, headings = _filter_section_text(joined, section_query)
            if not headings or not joined.strip():
                sec_err = f"Requested section not found: {section_query}"
                status = "METADATA_ONLY"
                extracted = 0
                cov = 0.0
            else:
                status = "READ_PARTIAL"
                cov = round(extracted / float(total_cells), 4)
        else:
            status = "READ_PARTIAL" if truncated else "READ_FULL"
            cov = round(extracted / float(total_cells), 4)
        return {"machine_extraction_status": status, "extraction_method": "ipynb-json", "coverage_unit": "cell", "total_units": total_cells, "units_extracted": extracted, "sections_read": headings if status != "METADATA_ONLY" else [], "toc": all_headings, "coverage_ratio": cov, "truncated": truncated, "text": joined, "error": sec_err}
    except Exception as exc:
        return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": "ipynb-json", "coverage_unit": "cell", "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": f"{type(exc).__name__}: {exc}"}


def _extract_text_like(path: Path, ext: str, *, mode: str, section_query: str | None, max_chars: int) -> dict[str, Any]:
    max_input_bytes = max(max_chars * 8, 5_000_000)
    try:
        st_size = path.stat().st_size
        if ext in (".html", ".htm") and st_size > max_input_bytes:
            return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": "html-parser", "coverage_unit": "section", "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": f"HTML input exceeds byte limit ({st_size} > {max_input_bytes})"}
        with path.open("rb") as fh:
            raw_bytes = fh.read(max_input_bytes)
        byte_truncated = st_size > len(raw_bytes)
        raw = raw_bytes.decode("utf-8", errors="replace")
    except OSError as exc:
        return {"machine_extraction_status": "EXTRACTION_FAILED", "extraction_method": "text-utf8", "coverage_unit": "line", "total_units": 0, "units_extracted": 0, "sections_read": [], "toc": [], "coverage_ratio": 0.0, "truncated": False, "text": "", "error": f"{type(exc).__name__}: {exc}"}

    if ext in (".html", ".htm"):
        parser = _VisibleHTMLParser()
        parser.feed(raw)
        parser.close()
        text = re.sub(r"\n{3,}", "\n\n", "".join(parser.chunks)).strip()
        toc = parser.headings
        method = "html-parser"
        unit = "section"
    elif ext == ".tex":
        toc = [f"{m.group(1)}: {m.group(2)}" for m in _TEX_SECTION_RE.finditer(raw)][:50]
        text = raw
        method = "latex-utf8"
        unit = "section"
    else:
        toc = [m.group(2).strip() for ln in raw.splitlines() if (m := _MD_HEADING_RE.match(ln))][:60]
        text = raw
        method = "text-utf8"
        unit = "section" if ext == ".md" and toc else "line"

    total_lines = len(text.splitlines())
    if mode == "toc":
        return {"machine_extraction_status": "METADATA_ONLY", "extraction_method": method, "coverage_unit": unit, "total_units": max(total_lines, len(toc)), "units_extracted": 0, "sections_read": [], "toc": toc, "coverage_ratio": 0.0, "truncated": byte_truncated, "text": "\n".join(toc), "error": None}

    truncated = bool(byte_truncated)
    sec_err: str | None = None
    if mode == "abstract":
        out = _extract_abstract_from_text(text)
        if len(out) > max_chars:
            out = out[:max_chars]
            truncated = True
        status = "ABSTRACT_READ" if out.strip() else "METADATA_ONLY"
        secs = toc[:2] if status == "ABSTRACT_READ" else []
    elif mode == "section" and section_query:
        out, secs = _filter_section_text(text, section_query)
        if not secs or not out.strip():
            sec_err = f"Requested section not found: {section_query}"
            status = "METADATA_ONLY"
            secs = []
            out = ""
        else:
            if len(out) > max_chars:
                out = out[:max_chars]
                truncated = True
            status = "READ_PARTIAL"
    else:
        out = text
        if len(out) > max_chars:
            out = out[:max_chars]
            truncated = True
        if truncated and toc:
            secs = [h for h in toc if h in out]
        else:
            secs = toc
        status = "READ_PARTIAL" if truncated else "READ_FULL"

    extracted_lines = len(out.splitlines()) if out else 0
    if status == "METADATA_ONLY" and sec_err:
        cov = 0.0
    elif status == "READ_FULL":
        cov = 1.0
    else:
        cov = round(min(extracted_lines, total_lines) / float(max(total_lines, 1)), 4)
    return {
        "machine_extraction_status": status,
        "extraction_method": method,
        "coverage_unit": unit,
        "total_units": total_lines,
        "units_extracted": extracted_lines,
        "sections_read": secs,
        "toc": toc,
        "coverage_ratio": cov,
        "truncated": truncated,
        "text": out,
        "error": sec_err,
    }


def _redact_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return C.redact_sensitive_text(obj)
    if isinstance(obj, list):
        return [_redact_obj(v) for v in obj]
    if isinstance(obj, dict):
        return {k: _redact_obj(v) for k, v in obj.items()}
    return obj


def extract_document(
    path: Path,
    *,
    project_root: Path | None = None,
    mode: str = "full",
    pages: str | None = None,
    section_query: str | None = None,
    max_chars: int = 200_000,
    max_pages: int = 200,
    max_archive_entries: int = 2000,
    max_uncompressed_bytes: int = 10_000_000,
    max_xml_bytes: int = 2_000_000,
) -> dict[str, Any]:
    """Safely extract structured content and honest machine coverage without inventing semantic review."""
    if C.is_reparse_point(path):
        raise ValueError(f"Symlink/ReparsePoint refused: {path.name}")
    if project_root is not None:
        resolved = C.safe_resolve_within(project_root, path, allow_missing=False)
    else:
        resolved = Path(os.path.abspath(str(path)))
        if not resolved.is_file():
            raise FileNotFoundError(f"Document not found: {resolved.name}")
    if C.is_sensitive_filename(resolved.name):
        raise ValueError(f"Refusing sensitive filename: {resolved.name}")

    ext = resolved.suffix.lower()
    chash = C.sha256_file(resolved)
    if ext == ".pdf":
        core = _extract_pdf(resolved, mode=mode, pages_spec=pages, section_query=section_query, max_chars=max_chars, max_pages=max_pages)
    elif ext in (".docx", ".pptx", ".xlsx"):
        core = _extract_ooxml(
            resolved,
            ext,
            mode=mode,
            section_query=section_query,
            max_chars=max_chars,
            max_archive_entries=max_archive_entries,
            max_uncompressed_bytes=max_uncompressed_bytes,
            max_xml_bytes=max_xml_bytes,
        )
    elif ext == ".ipynb":
        core = _extract_ipynb(resolved, mode=mode, section_query=section_query, max_chars=max_chars)
    elif ext in (".md", ".txt", ".tex", ".html", ".htm", ".bib") or ext in CODE_EXTS:
        core = _extract_text_like(resolved, ext, mode=mode, section_query=section_query, max_chars=max_chars)
    else:
        core = {
            "machine_extraction_status": "EXTRACTION_FAILED",
            "extraction_method": f"unsupported-{ext or 'noext'}",
            "coverage_unit": "file",
            "total_units": 0,
            "units_extracted": 0,
            "sections_read": [],
            "toc": [],
            "coverage_ratio": 0.0,
            "truncated": False,
            "text": "",
            "error": f"Unsupported document format: {ext or 'none'}",
        }

    redacted_text = C.redact_sensitive_text(core.pop("text", ""))
    inj = C.scan_prompt_injection(redacted_text) if redacted_text else []
    m_stat = core["machine_extraction_status"]

    out: dict[str, Any] = {
        "schema_version": "1.0.0",
        "file_name": resolved.name,
        "format": ext.lstrip(".") or "other",
        "size_bytes": int(resolved.stat().st_size),
        "content_hash": chash,
        "extracted_text_sha256": C.sha256_bytes(redacted_text.encode("utf-8")),
        "machine_extraction_status": m_stat,
        "extraction_status": m_stat,
        "semantic_review_status": "UNREVIEWED",
        "pages_read": core.get("pages_read", []),
        "total_pages": core.get("total_pages"),
        "pages_inspected": core.get("pages_inspected"),
        "pages_with_text": core.get("pages_with_text"),
        "pages_without_text": core.get("pages_without_text"),
        "ocr_needed_pages": core.get("ocr_needed_pages", []),
        "tesseract_available": core.get("tesseract_available"),
        "prompt_injection_warnings": inj,
        "text": redacted_text,
    }
    out.update({k: v for k, v in core.items() if k not in out})
    return _redact_obj(out)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(allow_abbrev=False, description="Bounded document extractor for domain-skill-builder.")
    parser.add_argument("--file", required=True)
    parser.add_argument("--project-root")
    parser.add_argument("--mode", choices=("toc", "abstract", "pages", "section", "full"), default="full")
    parser.add_argument("--pages")
    parser.add_argument("--section-query")
    parser.add_argument("--max-chars", type=int, default=200_000)
    parser.add_argument("--max-pages", type=int, default=200)
    parser.add_argument("--output", help="Optional path strictly under .domain-kb/reports/ or .domain-kb/extracts/.")
    parser.add_argument("--format", choices=("json", "compact"), default="json")
    args = parser.parse_args(argv)

    try:
        root = C.resolve_project_root(args.project_root) if args.project_root else None
        res = extract_document(
            Path(args.file),
            project_root=root,
            mode=args.mode,
            pages=args.pages,
            section_query=args.section_query,
            max_chars=max(500, args.max_chars),
            max_pages=max(1, args.max_pages),
        )
        if args.output:
            if root is None:
                raise ValueError("--output requires --project-root")
            out_p = C.safe_resolve_within(root, args.output, allow_missing=True, refuse_hardlink=True)
            rel_out = C.normalize_rel_posix(out_p, root)
            if not (rel_out.startswith(".domain-kb/reports/") or rel_out.startswith(".domain-kb/extracts/")):
                raise ValueError("--output must stay strictly inside .domain-kb/reports/ or .domain-kb/extracts/")
            GP.assert_kb_write_allowed(root)
            C.atomic_write_json(out_p, res, project_root=root)
    except Exception as exc:
        print(f"ERROR: {C.redact_sensitive_text(str(exc))}", file=sys.stderr)
        return 2

    if args.format == "compact":
        print(
            f"EXTRACT file={res['file_name']} status={res['machine_extraction_status']} "
            f"semantic={res['semantic_review_status']} unit={res['coverage_unit']} "
            f"extracted={res['units_extracted']}/{res['total_units']} truncated={res['truncated']} "
            f"hash={res['content_hash'][:12]}"
        )
        if res["ocr_needed_pages"]:
            print(f"OCR_NEEDED_PAGES={res['ocr_needed_pages'][:20]} tesseract={res['tesseract_available']}")
        if res["prompt_injection_warnings"]:
            print(f"PROMPT_INJECTION_WARNINGS={','.join(res['prompt_injection_warnings'])}")
    else:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
