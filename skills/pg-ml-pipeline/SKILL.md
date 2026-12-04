---
name: pg-ml-pipeline
description: >
  Author the config blocks of a triage-pg experiment.yaml (Triage/DSSG
  methodology) on data already in PostgreSQL: cohort_config and label_config
  SQL with {as_of_date}/{label_timespan} placeholders, the feature_config
  ER-graph, and grid_config's baseline floor, with temporal-leakage discipline
  (knowledge_date vs occurred_date, as-of dates, base rates). Produces config
  and SQL; triage-pg runs it. Triggers on "set up the ML pipeline", "write the
  cohort_config", "write the label_config", "define the feature_config",
  "define entities and events", "what am I predicting", "write the cohort
  SQL", "write the label SQL", "as-of date", "base rate", or "now let's do ML"
  / "build a model for this" on clean PostgreSQL data. A document-only "define
  the label/cohort" is ml-formalization; running the full experiment.yaml is
  ml-implement. Data not loaded yet: pg-data-discovery. Production hardening:
  pg-data-stabilize.
effort: high
---

# PostgreSQL ML Pipeline (triage-pg config authoring)

This skill authors the ML problem definition — and the specific config blocks
that drive it — for **triage-pg** (`github.com/ccd-ia/triage-pg`), the
PostgreSQL-native rewrite of DSSG Triage. Its output is an `experiment.yaml`:
one config file that triage-pg runs end-to-end with a single CLI invocation.

The philosophy: an ML problem is not "train a model." It is a precise
definition of *who* you're predicting about (entities), *what* happened to
them (events), *when* you're making predictions (as-of dates), *what* you're
predicting (labels), *who* qualifies for prediction (cohorts), and *what*
information you're allowed to use (temporal features). Getting this right
matters more than model selection — and it is exactly the part triage-pg does
**not** do for you. This skill owns the *methodology*; triage-pg owns the
*execution*.

## Two layers: what this skill does vs. what triage-pg does

**This skill (methodology — you author it):**

- The problem statement (entity / event / decision point / action / horizon),
  including `problem_type` and the `task_framing` tag.
- The `cohort_config` SQL block (name + SQL with `{as_of_date}`).
- The `label_config` SQL block (name + SQL with `{as_of_date}` / `{label_timespan}`).
- The `feature_config` ER-graph (via the `featurizer-dfs` skill).
- The **baseline floor** entries of `grid_config` — every grid carries at least
  one trivial model per `problem_type` (Step 7), plus the target-history keys
  (`history_query` / `target_history_lags` / `history_series_width`) when
  time-series baselines are in the grid.
- The leakage discipline: `knowledge_date` vs `occurred_date`, states, base rates.

**triage-pg (execution — handed off, NOT authored here):**

- Temporal CV splits → the `temporal_config` block.
- Feature matrix / point-in-time aggregation → the featurizer, driven by
  `feature_config`.
- Model governance, predictions, evaluations → the per-project `triage.*` schema.
- Training → `uv run triage run <experiment.yaml> --project-path <dir>`.
- Evaluation / audition / bias audit → triage-pg's in-PG eval + the
  `ml-evaluate` skill.

Everything downstream of these config blocks is triage-pg's job. Do not
hand-roll a feature matrix, a temporal-split generator, a governance schema, or
a training loop — those existed in earlier versions of this skill and are now
dead weight.

## Pipeline Orchestration (hard requirement)

The config this skill authors feeds a **triage-pg** run, and that run must be
orchestrated, not launched by hand. The downstream `uv run triage run
<experiment.yaml>` is wrapped as a **Dagster** op (default) or a **Snakemake**
rule, with **dbt** owning the `raw → clean → ontology` SQL transformation layer
that produces the tables the cohort/label SQL reads from. Manual `psql -f ...`
or a bare `triage run` as a user-facing pipeline entrypoint is forbidden — wrap
it in a Dagster asset. `pg_cron` is reserved for in-database housekeeping only.
See `pipeline-check/references/orchestration-standard.md` for the full contract.

## Prerequisites

- Source data already in PostgreSQL as `raw → clean → ontology.*` tables
  (that's the `pg-data-discovery` skill's job — see Step 2). The cohort and
  label SQL you author here read from `ontology.*`.
