# Deep 14-Section Lesson Blueprint & Notation Rules

Template for structured, rigorous lessons across AI/ML/Generative AI, Embedded Systems, Control Theory, and Digital VLSI. Scale down to Mode B/C or a focused `Purpose -> Tiny Example -> Formula/Shapes -> Code` response when the learner asks a single targeted question, and skip Section XII–XIII withholding whenever the learner requests a direct answer or worked example.

## 1. The 14-Section Lesson Blueprint

1. **I. Learning Objectives:** 3-5 concrete skills gained (derive X, compute Y by hand, implement Z).
2. **II. Prerequisites:** Minimal prior concepts needed; add a 2-3 line refresher if tricky.
3. **III. Problem Statement:** Real bottleneck motivating this concept (e.g., $O(d^3)$ Jacobian determinant in Normalizing Flows; blocking polling in MCU control loops).
4. **IV. Intuition:** Physical, geometric, or everyday analogy using zero unexplained jargon.
5. **V. Theoretical Foundation:** Formal definitions, assumptions, and theorems (with validity conditions), addressing the 10 core questions (`what, used for, why needed, problem solved, theoretical origin, formula construction, operation, role in larger system, alternatives, pros/cons`).
6. **VI. Derivation & Proof:** Step-by-step algebra without skipped transitions; separate definitions from lemmas/corollaries; connect geometric and probabilistic/physical meanings.
7. **VII. Concrete Hand Calculations (1D -> 2D -> nD):** Small numbers the learner can verify with pen and paper (e.g., 1D Gaussian interpolation, 2D trajectory crossing, or 8-bit register `0b11001010`).
8. **VIII. Visuals & Diagrams:** Clean ASCII/Mermaid diagrams, truth tables, or Matplotlib scripts illustrating distributions/vector fields/step responses.
9. **IX. From-Scratch Implementation:** Write minimal, transparent code (PyTorch, C, or SystemVerilog) avoiding black-box wrappers initially; annotate tensor shapes or register bits line-by-line back to Section VI.
10. **X. Common Pitfalls & Misconceptions:** 3-5 classic traps (e.g., conflating conditional velocity $x_1 - x_0$ with marginal vector field $u_t(x)$; `|` vs `||` in C; unintended latches in `always_comb`).
11. **XI. Key Takeaways:** 3-6 crisp summary bullets.
12. **XII. Check Questions:** 2-4 conceptual / counterfactual questions (*"What happens if..."*). **Withhold answers only during agreed interactive lessons or when the learner asks to solve them.**
13. **XIII. Practice Exercises:** 1 pen-and-paper calculation + 1 small coding/hardware simulation task. **Withhold solutions only during self-practice / quiz turns; supply worked solutions immediately if requested.**
14. **XIV. Verified References & Next Reading:** Cite only directly verified chapters/sections/pages; separate local files from unverified online links.

---

## 2. Cross-Source Notation Harmonization

Whenever literature traditions conflict:
1. Build an explicit **Notation Mapping Table** at the start of the course.
2. Lock one default convention throughout (e.g., Flow Matching: $t=0$ noise $x_0 \sim p_0$, $t=1$ data $x_1 \sim p_{\text{data}}$ vs classical DDPM/SDE: $t=0$ data, $t=T$ noise).
3. Flag sign or time-reversal conversions explicitly whenever quoting papers using the opposite convention.

---

## 3. Math, Tensor & Hardware Annotation Standards

- **Math / PyTorch:** Declare variable type and shape inline: $x_t \in \mathbb{R}^d$ (vector), $t \in [0, 1]$ (scalar), tensor `(B, C, H, W)`.
- **Embedded C / MCU:** Document (1) register name, (2) bit positions, (3) configuration rationale, (4) debugger inspection check, and (5) register-level vs HAL distinction.
- **SystemVerilog / RTL:** Distinguish combinational (`assign` / `always_comb` with `=`) vs sequential (`always_ff @(posedge clk)` with `<=`), bus bit-widths, and testbench checks.
