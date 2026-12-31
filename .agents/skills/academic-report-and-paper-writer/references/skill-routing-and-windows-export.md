# Task Routing, Conflict Precedence & Windows Output Interoperability

Coordinate managed first-party skills and unmodified third-party skills (`technical-writing`, `analytics-data-analysis`, `internal-comms`, `docx`, `pdf`, `pptx`, `xlsx`) cleanly without loading all 23 skills by default.

## 1. Selective Activation & Primary/Supporting Routing Matrix

Activate **only** the task's Primary Skill plus required Supporting Skill(s) (via a targeted preset such as `report`, `office`, `analytics`, `research`, `dl`, `embedded`, or `fpga-ai`). Never load all 23 skills by default.

| Deliverable / Task Type | Primary Skill | Supporting Skill(s) | Authority Boundary |
| :--- | :--- | :--- | :--- |
| **Academic, Capstone, Lab & Research Reports / Papers** | `academic-report-and-paper-writer` | Domain skill (`rtl-systemverilog-mentor`, `embedded-bringup`, `sim-to-real-edge-ai`, `scientific-dl-experiment-rigor`, `exam-and-lab-strategist`); optional `technical-writing` (architecture prose), `humanizer` (polish), `docx`/`pdf`/`pptx`/`xlsx` (export) | `academic-report-and-paper-writer` owns structure, numeric parity, evidence tags, and verification gates. |
| **Developer Guides, Architecture Explanations & Code Docs** | `technical-writing` | `academic-report-and-paper-writer` (only if citing verified lab/benchmark logs), `humanizer` | `technical-writing` governs direct developer tutorials and implementation walkthroughs. |
| **Team Weekly 3P, Status Digests & Leadership Updates** | `internal-comms` | `humanizer`, `academic-report-and-paper-writer` (if citing verified milestones) | Use `internal-comms` for team/org comms; **never** overwrite append-only hardware `WORKLOG.md` diaries. |
| **Exploratory Data Analysis & Statistical Plots** | `analytics-data-analysis` | `xlsx` (workbook output), `pptx` (visual summary deck) | Tabular cleaning, EDA, and visualization; defers experimental rigor to `scientific-dl-experiment-rigor` in AI/ML evaluations. |
| **AI / ML / DL / RL Experiment Rigor & Ablations** | `scientific-dl-experiment-rigor` | `analytics-data-analysis` (EDA/charts), `academic-report-and-paper-writer` (paper/report), `paper-dissector-reproducer` | `scientific-dl-experiment-rigor` enforces `Random` + `Heuristic` baselines, 1-touch Test set, and 3+ seed `mean ± std`. |
| **Prose Polishing & AI-Tell Cleanup** | `humanizer` *(standalone)* or `academic-report-and-paper-writer` *(reports)* | Either pairs cleanly without altering numbers or scope | Preserves exact numbers, units, `[Simulated]`/`[Real-Measured]`/`[Untested]` caveats, and untouched sections. |
| **Physical `.docx`, `.pdf`, `.pptx`, `.xlsx` Build & Edit** | `docx`, `pdf`, `pptx`, `xlsx` *(format-only tasks)* or Supporting under `academic-report-and-paper-writer` | `token-budget-guard` (Windows PowerShell 5.1 safety) | Third-party office skills own file-format mechanics (OOXML, formulas, layout); content parity stays locked to project ground truth. |

---

## 2. Conflict Resolution Precedence Hierarchy

When two active skills give conflicting style or process instructions, resolve strictly in this order (highest wins):

1. **Explicit User Request** — requested scope, direct completion vs. outline pause, target format, line cap, or tone.
2. **Active Rubric & Template** — course/conference rubric, typography, required bullet lists, tables, or citation format.
3. **Verified Project Ground Truth** — workspace source code, configs, schematics, hardware pinouts, and latest run logs.
4. **Primary Skill Rules** — e.g., `academic-report-and-paper-writer` for reports/papers; `scientific-dl-experiment-rigor` for AI experiments.
5. **Supporting / Third-Party Skill Defaults** — advisory unless consistent with Layers 1–4.

