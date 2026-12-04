---
name: ml-evaluate
description: >
  Evaluate trained ML models stored in the project's PostgreSQL `triage.*`
  schema (or the Path B governance tables): cohort/label validation, temporal
  performance, model selection with `triage audition`, global interpretability
  (Rayid curves, feature importance), bias audit from the in-PG fairness
  metrics, crosstabs; org-mode reports with SQL, matplotlib plots and summary
  tables. Use after ml-implement, or whenever the user has Triage results to
  understand. Triggers on "evaluate the models", "show model results",
  "audition", "model selection", "bias audit", "fairness audit", "crosstabs",
  "feature importance", "Rayid curve", "precision over time", "cohort and
  label results", "interpret the model", "which model is best", "compare
  models", "model performance", "postmodeling analysis", "are the labels
  right", "check the cohort". Not for formalization (ml-formalization),
  pipeline building (ml-implement), SQL features (pg-ml-pipeline), deep
  diagnostics of the selected model such as error trees and calibration
  (pg-post-model), or the report that explains the models to a partner
  (ml-partner-report).
user-invocable: true
effort: high
---

# ML Model Evaluation

Evaluate trained models from a triage-pg run (or the Path B residue pipeline).
Produces an org-mode evaluation report with queries, plots, and actionable
recommendations.

This is a **READ / reporting** skill: it reads a trained run's results and
renders them. It does **not** train, and it does **not** recompute evaluation or
fairness metrics — those are computed **in-PG during the run** and
land in `triage.evaluations` / `triage.bias_metrics`. This skill reads those
rows. As of triage-pg 1.6.0 it computes **no** metric itself:

- `lift@`, `captured@`, `aucc`, `spearman` (regression_ranking) and `wape`
  (both regression types) are stored in `triage.evaluations` like `rmse`/`mae`,
  so `triage audition` ranks on them directly.
- `pinball@<τ>` (τ = 0.5 / 0.8 / 0.95 by default) is stored too, but only for a
  model that forecasts that quantile (`triage.models.forecast_quantile`). It is
  NULL for every other model.
- Forecast bias (mean forecast − outcome) is printed by
  `triage postmodel residuals` and `triage postmodel compare-rows`.
- Uno's C, AUC(t), Brier(t) and survival calibration are computed and persisted
  by `triage postmodel survival` (`triage.survival_diagnostics`).

Prefer the triage-pg CLI (`triage audition`, `models`, `leaderboard`,
`model curve`, `plot ...`, `postmodel ...`) over hand-written SQL or pandas.
The SQL below remains for in-report tables the CLI does not print.

This skill sits between `ml-implement` (train models) and deployment decisions.

**Handoff to pg-post-model**: After model selection, use `pg-post-model` for
deep single-model diagnostics: error trees, near-miss, calibration, score
distributions, list overlap, prototypes, the survival deep-dive (the §4b
calibration gate) and the forecasting deep-dive (bias over time, residuals,
skill against the baseline group, WAPE by segment). pg-post-model drives
triage-pg's `triage postmodel` / `triage plot` commands and writes the report.

## Pipeline Orchestration (hard requirement)

The report-generation steps (rendering plots, tables, and the org document from
the already-computed metrics) are **wrapped as a Dagster op** (default) or
Snakemake rule that depends on the trained-and-evaluated run. Each report output
is a reproducible, versioned artifact with provenance — not a one-off notebook.
The heavy lifting (precision@k, AUC, bias disparities, the Rayid curve) already
happened in-PG during the run; dbt handles any further SQL-side
read-model aggregation over `triage.models` / `triage.evaluations` /
`triage.leaderboard`. See `pipeline-check/references/orchestration-standard.md`
for the full contract.

## Prerequisites

- Models trained and **evaluated in-PG** by a triage-pg run (from
  `/ml-implement` → Path A), or by the Path B residue pipeline
- Results in the per-project PostgreSQL `triage` schema: `triage.models`,
  `triage.model_groups`, `triage.evaluations`, `triage.predictions`,
  `triage.feature_importances`, `triage.bias_metrics`, `triage.protected_groups`
  — plus the read views (`triage.leaderboard`, `triage.audition`,
  `triage.prediction_ranks`, `triage.model_threshold_curve`,
  `triage.evaluations_windowed`). For the Path B residue, its own governance
  tables (e.g. `results.model_registry`)
- The `ml-formalization` document (for baselines, metrics, capacity constraints)

### `triage.*` schema cheat-sheet (what to SELECT from)

