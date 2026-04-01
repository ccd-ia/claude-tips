---
name: review-pipeline
description: 'Review a data/analysis pipeline for reproducibility, data leakage, sample construction, merge diagnostics, missing data handling, hardcoded values, and output determinism. Invoke with /review-pipeline [path].'
---

Review the data pipeline / analysis code at: $ARGUMENTS

Check for:
1. **Reproducibility**: Can someone else run this end-to-end? Are paths relative? Are dependencies documented?
2. **Data leakage**: In ML pipelines, is preprocessing fit on training data only? Are features computed before/after the split correctly?
3. **Sample construction**: Are drops/filters documented? How many observations are lost at each step?
4. **Merges/joins**: Are merge diagnostics checked (1:1, m:1, unmatched)?
5. **Missing data handling**: How are NAs treated? Is it explicit or silent?
6. **Hardcoded values**: Magic numbers that should be constants or parameters
7. **Variable construction**: Do variable definitions match what the paper claims?
8. **Output determinism**: Are random seeds set? Will this produce identical results on rerun?

Produce a structured report. If you find code that silently drops observations, flag it as critical.