### Specific Conflict Overrides (Without Modifying Third-Party Files)
- **`technical-writing` vs. Academic / Rubric Formats:** `technical-writing`'s *"no bullet points"* and *"omit pros/cons"* rules apply **only** to developer tutorials where `technical-writing` is Primary; they **never** override rubric bullets, contribution lists, comparison tables, or Trade-offs/Limitations sections in `academic-report-and-paper-writer`.
- **Technical Vocabulary Lock:** `technical-writing`'s word-avoidance heuristics never ban literal technical terms (*robust*, *gating*, *key*, *loss landscape*) protected by `academic-report-and-paper-writer` and `humanizer`.
- **Work-Log vs. 3P Templates:** `internal-comms` fixed emoji/3-sentence templates do **not** replace chronological append-only engineering `WORKLOG.md` entries.
- **ML/DL Rigor Floor:** `analytics-data-analysis` quick EDA shortcuts never relax `scientific-dl-experiment-rigor` baseline, leakage, or seed error-bar standards.

---

## 3. Windows PowerShell 5.1 Interoperability & Output Verification

Third-party office skills (`docx`, `pdf`, `pptx`, `xlsx`) often show POSIX bash commands and Linux-only LibreOffice shims (`gcc`/`LD_PRELOAD` in `soffice.py`). Follow these four mandatory Windows rules whenever generating or inspecting deliverables:

### 3.1 Pre-Flight Tool & Library Probe (Before Writing Scripts)
Probe available binaries and packages first using Windows PowerShell 5.1 syntax (`;` instead of `&&`/`||`):
```powershell
Get-Command python, node, npm, soffice, pdftoppm, pandoc, pdflatex -ErrorAction SilentlyContinue | Select-Object Name, Source
@'
import importlib.util
mods = ["openpyxl", "pandas", "pypdf", "pdfplumber", "reportlab", "docx", "pptx", "defusedxml", "lxml", "PIL"]
for m in mods:
    print(f"{m}: {importlib.util.find_spec(m) is not None}")
'@ | python -
```
If Node packages (`docx`, `pptxgenjs`, `sharp`) are needed, probe via `node -e "console.log(require.resolve('docx'))"`. Never claim an automated step ran if the required binary or library is absent—use an installed fallback or report the missing dependency clearly before asking to install.

### 3.2 Bash-to-PowerShell 5.1 / Python Translations

| Third-Party Bash Pattern | Safe Windows PowerShell 5.1 / Python Equivalent |
| :--- | :--- |
| `rm -f slide-*.jpg` | `Remove-Item -Path .\slide-*.jpg -Force -ErrorAction SilentlyContinue` |
| `zip -d out.docx '*/'` or `(cd unpacked && zip -XrDy ../out.docx .)` | Python `zipfile.ZipFile` packing only file entries (`not p.is_dir()`) with `arcname = p.relative_to(unpacked).as_posix()` |
| `... \| grep -iE "pattern"` | `... \| Select-String -Pattern "pattern"` |
| `ls -1 "$PWD"/slide-*.jpg` | `Get-ChildItem -LiteralPath . -Filter "slide-*.jpg" \| ForEach-Object { $_.FullName }` |
| `python scripts/office/soffice.py ...` *(uses Linux `gcc` if `AF_UNIX` fails)* | Call `soffice --headless --convert-to pdf ...` directly if `soffice` is installed on Windows, or verify XML/Python text/formula checks and mark visual render unverified |

### 3.3 Path Portability & Pre-Completion Output Verification Gate
- **Zero Hard-Coded Personal Paths:** Use relative paths from workspace root, `$PSScriptRoot`, `Path(__file__).resolve()`, or `$env:TEMP`—never embed user-specific home folders or external machine paths inside scripts or outputs.
- **Verify Before Reporting Done:** Never declare `.docx`, `.pdf`, `.pptx`, `.xlsx`, or compiled LaTeX `.pdf` complete until confirming on disk:
  1. **Existence & Non-Zero Size:** `Get-Item` confirms non-empty output at the target path.
  2. **Structural / Content / Formula Parity:** Run structural validation (`validate.py` / OOXML check, `recalc.py` zero `errors_found` if LibreOffice is available, `slide_text.py`, `pdfplumber`/`pypdf` text extraction, or LaTeX `.log` zero fatal errors) and confirm Unicode/Vietnamese diacritics survived intact.
  3. **Visual Page Render (When Tools Exist):** Convert via `soffice` + `pdftoppm` and inspect rendered images for overflow, overlap, and table clipping. If `soffice` or `pdftoppm` is absent on the machine, explicitly report: `"Structural/content checks passed; visual page rendering not verified (missing <tool>)."`
