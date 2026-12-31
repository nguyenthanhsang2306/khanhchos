---
name: academic-report-and-paper-writer
description: >-
  Draft, cross-verify, peer-review, and coordinate capstone reports,
  technical/lab reports, slide decks (.docx/.pptx/.tex/.md), cumulative work
  logs, and conference papers. Use when writing new reports with
  evidence-mapped outlines, doing scoped section edits, auditing code/logs
  against prose, or coordinating office exporters. Do NOT use for editing
  source code, debugging builds, tutoring, or standalone general prose rewrites.
---

# Academic Report, Work-Log & Paper Writer

Produce technical/lab reports, presentation decks, append-only work logs, and conference manuscripts strictly matching verified code, configs, schematics, and logs. Match the user's prompt language in responses; retain canonical English technical terms in parentheses when replying in non-English.

## Two-Mode Smart Reporting Workflow

Select **Fast Mode** or **Deep Mode** upfront—never force multi-question interrogation on scoped edits, and never block direct-completion requests when evidence suffices:

| Mode | When to Use | Workflow | Pause Policy |
| :--- | :--- | :--- | :--- |
| **Fast Mode** | Single-section edit, prose polish, numeric update, slide-note tweak, append-only `WORKLOG.md` entry | Inspect target scope -> verify facts/units -> edit only requested section | **0 questions** when facts exist; **skip** outline pause |
| **Deep Mode (4 Stages)** | New multi-section report, capstone/lab deliverable, paper draft, or full slide deck | **1.** Read all docs, code, configs, logs, rubric -> **2.** Conditional reverse interview -> **3.** Evidence-mapped outline -> **4.** Pre-draft Fact-Lock + write + post-export check | Pause at Stage 3 **only** if user requested outline approval or a major structural decision blocks drafting; otherwise complete end-to-end |

See [report-factcheck-protocol.md](./references/report-factcheck-protocol.md) for the full 4-stage protocol and six-point cross-verification checklist.

## Ground-Truth Parity, Sim-vs-Real Split & Scoped Discipline

1. **Pre-Draft Fact-Lock & Contradiction Surfacing:** Before drafting prose, reconcile configs, hardware revisions, arithmetic, units (`ms` vs `us`, `Mbps` vs `MB/s`), and latest logs. Explicitly flag **missing, wrong, or contradictory** numbers (`[Missing]`) instead of inventing statistics or smoothing mismatches.
2. **Simulation vs. Real-Hardware & Suite Separation:** Keep `[Simulated]`, `[Real-Measured]`, `[Prior-Log]`, `[Paper-Reported]`, `[Shop-Listed]`, `[Datasheet]`, `[Proposed]`, and `[Untested]` distinct—never transfer Arduino UNO results into ESP32-S3 columns or claim simulated RL results on real robots. Separate intentional `SELFTEST` fault injections from normal DUT passes and unrun test IDs.
3. **Scoped Edits & Conditional Formatting:** When revising one section, preserve untouched sections, numbers, units, conditions, captions, and tags intact. Apply specific typography (e.g., Times New Roman 14 pt) **only** when mandated by active rubric/template/prompt; append chronologically to work logs without overwriting prior entries.

## Skill Coordination, Conflict Precedence & Windows Export Gate

- **Selective Loading & Precedence:** Load only Primary + needed Supporting skill(s) (never load all 23 skills by default). Resolve conflicts strictly by: **User Request > Active Rubric/Template > Verified Project Ground Truth > Primary Skill > Supporting/Third-Party Defaults**.
- **Role Boundaries:** Own academic/report structure, ground-truth parity, and verification; delegate pure developer tutorials/architecture prose to `technical-writing`, team 3P updates to `internal-comms`, EDA/plots to `analytics-data-analysis`, ML experiment rigor to `scientific-dl-experiment-rigor`, prose polish to `humanizer` (preserving literal terms *robust*, *gating*, *key* and ignoring `technical-writing` *"no bullets"* overrides when rubrics/reports require bullets), and file generation/QA to `docx`/`pdf`/`pptx`/`xlsx`.
- **Windows Interop & Verification Gate:** On Windows PowerShell 5.1, probe CLIs/packages first (`Get-Command`, `importlib.util.find_spec`), convert third-party POSIX Bash commands to PowerShell/Python, avoid hard-coded personal paths, and **never** report `.docx/.pdf/.pptx/.xlsx`/LaTeX outputs complete until verifying file integrity on disk (explicitly noting missing visual render tools if `soffice`/`pdftoppm` are unavailable). See [skill-routing-and-windows-export.md](./references/skill-routing-and-windows-export.md).

## Structure, Peer-Review & Academic Prose Hygiene

| Document Section | Core Questions Answered | Common Rejection / Point-Loss Traps |
| :--- | :--- | :--- |
| **Abstract** | Problem -> Prior gap -> Proposed fix -> Key numbers | Overloading implementation minutiae |
| **Related Work** | Grouped approaches -> How this work differs | Flat chronological laundry list |
| **Experiments** | Matched baselines, `mean ± std`, ablations, compute | Confounders, sim/hardware conflation, single-seed claims |
| **Limitations** | Failure modes, narrow assumptions, hardware/cost | Missing section or defensive excuses |

Draft in plain, evidence-bounded prose (avoid *not-X-but-Y* framing, inflated significance, shallow `-ing` filler, and chatbot wrappers) while keeping explicit cross-references (*"Table 1 compares..."*) and literal technical terms, then audit against [reviewer-rubric.md](./references/reviewer-rubric.md).
