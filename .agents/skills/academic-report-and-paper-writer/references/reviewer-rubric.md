# Conference Peer-Review Rubric & Reproducibility Checklist

Evaluation standards synthesized from flagship ML and Systems/Hardware conferences (`NeurIPS`, `ICLR`, `CVPR`, `DAC`) for self-auditing papers and technical reports.

## 1. Five Core Peer-Review Dimensions

| Dimension | What Reviewers Evaluate | Primary Weaknesses That Sink Scores |
| :--- | :--- | :--- |
| **1. Soundness** | Valid proofs, matched baselines, error bars (`mean ± std`), causal ablations supporting claims | Overclaiming beyond tested scope; mismatched compute/augmentation baselines; cherry-picked seeds |
| **2. Contribution / Novelty** | Conceptual insight and measurable advance over prior work | Incremental tweaks lacking mechanistic explanation; unsupported *"first to do X"* claims |
| **3. Significance** | Solves a real field bottleneck *(note: CVPR explicitly warns beating SOTA accuracy alone is neither necessary nor sufficient)* | Overly narrow toy assumptions with unclear generalizability |
| **4. Presentation** | Clear narrative, defined symbols, readable self-contained tables and captions | Undefined notation, tiny figure labels, buried key experimental conditions, AI-prose hype (*"not X but Y"*, *"pivotal"*, shallow `-ing` filler) |
| **5. Reproducibility & Limitations** | Sufficient splits, hyperparameters, code/compute transparency, honest failure analysis | Omitted hyperparameters, hidden splits, missing or evasive Limitations section |

---

## 2. Section-by-Section Paper Architecture

1. **Title & Abstract:** Crisp 4–6 sentences covering Problem -> Prior Limitation -> Proposed Method -> Headline Quantitative Gain.
2. **Introduction:** Context -> Bottleneck -> Core Idea -> Verifiable Contributions bullet list mapping directly to later sections.
3. **Related Work:** Group prior art thematically by mechanism rather than listing papers chronologically; contrast cleanly against your approach.
4. **Method:** Formal problem setup & notation -> Core equations -> Distinct Training vs. Inference algorithms -> Architectural intuition.
5. **Experiments:** Datasets, splits, compute, seeds -> Main baseline comparison -> **Ablation study** isolating *why* it works -> Qualitative failure analysis.
6. **Conclusion & Limitations:** Synthesize key results and state failure modes, compute footprints, and real-world deployment risks candidly.

---

## 3. Pre-Submission NeurIPS-Style Reproducibility Audit
- [ ] Every claim in the Abstract and Introduction maps directly to a theorem or experiment.
- [ ] Generalization scope and a dedicated **Limitations** section are explicitly included.
- [ ] Dataset splits, seed count, `mean ± std` (or compute justification if single-seed), and optimizer/schedule details are complete.
- [ ] Hardware type, runtime/compute budget, and library versions are documented.
- [ ] All externally cited benchmark numbers match original sources and specify protocol differences.
- [ ] Prose is free of AI-writing inflation (*"pivotal"*, *"groundbreaking"*, *"not just X, but Y"*, dramatic closers, unnamed *"experts argue"*) while preserving standard academic cross-references (*"Table X compares..."*) and literal technical terminology.
