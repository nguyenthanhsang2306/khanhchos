# Research Mode (Mode C — Scientific & AI/ML Research Projects)

Use when building a project-local knowledge base and research assistant skills from a research topic, paper collection, thesis proposal, or research repository. Pair with **[research-depth.md](./research-depth.md)** (`QUICK` / `STANDARD` / `DEEP` rubrics) and **[evidence-model.md](./evidence-model.md)** (`claims.json`, reading ladder, work deduplication).

## 1. Local Hypothesis Preservation, Confidentiality & Anti-Fabrication Gate

- **Preserve user research foundation (`PRIMARY_USER_MATERIAL`, `authority_scope="RESEARCH_FOUNDATION"`):** Keep the user's hypotheses, research questions, and problem direction central across `QUICK`/`STANDARD`/`DEEP` without letting external literature displace local drafts. Honestly identify unsupported hypotheses, contradictory papers (`[CONFLICT]`), and relevant competing baselines (`RESEARCH_EXTENSION` vs core hypothesis).
- **Never leak unpublished ideas:** External search queries may use **only** public domain terms, public method names, or public identifiers (`DOI`, `arXiv ID`). Never paste private method names, unpublished drafts, or proprietary datasets into web queries.
- **Never fabricate:** Zero invented papers, DOIs, venues, acceptance rates, SOTA claims, or benchmark numbers.
- **No novelty from search absence:** Document exact query terms, databases checked, and date cutoffs; missing results are not proof of novelty.
- **No auto-GPU:** Never launch training runs, hyperparameter sweeps, or large weight downloads without explicit user authorization.

## 2. Research Knowledge Artifacts (in `.domain-kb/`)

1. **Problem Formulation & RQ Sheet:** Exact research question, setting/stream (e.g., Class-IL vs Task-IL, IID vs non-stationary), constraints (memory, compute, parameters), notation table.
2. **Literature Matrix (`topics/literature-matrix.md`):**
   - Method, year, venue, verified DOI/arXiv ID, `verification_status` (`ONLINE_VERIFIED` / `ABSTRACT_ONLY` / etc.).
   - Closest-competitor comparison columns: dataset & split, backbone/pretrained weights, trainable params/PEFT type, replay buffer/memory, compute budget, primary metrics (`mean ± std`, seeds).
3. **Research Gap Audit:** Distinguish genuine algorithmic bottlenecks from under-tuned baselines, split mismatches, or compute disparity.
4. **Mathematical Assumption Audit:** Convexity, smoothness, independence, stationarity, full-rank covariance, edge cases (`N=1`, class imbalance, extreme shift), computational & memory scaling.
5. **Experimental Rigor Checklist:**
   - **Data leakage & split isolation** (fit scalers/tokenizers/exemplars on `train` only; group/patient/video isolation; pre-trained backbone overlap check).
   - **Baseline fairness** (`Random` + simple `Heuristic` + closest SOTA at matched budget).
   - **Reproducibility** (seeds, code revision, deterministic flags, config lock, environment versions).
   - **Ablation design** (single-variable changes, negative controls, sensitivity sweeps).
   - **Statistical evidence** (for `n >= 2` seeds: sample SD `ddof=1`, 95% CI, raw per-seed values, paired test where appropriate; for `n = 1`: explicitly note `between-seed SD/CI unavailable`).
   - **No test/Oracle tuning:** Hyperparameters and thresholds must be selected strictly on validation data.

## 3. Mandatory Distinctions (7 Categories)

Keep these strictly labeled across all KB notes and generated skills:
1. `Proposed method` | 2. `Existing method` | 3. `Hypothesis` | 4. `Oracle diagnostics` (e.g., task-ID oracle, joint upper bound) | 5. `Deployable solution` | 6. `Experimental results` (actually measured) | 7. `Estimated results` (projected/analytical).

Never mix Oracle upper bounds into deployable comparison rows. Never cite unmeasured estimates as results.

## 4. Candidate Research Skills (Select Minimum Necessary)

- `domain-<proj>-research-assistant` — problem framing, KB lookup, rival explanations, falsification criteria.
- `domain-<proj>-literature-review` — closest-competitor tracking, PRISMA-style updates, provenance auditing.
- `domain-<proj>-methodology` — math assumptions, counterexamples, complexity, theorem vs conjecture tracking.
- `domain-<proj>-experiment-auditor` — leakage audit, fair budget parity, pre-GPU dry-run, seed/stat rigor.
- `domain-<proj>-result-analysis` — error breakdown, ablations, forgetting-vs-plasticity diagnostics, honest tables.
- `domain-<proj>-paper-writer` — manuscript structure, verified citations only, claim-to-evidence alignment.

*Default rule:* Start with 2 focused skills (e.g., `literature-review` + `experiment-auditor`, or `research-assistant` + `experiment-auditor`) and split only when scope justifies the Tier-1 context cost.

## 5. Paper Dissection, Completion & Citation Integration

For `DEEP`, `validate-depth-completion` refuses `DEEP_COMPLETE` when core sources lack full-text review (`FULL_TEXT_UNAVAILABLE` / `ABSTRACT_READ` / `UNREVIEWED`) or `claims.json` has ungrounded claims. Never count preprints/mirrors as separate independent works. When `paper-dissector-reproducer` or `citation-verification` is installed locally, route deep single-paper reproduction and `.bib` auditing to them; otherwise apply built-in checklist rules: verify full PDF + appendices before claiming missing hyperparameters, mark `[Abstract-Only]` honestly, and flag retractions/errata if observed.