| Read surface | Key columns |
|---|---|
| `triage.model_groups` | `model_group_id`, `model_type`, `hyperparameters` (jsonb), `feature_list` |
| `triage.models` | `model_id`, `model_group_id`, `run_id`, `train_end_time`, `training_label_timespan`, `model_hash` |
| `triage.evaluations` | `model_id`, `split_kind`, `as_of_date`, `subset_hash`, `metric`, `parameter`, `value`, `value_expected`, `value_std`, `num_labeled`, `num_positive` |
| `triage.predictions` | append-only: `model_id`, `entity_id`, `as_of_date`, `split_kind`, `score`, `scored_at` (read via `triage.latest_predictions` / `triage.prediction_ranks`) |
| `triage.prediction_ranks` | latest score per entity + `rank_abs`, `rank_pct` |
| `triage.feature_importances` | `model_id`, `feature`, `feature_importance`, `rank_abs`, `rank_pct` |
| `triage.bias_metrics` | `model_id`, `split_kind`, `as_of_date`, `parameter`, `attribute_name`, `attribute_value`, `metric`, `value`, `ref_group_value`, `disparity` |
| `triage.labels` | `entity_id`, `as_of_date`, `label_timespan`, `outcome`, `duration`, `event_observed` |

**Metric / parameter encoding** (how the run wrote the rows, not the old
`precision@` / `10_pct` free-strings):
- `metric` ∈ `'precision@'`, `'recall@'`, `'auc_roc'`, `'average_precision'`
  (classification); `'rmse'`, `'mae'`, `'r2'`, `'pinball@<τ>'` (regression —
  pinball is stored with the quantile in the metric name, e.g.
  `'pinball@0.9'`, and is a LOSS: lower is better); `'c_index'`
  (survival). All scalar metrics carry `parameter = ''`.
- `parameter` for threshold metrics is `'<n>_abs'` (top-N absolute) or
  `'<n>_pct'` (top-N percent) — e.g. `'100_abs'`, `'10_pct'`. There is **no**
  separate `10_pct` value under a `precision@` key; the two travel together as
  `(metric='precision@', parameter='10_pct')`.
- `model_type` and `hyperparameters` live on **`triage.model_groups`**, not on
  `triage.models` (de-duplicated — join through `model_group_id`).

## Evaluation Report Structure

Generate each section in order. Each section produces both a **query/code block**
and a **filled results table** in the org document.

### 1. Cohort and Label Results

Validate that cohort and labels were generated correctly before interpreting models.

```org
** Cohort and Label Results

Read the run's realized labels from =triage.labels= (survival-ready:
=outcome= for classification/regression, =duration=/=event_observed= for
survival), and fill the table for the three most recent =as_of_dates=:

#+NAME: cohort-label-results
| as_of_date | label_timespan | Total # Rows | Distinct # entity_ids | Count outcome=1 | Count outcome=0 | Count NULL outcome |
|------------+----------------+--------------+-----------------------+-----------------+-----------------+--------------------|
| [date] | [span] | [n] | [n] | [n] | [n] | [n] |
| [date] | [span] | [n] | [n] | [n] | [n] | [n] |
| [date] | [span] | [n] | [n] | [n] | [n] | [n] |
```

**SQL to generate** (triage-pg — the label is `outcome`, not `label`):

```sql
select
  as_of_date,
  label_timespan,
  count(*)                                          as total_rows,
  count(distinct entity_id)                         as distinct_entities,
  sum(case when outcome > 0 then 1 else 0 end)      as outcome_1,
  sum(case when outcome = 0 then 1 else 0 end)      as outcome_0,
  sum(case when outcome is null then 1 else 0 end)  as outcome_null
from triage.labels
group by as_of_date, label_timespan
order by as_of_date desc
limit 3;
```

For the run-scoped base rate directly, the read view
`triage.label_base_rate(run_id, as_of_date, label_timespan, base_rate,
n_labeled)` already rolls this up per run.

**Gates before reading any model** (each runs in a ROLLBACK and changes nothing):
- `triage check leakage experiment.yaml` — does the cohort, label or feature
  definition read data it should not know yet?
- `triage check history experiment.yaml` — is the target-history series
  complete on the calendar?
- `triage check metrics --experiment HASH` — do the stored metrics match a
  recomputation? Exit 1 on a gap.

**What to check:**
- Base rate (`outcome > 0` / total) should be consistent across dates —
  cross-check against `triage.label_base_rate`
- NULL `outcome` indicates cohort/label mismatch — investigate if > 5%
- Distinct entities should match the expected cohort size (compare to
  `triage.cohort_profile`)
- Compare base rate to the Prior baseline from the formalization
- **Survival**: a row with `event_observed = false` is *right-censored*
  (`duration` is a lower bound, not an event time) — count it, don't drop it.

### 2. Model Grid Status

Update the model grid table from the formalization with actual results.

```org
** Model Grid Status

| Algorithm | Grid | Status | # Models Trained | Best precision@k |
|-----------+------+--------+------------------+------------------|
| DT | [from config] | Completed | [n] | [x%] |
| RF | [from config] | Completed | [n] | [x%] |
| ET | [from config] | Completed | [n] | [x%] |
| LR | [from config] | Completed | [n] | [x%] |
| XGB | [from config] | Failed | [n] | — |
```

