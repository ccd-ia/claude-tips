---
name: pg-post-model
description: >
  Deep single-model diagnostics for Triage/DSSG ML pipelines AFTER model
  selection. Use this skill when a specific model has been chosen (via
  ml-evaluate) and the user wants to understand its behavior in depth —
  error trees (decision tree on FP/FN), near-miss analysis, calibration
  diagrams, score distributions, Jaccard similarity between model lists,
  prototype entity identification, and temporal stability of a fixed model.
  Triggers on "error tree", "near-miss analysis", "calibration diagram",
  "score distribution", "Jaccard similarity", "prototype entities",
  "false positive analysis", "false negative analysis", "diagnose this model",
  "post-modelado profundo", "análisis de error profundo", "why does the model
  fail", "characterize errors", "threshold robustness", "near-miss zone".
  Do NOT use for model selection, audition, bias audit, or Rayid curves —
  those belong to ml-evaluate. Do NOT use for pipeline building (ml-implement)
  or problem formalization (ml-formalization).
user-invocable: true
effort: high
---

# pg-post-model

Deep single-model diagnostic suite for Triage/DSSG ML pipelines.
Assumes a PostgreSQL-first workflow with Triage's schema conventions.

**Relationship to ml-evaluate**: ml-evaluate selects the model (audition,
bias audit, Rayid curves, crosstabs across model groups). pg-post-model
diagnoses the *selected* model deeply (error trees, near-miss, calibration,
score distributions, prototype identification).

## When to use

After `ml-evaluate` has selected a model and the user wants to understand
its behavior, diagnose errors, assess threshold robustness, and decide
what to change in the data product or model.

## Prerequisites

- Triage predictions in `results.predictions` (entity_id, as_of_date, score,
  label_value, rank_abs, rank_pct, model_id)
- Feature matrices accessible (typically `features.{feature_group}`)
- Python with scikit-learn, matplotlib, scipy available

## Workflow

The skill runs a fixed diagnostic battery given three parameters:
- `model_id`: which model to diagnose
- `as_of_date`: which temporal split (or 'all' for aggregated)
- `threshold_k`: top-k percent defining the intervention capacity

### Step 1: Read the SQL templates

Read `references/sql_templates.md` for all parameterized queries. These are the
core diagnostic computations — run them against the Triage database.

### Step 2: Read the Python scripts

Read `scripts/` for:
- `error_tree.py` — trains shallow decision tree on TP/FP/FN/TN labels,
  extracts human-readable rules
- `visualizations.py` — generates all diagnostic plots
- `report_generator.py` — assembles org-mode report from SQL results + plots

### Step 3: Run the diagnostic battery

Execute in this order:
1. **Cross-tabs** (SQL) → razones + p-values per feature
2. **Precision-Recall-k curve** (SQL + Python viz)
3. **Score distributions** (SQL + Python viz)
4. **Calibration** (SQL + Python viz)
5. **Jaccard between models** (SQL, if comparing multiple model_ids)
6. **Error tree** (SQL extract → Python tree)
7. **Near-miss analysis** (SQL)
8. **Prototype identification** (SQL + Python)
9. **Temporal stability** (SQL + Python viz, if multiple as_of_dates)

### Step 4: Assemble report

Run `report_generator.py` to produce an org-mode file with:
- Summary table of cross-tab razones (sorted by magnitude)
- Precision-recall-k curve with vertical line at operational k
- Score distribution histograms (positives vs negatives)
- Calibration reliability diagram
- Error tree rules as structured text
- Near-miss characterization
- Prototype entities (most typical TP, FP, FN, TN)
- Temporal stability plot (if applicable)
- Action items section (pre-populated from error tree findings)

### Step 5: Interpret and recommend

Based on the diagnostic results, generate actionable recommendations in three
categories:
- **Data product changes**: feature engineering, label refinement, cohorte changes
- **Model changes**: algorithm selection, hyperparameters, interaction features
- **Operational decisions**: threshold selection, program dimensioning, subpopulation handling

## Completion Checklist

- [ ] All 9 diagnostic items from Step 3 executed (or documented why skipped)
- [ ] Org-mode report generated with all sections populated
- [ ] All visualizations saved as PNG with proper org image attributes
- [ ] Cross-tab razones sorted by magnitude in summary table
- [ ] Error tree rules rendered as structured text
- [ ] Prototype entities include entity_id and key features for inspection
- [ ] Action items populated from error tree and near-miss findings
- [ ] Report saved as `docs/{model_id}-post-model-diagnostic.org`

## Integration with Other Skills

| Related Skill | Relationship |
|---|---|
| `ml-evaluate` | **Upstream** — selects the model. pg-post-model diagnoses the selected model. |
| `ml-formalization` | **Upstream** — defines entity, events, labels, cohorts. |
| `ml-implement` | **Upstream** — builds the pipeline. pg-post-model queries its output tables. |
| `org-export` | **Downstream** — exports the diagnostic report to PDF. |
| `explorable` | **Downstream** — can convert diagnostic findings into interactive document. |

## Conventions

- All SQL uses CTEs, window functions, `ntile()`. No temp tables.
- Python is type-hinted, uses pathlib, logging. No pandas — use psycopg2 + native.
- Visualizations use matplotlib with a clean style (no gridlines, muted palette).
- Output is .org, not .html or .ipynb.
- Feature names follow Triage conventions: `{feature_group}_{feature_name}_{aggregation}_{time_window}`.

## File reference

| File | Purpose | When to read |
|---|---|---|
| `references/sql_templates.md` | All SQL queries | Always — this is the core |
| `references/interpretation_guide.md` | How to read each diagnostic | When assembling recommendations |
| `scripts/error_tree.py` | Decision tree on errors | Step 3, item 6 |
| `scripts/visualizations.py` | All plots | Step 3, items 2-5, 8-9 |
| `scripts/report_generator.py` | Org-mode assembly | Step 4 |
| `assets/report_template.org` | Org-mode skeleton | Step 4 |

## Critical Reminders

1. **Read SQL templates first** — `references/sql_templates.md` contains all parameterized queries. Never write SQL from scratch.
2. **No pandas** — use psycopg2 + native Python. Keep the dependency footprint minimal.
3. **Output is .org** — not .html, not .ipynb. Follow the user's org-mode conventions.
4. **All SQL uses CTEs** — no temp tables, no materialized views.
5. **Report file** — save as `docs/{model_id}-post-model-diagnostic.org`.
