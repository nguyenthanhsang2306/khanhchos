# Plan-First Audit, 4-Phase Debugging & Safe OS Hygiene Reference

Templates and checklists adapted from `obra/superpowers` (`systematic-debugging`, `writing-plans`, `verification-before-completion`) and `DietrichGebert/ponytail` (`ponytail-review`, `ponytail-audit`) for software, embedded, and Windows workflows.

## 1. Read-Only Audit & `PLAN.md` Template

Use when the user asks for an audit, task breakdown, or `PLAN.md` without modifying source code:

```markdown
# Audit & Action Plan: <Project Name>

## 1. Scope & Assets to Preserve
- **Directly inspected:** `<files, configs, logs, commits>`
- **Working baseline parameters to keep:** `<control gains, pinout, seed, SHA256 anchors>`

## 2. Verified Evidence vs. Hypotheses to Measure
### A. Proven in Code / Logs
- **`<file>#L..-L..`:** Exact defect and downstream consequence (race condition, overflow, config mismatch).

### B. Hypotheses Requiring Real Hardware / Runtime Measurement
- **Symptom:** `<observed failure>`
- **Distinguishing test:** `<exact UART command, voltmeter check, logic probe, or minimal test run>`

## 3. Prioritized Tasks (P0 -> P1 -> P2)
### P0 -- Blocking (Fix before hardware/production run)
- [ ] **Task 1 (2-5 min):** `<exact change + target file>`
  - *Done when:* `<verification command + expected output>`

### P1 -- Stability / Sim-to-Real / Performance
- [ ] **Task 2:** ...

### P2 -- Cleanup / Refactoring (Optional)
- [ ] **Task 3:** ...
```

---

## 2. Six-Axis On-Call Review & Lean Audit Protocol (`DietrichGebert/ponytail`)

Use when reviewing a diff/PR or auditing an entire repository (read-only: list findings, change zero code):

### A. 6-Axis Priority Scan (Most Important First)

| Axis | What to Catch |
| :--- | :--- |
| **1. Bug** | Wrong results, crashes, edge cases (empty, zero, boundary, rounding, time zones), broken callers *outside* the diff, or inconsistent fixes applied to one caller instead of shared code |
| **2. Risk** | Security holes (injection, weak randomness, secrets, missing trust-boundary input checks) and data loss (swallowed errors, out-of-order writes, missing transactions) |
| **3. Scale** | Judge against expected repo load (from README/deploy configs; state assumed load): check-then-write races, `O(n^2)` on large inputs, unbounded list/memory growth, N+1 queries, per-process state that must be shared |
| **4. Missing Test** | Risky new logic (branch, loop, parser, security, money, data writes, bug fix) lacking one targeted test that fails when broken |
| **5. Speed** | Real latency/throughput slowdowns vs. small hot-loop cleanups |
| **6. Lean (Anti-Bloat)** | `delete` dead code/unused flags; `reuse` existing repo helpers (name path); `stdlib/native` over adding dependencies for a few lines; `yagni` single-impl abstractions or pass-through wrappers; `merge` near-copies; `split` functions mixing unrelated jobs (by responsibility, never line count) |

### B. Evidence & Restraint Rules

- **No case, no finding:** Every reported issue requires a concrete input or scenario leading to a specific wrong outcome. Zero style-taste nitpicks or vague *"consider..."* remarks.
- **Grep before declaring unused or fixing:** Grep the entire repository (including tests, fixtures, configs, and dynamic references) before flagging dead code or editing a shared function.
- **Respect documented shortcuts:** Treat `shortcut: <limit>, <when to upgrade>` comments as deliberate decisions unless expected load already crosses the stated limit.

### C. Compact 4-Part Finding Format & Footer

Group numbered findings under **P0 (Must fix)**, **P1 (Should fix)**, and **P2 (Nice to have)**, skipping empty groups:
- **`<N>. <Title>` (`<file>#L..-L..`):** **What this is** (1 sentence) -> **Problem** (concrete failure case) -> **Smallest Fix** (prefer deleting bloat over adding layers) -> **If skipped** (impact).
- End with `Verdict:` (*Ship.* or *Fix # first.*), `Lean:` (`-<N> lines / -<M> deps possible` when applicable), and `Not checked:` (any critical scope unread or unrun).

---

## 3. Red Flags (Anti-Rationalization & Safety Checklist)

Stop immediately and reset to Phase 1 if you catch yourself doing any of these:
- Proposing a fix before reading partner modules or the log tail + first error (e.g., diagnosing an MCU bug without reading the companion script/board config, or blaming GPU hardware on an interrupted training session before checking persisted `outputs/` and logs).
- Advising battery cell wiring (`1S`/`2S`), soldering bare cells, or energizing hardware before verifying polarity, rail-to-GND short checks, dual-`5V` back-feed protection, cell chemistry (`CR123A` primary `3.0 V` vs `16340`), BMS/protection circuit, or charger IC `I_CHG` programming (never treat `< 0.1 V` delta as safe pairing or infer battery charge current from a `5V` boost output rating; zero trial-and-error on electrical faults).
- Blaming dead USB/LCD hardware after LCD init without checking Native USB `GPIO19/20` pin collisions (`DISABLE_LCD` / hardware `UART0`) or `3.3V` brownout sag.
- Claiming firmware/RTL works on hardware when only `code-read`, `built`, or `flashed` status was observed (`code-read` != `built` != `flashed` != `hardware-measured`).
- Guessing *"just change X and see if it works"* or bundling 4 unrelated edits at once.
- Modifying `.c` / `.py` / `.sv` files when the user explicitly requested *"tasks only"* or *"create PLAN.md only"*.
- Overwriting cumulative markdown work logs instead of appending dated entries.
- Deleting directories (`outputs/`, `data/`, or non-temp folders) without preserving checkpoints first and obtaining explicit user confirmation.

---

## 4. Safe Windows Disk & System Hygiene Protocol

1. **Group 1 -- Safe Temp & Build Caches:** `%TEMP%\*`, `C:\Windows\Temp\*`, `CrashDumps\*`, simulation/build caches (`slprj`, `*.slxc`, `*.autosave` inside build dirs), pip/npm/Windows Update caches. Report disk space before and after.
2. **Group 2 -- Mandatory Ask-First Inventory:** Top space consumers in `AppData`, `Downloads`, or messaging apps. State clearly *what each folder stores and what is lost if deleted*, then act strictly on the user's item-by-item decision.
3. **Group 3 -- Parallel Installations & Backups:** Distinguish independent parallel tool installations (e.g., standalone CLI vs IDE runtime) before touching binaries. Back up configs (`my.ini`, registry exports) before applying firewall, service, or registry hardening.