`triage models HASH` prints every group with avg ± σ, max regret and average
fit time (`-g GROUP` lists the group's models). For the per-algorithm table:

**SQL** (triage-pg — `model_type` lives on `model_groups`; join through it):

```sql
select
  mg.model_type,
  count(distinct m.model_id)       as n_models,
  round(max(e.value)::numeric, 4)  as best_metric
from   triage.model_groups mg
join   triage.models       m using (model_group_id)
join   triage.evaluations  e using (model_id)
where  e.split_kind = 'test'
  and  e.metric = 'precision@'
  and  e.parameter = '10_pct'  -- adjust to your k% ('<n>_pct' | '<n>_abs')
group by mg.model_type
order by best_metric desc;
```

### 3. Temporal Performance (Metric Over Time)

Plot the primary metric across all temporal validation splits. This reveals
whether model performance is stable, improving, or degrading over time.

Start with the CLI: `triage leaderboard HASH --windowed` (mean, σ and min per
model over its test window) and `triage plot curve-dates GROUP` (one group's
precision curve on each test date; `triage plot bias MODEL --by date` for
regression). The Python below is for the cross-algorithm envelope plot, which
no CLI command draws.

```org
** Temporal Performance

#+CAPTION: [metric]@[k] over time, by algorithm
[[file:plots/metric_over_time.png]]
```

**Python to generate:**

```python
import matplotlib.pyplot as plt
import pandas as pd
import sqlalchemy

# DATABASE_URL is psycopg3-driver (postgresql+psycopg://...); triage-pg is
# psycopg3 throughout. Fail loudly if it's unset (env-first, no defaults).
engine = sqlalchemy.create_engine(DATABASE_URL)

query = """
select
  mg.model_type,
  m.train_end_time,
  e.value as metric_value
from   triage.model_groups mg
join   triage.models       m using (model_group_id)
join   triage.evaluations  e using (model_id)
where  e.split_kind = 'test'
  and  e.metric = 'precision@'
  and  e.parameter = '50_abs'  -- adjust: '10_pct', '50_abs', etc.
order by m.train_end_time
"""

df = pd.read_sql(query, engine)

fig, ax = plt.subplots(figsize=(14, 6))
for model_type, group in df.groupby('model_type'):
    ax.plot(group['train_end_time'], group['metric_value'],
            alpha=0.6, label=model_type, linewidth=0.8)

# Best case envelope (upper bound across all models per time)
best = df.groupby('train_end_time')['metric_value'].max()
ax.plot(best.index, best.values, 'k--', linewidth=2, label='best case', alpha=0.7)

ax.set_xlabel('train end time')
ax.set_ylabel('precision@k')
ax.set_title(f'precision@50_abs over time')
ax.legend(loc='upper right', fontsize=8)
plt.tight_layout()
plt.savefig('plots/metric_over_time.png', dpi=150)
```

**What to check:**
- Is there a clear winner or do algorithms trade positions over time?
- Is performance degrading in recent splits? (concept drift)
- Compare the "best case" envelope to the baseline from formalization
- Look for temporal anomalies (sudden drops = data quality issues)
- For the across-window rollup (mean / min / max / stddev of a metric per model
  over its whole test window), read `triage.evaluations_windowed` instead of
  aggregating in pandas — it already computes `value_mean`, `value_min`,
  `value_max`, `value_stddev` per `(model_id, metric, parameter)`.

### 4. Model Selection (Audition)

Select the best model using the **audition pattern**: prefer models that are
consistently good across all temporal splits, not just best on one split.
triage-pg ships this natively — as a `triage audition` CLI subcommand **and** as
the in-PG `triage.audition` view + `triage.audition_pick(...)` selection-rule
catalog (migration `0004_dashboard_reads`). Prefer those over hand-written SQL.

#### 4.0 Native `triage audition` (preferred)

Run the CLI — headless, over the in-PG audition views (no audition config
file; the old config-file audition from upstream Triage's
`component/audition` is retired):

```bash
# Positional arg = the experiment (problem) hash; metric/parameter default to
# the experiment's most-evaluated pair.
triage audition <experiment_hash> --metric 'precision@' --parameter '10_pct' \
    --rule best_average_value

# machine-readable, for embedding in the report:
triage audition <experiment_hash> --json

# select on a regime (the last seasons) rather than over all of history:
triage audition <experiment_hash> --from 2025-01-01

# compare groups on the labeled rows every one of them scored (a group that
# skips hard rows otherwise looks better than it is):
triage audition <experiment_hash> --common-rows
```

It prints the ranking (avg ± σ, distance-from-best, max regret), one pick per
standard selection rule, and the audition-vs-leaderboard divergence — straight
from `triage.audition` / `triage.audition_pick()`. The rule catalog
(`best_current_value`, `best_average_value`, `lowest_metric_variance`,
`most_frequent_best_dist`, `best_avg_var_penalized`,
`best_avg_recency_weight`, `best_average_two_metrics`, `random_model_group`)
ports the standard-triage rules.

Embed the CLI's pick and ranking in the report; you rarely need hand-written
audition SQL. Use §4.1 below only for a bespoke leaderboard the CLI doesn't
express, or for a quick in-report table; render any comparison plots yourself
from the `--json` output or the `triage.audition` view.

```org
** Model Selection (Audition)

*** Selection criteria
- Metric: [precision@k%]
- Strategy: best average performance across most recent N validation splits
- Tie-breaker: stability (lower variance across splits)

*** Top model groups

| Rank | model_group_id | Algorithm | Hyperparameters | Mean metric | Std | Worst split |
|------+----------------+-----------+-----------------+-------------+-----+-------------|
| 1 | [id] | [type] | [params] | [mean] | [std] | [min] |
| 2 | [id] | [type] | [params] | [mean] | [std] | [min] |
| 3 | [id] | [type] | [params] | [mean] | [std] | [min] |
```

#### 4.1 In-report leaderboard SQL (over the in-PG audition surface)

The in-PG `triage.audition` view already aggregates per `(run_id, metric,
parameter, model_group_id)`: `avg_value`, `stddev_value`,
`avg_distance_from_best`, `max_regret`, `n_splits_evaluated`. Read it directly
rather than re-aggregating `triage.evaluations` by hand:

```sql
select
  a.model_group_id,
  mg.model_type,
  mg.hyperparameters,
  round(a.avg_value::numeric, 4)              as mean_metric,
  round(a.stddev_value::numeric, 4)           as std_metric,
  round(a.avg_distance_from_best::numeric, 4) as avg_dist_from_best,
  round(a.max_regret::numeric, 4)             as max_regret,
  a.n_splits_evaluated
from   triage.audition   a
join   triage.model_groups mg using (model_group_id)
where  a.run_id = %(run_id)s          -- audition is run-scoped
  and  a.metric = 'precision@'
  and  a.parameter = '10_pct'         -- adjust
order  by a.avg_value desc            -- higher_is_better(metric); flip for rmse/mae
limit 10;
```

To let the DB pick under a named strategy rule (the same catalog the CLI runs),
call the function:

```sql
-- best_current_value | best_average_value | lowest_metric_variance |
-- most_frequent_best_dist | best_avg_var_penalized | best_avg_recency_weight |
-- best_average_two_metrics | random_model_group
select triage.audition_pick(
         %(run_id)s, 'precision@', '10_pct',
         'best_average_value', '{}'::jsonb) as picked_model_group_id;
```

Direction is centralized in `triage.higher_is_better(metric)` (rmse/mae and
`pinball@%` are lower-is-better; everything else higher-is-better), so both the
view and the picker sort correctly for regression and quantile metrics too —
audition ranks `pinball@τ` ascending with no manual `ASC`/`DESC` guard.

**Selection rules:**
- Pick the model group with highest mean metric
- If two groups are within 1% of each other, pick the more stable one (lower std)
- If a simpler model (DT, LR) is within 2% of a complex one (RF, XGB), prefer simple
- Document the chosen model group and justify

#### 4a. Audition for regression models

Regression is **native in triage-pg** (`problem_type` ∈ `regression`,
`regression_ranking`). Every regression model gets `rmse`, `mae`, `r2` and
`wape` in `triage.evaluations` as scalar rows (`parameter = ''`). A
**regression_ranking** experiment also stores the allocation family:
`lift@` and `captured@` at the `precision@` cuts (`parameter = '10_pct'`, …),
plus `aucc` and `spearman` as scalars. `pinball@τ` is stored only for a model
that forecasts τ. `triage.higher_is_better` knows the direction of each, so
`triage audition` ranks regression exactly as it ranks classification.

For allocation under a budget, audition on the ranking metrics and keep
`rmse`/`mae` as sanity checks. The priority flips relative to classification's
accuracy-first habit.

**This default leaderboard is for allocation under a budget** (triage,
inspection, prioritization — act on the top-`k`). For **level forecasting**
— demand, inventory, capacity, where the predicted *number itself* is the
deliverable — the priority flips back: RMSE/WAPE/bias are primary and
lift@k is the sanity-check. Use the forecasting branch at the end of this
section, not the ranking leaderboard below.

```org
*** Top model groups (regression)

| Rank | model_group_id | Algorithm | Hyperparameters | Lift@10% | AUCC | Spearman | RMSE | MAE |
|------+----------------+-----------+-----------------+----------+------+----------+------+-----|
| 1 | [id] | [type] | [params] | [mean] | [mean] | [mean] | [mean] | [mean] |
| 2 | [id] | [type] | [params] | [mean] | [mean] | [mean] | [mean] | [mean] |
```

```bash
triage audition <experiment_hash> -m 'lift@' -p 10_pct   # headline pick
triage audition <experiment_hash> -m aucc                # tie-break columns
triage audition <experiment_hash> -m spearman
triage audition <experiment_hash> -m rmse                # sanity check
```

If `lift@` rows are missing, the experiment was run as pure `regression`, not
`regression_ranking`. Say so in the report. Do not compute lift by hand.

**Selection rules (regression-specific):**
- Pick the model group with highest mean **lift@k** at the operational `k`
  the program will use — not the highest RMSE. RMSE-best can have a flat
  lift curve (regress-to-mean pathology) and be useless for triage.
- AUCC ties broken by lift@k (top-of-ranking weight) and then Spearman
  (whole-ranking sanity).
- Flag any model where lift@10% is high but RMSE is also high relative to
  others — it ranks well but predicts levels poorly. Fine for triage;
  bad for any downstream calculation that needs the predicted level.
- See pg-post-model → "Matching the metric to the decision" for when to
  lean on which family.

##### Demand / level forecasting: flip the priority

When the predicted *level* is the product (units to stock, capacity to
provision, calls to staff), select on error magnitude, not ranking. `rmse`,
`mae` and `wape` are stored metrics. Bias is not, but `compare-rows` prints it
with the other errors on the rows every group scored:

```bash
triage audition <experiment_hash> -m wape --common-rows
triage postmodel compare-rows <experiment_hash>          # MAE, RMSE, WAPE, bias on common rows
triage postmodel baseline <model_group_id>               # per-segment MAE against the baseline group
```

**Selection rules (forecasting):**
- Primary = **WAPE** (or RMSE, scale-matched to the operational decision),
  NOT lift@k. WAPE is usually the number the supply-chain / capacity team
  already reports against.
- **Bias is a first-class criterion, not a footnote.** A model with the
  lowest RMSE but a persistent positive `mean_bias` systematically
  over-stocks every cycle; the cost compounds. Reject models whose
  |mean_bias| is large relative to the field, even if RMSE wins.
- **Must beat the seasonal-naive baseline.** The grid should carry it:
  `triage.component.catwalk.baselines.timeseries.SeasonalNaive` (with a
  `history_query`), alongside the other time-series floors (`Persistence`,
  `MovingAverage`, `Drift`, `HoltWinters`, `Croston`) — see the baselines
  catalog (`docs-site/.../reference/baselines.md`). `triage postmodel baseline
  GROUP` compares a group with its baseline group per segment, on the rows both
  scored, and tests whether the wins beat chance. Any group that does not beat
  the baseline is worthless. If the run's grid has no floor, flag it as a gap.
- For quantile forecasters (`DummyRegressor(strategy=quantile)`, Croston,
  ETS): read **`pinball@τ`** from `triage.evaluations`; audition ranks it
  ascending (`pinball@0.5` is half the MAE). `triage postmodel residuals MODEL
  --quantiles` adds the gap between point coverage and the declared τ. Under
  coverage means the safety stock is too low.
- Temporal stability still matters: low `std_wape` across splits beats a
  model that is great one quarter and off the next.

#### 4b. Audition for survival / time-to-event models

Survival is **native in triage-pg** (`problem_type = 'survival'`). The label is
the `(duration, event_observed)` pair on `triage.labels` (survival-ready from
day one): a censored entity (`event_observed = false`) has only a
*lower bound* on its event time. Computing RMSE on `duration` (the §4a path) is
invalid — it treats a censoring time as if the event had happened. Survival
audition uses censoring-aware **discrimination + calibration** instead.

**Harrell's C is computed in-PG** (`triage.c_index`, migration
`0011_survival_c_index`) and lands in `triage.evaluations` as a scalar row
(`metric = 'c_index'`, `parameter = ''`, value = the concordance) — semantics
match `sksurv.metrics.concordance_index_censored`. The survival risk score lives
in `triage.predictions.score` (higher = sooner event), and the leaderboard reads
the logged `c_index` rows exactly like §4 reads precision@k. So the native
`triage.audition` / `triage.audition_pick` surface ranks survival model groups
on `metric = 'c_index'` with no extra logging.

