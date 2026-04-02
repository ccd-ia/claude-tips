---
name: make-table
description: 'Generate a publication-ready LaTeX regression table with booktabs, significance stars, and proper formatting. Invoke with /make-table [path].'
---

Read the regression output or data in: $ARGUMENTS

Produce a publication-ready LaTeX table using `booktabs`. Requirements:
- Use `\toprule`, `\midrule`, `\bottomrule`. No vertical lines.
- Significance stars with a footnote: `* p<0.10, ** p<0.05, *** p<0.01`
- Standard errors in parentheses below coefficients
- Align numbers on decimal point (use `S` column from `siunitx` if appropriate)
- Include N, R-squared, and any relevant fit statistics at the bottom
- Panel labels if multiple panels
- Descriptive column headers (not "(1)", "(2)" alone — add a brief label)
- The table should be wrapped in a `table` float with `\caption{}` and `\label{tab:}`
- If the source is an R/Stata/Python output file, parse it. If it's raw numbers, format them.

Output a complete, compilable LaTeX snippet.
