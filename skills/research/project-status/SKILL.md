---
name: project-status
description: 'Quick dashboard of a research project directory: files, paper status, code, data, outputs, TODOs, and git status. Invoke with /project-status.'
---

Scan the current project directory and give me a concise status report:

1. **Files**: What types of files are here? (.tex, .py, .R, .do, .bib, data files)
2. **Paper status**: If there are .tex files, what sections exist? Is there an abstract? How many pages/words roughly?
3. **Code status**: List scripts and briefly describe what each does (based on filename and first few lines/comments)
4. **Data**: What datasets are present? Approximate sizes?
5. **Outputs**: What tables/figures have been generated? When were they last modified?
6. **TODOs**: Grep for TODO, FIXME, HACK, XXX across all code and tex files
7. **Git status**: If this is a git repo, what's the last commit and are there uncommitted changes?

Keep it brief. This is a dashboard, not a deep dive.
