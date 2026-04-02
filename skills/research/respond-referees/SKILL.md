---
name: respond-referees
description: 'Read referee reports and draft structured responses: classify each comment, draft professional replies, point to manuscript changes, and output a LaTeX response letter. Invoke with /respond-referees [path].'
---

Read the referee report(s) at: $ARGUMENTS

For each referee comment:
1. Quote or summarize the comment
2. Classify it: (a) easy fix, (b) substantive but addressable, (c) requires new analysis, (d) fundamental disagreement
3. Draft a response. Use the standard format:
   - Restate the concern (briefly)
   - Explain what was done to address it
   - Point to specific changes in the manuscript (page, section, table)
4. If the comment requires new analysis you haven't done yet, outline exactly what needs to be run and where in the code it would go.

Tone:
- Professional, respectful, but not obsequious
- Never say "the referee is right" when they're wrong — instead: "We appreciate the comment. We believe [X] because [evidence]. We have added [clarification] to the text."
- Group related comments when possible
- Flag any comment that contradicts another referee's comment

Output in LaTeX format ready for a response letter (using itemize or description environments).