```bash
triage audition <experiment_hash> -m c_index
```

**Uno's C, AUC(t), Brier(t) and calibration at a horizon** are not in
`triage.evaluations`, because they need the training fold's censoring
distribution and, for Brier and calibration, the predicted survival function.
`triage postmodel survival MODEL --horizon H` computes them for one model and
persists them to `triage.survival_diagnostics`. Run it on the latest model of
each of the top three to five groups by C-index, then fill the table. The
integrated Brier score is not stored. Read Brier(t) over the grid instead.

```org
*** Top model groups (survival)

| Rank | model_group_id | Algorithm | Hyperparameters | Mean C (Uno/Harrell) | Std | Worst | Mean AUC(t) | Brier(H)↓ | Mean censoring |
|------+----------------+-----------+-----------------+----------------------+-----+-------+-------------+-----------+----------------|
| 1 | [id] | cox_ph | [params] | [mean] | [std] | [min] | [mean] | [mean] | [frac] |
| 2 | [id] | weibull_aft | [params] | [mean] | [std] | [min] | [mean] | [mean] | [frac] |
```

**Selection rules (survival-specific):**
- Primary = highest mean **C-index** across recent splits — the survival
  analogue of "consistently high precision@k." Harrell's C is the in-PG
  `metric = 'c_index'` row in `triage.evaluations`; rank on it directly (or via
  `triage.audition_pick(run, 'c_index', '', 'best_average_value')`). Use
  **Uno's C** (from `triage postmodel survival`) instead of Harrell's
  whenever mean censoring exceeds ~50%; Harrell's C is optimistically
  biased under heavy censoring.
