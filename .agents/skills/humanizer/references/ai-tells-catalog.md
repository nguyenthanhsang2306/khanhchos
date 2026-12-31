# AI Writing Tells Catalog (26 Patterns)

Distilled from [`blader/humanizer`](https://github.com/blader/humanizer) (MIT) and Wikipedia's *Signs of AI writing* (WikiProject AI Cleanup). Per El Attar et al. (2026, [arXiv:2606.04177](https://arxiv.org/abs/2606.04177)), lexical habits shift across LLM releases while structural patterns persist.

---

## Group A — Staging Instead of Stating (Strongest: Act on 1 Sighting)

| # | Pattern | Watch For | Fix |
| :--- | :--- | :--- | :--- |
| **§1** | **Not X but Y** | *"not just/only/merely X, but Y"*, *"it's not X, it's Y"*, *"X rather than Y"*, split-sentence (*"This does not mean X. It means Y."*), clipped tail (*"..., no guessing"*), cross-language equivalents | State the positive claim directly. Keep contrast only if correcting a real misconception or both halves add distinct facts. |
| **§2** | **One-line closers & fragments** | One-sentence summary paragraphs (*"That is the real win."*, *"Let that sink in."*, *"Read that again."*), post-example morals (*"This shows the importance of..."*), fragment chains, ALL-CAPS / period-separated emphasis, restating *"Overall/Ultimately"* closers | Cut restating closers; keep a short closer only when it adds a new fact or consequence. Merge fragment chains into one concrete sentence. |
| **§3** | **Sayings that sound deep** | *"the real question is"*, *"at its core"*, *"what really matters"*, *"fundamentally"*, *"the deeper issue"*, *"X is the Y of Z"*, *"X becomes a trap"*, *"language/currency/architecture of"* | Replace aphoristic framing with the underlying specific mechanism or claim. |
| **§4** | **Staged run-up** | *"Let's dive in"*, *"let's explore"*, *"here's what you need to know"*, *"without further ado"*, *"Honestly?"*, *"Look"*, *"Here's the thing"*, *"Real talk"*; vague *"the part"* (*"the hard part is"*, *"the part worth sharing"*) | Delete the windup and state the point directly. Replace *"the part"* with the named component (keep literal *"part"*, e.g., multipart upload). |
| **§5** | **Arguing with no one** | *"This isn't [mainly] about"*, *"I'm not saying"*, *"To be clear"*, *"Don't get me wrong"*, *"Some might say... but"*, *"A tempting/obvious approach would be"*, *"You might think... but"* | Cut unraised objections and strawman alternatives; keep real trade-offs a reader would weigh. |

---

## Group B — Rhythm by Rule

| # | Pattern | Scope / Cues | Fix |
| :--- | :--- | :--- | :--- |
| **§6** | **Forced triads** | Unnecessary groups of 3 (*"innovation, inspiration, and insights"*) or 3 parallel examples + moral | Use the exact count the meaning warrants; merge or cut redundant examples. |
| **§7** | **Repeated sentence openings** | Consecutive sentences starting with the same subject (*"She noted... She noted... She filed..."*) | Combine clauses or vary the opening unless repeating deliberately for rhetoric. |
| **§8** | **Dashes as universal connector** (*weak alone*) | Em dashes (`—`), en dashes (`–`), or spaced double hyphens (` -- `) chaining unrelated clauses | Replace with periods, commas, colons, or parentheses unless matching a user sample. Never touch code, CLI flags, paths, or URLs. |
| **§9** | **Stacked qualifiers** (*weak alone*) | *"to be fair"*, *"could potentially"*, *"might arguably"*, *"in some cases it may"*, *"this is an inference"* | Keep only hedges backed by source evidence, scope bounds, or safety notices. |
| **§10** | **Hyphenated pairs everywhere** (*weak alone*) | Compound modifiers kept hyphenated after nouns (*"the report is high-quality"*) | Keep hyphen before noun (*"high-quality report"*) and dictionary fixed forms (*"third-party"*); drop after noun (*"is high quality"*). |
| **§11** | **Passive voice / missing subjects** (*weak alone*) | Hidden actors (*"No configuration file needed. Results are preserved."*) | Prefer active voice when naming the actor clarifies responsibility or behavior. |

---

## Group C — Inflation & Borrowed Authority

- **§12 Overused AI Words (especially in clusters):** *actually, additionally, align with, bolstered, crucial, deep dive, delve, enduring, enhance, garner, gate/gated/gating* (figurative), *highlight* (verb), *interplay, intricate/intricacies, key* (adj.), *landscape* (abstract), *meticulous/meticulously, pivotal, quietly, robust* (figurative), *showcase, tapestry* (abstract), *testament, underscore* (verb), *valuable, vibrant*. Replace with plain words while preserving literal technical uses.

| # | Pattern | Watch For | Fix |
| :--- | :--- | :--- | :--- |
| **§13** | **Inflated significance** | *"stands as a testament"*, *"pivotal moment"*, *"enduring legacy"*, *"setting the stage for"*, *"Despite these challenges... continues to thrive"*, stock *"Future Outlook"* / *"exciting times ahead"* closers | Keep the concrete fact; delete unearned significance and stock closing paragraphs. |
| **§14** | **Vague connection** | *"associated with"*, *"in association with"*, *"connected/linked/tied to"* | Name the exact relationship (*founded, regulates, depends on*) if known. |
| **§15** | **Shallow `-ing` phrases** | Trailing participles (*highlighting, underscoring, emphasizing, ensuring, reflecting, symbolizing, fostering, encompassing, showcasing*) | Keep only when the cited source explicitly supports the causal or symbolic link. |
| **§16** | **Sales language** | *"rich"*, *"profound"*, *"exemplifies"*, *"commitment to"*, *"nestled"*, *"in the heart of"*, *"groundbreaking"*, *"renowned"*, *"breathtaking"*, *"stunning"* | State plainly what the subject is and does. |
| **§17** | **Borrowed authority** | Unnamed *"experts argue"*, *"industry reports"*, *"some critics"*; prestige-outlet name-dropping (*"cited in NYT, BBC, FT..."*); *"over N followers"* | Cite the real named source and specific claim, or cut the unsupported authority. |
| **§18** | **Avoiding `is` / `are` / `has`** | *"serves as"*, *"stands as"*, *"functions as"*, *"operates as"*, *"marks"*, *"represents a"*; *"boasts"*, *"features"*, *"offers"* | Replace padded verbs with plain *is*, *are*, or *has*. |

---

## Group D — Formatting by Rule

- **§19 Bold as Decoration:** Strip pointless inline bolding (`**OKRs**`) and convert empty `- **Label:** Sentence repeating label` lists into plain prose.
- **§20 Decorative Headings:** Use sentence case instead of Title Case; remove emojis (`🚀`, `💡`), decorative arrows (`→`), horizontal rules between every section, top headings duplicating the document title, and teaser titles — name what the section contains.
- **§21 Curly Quotation Marks** (*weak alone*): Normalize curly quotes (`“...”`) to straight quotes (`"..."`) unless the target style requires typographic quotes.

---

## Group E — Leftovers from Chat & Draft

- **§22 Chatbot Residue (Remove Outright):** Strip *"Great question!"*, *"Certainly!"*, *"Of course!"*, *"You're absolutely right"*, *"Here is a..."*, *"I hope this helps!"*, *"Would you like..."*, *"Let me know if..."* (preserve genuine human email salutations/sign-offs when writing an email).
- **§23 Knowledge-Limit Disclaimers & Guesses:** Remove cutoff hedges (*"as of [date]"*, *"while specific details are limited"*, *"maintains a low profile"*, *"likely grew up..."*). State plainly what the sources do not cover, or omit.
- **§24 Heading Repeated in First Sentence:** Delete a short opener immediately below a heading that restates the heading (`## Performance` -> `Speed matters.`).
- **§25 Writing About the Document** (*weak alone*): Cut self-referential filler (*"was added to replace..."*, *"compiled from..."*, *"the table below compares..."*) when the subject or layout speaks for itself; keep migration notes in changelogs and explicit captions/references in academic papers.

---

## Group F — Writing for the Wrong Reader

- **§26 Re-Explaining What the Reader Knows:** In thread, ticket, or PR replies where context is shared, do not recap the problem, diagnosis, and verification steps before burying the answer at the end. Lead with the decision, include only the missing fact or link needed to act, and link the full write-up separately.

---

## High-Survival Re-Check & Technical Overrides

- **5 Tells That Most Often Survive Pass 1:** **§1** (`Not X, but Y`), **§2** (one-line closers), **§6** (forced triads), **§8** (dashes), **§19** (bold labels).
- **Technical & Academic Overrides:** Preserve explicit figure/table cross-references (*"Table 1 compares..."*), justified passive voice in Methods/Experiments, literal technical terminology (*robust control*, *gating network*, *key-value cache*, *loss landscape*), and functional bold keys in dense hardware/API reference tables.
