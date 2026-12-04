---
name: eda
description: >
  Ontology-aware EDA for an ML problem, as an org-mode report with plots,
  BEFORE modeling: distributions, missingness, and the temporal profile of
  each entity, event type, outcome, label and base rate. Triggers on "EDA",
  "exploratory data analysis", "explore the data", "data exploration", "base
  rate over time", "label over time", "outcome over time", "is the label
  stable", "entity/event profile", "plot the cohort", "look at the data before
  modeling", "distribution of the label", "data audit before training". Runs
  after pg-domain-model / ml-formalization / pg-ml-pipeline have defined
  entities and labels and the data is in clean.*/ontology.* tables, before
  ml-implement. Raw-table SQL profiling is pg-data-discovery. Not for
  post-model diagnostics (pg-post-model) or model selection (ml-evaluate).
user-invocable: true
effort: high
---

# EDA — entity / event / outcome / label exploration

Produce the exploratory profile of an ML problem *before* training: an org-mode
report of how the **entities**, **events**, **outcome**, **label**, and **base
rate** behave — and especially how they move **over time**. This is the
DSSG-style "look hard at the data" step that catches the silent killers (regime
change, label drift, leakage, a base rate that wanders) while they are still
cheap to fix.

The spine of the report is temporal: almost every chart is *something* plotted
across `as_of_date` / period. A static histogram hides the cohort drift that a
time series exposes.

## Where this sits

| Skill | Scope | Output |
|---|---|---|
| `pg-data-discovery` | **Raw → clean** SQL profiling (null rates, type detection, table-level temporal stability), *pre-ontology* | logbook, query results — no plots |
| **`eda` (this)** | **Ontology-aware** entity/event/outcome/label/base-rate exploration with **plots**, post-cohort/label | org report + matplotlib plots |
| `ml-evaluate` | **Post-model** metrics, audition, bias | evaluation report |
| `pg-post-model` | **Post-selection** single-model deep dive | diagnostic report |

`eda` runs after `ml-formalization` (which defines entity, event, label, cohort,
baselines) and after `pg-ml-pipeline` has authored the cohort/label config
blocks. Note the materialization seam: `pg-ml-pipeline` authors config, it does
NOT run anything — `triage.cohorts` / `triage.labels` only materialize when
`triage run` executes (cohort→labels→matrix→model is one pipeline). So the
label/base-rate sections of this report read `triage.*` **after a first
(small-grid, throwaway) `triage run`**; the entity/event sections need only
`ontology.*` and run before any training. Profiling that first run's cohort and
labels BEFORE trusting a real grid is exactly the point of this gate.

## Prerequisites

- Entities + events in `ontology.entities` / `ontology.events` (or the project's
  `clean.*` equivalents), with an entity key and an event timestamp.
- Cohort + labels materialized in triage-pg's `triage.*` schema
  (`triage.cohorts` keyed by `(cohort_hash, entity_id, as_of_date)`;
  `triage.labels` keyed by `(label_hash, entity_id, as_of_date, label_timespan)`
  with the realized target in `outcome`). Substrate-agnostic: any project whose
  cohort/label tables follow the same `(entity_id, as_of_date)` grain works.
- The prediction times (`as_of_date`) — read from `triage.cohorts` /
  `triage.labels`; there is no separate `as_of_dates` table in triage-pg (the
  as-of dates are the distinct `as_of_date` values in those tables).
- The `ml-formalization` document — for the **Prior** and **Common-Sense**
  baselines and the label definition (window, horizon).
- Python with pandas, matplotlib, sqlalchemy. Plots → `plots/`. Output is `.org`,
  house headers + `#+THEME`, figures with the standard `#+attr_latex`/`#+caption`/
  `#+name` block (see the global org conventions).

## Read the outcome vs label distinction first

These are different things and the report must not conflate them:

- **Outcome** = the *realized result of an action already taken*. "The inspection
  on 2024-03-02 found violations." It is **observed / past**. Plotting the outcome
  rate over time tells you how the world actually behaved.
- **Label** = the *forward-looking prediction target*. "If this entity is
  inspected in the next 3 months, the inspection will find violations." It is
  **future-relative to the as-of date** and only known once the **label window
  has fully elapsed**.

**Leakage guard:** the label at `as_of_date` may only use information available
**at or before** `as_of_date`; its *value* is determined by events strictly
**after** `as_of_date` within the label window. The most recent as-of dates have
**immature labels** (window not yet elapsed) — exclude or shade them in every
label-over-time chart, or you will report a base rate that collapses at the right
edge purely as an artifact.

## The report spine

Each section: a query (see `references/sql_templates.md`), a plot, and what to
read off it. Generate in order.

### 1. Entities over time
- **Count over time** — distinct active entities per period. *Watch for:* cohort
  growth/shrinkage, sudden steps (a data-source change, not reality).
- **Type / category mix over time** — share of each entity category per period
  (stacked area / 100%-stacked). *Watch for:* composition shift that makes old
  data unrepresentative.
- **Behavior over time** — a few activity signals per entity averaged across the
  cohort (events per entity, recency), to characterize how the *typical* entity
  acts and whether that drifts.

### 2. Events over time
- **Volume per event type over time** — counts per type per period. *Watch for:*
  collection gaps (zeros), regime changes, seasonality.
