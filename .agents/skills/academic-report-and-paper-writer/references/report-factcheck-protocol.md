# Two-Mode Smart Reporting & Ground-Truth Fact-Check Protocol

Workflow for drafting, updating, and verifying technical reports, lab documents, slide decks, and papers against workspace ground truth without unnecessary interrogation or unverified numbers.

## 1. Mode Selection Gate

Choose mode immediately from user intent and workspace completeness:

| Mode | Trigger Condition | Question Policy | Outline Gate | Scope Rule |
| :--- | :--- | :--- | :--- | :--- |
| **Fast Mode** | Single-section edit, prose polish, numeric update, appending a work-log entry, or updating slides | **0 questions** when facts exist in prompt/files (`1–2` max only if blocking) | **Skip** | Edit strictly requested scope; keep untouched text, formatting, numbers, units, and tags intact |
| **Deep Mode (4 Stages)** | New multi-section report, capstone/lab deliverable, paper draft, or full-deck creation | **Conditional reverse interview** (fill missing blocking facts only) | **Conditional pause** (see Stage 3) | Follow Stages 1–4 end-to-end |

---

## 2. Deep Mode — Four-Stage Execution Protocol

### Stage 1: Read-First Evidence Audit
Inspect all relevant workspace artifacts **before** asking any question or outlining:
- Rubric, assignment prompt, formatting template, and existing drafts.
- Source code (`src/`, `rtl/`, `firmware/`), configs (`configs/*.yaml`, `board_config.h`, `*.ioc`, `run.do`), schematics/pinouts.
- Latest simulation, benchmark, and hardware test logs (`results/`, `outputs/`, `logs/`).

### Stage 2: Conditional Reverse Interview
- **Never re-ask facts already answered by workspace files or the prompt.**
- If critical decisions or data remain missing and alter the report, ask **1 concise targeted batch** covering only true gaps:
  1. *Audience & Grading Rubric:* Course lab, capstone defense, research paper venue, or manager update (typography like Times New Roman 14 pt applied only when template/prompt mandates it).
  2. *Canonical Baseline & Submitter Scope:* Final branch/checkpoint/board revision and current project submitter metadata (never carry over names/hardware from unrelated projects).
  3. *Uncommitted Results & Gaps:* Whether unstored hardware measurements, images, or lab runs exist outside the repo.
- Ask **0 questions** if prompt + workspace files already cover these completely.

### Stage 3: Evidence-Mapped Outline & Conditional Pause Rule
Build a hierarchical section outline where every section explicitly lists:
- **Backing evidence** (exact source files, configs, logs, figures) and
- **Verification gaps** (`[Simulated]`, `[Real-Measured]`, `[Prior-Log]`, `[Untested]`, or `[Missing]`).

**Conditional Pause Rule:**
- **Pause for outline confirmation ONLY when:** (a) the user explicitly requests reviewing/approving the outline first, OR (b) an unresolved high-impact structural/scope choice affects the whole deliverable.
- **Proceed straight to Stage 4 WITHOUT pausing** when the user asks to complete the deliverable directly **and** workspace/prompt evidence is sufficient.

### Stage 4: Pre-Draft Fact-Lock Ledger & Post-Export Verification
1. **Pre-Draft Fact-Lock (Before Writing Prose):** Assemble a locked numerical/fact table reconciling configs, hardware revisions, arithmetic, units, `Normal DUT` vs. `SELFTEST`, and **Simulation vs. Real-Hardware separation** (`[Simulated]` vs. `[Real-Measured]` vs. `[Prior-Log]` vs. `[Untested]`). Explicitly surface any **missing, wrong, or contradictory numbers** upfront—never paper over contradictions or extrapolate simulated/old-board results onto untested hardware.
2. **Drafting & Prose Generation:** Generate text strictly from the locked Fact Ledger; insert explicit `[Missing: <needed metric/log>]` placeholders rather than inventing figures.
3. **Post-Export Verification:** Run the six-point cross-verification checklist below **plus** the Windows export verification gate in [skill-routing-and-windows-export.md](./skill-routing-and-windows-export.md).

---

## 3. Six-Point Code-to-Report Cross-Verification Checklist

Verify every applicable item before releasing any report, deck, or work-log update:

- [ ] **Hardware & Model Revision Parity:** Every board, chip, sensor, pin mapping, and model variant matches final verified code—never obsolete prototypes or unrelated projects.
- [ ] **Config-to-Prose Consistency:** Reward weights, learning rates, batch sizes, epoch counts, deadband offsets, clock frequencies, and seeds match `configs/*.yaml` / headers verbatim.
- [ ] **Latest Log & Suite Separation (`Normal DUT` vs. `SELFTEST`):** Read the newest log per suite; never report intentional `SELFTEST` fault injections (`9` detections) as DUT failures or collapse `24` unrun test IDs into `0/32`.
- [ ] **Simulation vs. Real-Hardware & Unit/Arithmetic Lock:** Separate `[Simulated]`, `[Real-Measured]`, `[Prior-Log]`, and `[Untested]` results into distinct rows/columns (never copy Arduino UNO slow-SPI passes to ESP32-S3 40 MHz, or Gazebo/MuJoCo simulation metrics onto physical robot columns). Recompute derived percentages/ratios manually and lock exact units (`ms` vs `us`, `Mbps` vs `MB/s`).
- [ ] **Scoped Edit & Dual-Part Discipline:** In Fast Mode, touch only the requested section without altering neighboring formatting, numbers, captions, or caveats; separate verified facts from data still needed to conclude, and append chronologically to work logs.
- [ ] **Export & Render Verification Gate:** Confirm output file exists (`> 0` bytes), XML/formulas/Unicode text check cleanly, and visual pages are inspected when tools are available (explicitly disclose missing rendering tools if headless visual inspection cannot run).