- **Horizon-match.** If the program intervenes at a fixed window (a 90-day
  retention campaign, a maintenance interval), select on **time-dependent
  AUC(t = horizon)** and calibration at that `t` (both from
  `triage postmodel survival --horizon H`), not the lifetime C-index — a model can order lifetime risk well yet
  misorder who fails *inside the window*.
- **Calibration gate.** C-index is rank-only. If a downstream decision
  needs actual probabilities (expected-value math, an SLA promise), gate on
  **Brier(t)** and calibration at the horizon (ICI, E50), both from
  `triage postmodel survival` and drawn by `triage plot brier` and
  `triage plot survival-calibration`. They need an estimator with
  `predict_survival_function`. A
  well-ranked but miscalibrated model is fine for triage, wrong for any
  probability-weighted decision.
- Tie-breaks: lower `std_c`, then prefer **Cox PH** over AFT / random
  survival forest within 0.02 C-index (interpretable hazard ratios).
- **Always report `mean_cens` beside the C-index** so a "good" score isn't
  a censoring artifact.

##### Churn: pick the framing before the leaderboard

Churn is dual-framed, and the framing dictates which audition above to run:
- **Binary-in-horizon** ("will this account churn within H?") → **§4
  classification audition** (precision@k). Right when retention acts on a
  fixed budget of top-`k` at-risk accounts each cycle.
