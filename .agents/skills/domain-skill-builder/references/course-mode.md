# Course Mode (Mode B — University Courses & Structured Learning)

Use when the user names a subject/course or supplies syllabi, lecture slides, textbooks, problem sets, or lab manuals. Pair with **[research-depth.md](./research-depth.md)** (`QUICK` / `STANDARD` / `DEEP`) and **[evidence-model.md](./evidence-model.md)**.

## 1. Source Priority (Course Local-First)

1. **Lecturer syllabus, CLOs/LOs, grading rubric, and assignment briefs** (`PRIMARY_USER_MATERIAL`, `authority_scope="COURSE_CANONICAL"`, `[DOCUMENTED REQUIREMENT]`).
2. **Lecturer slides and official lab handouts** (`PRIMARY_USER_MATERIAL`) — preserve exact course terminology, timing/clock-skew sign conventions (`NOTATION_OR_CONVENTION_DIFF`), and chapter sequence. Follow lecturer conventions for coursework/exams while flagging genuine factual errors explicitly (`[CONFLICT]`).
3. **Required/recommended textbook or open university equivalent** (`SUPPLEMENTARY_ACADEMIC` unless user-provided/designated primary) to fill `MISSING_DERIVATION` or `MISSING_EXAMPLE` gaps.
4. **Supplementary worked examples and errata** (cross-checked against course notation; never rewrite syllabus scope or ordering from externals).

Never invent textbook page numbers, exam weights, or grading criteria. If no local syllabus exists, disclose the missing local foundation and tag course-specific details `[ASSUMPTION]`.

## 2. Course Knowledge Artifacts (in `.domain-kb/`)

- **Learning Roadmap** (`./templates/learning-roadmap-template.md`): map **CLOs -> modules -> prerequisites -> exercises -> labs**.
- **Prerequisite DAG:** Order topics by conceptual dependency rather than arbitrary chapter numbers.
- **Theory Synthesis (`topics/`):** Core definitions, theorems, intuition, boundary conditions, and source pointers.
- **Formula Sheet (`formulas.md`):** Formula + symbol definitions + units + applicability conditions + edge traps.
- **Problem-Type Analysis:** Recurring exam/homework archetypes, recognition cues, solution blueprint, and sanity checks.
- **Common Misconception & Error Catalog (`common-errors.md`):** Concrete error pattern -> why it happens -> how to spot/fix it.
- **Practice & Diagnostic Quiz Bank:** Separate questions from answer keys/rubrics so self-testing stays unspoiled.
- **Lab Report Guidance:** Align structure with actual lab rubric and measured results (never fabricate lab readings).

## 3. Adaptive Learner Depth (4 Levels)

Allow the learner to switch level anytime:
- **Beginner:** Intuition, analogies, concrete small-number traces, minimal notation jumps.
- **Intermediate:** Standard derivations, worked problem archetypes, common traps.
- **Advanced:** Edge cases, proofs, trade-offs, multi-concept synthesis, optimization.
- **Research-oriented:** Connections to open problems, primary papers, and formal limitations.

## 4. Candidate Course Skills (Select Minimum Necessary)

Generate only the roles the user actually needs in `<PROJECT_ROOT>/.agents/skills/`:
- `domain-<subject>-tutor` — step-by-step explanations, prerequisites, Feynman analogies, Socratic hints.
- `domain-<subject>-problem-solver` — worked solutions, formula checks, sanity verification, problem-type routing.
- `domain-<subject>-lab-assistant` — lab setup, HDL/code/measurement checks, troubleshooting, no fabricated logs.
- `domain-<subject>-exam-strategist` — diagnostic quizzes, mock exams with rubrics, formula review, weak-spot plans.
- `domain-<subject>-report-writer` — lab/project report structure grounded in rubric and real measurements.

*Default rule:* For a compact course, 2 focused skills (e.g., `tutor` + `lab-assistant` or `tutor` + `exam-strategist`) beat 5 fragmented skills that inflate Tier-1 context.

## 5. Opt-In Learning Progress State

Track learner progress **only when the user requests and approves saving state**, stored strictly inside `.domain-kb/progress.md` (never outside `.domain-kb/`). Record mastered concepts, weak areas strictly from **demonstrated errors** (never penalize clarifying questions), completed quizzes, and next recommended topic.
