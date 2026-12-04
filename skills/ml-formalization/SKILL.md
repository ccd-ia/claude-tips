---
name: ml-formalization
description: >
  Formalize a predictive/ML problem BEFORE implementation, as an org-mode
  problem-definition DOCUMENT (for courses, proposals or handoff to
  ml-implement): entity, event, label, cohort, prediction horizon and temporal
  validation; problem type (binary classification, regression, early warning,
  resource prioritization, visit-level, survival, inspection targeting); the
  mapping onto a triage-pg experiment.yaml. Triggers on "formalize the ML
  problem", "define the prediction", "what are we predicting", "define the
  label", "define the cohort", "problem formulation", "problem type",
  "entity-event structure", "prediction horizon", "label window", "early
  warning system", "resource prioritization", "inspection targeting", "how
  does this map to triage-pg", "before we start building". Not for writing
  SQL, generating configs, training or evaluating (pg-ml-pipeline,
  ml-implement).
effort: high
---

# ML Problem Formalization

Produce a rigorous problem formulation document in org-mode — the ML equivalent
of `/or-formalization`. This document defines the *what*, *who*, *when*, and *how*
of a prediction problem **before** any code is written.

This skill has two layers. The **methodology** (entity/event/label/cohort/temporal
validity/base rates below) is engine-agnostic — it is the durable, teachable core
and binds to no framework. The **operationalization** step (§10) maps that
methodology onto our current substrate, triage-pg.

The output feeds into either:
- `pg-ml-pipeline` (author the cohort/label SQL + `feature_config` for triage-pg)
- `ml-implement` (drives triage-pg — or a custom sklearn/lifelines path for the
  residue: multi-class, reinforcement learning, deep learning)

> **Explore before you commit the label/cohort.** Once entities/events exist
> and a draft cohort/label is materialized, run the `eda` skill — it plots the
> entity/event/outcome/label and **base-rate-over-time** profile. Its findings
> (regime changes, label maturity, base-rate drift, leakage suspects) directly
> set this document's temporal-validation strategy and baseline numbers. The
> baselines you define below are exactly the reference lines `eda` draws.

## Pipeline Orchestration (downstream constraint)

This skill produces a formulation document (not code). The downstream implementation skills (`pg-ml-pipeline`, `ml-implement`) will wrap the training / evaluation pipeline in **Dagster** (default) or **Snakemake**, with **dbt** for any SQL feature engineering. For a triage-pg run this means wrapping the single `triage run` invocation as one Dagster op. When writing the formulation, prefer vocabulary that maps cleanly onto dbt models (entities → sources, events → staging, labels/features → marts) so the translation is mechanical. See `pipeline-check/references/orchestration-standard.md`.

## Output Structure

Produce the formulation in this order:

1. **Problem Statement** — One paragraph, plain language: what decision does this model support?
2. **Problem Type Classification** — Which category (see below)
3. **Entity-Event Framework** — Who/what, what happens, temporal structure
4. **Label Definition** — Precise definition of positive/negative (or target value)
5. **Cohort Definition** — Who is eligible for prediction and when
6. **Feature Families** — What information is available (not specific features yet)
7. **Temporal Validation Strategy** — How to split, how often to update
8. **Operational Integration** — Who acts on predictions, what action, at what capacity
9. **Bias and Fairness Audit Plan** — Protected attributes, reference groups, metrics
10. **Operationalization** — map the formulation onto a triage-pg `experiment.yaml` (see references)

## Problem Type Classification

Classify the problem into exactly one type. This determines label definition,
evaluation metrics, and implementation path.

### Binary Classification
- **Label**: 0/1 within a time window
- **Metrics**: precision@k%, recall@k%, AUC-ROC
- **Example**: Will this container be held for extended inspection within 7 days?
- **triage-pg**: native — `problem_type: classification`

### Early Warning System
- **Label**: 0/1 — event occurs within prediction horizon
- **Metrics**: precision@k% with lead time, detection rate
- **Key difference from classification**: emphasis on *lead time* (how far in advance)
- **Example**: Will this facility have a critical violation in the next 6 months?
- **triage-pg**: native — `classification` (long label window), tagged
  `task_framing: early_warning`

### Resource Prioritization / Inspection Targeting
- **Label**: 0/1 or severity score
- **Metrics**: precision@k% where k = inspection capacity, lift over random
- **Key difference**: hard capacity constraint — can only inspect top N
- **Example**: Which 100 facilities should we inspect this month?
- **triage-pg**: native — `classification` / `regression_ranking` (precision@k,
  k = capacity), tagged `task_framing: resource_prioritization`

