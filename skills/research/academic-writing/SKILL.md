---
name: academic-writing
description: 'Conventions for academic writing in economics, political science, and public policy manuscripts. Use this skill whenever writing, editing, or reviewing prose in a .tex file, drafting sections of a paper (introduction, literature review, empirical strategy, results, conclusion), writing abstracts, or when the user asks for help improving academic writing. Also use when the user mentions "paper", "manuscript", "draft", "introduction", "lit review", "framing", "contribution", or journal-specific formatting.'
---

# Academic Writing Conventions

Standards for manuscript prose targeting economics, political science, and public policy journals. These apply to LaTeX documents in this folder.

## General Style

- **Concise over elaborate.** Cut every word that doesn't do work. "We exploit exogenous variation in X to identify the effect of Y on Z" beats "In this paper, we aim to contribute to the growing body of literature by exploiting exogenous variation in X in order to identify the causal effect of Y on Z."
- **Active voice by default.** "We estimate..." not "It is estimated that..." Passive is fine when the agent is genuinely irrelevant.
- **Present tense for established facts and methodology** ("Column 3 shows...", "The model predicts..."). **Past tense for describing what was done** ("We collected data from...", "The reform was implemented in 2010").
- **No filler phrases**: "It is worth noting that...", "It is important to emphasize that...", "Interestingly,...", "It goes without saying that..." — delete all of these.
- **One idea per paragraph.** Topic sentence first. Evidence/argument. Transition.
- **One sentence per line** in `.tex` files for clean version control diffs.

## Section-Specific Conventions

### Introduction (target: 3-5 pages)
The introduction should answer five questions in roughly this order:
1. **What's the question?** (1-2 sentences, immediately)
2. **Why does it matter?** (1 paragraph — policy relevance, intellectual gap, or both)
3. **What do you do?** (1-2 paragraphs — data, method, identification in plain language)
4. **What do you find?** (1-2 paragraphs — main results with magnitudes)
5. **What's the contribution?** (1-2 paragraphs — how this relates to and advances existing work)

Do NOT start with "Since the dawn of time..." or a broad historical sweep. Start with the specific question or a motivating fact.

The literature positioning in the intro should be surgical: 2-3 strands of literature, 2-4 key papers each, one sentence per paper explaining how yours differs. The full lit review (if the journal format has one) goes in a separate section.

### Empirical Strategy
- State the estimating equation in display math with equation number.
- Define every variable in the equation immediately after displaying it.
- State the identification assumption in plain language AND formally.
- Discuss the main threat(s) to identification and what you do about each.
- If using a natural experiment or policy change: describe the institutional context in enough detail that a reader unfamiliar with the setting can evaluate the design.

### Results
- Walk through tables in order. Don't make the reader guess which column you're discussing.
- Always report magnitudes in interpretable terms: "a one-standard-deviation increase in X is associated with a Y percent increase in Z, relative to the mean."
- Distinguish statistical significance from economic significance. A precisely estimated zero is a finding worth discussing.
- Subsections: Main results → Mechanisms → Heterogeneity → Robustness. Not all papers need all four, but this is the default structure.

### Conclusion (target: 1-1.5 pages)
- Summarize the finding in 2-3 sentences.
- State the policy implication (if any) carefully — don't overclaim.
- Acknowledge limitations honestly.
- Suggest 1-2 concrete directions for future work.
- Do NOT introduce new results or new arguments in the conclusion.

## LaTeX-Specific Formatting

- Use `\citet{}` for textual citations ("As shown by \citet{Autor2003}") and `\citep{}` for parenthetical citations ("(see \citep{Autor2003})"). Never hardcode citations.
- Tables: `booktabs` package. See the `make-table` command for formatting specifics.
- Figures: vector format (PDF) preferred over raster (PNG). If raster is necessary, minimum 300 DPI.
- Footnotes: use sparingly. If a footnote is longer than 3 lines, it probably belongs in the text or an appendix.
- Appendix: label tables as A1, A2... and figures as A1, A2... Use `\setcounter` or a package like `appendix`.
- Cross-references: always use `\ref{}` and `\eqref{}`, never hardcode numbers.

## Common Phrases to Avoid

| Instead of | Write |
|---|---|
| "This paper contributes to the literature on..." | "We show that..." or "We provide evidence that..." |
| "To the best of our knowledge, this is the first paper to..." | "We are the first to..." (if true) or just state what you do |
| "The results are robust to..." | "Table X shows the result holds under..." |
| "Interestingly, we find that..." | Just state the finding |
| "We utilize..." | "We use..." |
| "In order to..." | "To..." |
| "It is important to note that..." | Just state the thing |
| "A vast body of literature has..." | Name the specific papers |

## Bilingual Notes

Some projects are written in Spanish. When writing in Spanish:
- Academic Spanish tends to be more formal than English academic writing. This is fine — don't force English-style brevity if it sounds unnatural.
- Use consistent terminology throughout. Pick one translation for technical terms (e.g., decide between "efectos fijos" and "efectos constantes" and stick with it).
- For journals like El Trimestre Economico, Politica y Gobierno, or Latin American Research Review, check their style guide for citation format (some use APA, some use Chicago).
