# Presentation Patterns

Deliverables vary by audience. The domain model defines what to communicate;
this reference defines how.

## Audience Matrix

| Audience | Cares About | Format | Tool | Frequency |
|---|---|---|---|---|
| Executive/Board | KPIs, trends, decisions, ROI | Slides, 1-pagers | PPTX or Beamer | Monthly/Quarterly |
| Technical team | Methods, reproducibility, code | Notebooks, reports | Org-mode + Jupyter | Per analysis |
| Operations | Real-time metrics, alerts, actions | Dashboards | Streamlit/Panel | Daily/Hourly |
| Partner/Client | System understanding, data requirements | Domain spec | Org-mode PDF | At kickoff |
| Regulator/Auditor | Governance, fairness, methodology | Formal reports | LaTeX/DOCX | Per audit |

## Executive Deliverables

### Slide deck structure (PPTX or Beamer)

1. **Context slide**: what system, what problem, what data
2. **Key findings** (3 max): one slide each, single KPI with trend
3. **So what**: what should change based on these findings
4. **How**: recommendation with cost/benefit
5. **Appendix**: methodology, caveats (they won't read this, but it protects you)

### One-pager structure (DOCX or org → PDF)

```
[TITLE: Action-oriented, not descriptive]
[1 paragraph: situation + key finding]
[1 chart: the most important visual]
[2-3 bullet points: recommended actions]
[1 line: methodology note + contact]
```

### KPI design

Good KPIs for executives:
- Have a clear direction (higher is better / lower is better)
- Have a baseline and a target
- Are comparable over time (same definition month to month)
- Connect to a decision they can make

## Technical Deliverables

### Org-mode notebook structure

```org
#+TITLE: [Analysis Name]
#+PROPERTY: header-args:python :session *analysis*
#+PROPERTY: header-args:sql :engine postgresql

* Objective
  [What question are we answering?]

* Data
  [What data, what time range, what filters]
  #+begin_src sql
  select count(*) from clean.containers where ...
  #+end_src

* Methodology
  [What approach, why, assumptions]

* Results
  [Findings with inline code blocks producing tables/charts]

* Discussion
  [Interpretation, limitations, next steps]

* Reproducibility
  [Environment, random seeds, data versions]
```

### Jupyter notebook structure

Same sections as org-mode, but:
- Use nbformat cells with clear markdown headers
- Pin library versions in first cell
- Include `random_state` everywhere
- Save to `.py` via jupytext for version control

## Operational Dashboards

### Streamlit app structure

```python
# dashboard.py
import streamlit as st
import psycopg
import plotly.express as px

st.set_page_config(page_title="[System] Operations", layout="wide")

# Sidebar: filters
date_range = st.sidebar.date_input("Date range", ...)
entity_filter = st.sidebar.multiselect("Entity type", ...)

# Main: KPI cards row
col1, col2, col3 = st.columns(3)
col1.metric("KPI 1", value, delta)
col2.metric("KPI 2", value, delta)
col3.metric("KPI 3", value, delta)

# Charts
st.plotly_chart(fig1)  # Time series of primary KPI
st.plotly_chart(fig2)  # Distribution of key quantity
st.plotly_chart(fig3)  # Map (if spatial)

# Detail table
st.dataframe(detail_df)
```

### Dashboard KPI patterns from domain model

| Domain Model Element | Dashboard Panel |
|---|---|
| Entity counts by state | State breakdown bar/pie chart |
| Event rates over time | Time series line chart |
| Expected distribution | Histogram + fitted distribution overlay |
| Temporal patterns | Heatmap (hour × day_of_week) |
| Causal relationship | Scatter plot with regression |
| Spatial reference entities | Map with PostGIS geometries |
| Objectives / KPIs | Metric cards with delta |
| Constraints | Gauge charts (% of capacity) |

## Multi-format generation

From a single domain model, generate all formats:

```bash
# Executive slides
python3 generate_slides.py --domain domain_model.org --audience executive --format pptx

# Technical report
emacs --batch -l org domain_model.org --funcall org-latex-export-to-pdf

# Dashboard scaffold
python3 generate_dashboard.py --domain domain_model.org --output dashboard.py

# Partner brief
python3 generate_brief.py --domain domain_model.org --format docx
```

The generation scripts read the structured org-mode file and extract the
relevant sections for each audience.
