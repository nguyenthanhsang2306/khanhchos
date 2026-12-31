<!-- personal-ai-skills-library:language-policy:start -->
# Language Policy

- Use concise technical English for internal skill instructions, references, checklists, and workflows.
- Respond to the user in natural Vietnamese by default, regardless of internal skill language.
- Preserve standard English technical terms, identifiers, API names, commands, file paths, equations, and code.
- Honor explicit user language requests and required deliverable languages (papers, abstracts, reports, docs, or code in English when requested or required); add concise Vietnamese notes only when helpful.
- Understand Vietnamese (with/without diacritics, common abbreviations), English, and mixed EN-VI prompts.
- Do not duplicate the full answer in both languages unless explicitly requested.
<!-- personal-ai-skills-library:language-policy:end -->

<!-- personal-ai-skills-library:skill-routing:start -->
## Operating Principles & On-Demand Routing

- **Explicit Intent First:** Direct user requests, commands, or named formats override default heuristics.
- **Local-First:** Inspect and cite local workspace sources before external search; never fabricate results or citations.
- **Token Efficiency:** Match frontmatter first; load only needed skills/references—never preload full policies or references.
- **Routing Policy (On-Demand):** Read `.agents/policies/skill-routing.md` (or `policies/skill-routing.md` at library root) only when disambiguating overlapping clusters.
<!-- personal-ai-skills-library:skill-routing:end -->
