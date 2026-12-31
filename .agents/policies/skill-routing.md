## Skill Routing & Negative Triggers

Use this policy when choosing between overlapping skills (explicit user intent, named file extension, or direct command ALWAYS overrides defaults; never fabricate missing capabilities and never load full sibling `references/` proactively).

### 1. Cluster Disambiguation Table (14 Core Boundaries)

| Cluster | Primary Skill | Use When | Do NOT Use — Route Instead When |
|---|---|---|---|
| **Skill Authoring vs Domain KB** | `skill-architect` | Authoring/auditing central library `SKILL.md`, YAML triggers, V5 presets, or contrastive discovery evals | Building a project-local `.domain-kb/` or generating skills from workspace sources -> `domain-skill-builder` |
| **Skill Authoring vs Domain KB** | `domain-skill-builder` | Indexing workspace courses/papers/repos/datasheets into `.domain-kb/` with citations & 3-way updates | Auditing central library manifests/presets -> `skill-architect`; solving a single homework/exercise -> `first-principles-tutor` / `math-engineering-verification` |
| **Tutoring vs Exam Prep** | `first-principles-tutor` | Conceptual learning from textbooks/slides, prerequisite DAGs, Feynman analogies, Socratic hints, or line-by-line dry-run traces | Timed mock exams, Anki TSV flashcards, formula cheatsheets, or Packet Tracer / IELTS drills -> `exam-and-lab-strategist` |
| **Math Verification vs Conceptual Tutor** | `math-engineering-verification` | Proving/verifying linear algebra, matrix calculus, convex optimization, transforms, KCL/KVL, truth tables, or SymPy/NumPy parity | Intuitive beginner explanations or step-by-step Socratic tutoring -> `first-principles-tutor` |
| **Documents, Office & Writing** | `docx` / `pdf` / `pptx` / `xlsx` | Pure file manipulation (`OOXML` tracked changes/comments, slide XML, PDF merge/split/OCR/forms, spreadsheet formulas/CSV cleanup), format conversion, `validate.py`/`recalc.py` | Drafting/Fact-Lock auditing academic reports -> `academic-report-and-paper-writer` (pair with `docx`/`pdf` when exporting); `.tex` -> `latex-paper-workflow`; EDA -> `analytics-data-analysis` |
| **Academic vs Technical Writing** | `academic-report-and-paper-writer` | Drafting/auditing academic, lab, capstone, internship, or thesis reports (`.docx`/`.pdf`/`.md`, rubric parity, `[Real-Measured]` vs `[Simulated]`, TOC) | Developer SDK/API tutorials -> `technical-writing`; team memos/newsletters -> `internal-comms`; `.tex`/BibTeX -> `latex-paper-workflow`; prose de-AI polish -> `humanizer` |
| **LaTeX Venue Papers** | `latex-paper-workflow` | Writing/formatting `.tex`, BibTeX/BibLaTeX, TikZ/PGFPlots, or Overleaf IEEE/ACM/ACL/NeurIPS/ICML/ICLR/CVPR/Springer papers & typeset author responses | Word `.docx` reports -> `academic-report-and-paper-writer` / `docx`; confidential peer refereeing -> `academic-peer-review`; raw DOI/BibTeX auditing -> `citation-verification` |
| **Research Method vs Reproduction** | `scientific-research-methodology` | Formulating hypotheses/estimands, hunting counterexamples, rival explanations, or ablation/power plans | Dissecting a published paper equation-by-equation to code baselines -> `paper-dissector-reproducer`; confidential refereeing -> `academic-peer-review` |
| **DL Experiments vs Math/Stats** | `scientific-dl-experiment-rigor` | Coding/auditing PyTorch/DL/CL experiments, BWT/FWT/forgetting, train/val leakage, multi-seed stats, or LoRA/PEFT VRAM dry-runs | Formal symbolic/matrix proof checks -> `math-engineering-verification`; tabular Jupyter EDA -> `analytics-data-analysis`; active crash triage -> `plan-first-debugger` |
| **SOTA Search vs Citation Check** | `sota-radar-researcher` | Benchmarking SOTA models/accelerators, systematic PRISMA surveys, HTTP-200 API payload traps, or venue positioning | Auditing `.bib` entries, DOI/arXiv existence, retraction notices, or claim-level quote/unit matching -> `citation-verification` |
| **Software TDD vs Debugging** | `software-engineering-workflow` | Designing features via Red-Green-Refactor TDD, refactoring, code reviews, requirements, or CI/PR checks | Isolating an active runtime crash, traceback, regression, or read-only bug audit -> `plan-first-debugger`; git worktree diffs -> `git-branch-hygiene`; layouts -> `folder-scaffold-organizer` |
| **Embedded Bring-Up vs Firmware** | `embedded-bringup` | Physical power-rail/battery/ESD safety stops, USB-UART/SWD wiring triage, I2C/SPI/I2S probing, or toolchain/evidence checks | Writing ESP-IDF/FreeRTOS SDK code -> `esp32-firmware`; STM32CubeMX/HAL DMA code -> `stm32-firmware` |
| **ESP32 vs STM32 vs FPGA RTL** | `esp32-firmware` / `stm32-firmware` / `rtl-systemverilog-mentor` | `esp32-firmware` (ESP32/S3/CAM/PSRAM/OV2640/Wi-Fi); `stm32-firmware` (`.ioc`/HAL/CMSIS/FreeRTOS NVIC/peripheral DMA/`USER CODE`); `rtl-systemverilog-mentor` (Verilog/SV/VHDL FSM/FIFO/CDC, AXI-Stream/Vivado AXI DMA, PYNQ-Z2/Kria K26, testbenches/STA) | Never cross MCU peripheral C DMA with FPGA AXI-Stream HDL; physical rail stops -> `embedded-bringup` |
| **CV Pipelines vs Edge AI Export** | `computer-vision-workflow` | OpenCV BGR/RGB contracts, video/patient leakage splits, ViT/CLIP/SAM, mAP/IoU/Dice, camera preprocessing | Quantizing models (`INT8`/`INT4`/QAT), ONNX/TFLite Micro/ESP-DL/Cube.AI export parity, or MuJoCo PID/PPO transfer -> `sim-to-real-edge-ai` |