### Visit-Level Prediction
- **Label**: outcome of a specific visit/interaction (not entity-level)
- **Metrics**: precision@k%, but entity = visit, not person/facility
- **Key difference**: entity is the *visit*, not the person/facility
- **Example**: Will this inspection visit find a violation?
- **triage-pg**: native — `classification` (entity = visit), tagged
  `task_framing: visit_level`

### Regression
- **Label**: continuous value within time window
- **Metrics**: RMSE, MAE, R², quantile loss (`pinball@τ` — a loss, computed
  in-PG; defaults τ = 0.5 / 0.8 / 0.95)
- **Example**: How many days until this container clears customs?
- **triage-pg**: native — `problem_type: regression` (score the level) or
  `regression_ranking` (rank by predicted value — the primary continuous path)

### Multi-class Classification
- **Label**: one of K categories
- **Metrics**: macro/micro F1, per-class precision/recall
- **Example**: What type of violation will be found?
- **triage-pg**: residue — not a triage-pg `problem_type`; custom sklearn (one-vs-rest)

### Survival / Time-to-Event
- **Label**: time until event (possibly right-censored)
- **Metrics**: concordance index (computed in-PG), Brier score, calibration
- **Example**: When will this equipment fail?
- **triage-pg**: native — `problem_type: survival` (survival-ready labels;
  scikit-survival estimators via the `survival` extra — fully runnable, not a
  future bolt-on)

### Reinforcement Learning
- **Label**: reward signal from environment
- **Metrics**: cumulative reward, regret
- **Example**: Optimal inspection routing policy
- **triage-pg**: residue — custom RL framework (outside triage-pg)

## Org-mode Output Format