- **Event-type mix over time** — each type's share per period. A shifting mix
  often means the label definition is built on unstable ground.

### 3. Outcome over time
- **Outcome rate over time** — among actions taken (e.g., inspections), the
  fraction with the result of interest (e.g., found violations), per period.
  Observed/past. *Watch for:* policy changes in *who gets actioned* that change
  the realized rate without the underlying risk changing.

### 4. Label over time
- **Label prevalence over time** — fraction `label = 1` per `as_of_date` over the
  cohort. Forward-looking. **Shade/drop immature-label dates at the right edge.**
- **Outcome vs label overlay** — plot the outcome rate (§3) and the label
  prevalence (§4) together and explain the gap: the label conditions on a
  *future window* and the *eligible cohort*, the outcome conditions on *actions
  actually taken*. Divergence is expected and informative — if they're identical,
  suspect the label is just the past outcome (leakage).

### 5. Baseline & base rate over time
- **Base rate over time** — the `label = 1` fraction (same series as §4) framed as
  *the number every model must beat*. A wandering base rate means a single
  threshold won't hold across time.
- **Baselines over time** — the **Prior** (predict the base rate for everyone) and
  the **Common-Sense** baseline from the formalization (e.g., "rank by last
  outcome" / "always pick the longest-overdue"), evaluated per period. These are
  the reference lines `ml-evaluate` will compare the model against — compute them
  here so the team sees the bar before training.

### 6. Support EDA (standard, not the spine)
- **Missingness heatmap** — % missing per feature/column; NULLs are signal, do not
  impute here.
- **Distributions** — histograms / violins for key numeric features; flag
  degenerate or heavy-tailed columns.
- **Correlations** — clustered correlation heatmap to spot redundant features and
  obvious target leakage (a feature near-perfectly correlated with the label).

## Output

A single org-mode EDA report (house headers, `#+THEME`, `#+OPTIONS`), plots in
`plots/`, SQL + Python in named babel blocks (`:exports both` where the query is
worth showing). Suggested skeleton:

```
eda-report.org
├── Entities over time (count / type-mix / behavior)
├── Events over time (volume / type-mix)
├── Outcome over time
├── Label over time (+ outcome-vs-label overlay)
├── Baseline & base rate over time
├── Missingness / distributions / correlations
└── Findings → feed ml-formalization (temporal CV, label maturity, drift)
```

The **Findings** section is the payload: it tells `ml-formalization` where to cut
temporal splits (regime changes), how long to hold out for label maturity, which
features look leaky, and whether the base rate is stable enough for a fixed
threshold.

## Orchestration posture

Same as `ml-evaluate`: the report is producible as a **Dagster asset** /
**Snakemake rule** depending on the cohort/label tables — a reproducible,
versioned artifact, not a one-off notebook. While you are *interactively
exploring*, an `.org`/notebook session is exempt (per the orchestration
standard's exemptions); the moment it's re-run, promote it to an asset.

## Anti-patterns

- ❌ Reporting label base rate including immature-label as-of dates → a fake
  collapse at the right edge. Always shade/drop them.
- ❌ Conflating outcome and label → leakage hidden in plain sight.
- ❌ Static-only charts → the temporal drift that kills the model is invisible.
- ❌ Imputing NULLs during EDA → destroys the "no activity" signal.
- ❌ Re-deriving cohorts/labels here → that's `pg-ml-pipeline`; this skill reads
  them.
- ❌ Treating a feature perfectly correlated with the label as "great signal" →
  it's usually leakage; investigate before celebrating.

## HTML report twin (`--html`, optional)

The org report above is the primary, org→PDF deliverable. When invoked with
`--html` (or the user asks for a shareable HTML version), ALSO render an
`analysis`-mode report via the `html-report` skill:

- Mirror the report spine (entities / events / outcome / label / base-rate /
  missingness / findings).
- Inline every plot from `plots/` as base64 (or inline SVG) so the file is
  self-contained — this is the win over the org+separate-PNG view.
- Lead with the **Findings** as the TL;DR box (it's the payload).
- export `prompt` = the temporal-CV / label-maturity / leakage findings, to feed
  `ml-formalization`.
- File: `/tmp/cc_report_analysis_eda-<cohort>_<ts>.html` (auto-opens via the hook).

This AUGMENTS the org report; it never replaces it, and the org→PDF path
(`org-export`) is unchanged.

## Integration

| Related skill | Relationship |
|---|---|
| `pg-data-discovery` | **Upstream** — raw→clean profiling; this is the ontology-aware, plotted successor |
| `ml-formalization` | **Bidirectional** — supplies the label/baseline definitions; EDA findings refine its temporal-CV and label-maturity choices |
| `pg-ml-pipeline` | **Upstream** — authors the cohort/label config blocks; the `triage.*` tables this reads materialize on the first `triage run` |
| `featurizer-dfs` | **Sibling** — `FeaturizerViz` covers feature-matrix plots; this covers the pre-feature entity/event/label profile |
| `ml-implement` | **Downstream** — trains once EDA clears the data |
| `org-export` | **Downstream** — exports the report to PDF |

See `references/sql_templates.md` for the parameterized temporal queries.