- **Time-to-churn with censoring** (active customers are *right-censored*,
  not "did not churn") → **§4b survival audition**. Right when *when*
  matters, when censoring is heavy (most customers are still active), or
  when the intervention horizon varies; select on time-dependent AUC at the
  campaign window.
- **Anti-pattern: regressing raw tenure via §4a.** An active customer's
  tenure is a censoring time, not a churn time, so `y_true` is wrong and
  RMSE rewards whoever has simply been around longest. If any account is
  still active at scoring, it is a survival problem, not regression.

### 5. Global Interpretability

For the selected model (trained on the most recent training set), produce:

#### Decision-aware vs. distance-based metrics

The Rayid curve below (and its regression analogues — lift curve,
cumulative gains) measures **allocation quality under a budget**:
"if we can act on N cases, what fraction of the problem do we reach
and at what concentration?" That's the question every triage / inspection /
intervention program is actually asking. RMSE / MAE / R² answer a
*different* question: "is the model accurate on average?" — useful for
forecasting tasks where the predicted level matters, near-useless for
allocation under a fixed budget. A model with great RMSE and a flat lift
curve is useless for triage; a model with mediocre RMSE but steep
concentration in the top decile may be exactly what an intervention
budget needs. **Pick the metric family that matches the decision** — see
`pg-post-model` → "Matching the metric to the decision".

#### 5a. Rayid Curve (Precision-Recall at Population %)

```org
** Global Interpretability

*** Rayid Curve

Model: [Algorithm, Hyperparameters, train_end_time]

#+CAPTION: Precision and recall as function of population fraction
[[file:plots/rayid_curve.png]]
```

**The curve is computed in-PG** by `triage.model_threshold_curve(model,
as_of_date, subset_hash)`: precision and recall at every cut of one test date,
against that population's base rate. Read and draw it with the CLI:

```bash
triage model curve <model_id> --json                       # latest test date; --date YYYY-MM-DD for another
triage plot curve <model_id> -o plots/rayid_curve.png      # add --subset NAME to rank inside a subset
```

For a **regression_ranking** model the same curve applies, with "positive"
meaning `outcome > 0`. For pure **regression**, use the cumulative gains curve
instead: `triage plot gains <model_id> -o plots/gains.png`.

#### 5b. Feature Importance

```org
*** Feature Importance

#+CAPTION: Top 30 feature importance scores
[[file:plots/feature_importance.png]]
```

**Python:** Feature importances are persisted at train/predict time
in `triage.feature_importances` (`feature`, `feature_importance`, `rank_abs`,
`rank_pct`). Read them straight — no need to reach into the fitted estimator:

```python
# Persisted importances; rank_abs is 1 = most important.
query = """
select feature, feature_importance, rank_abs, rank_pct
from   triage.feature_importances
where  model_id = %(model_id)s
order  by rank_abs
limit  30
"""
fi = pd.read_sql(query, engine, params={"model_id": SELECTED_MODEL_ID})

fig, ax = plt.subplots(figsize=(10, 8))
ax.barh(fi['feature'][::-1], fi['feature_importance'][::-1], color='#e74c3c')
ax.set_xlabel('Importance')
ax.set_title('Top Feature Importances')
plt.tight_layout()
plt.savefig('plots/feature_importance.png', dpi=150)
```

For stability across train ends, `triage postmodel importance GROUP` prints each
feature family's share of the importance per model, and the Jaccard index of
the top features between consecutive train ends. `triage plot importance GROUP`
draws it.

### 6. Crosstabs

Compare the mean feature values between the top-k% predicted entities and the
bottom-(100-k)% entities. This reveals what the model is actually using to
differentiate high-risk from low-risk entities.

Show 5-10 features where the difference or ratio between top-k% and bottom-(100-k)%
is most pronounced.