- triage-pg installed and reachable via `uv run triage` in the project. New
  projects pin it in `pyproject.toml`:

  ```toml
  [project]
  dependencies = [
    "triage @ git+https://github.com/ccd-ia/triage-pg.git@v1.1.0",
  ]
  ```

  (match the tag to the current `version` in triage-pg's `pyproject.toml`).
  Optional extras when needed: `survival` (scikit-survival + in-PG C-index),
  `baselines` (statsmodels, for the exponential-smoothing time-series floors),
  `dashboard`, `oidc`, `cloud` (awscrt / botocore[crt]), plus `dev` / `test`
  for hacking on triage-pg itself. Bootstrap order in a fresh project database:
  `triage db upgrade` → `triage analyze-config <cfg>` → `triage run <cfg>`
  (`ml-implement` owns the run).
- Understanding of the domain: what decision will the model support?

## The canonical example

The reference config to imitate lives at
`~/projects/triage/example/dirtyduck/experiment.yaml` (siblings cover the other
problem types: `experiment-regression.yaml`, `experiment-survival.yaml`,
`experiment-eis.yaml`, `experiment-visits.yaml`, …). Its blocks:
`problem_type`, `task_framing`, `temporal_config`, `cohort_config`,
`label_config`, `feature_config`, `grid_config`, `sources`,
`imputation_config`. This skill authors `problem_type` and `task_framing`
(via Step 1), `cohort_config`, `label_config`, `feature_config`, and the
baseline floor of `grid_config` (Step 7); the rest are triage-pg / featurizer
concerns you pass through. The authoritative key-by-key reference is
`~/projects/triage/docs-site/src/content/docs/reference/configuration.md`
(drift-guarded by a test — trust it over older docs); the validator warns on
any top-level key it doesn't know.

## Step-by-step workflow

The workflow mirrors the problem-definition process used in DSSG projects and
codified in Triage. The concrete deliverable is the set of `experiment.yaml`
config blocks below.

### Step 1: Define the problem statement

Before writing any config, answer these questions with the user. These are the
most important decisions in the entire ML pipeline — everything else follows
from them, and they map directly onto `problem_type` + `temporal_config` +
`label_config`.

Read `references/problem_definition.md` for detailed guidance on each question.

**The five questions:**

1. **Entity**: What are we predicting about?
   - A container, a person, a legal case, an electoral section, a facility
   - Must have a stable identifier across time
   - Example: "containers arriving at Manzanillo port"

2. **Event/outcome**: What happens that we want to predict?
   - Must be observable, time-stamped, binary or quantifiable
   - Example: "container is held for extended inspection (>72 hours)"

3. **Decision point**: When do we need the prediction?
   - The moment when someone must act on the prediction — the *as-of date*
   - Example: "at the moment the container arrives at port"

4. **Action**: What will someone do differently with the prediction?
   - This determines whether the model is useful at all
   - Example: "prioritize high-risk containers for immediate inspection"

5. **Time horizon**: How far into the future are we predicting?
   - The label window — how long after the decision point do we observe the
     outcome? This becomes `{label_timespan}` in `label_config` and
     `training_label_timespans` in `temporal_config`.
   - Example: "within 7 days of arrival"

The answers set `problem_type` — one of `classification`, `regression_ranking`
(the primary continuous path: rank entities by the predicted value),
`regression`, or `survival` (all four are fully runnable in triage-pg) — and
seed the `temporal_config` block that triage-pg owns (see Step 5). They also
set the identity-neutral **`task_framing`** tag — `early_warning` |
`resource_prioritization` | `visit_level` — which names the observation regime
(who gets a label and why) without changing the experiment's identity.

### Step 2: Source data lives in ontology.* (pg-data-discovery's job)

This skill does **not** build the ontology. Getting source files into
`raw → clean → ontology.*` tables is the `pg-data-discovery` skill's
responsibility. The `cohort_config` and `label_config` SQL you author in
Steps 3–4 read from `ontology.entities` and `ontology.events`.

If the data isn't in `ontology.*` yet, stop and run `pg-data-discovery` first.
Read `references/ontology_patterns.md` for what the ontology tables look like
and the entity/event conventions the cohort and label SQL depend on.

### Step 3: Author the cohort_config block

The cohort determines *who is eligible for prediction at each as-of date*. Not
every entity is eligible at every time point — a container that hasn't arrived
yet is not in the cohort. In triage-pg this is the `cohort_config` block: a
**name** plus a **SQL query** with an `{as_of_date}` placeholder that returns
the eligible `entity_id`s as of that date.

Read `references/cohort_patterns.md` for the common patterns (activity windows,
state membership, first-seen gating). `scripts/create_cohort.sql` is kept as a
worked SQL example of an activity-window cohort — read it as a template for the
SQL you drop into the `query:` field below; it is no longer executed as a
pipeline step.

```yaml
cohort_config:
  name: active_containers
  query: |
    select e.entity_id
    from ontology.entities as e
    where e.entity_type = 'container'
      and exists (
        select 1 from ontology.events ev
        where ev.entity_id = e.entity_id
          and ev.event_type = 'arrival'
          and ev.occurred_at <= {as_of_date}::timestamptz
      )
      and not exists (
        select 1 from ontology.events ev
        where ev.entity_id = e.entity_id
          and ev.event_type = 'departure'
          and ev.occurred_at <= {as_of_date}::timestamptz
      )
```

triage-pg iterates this query over every as-of date in `temporal_config` to
build the cohort — you write the SQL once with the placeholder, triage-pg does
the temporal fan-out.

### Step 4: Author the label_config block

The label encodes the outcome we're predicting. It must respect temporal
boundaries: the label is computed from events that occur *after* the as-of
date, within the label window. In triage-pg this is the `label_config` block: a
**name** plus a **SQL query** with `{as_of_date}` and `{label_timespan}`
placeholders that returns `(entity_id, outcome)` for the cohort.

```yaml
label_config:
  name: extended_inspection
  query: |
    select
      entity_id,
      bool_or(event_type = 'extended_inspection')::integer as outcome
    from ontology.events
    where {as_of_date}::timestamptz < occurred_at
      and occurred_at < {as_of_date}::timestamptz + {label_timespan}
    group by entity_id
```

Read `references/label_patterns.md` for binary, multiclass, regression, and
survival-time label definitions, and `references/cohort_label_temporal.md` for
how cohort, label, and as-of date interlock. The critical rule: labels filter
on `occurred_at` (the outcome window looks *forward*), while features filter on
`knowledge_date` (see Critical rules). triage-pg runs this query per as-of date
and joins it to the cohort.

### Step 5: Temporal splits → handed to triage-pg (temporal_config)

You do **not** generate temporal splits. Fill the `temporal_config` block with
the windows implied by Step 1's answers and hand it to triage-pg, which owns
the entire temporal cross-validation machinery (as-of dates, train/test
boundaries, training histories, label timespans).

```yaml
temporal_config:
  feature_start_time: '2020-01-01'
  feature_end_time:   '2024-06-01'
  label_start_time:   '2020-01-01'
  label_end_time:     '2024-06-01'
  model_update_frequency: '3month'
  training_as_of_date_frequencies: '3month'
  training_label_timespans: ['7day']
  test_as_of_date_frequencies: '3month'
  test_durations: '0day'
  test_label_timespans: ['7day']
  max_training_histories: '5year'
```

Read `references/temporal_cv.md` for the *methodology* behind temporal CV (why
random splits leak, what the windows mean) — kept as background; the mechanics
are triage-pg's.

### Step 6: Feature groups → the feature_config ER-graph (featurizer)

Features are **not** hand-written SQL in this skill. They are declared as the
`feature_config` ER-graph and synthesized by **featurizer** (PG-native Deep
Feature Synthesis) when triage-pg runs. Use the **`featurizer-dfs`** skill to
author `feature_config`: it emits point-in-time-correct feature SQL indexed by
`(as_of_date, entity_id)` that joins straight onto the cohort/label the config
above defines.

The `feature_config` block declares the target entity, child event entities
(with a `temporal_ix` = their knowledge date), the variables to featurize, the
parent/child relationships, and the aggregation `intervals` (ISO-8601, e.g.
`P1M`, `P3M`, `P6M`). See the canonical `experiment.yaml` for the full shape.

```yaml
feature_config:
  target: containers
  max_depth: 2
  intervals: [P1M, P3M, P6M]
  entities:
    - alias: containers
      id: entity_id
      table: ontology.entities
      variables:
        origin_port:   { type: categorical, role: categorical }
        commodity_code: { type: categorical, role: categorical }
    - alias: events
      id: ~
      table: ontology.events
      temporal_ix: knowledge_date   # when the system learned of the event
      variables:
        event_type: { type: categorical }
  relationships:
    - parent: { entity: containers, key: entity_id }
      child:  { entity: events,     key: entity_id }
      temporal: { mode: as_of }
```

Read `references/feature_patterns.md` for the *methodology* behind aggregation
windows and point-in-time correctness — kept as background; the generation is
featurizer's.

### Step 7: Put a floor in the grid (baselines)

**Every grid carries a baseline for its `problem_type`** — a deliberately
trivial model that runs through the same cohort → features → matrices → train
→ evaluate pipeline and lands on the same leaderboard, so the project can
answer "does the ML earn its complexity?" Baselines are **opt-in**: nothing is
auto-injected, so a grid without one has no metric floor. Add at least one
`grid_config` entry from the catalog
(`~/projects/triage/src/triage/component/catwalk/baselines/`, documented in
`~/projects/triage/docs-site/src/content/docs/reference/baselines.md`):

- **classification** — `sklearn.dummy.DummyClassifier` (`strategy: [prior]`,
  the base-rate floor), plus the expert-heuristic rankers
  `triage.component.catwalk.baselines.rankers.BaselineRankMultiFeature` /
  `LinearRanker` / `PercentileRankOneFeature` and rule-based
  `thresholders.SimpleThresholder`.
- **regression / regression_ranking** — `sklearn.dummy.DummyRegressor`
  (`mean` / `median` / `quantile`, the cross-sectional floor) and the
  time-series floors in `baselines.timeseries`: the lag family
  (`Persistence`, `PromedioDisponible`, `MovingAverage`, `Drift` — read the
  reserved `_target_lag_*` columns, no extra query needed) and the raw-series
  family (`SeasonalNaive`, `ETS`, `HoltWinters`, `Croston`, `CrostonSBA` —
  **require** a `history_query`; ETS/HoltWinters need the `baselines` extra).
- **survival** — `baselines.survival.KaplanMeierBaseline` /
  `NelsonAalenBaseline` / `MarginalHazardBaseline` (marginal risk, C-index
  ≈ 0.5 floor) and `SingleFeatureCox` (needs the `survival` extra).

```yaml
grid_config:
  'sklearn.ensemble.RandomForestClassifier': { n_estimators: [100, 500] }
  # the floor: does the forest beat a constant-prior guess / the expert rule?
  'sklearn.dummy.DummyClassifier': { strategy: ['prior'] }
  'triage.component.catwalk.baselines.rankers.BaselineRankMultiFeature':
    rules: [[{feature: inspections_count_P6M, low_value_high_score: false}]]
```

For the time-series floors, also author the **target-history keys** —
`target_history_lags` (lag family, default 12), `history_query` +
`history_series_width` (raw-series family, default 24). This is a **leakage
boundary**, the one place a config can quietly teach the floor to see the
future: a windowed label is admissible as a lag only where
`t + w <= as_of_date`, and the raw-series `history_query` may only select rows
with `knowledge_date < {as_of_date}`. Both shapes ride as reserved columns
(`_target_lag_*`, `_hist_*`) excluded from the feature set and from
imputation, so no real model trains on the label's own lags. Read
`~/projects/triage/docs-site/src/content/docs/concepts/target-history.md`
before authoring a `history_query`.

The floor is informative in both directions — in the DirtyDuck tutorial the
heuristic `BaselineRankMultiFeature` **beats the ML** at precision@100 (0.403
vs 0.388, though the ML wins on AUC), while on chicago311 the ML crushes the
same heuristic (AUC ≈ 0.87 vs 0.57). You only learn which story your project
tells if the floor is in the grid.

### Step 8: Everything downstream → triage-pg

The remaining blocks (the real estimators in `grid_config`, `sources`,
`imputation_config`, the optional `evaluation` metric selection) are
triage-pg / featurizer pass-through — copy the shapes from the canonical
`experiment.yaml`. Then hand the whole config to triage-pg:

- **Model governance, predictions, evaluations** → land in the per-project
  **`triage.*`** schema (models / predictions / evaluations). You query that
  schema; you do not create it.
- **Training** → `uv run triage run <experiment.yaml> --project-path <dir>`,
  wrapped as a Dagster op (see Pipeline Orchestration).
- **Evaluation, audition, bias audit** → triage-pg's in-PG eval, then the
  **`ml-evaluate`** skill for model selection and subgroup fairness.

Read `references/training_patterns.md` and `references/evaluation_patterns.md`
for the *methodology* behind training and evaluation — both kept as background;
the execution is triage-pg's.

## The output: a triage-pg experiment.yaml

Assembling Steps 1–8, the deliverable is a single `experiment.yaml`. The blocks
this skill authors are `cohort_config`, `label_config`, `feature_config`, and
the baseline floor of `grid_config` (plus the `problem_type` / `task_framing` /
`temporal_config` framing from Step 1). Skeleton:

```yaml
problem_type: classification            # Step 1 (classification | regression_ranking | regression | survival)
task_framing: resource_prioritization   # Step 1 (early_warning | resource_prioritization | visit_level)

temporal_config:                        # Step 1 → handed to triage-pg
  # ... windows from Step 5 ...

cohort_config:                          # Step 3 (this skill authors)
  name: active_containers
  query: | ...                          # {as_of_date} placeholder

label_config:                           # Step 4 (this skill authors)
  name: extended_inspection
  query: | ...                          # {as_of_date} / {label_timespan} placeholders

feature_config:                         # Step 6 (via featurizer-dfs)
  target: containers
  # ... ER-graph ...

grid_config:                            # real estimators: pass-through;
  # ... real estimators ...             # Step 7 floor: this skill authors it
  'sklearn.dummy.DummyClassifier': { strategy: ['prior'] }

# Step 7, only when time-series floors are in the grid (leakage-bounded):
# target_history_lags: 12
# history_series_width: 24
# history_query: | select entity_id, ... where knowledge_date < {as_of_date} ...

sources:          [ ... ]               # triage-pg pass-through
imputation_config: { ... }              # triage-pg pass-through
evaluation:       { ... }               # optional metric selection (e.g. pinball@τ for regression)
```

Run it with:

```bash
uv run triage run experiment.yaml --project-path <dir>
```

(wrapped as a Dagster op — never a bare user-facing invocation).

## Critical rules (methodology — these are why the skill exists)

- **knowledge_date, not occurred_at, for features.** Events have two timestamps:
  `occurred_at` (when it happened) and `knowledge_date` (when the system learned
  about it). Features must filter on `knowledge_date < as_of_date` — in the
  `feature_config` ER-graph this is the child entity's `temporal_ix`. Labels
  filter on `occurred_at` (the forward window in `label_config`). This asymmetry
  is intentional — it simulates real deployment. Read
  `references/states_knowledge_date.md` for full documentation.

- **Ontology before cohort/label.** Never write cohort/label SQL against clean
  tables. The ontology (entities + events) provides the semantic layer that
  makes temporal boundaries enforceable. Building it is pg-data-discovery's job.

- **Cohort before labels.** The cohort defines who is eligible for prediction at
  each as-of date. Without a cohort, you get label leakage from entities that
  couldn't possibly have been predicted at that time. In the config,
  `cohort_config` gates `label_config`.

- **Temporal boundaries are sacred.** Every feature must use only events where
  `knowledge_date < as_of_date` (enforced by the featurizer via `temporal_ix`).
  Every label must use only events where `occurred_at > as_of_date` (within the
  label window, enforced by your `label_config` SQL). No exceptions.

- **Multiple label formulations.** Author more than one `label_config` variant
  when the useful outcome is ambiguous, and compare which formulation is most
  useful for the action. triage-pg records which label each model was trained
  with in the `triage.*` schema.

- **The experiment.yaml is the source of truth.** If someone asks "what did this
  model predict, and how?" — the answer is in the `experiment.yaml` and the
  `triage.*` schema entry, not in a Jupyter notebook.

- **Check base rates before you trust anything.** The positive-class base rate
  at each as-of date (from the cohort + label) is the floor a model must beat.
  A drifting base rate over time is a signal that the label or cohort definition
  is unstable — inspect it before modeling. Read
  `references/cohort_label_temporal.md`.

- **Every grid carries a floor.** A grid without a baseline for its
  `problem_type` cannot answer "does the ML earn its complexity?" — add one in
  Step 7 before handing the config off. The base-rate check above is the
  eyeball version; the baseline in the grid is the version that lands on the
  leaderboard next to the real models.

- **Target history is a leakage boundary.** The reserved `_target_lag_*` /
  `_hist_*` columns the time-series baselines consume are admissible only
  where the label window has closed (`t + w <= as_of_date`) or the sidecar row
  was knowable (`knowledge_date < as_of_date`), and they are excluded from
  features and imputation. A `history_query` without the knowledge-date filter
  hands the floor the future and deceptively lowers the bar for every model in
  the grid.
