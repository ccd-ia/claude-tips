---
name: org-notebook
description: Create and edit org-mode literate programming documents with org-babel for Python. Use when (1) creating computational notebooks in org-mode, (2) setting up org-babel source blocks with sessions, (3) configuring tangle/weave for reproducible research, (4) exporting to LaTeX, reveal.js, or HTML. Triggers on "org notebook", "org-babel", "literate programming", "tangle", "create org document".
effort: medium
---

# Org-mode Notebook Workflow

## Document Structure

```org
#+TITLE: [Title]
#+AUTHOR: Adolfo De Unánue
#+DATE: [Date]
#+KEYWORDS: [topic1, topic2, topic3]
#+LANGUAGE: es
#+THEME: navy-gold
#+OPTIONS: toc:1 tags:nil ^:nil ':t H:4 prop:nil todo:nil email:t num:3
#+OPTIONS: eval:never-export
#+PROPERTY: header-args:python :session *py-[project]* :results output :exports results :eval never-export
#+STARTUP: fold

* Introduction
[Problem context, motivation]

* Mathematical Formulation
[LaTeX blocks with formalization]

* Implementation
** Data Loading
#+NAME: load-data
#+BEGIN_SRC python
import pandas as pd
# ...
#+END_SRC

** Model Definition
#+NAME: model
#+BEGIN_SRC python :noweb yes
<<load-data>>
# model code
#+END_SRC

* Results
** Computational Results
#+NAME: summary-results
#+BEGIN_SRC python :results table
# return DataFrame for org table
#+END_SRC

#+latex: \rowcolors[]{1}{}{gray!10}
#+attr_latex: :placement [H]
#+attr_latex: :environment tabular :font \small :center t :booktabs t :rmlines t :align L{0.40\textwidth}|L{0.40\textwidth}
#+caption: Summary of computational results
#+name: tbl:summary-results
#+RESULTS: summary-results

** Visualization
#+NAME: plot-results
#+BEGIN_SRC python :results file :file images/results.png
plt.savefig('images/results.png')
return 'images/results.png'
#+END_SRC

#+attr_latex: :width 0.38\textwidth :placement [H] :float nil
#+attr_org: :width 800
#+attr_html: :width 600px
#+caption: Results visualization
#+name: fig:results
#+RESULTS: plot-results

* Discussion
[Analysis, political implications]
```

## Source Block Headers

### Essential Headers
- `:session *py-projectname*` — persistent Python session
- `:results output` or `:results value` — what to capture
- `:exports results` — default (global PROPERTY); override with `:exports both` or `:exports code` per-block
- `:tangle src/module.py` — extract to file
- Every block **must** have a `#+NAME:` line above it

### Common Patterns
```org
# Silent execution (no output in doc)
#+NAME: setup
#+BEGIN_SRC python :results silent
setup_code()
#+END_SRC

# Table output with full attributes
#+NAME: data-summary
#+BEGIN_SRC python :results table :colnames yes
return df.to_records(index=False).tolist()
#+END_SRC

#+latex: \rowcolors[]{1}{}{gray!10}
#+attr_latex: :placement [H]
#+attr_latex: :environment tabular :font \small :center t :booktabs t :rmlines t :align L{0.40\textwidth}|L{0.40\textwidth}
#+caption: Data summary
#+name: tbl:data-summary
#+RESULTS: data-summary

# Figure output with full attributes
#+NAME: main-plot
#+BEGIN_SRC python :results file :file images/plot.png
plt.savefig('images/plot.png')
return 'images/plot.png'
#+END_SRC

#+attr_latex: :width 0.38\textwidth :placement [H] :float nil
#+attr_org: :width 800
#+attr_html: :width 600px
#+caption: Main analysis plot
#+name: fig:main-plot
#+RESULTS: main-plot

# Named block for noweb reference
#+NAME: utility-function
#+BEGIN_SRC python
def compute_cost(x):
    return sum(c[i,j] * x[i,j] for i,j in arcs)
#+END_SRC

# Using noweb reference
#+NAME: compute-result
#+BEGIN_SRC python :noweb yes
<<utility-function>>
result = compute_cost(solution)
#+END_SRC
```

## Export Configurations

### LaTeX (Papers)
```org
#+LATEX_CLASS: article
#+LATEX_HEADER: \usepackage{amsmath,amssymb}
#+LATEX_HEADER: \usepackage{algorithm2e}
```

### Reveal.js (Presentations)
```org
#+REVEAL_ROOT: https://cdn.jsdelivr.net/npm/reveal.js
#+REVEAL_THEME: simple
#+OPTIONS: reveal_single_file:t
```

### HTML
```org
#+HTML_HEAD: <link rel="stylesheet" type="text/css" href="style.css"/>
#+OPTIONS: html-style:nil
```

## Tangling Strategy

```org
# Tangle all Python to single module
#+PROPERTY: header-args:python :tangle src/main.py

# Tangle specific blocks differently
#+BEGIN_SRC python :tangle src/utils.py
# utility functions
#+END_SRC

#+BEGIN_SRC python :tangle src/models.py
# model definitions
#+END_SRC

# Don't tangle exploratory code
#+BEGIN_SRC python :tangle no
# scratch work
#+END_SRC
```

## Template Location

See `assets/notebook-template.org` for complete starter template.