```org
* ML Problem Formulation: [Name]
** Problem Statement

[One paragraph describing the decision this model supports, who uses it, and why.]

** Problem Type

- Type: [Binary Classification | Early Warning | Resource Prioritization | Visit-Level | Regression | Multi-class | Survival | RL]
- triage-pg: [native (problem_type: classification|regression|survival) | residue (custom)]
- If residue (multi-class | RL | deep learning), implementation path: [sklearn | custom RL | ...]

** Entity-Event Framework

*** Entity Definition
- Entity: [what we predict about]
- Identifier: [stable ID field]
- Source: [table/system]
- Example: [concrete instance]

*** Event/Outcome Definition
- Outcome event: [what we predict]
- Observable: [how we know it happened]
- Timestamp field: [field name]

*** Temporal Structure

#+NAME: temporal-structure
| Component | Value | Rationale |
|-----------+-------+-----------|
| Decision point | [when prediction is needed] | [why this moment] |
| Prediction horizon | [how far ahead] | [operational need] |
| Label window | [observation period] | [time to observe outcome] |
| Update frequency | [retrain cadence] | [data freshness need] |

** Label Definition

*** Positive class
[Precise definition: what conditions make label = 1]

*** Negative class
[Precise definition: what conditions make label = 0]

*** Edge cases and exclusions
- [Case 1]: [how to handle]
- [Case 2]: [how to handle]

*** Label SQL (draft)
#+begin_src sql
-- Draft label query (will be refined in pg-ml-pipeline)
select entity_id, as_of_date,
  case when [condition within label window]
  then 1 else 0 end as label
from cohort
#+end_src

** Cohort Definition

*** Inclusion criteria
1. [Criterion 1]
2. [Criterion 2]

*** Exclusion criteria
1. [Exclusion 1]
2. [Exclusion 2]

*** Temporal boundaries
- First eligible: [date or condition]
- Last eligible: [date or condition]
- Cohort stability: [does cohort change over time?]

** Feature Families

| Family | Source | Type | Notes |
|--------+--------+------+-------|
| [Entity attributes] | [table] | Static | [e.g., origin port, commodity] |
| [Event history] | [events] | Temporal | [counts, rates, recency] |
| [Spatial] | [coordinates] | Spatial | [distance, density] |
| [External] | [source] | Contextual | [weather, economic indicators] |

*Do not define specific features here.* That happens in =pg-ml-pipeline= or =ml-implement=.
List only the *families* of information available.

** Temporal Validation Strategy

*** Temporal stability check

Before choosing a validation scheme, review the temporal stability analysis
from `pg-data-discovery` (e.g., inspection volume drops 40% in 2022 due to
COVID staffing — training on 2018–2021 data may not reflect current patterns).
If entity population, event volume, or event type proportions shifted
significantly:

- Note the regime change date and cause (if known)
- Evaluate whether training data before the shift is still informative — if
  not, truncate the training window to post-shift data only
- Verify that the label definition is stable across the shift — if criteria
  changed, the positive class may not be comparable across years
- Test performance on splits that straddle the change to detect degradation

If no temporal stability analysis exists yet, request it before finalizing the
validation strategy — training on data from a different regime is a common
source of deployed model failure.

*** Cross-validation scheme
- Type: [expanding window | sliding window]
- Number of splits: [N]
- Training history: [2y, 5y, all]
- Gap between train and test: [label window duration]

*** Performance expectations
- Baseline: [random | majority class | current manual process]
- Minimum useful: [precision@k% > X for the problem to be worth deploying]
- Ideal: [what would be excellent performance]

** Operational Integration

*** Consumer
- Who uses predictions: [role/team]
- How they receive them: [dashboard, list, API, email]
- Decision cadence: [daily, weekly, monthly]

*** Action
- What changes with a high-risk prediction: [specific action]
- Capacity constraint: [can act on top N per period]
- Cost of false positive: [wasted inspection, unnecessary follow-up]
- Cost of false negative: [missed violation, delayed response]

*** Deployment
- Scoring frequency: [real-time | batch daily | batch weekly]
- Latency requirement: [< X seconds | next morning is fine]
- Integration point: [existing system, new dashboard, API]

** Bias and Fairness Audit

*** Protected attributes
| Attribute | Source | Reference group | Concern |
|-----------+--------+-----------------+---------|
| [attr 1] | [table] | [majority group] | [disparate impact on...] |

*** Fairness metrics
- [ ] Equal precision across groups at operating threshold
- [ ] False positive rate parity
- [ ] Calibration across groups
- [ ] Demographic parity (if legally required)

*** Mitigation strategy
[How will bias be addressed if detected: threshold adjustment, feature removal, post-processing]

** Operationalization (triage-pg experiment.yaml)

*** triage-pg native: [Yes/No]   (No only for multi-class, RL, deep learning)
*** If native — map to the experiment.yaml blocks (see references/experiment-mapping.md):
- Problem type        → =problem_type= (classification | regression_ranking | regression | survival)
- Problem framing     → =task_framing= (early_warning | resource_prioritization | visit_level)
- Temporal structure  → =temporal_config= (decision point, horizon, label window, update frequency)
- Cohort definition   → =cohort_config= (name + SQL with the ={as_of_date}= placeholder)
- Label definition    → =label_config= (name + SQL with ={as_of_date}= / ={label_timespan}=)
- Feature families    → =feature_config= (the featurizer ER-graph — see =featurizer-dfs=)
- Model grid          → =grid_config= (sklearn class-path → hyperparameter lists)
- Baselines           → =grid_config= floor entries (the baseline catalog: =sklearn.dummy.*=,
  =triage.component.catwalk.baselines.*=; time-series floors also need the
  =history_query= / =target_history_lags= target-history keys)
- Sources / imputation → =sources= (version-pinned) / =imputation_config= (fit-free vs fit-based)
*** If residue (custom):
- Alternative framework: [sklearn pipeline / custom RL / deep learning]
- What to preserve from this methodology: temporal CV, precision@k evaluation, the
  cohort/label discipline, the bias audit.
```

## Baselines

Every formalization MUST include baselines. These are the "without ML" benchmarks
that the model must beat to justify deployment.

These are not prose-only: each one maps to a runnable `grid_config` entry from
triage-pg's baseline catalog (`sklearn.dummy.DummyClassifier` /
`DummyRegressor` for the prior, `BaselineRankMultiFeature` / `LinearRanker` /
`SimpleThresholder` for expert heuristics, the `baselines.timeseries` /
`baselines.survival` floors for forecasting and time-to-event), so the floor
lands on the same leaderboard as the models. `pg-ml-pipeline` and
`ml-implement` own putting them in the grid; this document decides *which*
floors are worth running.

```org
** Baselines

*** Prior (Base Rate)
What would the base rate be given your data and problem?

- Base rate: [X% of entities have label=1 in historical data]
- Interpretation: [Random selection would find a positive case X% of the time]
- At capacity k: [If we inspect top k entities randomly, expected positives = k × base_rate]

*** Common Sense / Current Practice
What they can do today without ML that's based on data?

1. [Rule-based approach: e.g., "inspect all containers from port X" — expected precision: Y%]
2. [Expert heuristic: e.g., "flag if value > threshold" — expected recall: Z%]
3. [Current manual process: e.g., "random sample" — precision@k: W%]

*** Minimum Viable Improvement
- Current best non-ML precision@k: [X%]
- Model must achieve precision@k: [> X% to justify deployment]
- Lift threshold: [model must be ≥ N× better than best baseline]
```

