---
name: lit-search
description: 'Search for academic literature on a given topic. Prioritizes top field journals and recent working papers. Invoke with /lit-search [topic].'
---

Search for academic literature relevant to: $ARGUMENTS

For each paper found:
1. Full citation (authors, year, title, journal)
2. One-sentence summary of the finding
3. Relevance to the user's topic

Prioritize:
- Top field journals (AER, QJE, JPE, Econometrica, ReStud, APSR, AJPS, JOP for polisci)
- NBER/IZA working papers if no published version exists
- Recent work (last 5 years) unless the user specifies otherwise

IMPORTANT: Only cite papers you are confident exist. If uncertain, flag it explicitly as "verify this citation". Never fabricate author names, titles, or journal placements.

After listing papers, briefly note any gaps: "I could not find work on [X specific aspect] — this may be a contribution opportunity or I may be missing relevant literature."
