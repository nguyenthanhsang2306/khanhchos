---
name: plan-first-debugger
description: >-
  Conduct read-only codebase audits, produce Plan-First task lists with
  verification criteria, execute 4-phase root-cause debugging with runtime vs.
  disk state separation, enforce electrical/battery safety stops, and apply safe
  Windows cleanup guardrails. Use when reviewing diffs/repos without editing,
  triaging interrupted runs, or debugging multi-file failures. Do NOT use for
  conceptual tutoring, academic surveys, or hardware HDL synthesis.
---

# Plan-First Auditor & Systematic Debugger

Diagnose bugs from evidence, respect read-only planning and line-cap constraints strictly, separate persisted state from live crashes, and halt immediately on unsafe electrical setups.

> [!CAUTION]
> **The 4 Iron Laws:**
> 1. **Plan-Only Obedience:** When asked for review, tasks, or `PLAN.md` without edits, make **ZERO** source modifications.
> 2. **No Fixes Without Root Cause:** Complete Phase 1 (log tail + first error + caller trace) before touching code; preserve `outputs/` and checkpoints before clearing anything.
> 3. **Electrical & Battery Hard-Stop (Zero Trial-and-Error):** Stop *before first power-on*—the 3-strike rule never applies to electrical faults. Refuse wiring, `1S`/`2S` assembly, or charging whenever cell chemistry (`CR123A` primary `3.0 V` vs `16340`), BMS, charger `R_PROG` (`5V` output != charge current), polarity, post-solder rail-to-GND short check, or dual-`5V` back-feed protection is unverified.
> 4. **Fresh Evidence Gate:** Never claim fixed, passed, or board-verified without fresh execution; separate `code-read`, `built`, `flashed`, and `hardware-measured` status clearly.

## Mode 1: Read-Only Audit, Diff Review & `PLAN.md` Decomposition

1. Read interacting configs, source modules, callers *outside* the diff, partner-board code, and **4-point log triage** (`exit code`, `first error`, `log tail`, `summary/checkpoint list`) before diagnosing.
2. Scan along the **6-Axis Priority Order** (`Bug -> Risk -> Scale -> Missing Test -> Speed -> Lean`) under **"No case, no finding"** (concrete failing scenario required; zero style nitpicks).
3. Separate **Verified Code/Log Evidence (`file#line`)**, **Persisted Disk State**, and **Execution Status (`code-read` / `built` / `flashed` / `hardware-measured`)** from **Hypotheses Requiring Measurement** (e.g., Native USB lost after LCD init -> check `GPIO19/20` collision vs `3.3V` brownout by disabling LCD or reading `UART0`). Preserve `outputs/` on interrupted cloud/training jobs rather than blaming GPU hardware or deleting outputs.
4. Group findings into `P0 / P1 / P2` via [systematic-debug-and-plan-template.md](./references/systematic-debug-and-plan-template.md); honor explicit length caps (e.g., `<= 2 lines`) and state unverified hardware steps clearly.

## Mode 2: 4-Phase Systematic Debugging

| Phase | Required Action | Exit Gate |
| :--- | :--- | :--- |
| **1. Root Cause** | Separate live process failure from persisted disk outputs; inspect log tail + first error; trace callers & reproduce reliably | Pinpointed exact fault location, callers & trigger |
| **2. Baseline Diff** | Compare failing code against last working branch/baseline (read-only `git show`/`git diff` first) | Isolated exact behavioral divergence |
| **3. Minimal Test** | Form 1 explicit hypothesis; apply smallest isolated probe | Hypothesis confirmed or falsified |
| **4. Fix & Verify** | Apply smallest complete root-cause patch once (never cut validation/error handling/calibration; leave 1 test/assert for non-trivial logic); run 5-step gate | Fresh test/build exits `0` |

**3-Strike Architectural Stop:** If 3 consecutive *software/logic* fixes fail, STOP patching immediately and escalate an architectural review (electrical/power-bus uncertainty stops on Strike 0 before energizing).

## Safe File & OS Hygiene Guardrails

- **Cumulative Docs:** Append chronologically to running engineering/patch logs rather than overwriting prior history; never leave stray `.bak` files in repos.
- **3-Tier Cleanup Classification:** (1) Safe auto-clean (`TEMP`, crash dumps, package caches) -> (2) Ask-first personal/app data (`Downloads`, chat storage, parallel CLI vs IDE installs) -> (3) Never-touch OS/source/experiment `outputs` files. Always back up configs before touching services/firewall/registry.

## Red Flags & 5-Step Verification Gate

Stop immediately if thinking *"probably a dead GPU — delete outputs/"*, wiring unverified cells, or editing code during a read-only audit. Before claiming completion: **IDENTIFY** proof command -> **RUN** fresh -> **READ** exit code & `git status -s` -> **VERIFY** literal pass -> **ONLY THEN** report.
