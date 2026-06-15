---
name: ml-formalization
description: >
  Formalize a predictive/ML problem BEFORE any implementation. This is the
  deliberation step — defining what to predict, for whom, when, and why, before
  writing code or SQL. Use this skill whenever the user wants to (1) define an ML
  problem from scratch — entity, event, label, cohort, prediction horizon, temporal
  structure, (2) classify a problem type — binary classification, regression, early
  warning, resource prioritization, visit-level, survival, or inspection targeting,
  (3) reason about label definitions, cohort eligibility, or temporal validation
  strategy, (4) assess Triage compatibility, (5) produce an org-mode problem
  definition document for courses, proposals, or handoff to ml-implement. Triggers
  on "formalize the ML problem", "define the prediction", "what are we predicting",
  "define the label", "define the cohort", "problem formulation", "problem type",
  "entity-event structure", "prediction horizon", "label window", "early warning
  system", "resource prioritization", "inspection targeting", "is this Triage
  compatible", "before we start building". Do NOT trigger when the user wants to
  write SQL, generate experiment configs, train models, or evaluate results — those
  are pg-ml-pipeline or ml-implement tasks. This skill produces a DOCUMENT, not code.
effort: high
---

# ML Problem Formalization

Produce a rigorous problem formulation document in org-mode — the ML equivalent
of `/or-formalization`. This document defines the *what*, *who*, *when*, and *how*
of a prediction problem **before** any code is written.

The output feeds into either:
- `pg-ml-pipeline` (if data is already in PostgreSQL)
- `ml-implement` (for Triage or custom implementation)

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
10. **Triage Compatibility Assessment** — Can this run on Triage? (see references)

## Problem Type Classification

Classify the problem into exactly one type. This determines label definition,
evaluation metrics, and implementation path.

### Binary Classification
- **Label**: 0/1 within a time window
- **Metrics**: precision@k%, recall@k%, AUC-ROC
- **Example**: Will this container be held for extended inspection within 7 days?
- **Triage compatible**: Yes

### Early Warning System
- **Label**: 0/1 — event occurs within prediction horizon
- **Metrics**: precision@k% with lead time, detection rate
- **Key difference from classification**: emphasis on *lead time* (how far in advance)
- **Example**: Will this facility have a critical violation in the next 6 months?
- **Triage compatible**: Yes (binary classification with long label window)

### Resource Prioritization / Inspection Targeting
- **Label**: 0/1 or severity score
- **Metrics**: precision@k% where k = inspection capacity, lift over random
- **Key difference**: hard capacity constraint — can only inspect top N
- **Example**: Which 100 facilities should we inspect this month?
- **Triage compatible**: Yes

### Visit-Level Prediction
- **Label**: outcome of a specific visit/interaction (not entity-level)
- **Metrics**: precision@k%, but entity = visit, not person/facility
- **Key difference**: entity is the *visit*, not the person/facility
- **Example**: Will this inspection visit find a violation?
- **Triage compatible**: Yes (entity = visit)

### Regression
- **Label**: continuous value within time window
- **Metrics**: RMSE, MAE, R², quantile loss
- **Example**: How many days until this container clears customs?
- **Triage compatible**: No — requires custom implementation (sklearn pipeline)

### Multi-class Classification
- **Label**: one of K categories
- **Metrics**: macro/micro F1, per-class precision/recall
- **Example**: What type of violation will be found?
- **Triage compatible**: No — requires custom implementation

### Survival / Time-to-Event
- **Label**: time until event (possibly right-censored)
- **Metrics**: concordance index, Brier score, calibration
- **Example**: When will this equipment fail?
- **Triage compatible**: No — requires lifelines or custom implementation

### Reinforcement Learning
- **Label**: reward signal from environment
- **Metrics**: cumulative reward, regret
- **Example**: Optimal inspection routing policy
- **Triage compatible**: No — requires RL framework

## Org-mode Output Format

```org
* ML Problem Formulation: [Name]
** Problem Statement

[One paragraph describing the decision this model supports, who uses it, and why.]

** Problem Type

- Type: [Binary Classification | Early Warning | Resource Prioritization | Visit-Level | Regression | Multi-class | Survival | RL]
- Triage compatible: [Yes/No]
- If No, implementation path: [sklearn pipeline | lifelines | custom RL | ...]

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

** Triage Compatibility Assessment

*** Compatible: [Yes/No]
*** Reason: [binary classification with temporal structure / regression not supported / etc.]
*** If yes:
- Entity maps to: [triage entity_id]
- Event maps to: [triage outcome]
- Label maps to: [triage label config]
- Temporal config maps to: [timechop parameters]
*** If no:
- Alternative framework: [sklearn pipeline / lifelines / custom]
- What Triage elements to preserve: [temporal CV, collate, evaluation at k%]
```

## Baselines

Every formalization MUST include baselines. These are the "without ML" benchmarks
that the model must beat to justify deployment.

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
| DT | criterion: gini, splitter: best, max_depth: [1,2,5,None], min_sample_split: 10 | Planned |
| RF | n_estimators: [100,500,1000], max_depth: [5,10,None], min_samples_split: [10,25] | Planned |
| ET | n_estimators: [100,500,1000], max_depth: [5,10,None], criterion: [gini,entropy] | Planned |
| LR | C: [0.001,0.01,0.1,1], penalty: [l1,l2] | Planned |
| XGB | n_estimators: [100,500], max_depth: [3,5,7], learning_rate: [0.01,0.1] | Planned |

Status values: Planned → Running → Completed → Failed
```

## Critical Reminders

- **Formalize before implementing.** This document must exist before `pg-ml-pipeline` or `ml-implement` begins.
- **The label is a political choice.** What you call "positive" encodes who gets scrutiny. Make it explicit.
- **Cohort defines fairness scope.** If certain populations are excluded from the cohort, the model can't be evaluated for bias against them.
- **Capacity constraints matter more than accuracy.** If you can only inspect 100 facilities/month, precision@100 is the metric, not AUC.
- **Time horizon shapes everything.** A 7-day horizon and a 6-month horizon are fundamentally different problems even with the same entity and event.
- **Knowledge date vs occurred date.** Features use knowledge_date (when system learned). Labels use occurred_at (when it happened). This asymmetry simulates deployment.
- Reference `references/problem-types.md` for detailed examples per problem type
- Reference `references/triage-compatibility.md` for Triage assessment checklist