### 2. Intent-Based Routing Overrides

Respect user intent directly before expanding workflows:
- **Learn / Explain Intuitively:** `first-principles-tutor` (pair `world-explorer-mental-models` only for broad macro overviews).
- **Direct Answer / Hint Only / Find First Mistake:** Route to `first-principles-tutor` or `math-engineering-verification`; honor answer-only vs unspoiled-hint boundary strictly.
- **Verify / Audit:** `math-engineering-verification` (math/circuits/logic/signals), `citation-verification` (BibTeX/DOI/claims), `scientific-research-methodology` / `scientific-dl-experiment-rigor` (experiments), `embedded-bringup` (hardware evidence tiers).
- **Code / Debug / Execute:** `software-engineering-workflow` (TDD), `plan-first-debugger` (crashes), `esp32-firmware` / `stm32-firmware` / `rtl-systemverilog-mentor` (target code; never flash/erase without explicit device confirmation).
- **Author Skill / Process File / Compress Context:** `domain-skill-builder` (local KB/skills), `skill-architect` (central library), `docx`/`pdf`/`pptx`/`xlsx` (files), `token-budget-guard` (long logs/repeated reads/tight quota).

### 3. Conditional Multi-Skill Coordination Protocol

- **Default Composition:** `1 primary skill` + `0–2 supporting skills` when cross-domain checks are strictly needed + `required_safety_deps` (`token-budget-guard` always kept; `embedded-bringup` safety gate on physical hardware tasks). Justified exceptions above 2 supporting skills are permitted only for genuine multi-stage systems (e.g., ESP32-S3 camera + CV + TinyML export).
- **Canonical Pairings:**
  - *Learning + Math Check:* `first-principles-tutor` + `math-engineering-verification`
  - *Exam Prep:* `exam-and-lab-strategist` + `first-principles-tutor` + `math-engineering-verification`
  - *ESP32-S3 Camera AI:* `esp32-firmware` + `embedded-bringup` + `computer-vision-workflow` (+ `sim-to-real-edge-ai` when quantizing)
  - *Academic Paper:* `latex-paper-workflow` (or `academic-report-and-paper-writer`) + `citation-verification` + `scientific-visualization`
- **Coordination Boundaries:** Acyclic handoff only (never form recursive skill-to-skill loops); never auto-load full sibling `references/` or repeat identical analyses; degrade gracefully to standalone execution when optional sibling skills are not installed while preserving all safety gates.
