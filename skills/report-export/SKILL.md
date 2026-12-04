---
name: report-export
description: >
  Export org-mode files to corporate white papers / consultancy reports using the
  corporate-report LaTeX class (XeLaTeX, section dividers, special environments).
  Use this skill whenever the user wants a professional report, white paper,
  executive summary, consultancy deliverable, or polished document as PDF. Also
  triggers on "make a report", "export as report", "corporate PDF", "white paper",
  "executive summary PDF", "client deliverable", "consultancy report",
  "professional document". Auto-injects required headers (LATEX_CLASS,
  LATEX_COMPILER, OPTIONS) and generates justfile recipes. Do NOT trigger for
  slides, beamer presentations, or lecture materials (use org-export), or for
  academic papers.
user-invocable: true
effort: medium
---

# Report Export Skill

Export `.org` files to professional corporate reports / white papers using the `corporate-report` LaTeX class via `emacs --batch`.

## Prerequisites

- `corporate-report.cls` installed at `~/.local/share/texmf/tex/latex/corporate-report/`
- Run `texhash ~/.local/share/texmf` after installing the class file

## Auto-inject Headers

Before exporting, check for required headers and inject them if missing. Corporate reports do NOT use `export.setup` (that's for teaching materials).

```bash
FILE="path/to/file.org"

# Inject #+LATEX_CLASS: if absent
grep -q '#+LATEX_CLASS:' "$FILE" || sed -i '1i#+LATEX_CLASS: corporate-report' "$FILE"

# Inject #+LATEX_COMPILER: if absent
grep -q '#+LATEX_COMPILER:' "$FILE" || sed -i '/#+LATEX_CLASS:/a#+LATEX_COMPILER: xelatex' "$FILE"

# Inject #+OPTIONS: if absent
grep -q '#+OPTIONS:' "$FILE" || sed -i '/#+LATEX_COMPILER:/a#+OPTIONS: toc:nil num:2 H:3' "$FILE"
```

**Important**: Do NOT inject `#+SETUPFILE:` — corporate reports use a standalone class, not the teaching `export.setup`.

## Export Command

```bash
emacs --batch -l ~/.config/emacs/early-init.el -l ~/.config/emacs/init.el \
  --eval "(progn
    (find-file \"$(realpath "$FILE")\")
    (nanounanue/org-export--file-corporate-report))" 2>&1
```

The function auto-renames the PDF based on `#+TITLE:` with a `-report` suffix.

## Available Environments

Use these org-mode LaTeX blocks for special formatting:

### Prediction Box
```org
#+begin_prediction
Key prediction or forecast content here.
#+end_prediction
```

### Case Study
```org
#+begin_casestudy
Real-world example or case analysis.
#+end_casestudy
```

### Key Insight
```org
#+begin_keyinsight
Critical insight or finding to highlight.
#+end_keyinsight
```

### Highlight Box
```org
#+begin_highlight
Important information to emphasize.
#+end_highlight
```

### Quote Box
```org
#+begin_quotebox
Notable quote or statement.
#+end_quotebox
```

## Section Dividers

Full-width colored divider pages between major sections:

```org
#+LATEX: \sectiondivider[crTerracotta]{Section Title}
#+LATEX: \sectiondivider[crOlive]{Foundation Trends}
#+LATEX: \sectiondivider[crBlue]{Capability Analysis}
#+LATEX: \sectiondivider[crLavender]{Impact Assessment}
#+LATEX: \sectiondivider[crPink]{Priorities & Recommendations}
```

| Color | Name | Usage |
|-------|------|-------|
| Terracotta | `crTerracotta` | Default, warm accent |
| Olive | `crOlive` | Foundation / data sections |
| Blue | `crBlue` | Analysis / technical sections |
| Lavender | `crLavender` | Impact / assessment sections |
| Pink | `crPink` | Recommendations / priorities |

## Headline Mapping

| Org Level | LaTeX | Rendered As |
|-----------|-------|-------------|
| `*` | `\chapter` | Chapter title |
| `**` | `\section` | Section heading |
| `***` | `\subsection` | Subsection |
| `****` | `\subsubsection` | Sub-subsection |

## Generate Justfile Recipe

After a successful export, delegate to the shared generator from the
`org-export` skill — both skills use a single code path so recipe
templates and the mandatory `just`-skill rules (first recipe is `default`,
every recipe carries a doc comment) are kept in one place. The verifier
lives at `~/.dotfiles/scripts/check-justfiles.sh`.

```bash
PROJECT_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
bash ~/.claude/skills/org-export/scripts/generate-justfile.sh "$PROJECT_ROOT" report
```

The `report` profile emits two recipes (plus the mandatory `default`):

- `export-report FILE` — runs `nanounanue/org-export--file-corporate-report` via `emacs --batch`
- `clean` — calls `nanounanue/cleanup-pdf-notes` to remove LaTeX auxiliary files (`.aux`, `.log`, `.fls`, `.toc`, `.nav`, `.out`, `.fdb_latexmk`, etc.) recursively. Never touches `.tex` or `.pdf`; skips `.git`, venvs, and `output/`.

Idempotent — skips recipes that already exist; prepends `default` if missing.

**Preferred export path:** once the justfile is in place, prefer `just export-report path/to/file.org` over a direct `emacs --batch` invocation (per the global tooling rule).

## Example Org File

```org
#+TITLE: AI Capability Assessment 2026
#+SUBTITLE: Annual Technology Review
#+AUTHOR: Consultancy Name
#+LATEX_CLASS: corporate-report
#+LATEX_COMPILER: xelatex
#+OPTIONS: toc:nil num:2 H:3

#+LATEX: \sectiondivider[crOlive]{Foundation Models}

* Foundation Model Landscape

** Current State

#+begin_keyinsight
Foundation model capabilities doubled in 2025.
#+end_keyinsight

** Market Analysis

#+begin_casestudy
Case: Enterprise adoption of multimodal AI...
#+end_casestudy

#+LATEX: \sectiondivider[crBlue]{Recommendations}

* Strategic Recommendations

#+begin_prediction
By 2027, 80% of enterprises will use AI agents.
#+end_prediction
```