```org
** Crosstabs

Model: [Algorithm, Hyperparameters, Training History]

| Feature | Mean Value (top k%) | Mean Value (bottom (100-k)%) | Ratio | Diff |
|---------+---------------------+------------------------------+-------+------|
| [feat1] | [val] | [val] | [ratio] | [diff] |
| [feat2] | [val] | [val] | [ratio] | [diff] |
| ... | ... | ... | ... | ... |
```

triage-pg computes the crosstabs from the model's test matrix and persists
them to `triage.crosstabs`:

```bash
triage postmodel crosstabs <model_id> -p 10_pct            # prints the top features by |log ratio|
triage plot crosstabs <model_id> -o plots/crosstabs.png
```

Fill the table from that output. The crosstabs are descriptive: they carry no
significance test, by design.

**What to check:**
- Do the top features make domain sense?
- Are any protected attributes showing high separation? (→ bias concern)
- Are proxy features (correlated with protected attrs) dominant?

### 7. Bias Audit

Fairness is computed **in-PG during the run** (Aequitas dropped in
favour of SQL group-bys) and stored long-format in `triage.bias_metrics`. This
skill **reads** those rows; it does not stand up Aequitas-in-Docker to recompute
them. Per `(attribute_name, attribute_value)` group at one top-k threshold the
run wrote: `group_size`, `num_selected`, `selection_rate`, `precision` (PPV
among selected), `tpr`, `fpr`, `fdr` — each with a `disparity` = group value ÷
reference-group value (reference = the largest group unless the run pinned one).

```org
** Bias Audit

*** Disparate Impact Analysis

Protected attribute: [attribute_name from triage.bias_metrics]
Reference group: [ref_group_value from triage.bias_metrics]

| Group | # Entities | Precision | FPR | Selection Rate | Disparity (sel. rate) |
|-------+------------+-----------+-----+----------------+-----------------------|
| [ref] | [n] | [val] | [val] | [val] | 1.0 (reference) |
| [grp1] | [n] | [val] | [val] | [val] | [ratio] |
| [grp2] | [n] | [val] | [val] | [val] | [ratio] |
```

**SQL — read the in-PG bias metrics** (long → wide pivot for the report table):

```sql
select
  b.attribute_name,
  b.attribute_value,
  max(b.value)      filter (where b.metric = 'group_size')     as group_size,
  max(b.value)      filter (where b.metric = 'selection_rate') as selection_rate,
  max(b.value)      filter (where b.metric = 'precision')      as precision,
  max(b.value)      filter (where b.metric = 'fpr')            as fpr,
  max(b.value)      filter (where b.metric = 'tpr')            as tpr,
  max(b.value)      filter (where b.metric = 'fdr')            as fdr,
  max(b.ref_group_value) filter (where b.metric = 'selection_rate') as ref_group,
  max(b.disparity)  filter (where b.metric = 'selection_rate') as disparity_sel_rate,
  max(b.disparity)  filter (where b.metric = 'fpr')            as disparity_fpr
from   triage.bias_metrics b
where  b.model_id   = %(model_id)s
  and  b.split_kind = 'test'
  and  b.as_of_date = %(as_of_date)s
  and  b.parameter  = '10_pct'          -- the operating top-k threshold
group by b.attribute_name, b.attribute_value
order by b.attribute_name, group_size desc;
```

If `triage.bias_metrics` is empty for the model, the run did not declare
protected attributes (`triage.protected_groups`) or bias thresholds — flag it;
do NOT recompute fairness here. The in-PG evaluator is the single source of
truth. Verify the attributes exist:

```sql
select attribute_name, count(distinct attribute_value) as n_groups
from   triage.protected_groups
group by attribute_name;
```

The dashboard's Bias tab (`triage serve`) adds the fairness tree, which picks
the disparity that matters for the intervention, and τ verdicts. See
triage-pg `docs/fairness.md`.

**Fairness criteria** (from formalization; evaluate against the read rows):
- [ ] `disparity` on `selection_rate` (disparate-impact ratio) > 0.8 for all groups
- [ ] `fpr` difference < 0.05 across groups (or `disparity` on `fpr` near 1.0)
- [ ] `precision` parity within 10% across groups (`disparity` on `precision`)
- [ ] If criteria fail: document mitigation plan (threshold adjustment, feature removal, etc.)

## Report Output Format

The complete evaluation report should be a single org-mode file:

```
evaluation-report.org
├── Cohort and Label Results (table)
├── Model Grid Status (table)
├── Temporal Performance (plot + commentary)
├── Model Selection / Audition (table + justification)
├── Global Interpretability
│   ├── Rayid Curve (plot)
│   └── Feature Importance (plot)
├── Crosstabs (table)
├── Bias Audit (table + pass/fail)
└── Recommendations (narrative)
```

Place plots in `plots/` directory relative to the org file.

## Adaptation for the Path B residue (multi-class / RL / deep learning)

