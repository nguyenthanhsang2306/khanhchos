---
name: token-budget-guard
description: >-
  Minimize LLM token waste and context bloat on Windows PowerShell 5.1 via
  targeted file reads, 4-point first-pass log triage, targeted build-summary
  inspection, observation masking, and tight-budget output discipline. Use when
  searching repositories, diagnosing verbose build or training logs, managing long
  sessions, or obeying strict quota/line limits. Do NOT use for GPU VRAM tuning,
  quantization, or deleting project files.
---

# Token Budget & Context Engineering Guard

Optimize **total tokens-to-verified-result**: cut raw tool noise aggressively, inspect exact build/log summaries without blind directory sweeps, and honor tight-quota or line-limit requests without dropping safety or fact checks.

## Windows PowerShell 5.1 Token-Safe Equivalents

Never run bash `&&`, `||`, `head -n`, `tail -n`, or `grep` in Windows PowerShell 5.1—failed shell syntax wastes an entire retry turn of context.

| Intent | Token-Safe Windows PowerShell 5.1 Pattern |
| :--- | :--- |
| **Chain commands** | `cmd1; if ($LASTEXITCODE -eq 0) { cmd2 }` |
| **4-point log triage** | `Get-Content -LiteralPath $log -Tail 30`; `Select-String -LiteralPath $log -Pattern "Error\|Fatal\|Exception\|FAIL" -Context 1,3 \| Select-Object -First 15` |
| **Targeted search** | `rg -n --max-count 10 "pattern" -g "!{.git,.venv,db,incremental_db,work,outputs}"` |
| **JSON projection** | `(Get-Content -LiteralPath $p -Raw \| ConvertFrom-Json).items \| Select-Object -First 5` |
| **Mask noisy build** | `vsim -c -do run.do *> "$env:TEMP\run.log"; "Exit:$LASTEXITCODE"; Select-String -LiteralPath "$env:TEMP\run.log" -Pattern "Error\|Fatal\|FAIL" -Context 1,2` |

See [powershell51-context-playbook.md](./references/powershell51-context-playbook.md) for PS 5.1 directory-walk filters, targeted build-summary reads, and scratchpad offloading recipes.

## Core Context-Engineering Rules

1. **4-Point First-Pass Log Triage:** Inspect `(1) exit code ($LASTEXITCODE)`, `(2) first error (-Context 1,3)`, `(3) log tail (-Tail 30)`, and `(4) summary metrics/checkpoint index` before reading bulk logs.
2. **Targeted Build/Output Reads Allowed (Ban Recursive Sweeps Only):** Never recursively grep or dump binaries inside `.venv/`, `outputs/`, `db/`, `work/`, `Debug/`, or `Release/`, **but do read targeted diagnostic files inside them** (`outputs/<run>/metrics.csv`, `quartus/output_files/*.sta.summary`, `Debug/*.map` filtered symbols, `results/sim.log` tail).
3. **Observation Masking & Minimal Skill Activation:** Redirect verbose compiler/training stdout (> 60 lines) to a scratch log and keep only exit codes, metrics, and error lines. Load **only** Primary + required Supporting skill(s) for a task (never load all 23 skills by default); use read-only subagent delegation only when wide surveys would bloat context.
4. **Tight-Quota & Line-Cap Obedience:** On `"quick export / low token"` or explicit line limits (e.g., `<= 2 lines`), prioritize a correct deliverable, distinguish `"built"` from `"verified on hardware"`, and flag unchecked scope concisely without padding or skipping fact verification.
5. **Windows Pre-Flight & Third-Party Tool Adaptation:** Before executing `docx`/`pdf`/`pptx`/`xlsx`/LaTeX workflows, probe local CLIs (`Get-Command`) and Python/Node modules (`importlib.util.find_spec` via here-string), translate POSIX Bash commands (`&&`, `rm -f`, `zip -d`, `grep`) to PowerShell 5.1 or Python `zipfile`, avoid hard-coded personal paths, and never report output files complete without disk verification.

## Verification Gate

Verify `$LASTEXITCODE` and first-error diagnostics remain preserved, zero raw binary/build-tree dumps entered context, and temporary logs live cleanly under `$env:TEMP` or scratch.