## Modeling Plan

Produce a summary table of key modeling choices. This is the compact "one-slide"
version of the formalization — useful for presentations and reviews.

```org
** Modeling Plan

| Choices | Value |
|---------+-------|
| Rows (unit of prediction — what and when?) | [entity_id × as_of_date, e.g., "facility as of the 1st of each month"] |
| Outcomes/Labels (what event, how far out?) | [label=1 if event within N days/months of as_of_date] |
| Features/Predictors | [high-level categories: demographics, history, spatial, temporal aggregations] |
| Training and Validation/Test Sets | [see temporal CV table below] |
| Model Selection Metric(s) | [precision@k%, recall@k%, where k = operational capacity] |
| Model Types to try | [DT, RF, ET, LR, XGB, ...] |
```

## Temporal Cross-Validation Pairs

Define the 3 most recent train/validation pairs. These will be implemented in
the experiment config but should be planned here.

```org
** Temporal Cross-Validation Pairs

List the 3 most recent sets (you will implement all of them in the config):

|   | Train Set |   |   |   | Validation Set |   |   |   |
| Pair ID | Earliest as_of | Latest as_of | Label start | Label end | Earliest as_of | Latest as_of | Label start | Label end |
|---------+----------------+--------------+-------------+-----------+----------------+--------------+-------------+-----------|
| 1 | [date] | [date] | [date] | [date] | [date] | [date] | [date] | [date] |
| 2 | [date] | [date] | [date] | [date] | [date] | [date] | [date] | [date] |
| 3 (most recent) | [date] | [date] | [date] | [date] | [date] | [date] | [date] | [date] |

*** Visual representation

#+begin_example
Pair 1: |===== Training =====|--gap--|=== Validation ===|--gap--|
Pair 2:    |======= Training =======|--gap--|=== Validation ===|--gap--|
Pair 3:       |========== Training ==========|--gap--|=== Validation ===|--gap--|
                                                                    ↑ today
#+end_example

- Gap = label window (ensures no label leakage)
- Training window: [expanding | sliding N months]
- Validation window: [M months]
```

## Model Grid (Status)

Plan which algorithms and hyperparameter grids to try. Track status as experiments run.

```org
** Model Grid

| Algorithm | Hyperparameter Grid | Status |
|-----------+---------------------+--------|
| Baseline (floor) | e.g. DummyClassifier: strategy: [prior]; BaselineRankMultiFeature: rules | Planned |
| DT | criterion: gini, splitter: best, max_depth: [1,2,5,None], min_sample_split: 10 | Planned |
| RF | n_estimators: [100,500,1000], max_depth: [5,10,None], min_samples_split: [10,25] | Planned |
| ET | n_estimators: [100,500,1000], max_depth: [5,10,None], criterion: [gini,entropy] | Planned |
| LR | C: [0.001,0.01,0.1,1], penalty: [l1,l2] | Planned |
| XGB | n_estimators: [100,500], max_depth: [3,5,7], learning_rate: [0.01,0.1] | Planned |

Status values: Planned → Running → Completed → Failed
```

The `grid_config` block of the triage-pg `experiment.yaml` takes these as sklearn
class-paths → hyperparameter lists; keep this table aligned with it. The
baseline row is mandatory — a grid without its floor cannot answer "does the
ML earn its complexity?"

## Critical Reminders

- **Formalize before implementing.** This document must exist before `pg-ml-pipeline` or `ml-implement` begins.
- **The label is a political choice.** What you call "positive" encodes who gets scrutiny. Make it explicit.
- **Cohort defines fairness scope.** If certain populations are excluded from the cohort, the model can't be evaluated for bias against them.
- **Capacity constraints matter more than accuracy.** If you can only inspect 100 facilities/month, precision@100 is the metric, not AUC.
- **Time horizon shapes everything.** A 7-day horizon and a 6-month horizon are fundamentally different problems even with the same entity and event.
- **Knowledge date vs occurred date.** Features use knowledge_date (when system learned). Labels use occurred_at (when it happened). This asymmetry simulates deployment.
- **Methodology is engine-agnostic; operationalization is triage-pg.** Keep §1–9 portable (teachable without triage-pg); bind only §10 to the substrate.
- Reference `references/problem-types.md` for detailed examples per problem type
- Reference `references/experiment-mapping.md` for the triage-pg `experiment.yaml` block mapping