Classification, regression, and survival are **Path A — triage-pg-native**;
their results are in `triage.*` and everything above binds to that schema. The
only models NOT in `triage.*` are the **Path B residue** that triage-pg cannot
express: **multi-class, reinforcement learning, deep learning** (ml-implement
Path B). Those log to their own governance tables — the Path-B analogue of
`triage.*` (e.g. `results.model_registry`, with per-model metrics in a `metrics`
jsonb). Point the report's queries at those tables **for the residue only**:

- Replace `triage.models` / `triage.model_groups` with the residue's model
  registry (e.g. `results.model_registry`); read `metrics` from its jsonb rather
  than `triage.evaluations`.
- Feature importance: use `model.feature_importances_` (sklearn) or `model.coef_`
  (LR) if the residue framework doesn't persist importances.
- Predictions: load from the residue's predictions table.
- Bias audit: the residue must run the same subgroup analysis its `bias_audit.py`
  produced (ml-implement Path B) — read those rows, or binarize the residue's
  score at the operating `k` threshold and group by protected attribute.

**Regression / forecasting (Path A — triage-pg-native, NOT residue):**
- Predicted value = `triage.predictions.score`; realized target =
  `triage.labels.outcome`. `rmse`/`mae`/`r2` are already in
  `triage.evaluations`.
- Audition leaderboard: §4a — for **allocation under a budget** the primary
  metrics are **lift@k**, **AUCC**, **Spearman** (rmse/mae secondary, all read
  from `triage.evaluations`); for **level forecasting** (demand, inventory,
  capacity) flip to the **WAPE / RMSE / bias** branch at the end of §4a, gated
  on the baseline group (`triage postmodel baseline`).
- Single-model deep-dive: `pg-post-model`, regression_ranking or regression
  battery.

**Survival / time-to-event (Path A — triage-pg-native, NOT residue):**
- Risk score = `triage.predictions.score`; label = `triage.labels`
  (`duration`, `event_observed`). Harrell's C is the in-PG `metric = 'c_index'`
  row in `triage.evaluations`.
- Audition leaderboard: §4b — primary is the **C-index** (in-PG Harrell's, or
  **Uno's IPCW** C — computed in the report — when censoring > ~50%),
  horizon-matched **time-dependent AUC(t)** when the program acts at a fixed
  window, and a calibration / **Brier(t)** gate when probabilities feed a
  downstream decision (Uno's C, AUC(t), Brier(t) and calibration come from
  `triage postmodel survival`).
- Single-model deep-dive: `pg-post-model`, survival battery. This is where the
  §4b calibration gate is executed.
- **Churn** is dual-framed (binary-in-horizon → §4, time-to-churn with
  censoring → §4b); never regress raw tenure (§4a) when accounts are still
  active — see "Churn: pick the framing".

## HTML report twin (`--html`, optional)

`evaluation-report.org` stays the primary, org→PDF deliverable. When invoked
with `--html` (or the user asks for a shareable version), ALSO render an
`analysis`-mode report via the `html-report` skill:

- Mirror the report sections (cohort/label, model grid, temporal performance,
  audition, interpretability, crosstabs, bias audit, recommendations).
- Inline the plots (Rayid curve, feature importance, temporal performance) as
  base64; use comparison tables for the audition and bias audit (pass/fail
  rendered via severity `tag`s).
- Lead with the selected model + recommendation as the TL;DR box.
- export `prompt` = the recommendation + chosen model id.
- File: `/tmp/cc_report_analysis_eval-<model>_<ts>.html` (auto-opens via the hook).

This AUGMENTS the org report; it never replaces it.

## Critical Reminders

- **Baselines first.** Before celebrating precision@10% = 40%, compare to the Prior (base rate) and Common Sense baselines from the formalization. If base rate is 35%, the model barely helps. The grid should already carry these as runnable floor entries (`DummyClassifier(prior)`, `BaselineRankMultiFeature`, the time-series and survival floors — `pg-ml-pipeline` / `ml-implement` put them there), so the floor is a leaderboard row, not a hand calculation; if the run has no baseline rows, flag the gap in the report.
- **Temporal stability > peak performance.** A model with 38% average and 2% std is better than one with 42% average and 15% std. The latter will surprise you in production.
- **Crosstabs reveal the model's "theory."** If the top feature is zip_code and your protected attribute is race, you have a proxy problem even if `triage.bias_metrics` says "fair."
- **The Rayid curve is for stakeholders.** It answers "if we can only act on N cases, what precision do we get?" in one picture.
- **NULL `outcome` in cohort results = data pipeline bug.** Fix before interpreting models (cross-check `triage.label_base_rate`).
- **Audition pattern**: pick the model that's *consistently good*, not *occasionally great*.
- **Match the leaderboard to the decision, not the algorithm.** Same regression model, three different auditions: allocation under a budget → lift@k (§4a); demand/level forecast → WAPE + bias vs seasonal-naive (§4a forecasting branch); time-to-event with censoring → C-index + calibration (§4b). Picking the wrong leaderboard picks the wrong model.
- **Censoring is not a missing value.** A right-censored row (`event=0`) is information ("survived at least this long"), not a NULL to filter. Never feed `duration` into an RMSE leaderboard, and never regress tenure for churn while customers are still active — use survival audition (§4b).
