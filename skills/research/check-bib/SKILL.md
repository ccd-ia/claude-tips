---
name: check-bib
description: 'Audit a BibTeX file for duplicate keys, missing fields, author name inconsistencies, journal name format mismatches, year plausibility, unused entries, and encoding issues. Invoke with /check-bib [path].'
---

Check the BibTeX file at: $ARGUMENTS

Perform these checks:
1. **Duplicate keys**: flag any entries with the same key
2. **Missing fields**: for each entry type (article, book, inproceedings, etc.), verify required fields are present
3. **Consistency**: are author names formatted consistently (First Last vs Last, First)?
4. **Journal names**: flag any that look like abbreviations mixed with full names
5. **Year plausibility**: flag anything before 1900 or after the current year
6. **Unused entries**: if a .tex file is available in the same directory, cross-reference `\cite{}` commands against .bib keys and list orphaned entries
7. **Encoding issues**: flag any broken characters (common with accented names from Spanish/Portuguese/French sources)

Output a summary of issues found, sorted by severity.
