# Windows PowerShell 5.1 Context & Token Efficiency Playbook

Operational patterns synthesized from `undefdev/token-efficiency` and `muratcankoylan/Agent-Skills-for-Context-Engineering` (`context-optimization`, `filesystem-context`) for Windows PowerShell 5.1 environments.

## 1. PowerShell 5.1 Pitfalls That Waste Retry Tokens

- **The `-Exclude` Recursion Trap:** `Get-ChildItem -Recurse -Exclude .venv,db` still traverses every nested file inside `.venv` and `db` before filtering leaf names. Exclude heavy directories at the top level first or use `rg --files`:
  ```powershell
  $skip = @('.git', '.venv', '__pycache__', 'node_modules', 'outputs', 'db', 'incremental_db', 'output_files', 'work', 'Debug', 'Release')
  Get-ChildItem -LiteralPath . -Directory | Where-Object { $skip -notcontains $_.Name }
  ```
- **Native PS 5.1 Content Search (Fallback When `rg` Is Absent):**
  ```powershell
  Get-ChildItem -LiteralPath src -Recurse -File -Include *.py,*.sv,*.c,*.h |
      Select-String -Pattern "TODO|ERROR" -CaseSensitive |
      Select-Object -First 30 Path, LineNumber, Line
  ```
- **Avoid `python -c` Quote Stripping:** Pipe multi-line inline Python checks via single-quoted here-strings (`@' ... '@ | python -`) instead of `python -c "..."` to prevent PowerShell 5.1 double-quote mangling and syntax-error retries.
- **4-Point First-Pass Log Inspection (Before Opening Full Files):**
  ```powershell
  # 1) Exit status (if from run), 2) Tail, 3) First error with context, 4) Summary lines
  Get-Content -LiteralPath "$env:TEMP\run.log" -Tail 30
  Select-String -LiteralPath "$env:TEMP\run.log" -Pattern "Error|Fatal|Exception|Traceback|FAIL" -Context 1,3 | Select-Object -First 15
  ```
- **Quiet CLI Flags (Drop Progress Bars, Keep Errors & Exit Codes):**
  - Pytest: `pytest -q --tb=short --no-header`
  - Git: `git status -s`, `git log -n 10 --oneline`, `git diff --stat`
  - Package installs: `uv pip install -q <pkg>` or `python -m pip install -q --disable-pip-version-check <pkg>`

---

## 2. Targeted Build/Output Reads vs. High-Burn Exclusions

Block **unfiltered recursive scans and binary blobs**, never targeted diagnostic summaries needed for root-cause triage:

| Stack | Never Scan Recursively / Dump Raw | Targeted Diagnostic Reads Permitted |
| :--- | :--- | :--- |
| **PyTorch / DL** | `*.pt`, `*.safetensors`, full `outputs/` trees, `wandb/`, raw CSV datasets | `configs/*.yaml`, specific `outputs/<run>/metrics.csv` tail (`-Tail 25`), checkpoint folder index (`Get-ChildItem`) |
| **STM32 / ESP32** | Full `Debug/`/`Release/`/`build/` sweeps, `*.elf`, `*.bin`, full `.map`, raw UART dumps | `*.ioc` pin summary, `Select-String` top RAM/Flash lines in `Debug/*.map`, boot log tail |
| **FPGA / Quartus / ModelSim** | `db/`, `incremental_db/`, `output_files/*.sof`, `work/`, `*.wlf`, `*.vcd`, `*.qws` | `*.qsf`, `quartus/output_files/*.sta.summary`, `*.fit.summary`, `results/sim.log` tail & errors |
| **Academic Docs** | Base64 blobs, raw `.docx`/`.pptx` XML dumps, full 800-page PDFs | Table of contents, bounded page ranges, extracted markdown outlines |

---

## 3. Filesystem-as-Memory & Tight-Quota Discipline

1. **Tool Output Offloading:** When a build, simulation, or test run emits > 80 lines, redirect `*> "$scratch\cmd.log"` once and query tail + first errors rather than re-running expensive commands.
2. **Optional Subagents (No Mandatory Fan-Out):** Delegate broad multi-file read-only exploration to a research subagent *only* when raw grep results would bloat the active window; run direct targeted reads for localized fixes or single-file debugging.
3. **Long-Horizon Checkpoint Notes & Tight-Budget Mode:** Persist verified file pointers (`path#L10-L30`) and ruled-out causes in `scratch/notes.md`. Under tight-token or line-cap requests, deliver the verified core output + a 1-line unchecked-scope note, preserving exact fact checks and `"built vs. hardware-verified"` distinctions.

---

## 4. Windows Interoperability for Third-Party Office & LaTeX Skills

When `docx`, `pdf`, `pptx`, `xlsx`, or LaTeX workflows show POSIX Bash recipes (`rm -f`, `zip -d`, `(cd ... && zip ...)`, `grep -iE`, Linux `LD_PRELOAD` shims in `soffice.py`):
1. **Probe Dependencies Upfront:** Run `Get-Command python, node, soffice, pdftoppm, pandoc, pdflatex -ErrorAction SilentlyContinue` and check Python imports (`importlib.util.find_spec(...)` via `@' ... '@ | python -`) before assuming any renderer or npm package exists.
2. **Translate Shell & Keep Paths Portable:** Use `Remove-Item`, `Select-String`, `Get-ChildItem`, and Python `zipfile`/`pathlib` with relative paths or `$env:TEMP`—never hard-code user-specific absolute paths.
3. **Honest Post-Export Verification:** Confirm output files exist (`> 0` bytes) and pass script/text/formula checks (`validate.py`, `slide_text.py`, `pdfplumber`/`pypdf`, `recalc.py`, LaTeX `.log`); if `soffice`/`pdftoppm` are missing on Windows, disclose clearly that visual page rendering was not verified.
