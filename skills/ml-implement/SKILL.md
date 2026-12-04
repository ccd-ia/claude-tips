---
name: ml-implement
description: >
  Implement an ML formulation as runnable CODE: author the triage-pg
  `experiment.yaml` (problem_type, task_framing, temporal_config, cohort/label
  queries, feature_config, grid_config with its baseline floor, sources) and
  run it with the `triage` CLI — `triage db upgrade`, `triage analyze-config`,
  `uv run triage run` — optionally as a Dagster op. A custom
  sklearn/scikit-survival pipeline only for what triage-pg cannot express
  (multi-class, reinforcement learning, deep learning). Use once an
  ml-formalization document exists. Triggers on "implement the ML problem",
  "author the experiment config", "run the experiment", "triage run", "build
  the pipeline", "train the model", "generate the experiment.yaml", "custom
  sklearn pipeline", "multi-class residue", "deep-learning path". Not for
  formalizing (ml-formalization), SQL features or ontology (pg-ml-pipeline),
  reading evaluation and bias audit (ml-evaluate), or optimization models
  (or-implement).
effort: high
---

# ML Implementation

Take an ML problem formulation (from `/ml-formalization`) and implement it as
a runnable pipeline. This is the ML equivalent of `/or-implement`.

Our ML substrate is **triage-pg** (`github.com/ccd-ia/triage-pg`, checked out
at `~/projects/triage`) — a PostgreSQL-native rewrite of DSSG Triage on uv /
psycopg3 / Python 3.12. It is headless-complete: its entire public surface is
ONE `experiment.yaml` config plus the `triage` CLI. There is **no** Docker
image to build, no experiment-container to stand up, no AWS wiring in the
default path — you author a config and run it.

New projects depend on it with a git tag pin in `pyproject.toml`:

```toml
[project]
dependencies = [
  "triage @ git+https://github.com/ccd-ia/triage-pg.git@v1.1.0",
]
```

Match the tag to the current `version` in triage-pg's `pyproject.toml`.
Optional extras, pulled only when the problem needs them: `survival`
(scikit-survival, for the survival problem_type), `baselines` (statsmodels,
for the ETS / Holt–Winters time-series floors), `dashboard` (FastAPI webapp),
`oidc`, `cloud` (awscrt / botocore[crt] for the AWS Batch submit path), and
`dev` / `test` for working on triage-pg itself.

## Pipeline Orchestration (hard requirement)

The training pipeline — data pull, feature engineering, cohort construction,
model training, evaluation, artifact persistence — must run inside **Dagster**
(default, asset-based, Python-native) or **Snakemake** with **dbt** as the SQL
transformation layer. Manual `python train.py` / `python evaluate.py` as
user-facing entrypoints are forbidden. For the triage-pg path, the entire
`uv run triage run experiment.yaml …` invocation is wrapped as a **single
Dagster op** (or one Snakemake rule) whose upstream dependency is the
`ontology` asset (produced by `pg-ml-pipeline`) and whose downstream consumers
read the `triage.*` results schema. `triage db upgrade` is a one-time schema
migration op that runs before the first `triage run`. `pg_cron` stays out of
the training DAG. See `pipeline-check/references/orchestration-standard.md` for
the full contract, the audit checklist, and the Dagster-vs-Snakemake decision
guide.

## Decision Flow

```
ml-formalization document exists?
├── No → Run /ml-formalization first
└── Yes → What problem type?
    ├── classification / regression_ranking / regression / survival
    │        → Path A: triage-pg (author experiment.yaml, triage run)
    └── multi-class / reinforcement learning / deep learning
             → Path B: custom uv-native pipeline (only what triage-pg can't do)
```

triage-pg natively supports **classification, regression_ranking, regression,
and survival** on one ranking/prioritization spine — all four are fully
runnable, including survival (scikit-survival estimators via the `survival`
extra, C-index evaluated in-PG). Those all go through Path A. The custom
Path B is now ONLY the residue triage-pg cannot express: **multi-class,
reinforcement learning, deep learning**. Regression and survival are NOT
custom anymore — do not build a lifelines/sklearn pipeline for them; point
them back at Path A.

## Path A: triage-pg (Default)

Use for classification, regression_ranking, regression, and survival. The
source data must already be in the `raw → clean → ontology` schemas
(produced by `pg-data-discovery` / `pg-ml-pipeline`); Path A consumes
`ontology.entities` and `ontology.events`, it does not load raw data.

### Step 1: Read the formalization and its experiment mapping

Load the org-mode formalization document (from `/ml-formalization`) and the
`experiment.yaml` field mapping (from `/pg-ml-pipeline`). Extract:

- Problem type → `problem_type`
- Problem framing (early warning / resource prioritization / visit-level)
  → `task_framing`
- Entity, outcome, decision point, label window → `cohort_config` / `label_config`
- Cohort criteria → `cohort_config.query`
- Feature families → `feature_config` (featurizer ER-graph)
- Temporal validation parameters → `temporal_config`
- Model grid **and its baseline floor** → `grid_config`
- Data sources → `sources` (for the derivation-DAG pins)
- Evaluation metrics, capacity constraints, bias-audit plan → read post-run
  via `/ml-evaluate` (evaluation runs in-PG)

### Step 2: Author the `experiment.yaml`

The config is the single source of truth. The canonical example is
`~/projects/triage/example/dirtyduck/experiment.yaml`. The authoritative
key-by-key reference is
`~/projects/triage/docs-site/src/content/docs/reference/configuration.md` —
it is drift-guarded by a test, so trust it over any older doc. The validator
(`triage analyze-config`) warns on any top-level key outside the known set.
The top-level blocks:

- **`problem_type`** — `classification` | `regression_ranking` (the primary
  continuous path: rank by predicted value) | `regression` | `survival`.
  All four are fully runnable.
- **`task_framing`** — optional, identity-neutral tag naming the observation
  regime: `early_warning` | `resource_prioritization` | `visit_level`.
- **`temporal_config`** — `feature_start_time` / `feature_end_time` /
  `label_start_time` / `label_end_time`, `model_update_frequency`,
  `training_as_of_date_frequencies`, `training_label_timespans`,
  `test_as_of_date_frequencies`, `test_durations`, `test_label_timespans`,
  `max_training_histories`. This is the temporal-CV block — no leakage between
  feature and label windows.
- **`cohort_config`** — `name` + `query` (parameterized with `{as_of_date}`),
  returning the `entity_id`s eligible at each as-of date.
- **`label_config`** — `name` + `query` (parameterized with `{as_of_date}` and
  `{label_timespan}`), returning `(entity_id, outcome)`. Survival labels carry
  the optional `(duration, event_observed)` columns.
- **`feature_config`** — the featurizer ER-graph: `target` entity, `max_depth`,
  ISO-8601 aggregation `intervals` (e.g. `P1M`, `P3M`, `P6M`), the `entities`
  (with `variables` / `role` / `vocabulary`), and `relationships` (parent/child
  with `temporal.mode: as_of`). Optional `feature_groups` (nested under
  `feature_config`) expand ONE experiment into several Runs, one per feature
  subset.
- **`grid_config`** — sklearn estimator paths mapped to hyperparameter lists,
  e.g. `sklearn.ensemble.RandomForestClassifier`,
  `sklearn.tree.DecisionTreeClassifier`, and triage's
  `triage.component.catwalk.estimators.classifiers.ScaledLogisticRegression`
  (minmax-scaler + LR, so coefficients are comparable on [0,1]-scaled features).
  **Every grid carries a baseline floor for its `problem_type`** — see
  "Grid assembly: the baseline floor" below.
- **`sources`** — declare each source relation with `knowledge_date_column`,
  a static `version_label` (so re-runs are idempotent), `role`, and an optional
  `type_column`, so the derivation DAG can pin the data.
- **`imputation_config`** — per-column-type fill strategy (`zero_noflag` for
  counts, `zero` for the rest — fit-free, safe on train and test equally).
- **`evaluation`** — optional metric selection per problem family. The
  regression default is `[rmse, mae, r2, pinball@0.5, pinball@0.8,
  pinball@0.95]`; `pinball@<τ>` is the quantile loss (lower is better —
  audition ranks it ascending automatically).
- **`history_query`** / **`target_history_lags`** / **`history_series_width`**
  — the point-in-time target-history path the time-series baselines consume
  (see the baseline-floor section below). Only needed when those floors are in
  the grid.

For regression/survival variants, start from the sibling examples
(`experiment-regression.yaml`, `experiment-survival.yaml`, and the
`experiment-pure-regression.yaml` / `experiment-eis.yaml` /
`experiment-visits.yaml` framings) rather than hand-
editing the classification config — the `problem_type`, label columns, and
`evaluation` metric block differ.

#### Grid assembly: the baseline floor

Baselines are deliberately trivial models that run through the same pipeline
and land on the same leaderboard, setting the score a real model must clear to
have earned its complexity. They are **opt-in** — nothing is auto-injected —
so grid assembly is where the floor gets in or doesn't. **Assemble every grid
with at least one baseline for its `problem_type`.** The catalog lives in
`~/projects/triage/src/triage/component/catwalk/baselines/` and is documented
in `~/projects/triage/docs-site/src/content/docs/reference/baselines.md`:

| problem_type | Floor entries |
|---|---|
| classification | `sklearn.dummy.DummyClassifier` (`strategy: [prior]`); heuristic rankers `…baselines.rankers.BaselineRankMultiFeature` / `LinearRanker` / `PercentileRankOneFeature`; rule-based `…baselines.thresholders.SimpleThresholder` |
| regression / regression_ranking | `sklearn.dummy.DummyRegressor` (`mean`/`median`/`quantile`); lag family `…baselines.timeseries.Persistence` / `PromedioDisponible` / `MovingAverage` / `Drift`; raw-series family `…baselines.timeseries.SeasonalNaive` / `ETS` / `HoltWinters` / `Croston` / `CrostonSBA` |
| survival | `…baselines.survival.KaplanMeierBaseline` / `NelsonAalenBaseline` / `MarginalHazardBaseline` (C-index ≈ 0.5 floor); `SingleFeatureCox` |

(`…` = `triage.component.catwalk`.)

Wiring notes:

- The **lag family** reads the reserved `_target_lag_*` columns — set
  `target_history_lags: N` (default 12), no query needed. The **raw-series
  family** requires a top-level `history_query` (a per-entity periodic series,
  e.g. monthly counts, filtered to `knowledge_date < {as_of_date}` — this is a
  leakage boundary, enforced at run start) capped by `history_series_width`
  (default 24). ETS / HoltWinters additionally need the `baselines` extra.
- These history columns are excluded from the feature set and from imputation,
  so real models never train on the label's own lags.
- The floor cuts both ways, which is the point: in the DirtyDuck tutorial the
  heuristic `BaselineRankMultiFeature` beats the ML at precision@100 (0.403 vs
  0.388) while the ML wins on AUC; on chicago311 the ML crushes the same
  heuristic (AUC ≈ 0.87 vs 0.57). Either verdict is only visible if the
  baseline is in the grid.

### Step 3: Run it

DB connection is env-first (`DATABASE_URL` / `PG*`, loaded by direnv from
`.envrc`) or `--dbfile <db>.yaml`. From a project that pins triage-pg (or
`~/projects/triage` itself, where `just install` = `uv sync --extra dev`):

```bash
uv sync                                        # install the pinned triage-pg (+ extras)
triage db upgrade                              # create the per-project triage.* schema (alembic)
triage analyze-config experiment.yaml          # cheap dry-run: split counts + grid size, touches no data
uv run triage run experiment.yaml \
    --project-path /tmp/run \
    --profile local
```

- `triage db upgrade` creates the `triage.*` results schema (models,
  predictions, evaluations, runs) via alembic. Run once per project database.
- `triage analyze-config` is a dry-run: it reports the temporal-split count and
  the total grid size (models × splits) so you catch a runaway grid before
  spending compute — no data is read or written.
- `uv run triage run` executes the whole pipeline end-to-end
  (cohort → labels → matrix → model → eval) in-process under `--profile local`.
  Flags:
  - `--project-path <dir>` — where Parquet matrices + joblib models land
    (local profile).
  - `--profile local|cloud` — `local` runs in-process; `cloud` submits one AWS
    Batch job and returns a `job_id` (out of scope for the default path).
  - `--random-seed <int>` — deterministic seed stored on the run and passed to
    models (default `0`).
  - `--cache-policy exact|logical` — artifact cache reuse policy (default
    `exact`).

Results — models, predictions, evaluations, runs — land in the per-project
**`triage.*`** schema. That schema is owned by `/ml-evaluate`; do not query it
ad-hoc here.

### Step 4: Evaluate and audit (via `/ml-evaluate`)

Evaluation metrics (precision@k, recall@k, AUC, average precision; regression
RMSE/MAE/R² plus the quantile loss `pinball@<τ>` — a loss, ranked ascending by
audition; the survival C-index) and the fairness/bias metrics run **in-PG
during the run** as PL/pgSQL functions and views over `triage.predictions`
— triage-pg does NOT stand up Aequitas-in-Docker. Read the
leaderboard, the per-model evaluations, and the bias audit through the
`/ml-evaluate` skill and triage-pg's dashboard (`just serve`, then the model /
audition views). Do not re-implement evaluation in this skill.

## Path B: Custom Pipeline (residue only)

Use ONLY for problem types triage-pg cannot express: **multi-class,
reinforcement learning, deep learning**. This is not a Triage alternative and
not a place for regression or survival (those are Path A / triage-pg-native).
It is "the small amount triage-pg can't do."

**Principle**: even off the triage-pg spine, keep its discipline — temporal
cross-validation with no feature/label leakage, cohort and label defined in
SQL, evaluation at k% (or the problem-appropriate ranking metric), a bias audit
over the protected attributes from the formalization, and governance logging of
every model / prediction / evaluation to PostgreSQL.

### Structure

A uv-native project (uv / ruff / ty / pytest), psycopg3 for the data layer, the
model layer swapped for the residue framework:

```
project/
├── pyproject.toml              # uv project with ML deps (sklearn / torch / RL libs)
├── src/
│   ├── __init__.py
│   ├── temporal.py             # temporal cross-validation (no leakage)
│   ├── cohort.py               # cohort generation (SQL)
│   ├── labels.py               # label generation (SQL)
│   ├── features.py             # feature generation
│   ├── matrix.py               # feature-matrix assembly
│   ├── train.py                # model training (multi-class / RL / DL)
│   ├── evaluate.py             # evaluation at k% + problem-appropriate metrics
│   ├── bias_audit.py           # subgroup analysis at the operating threshold
│   └── governance.py           # log models, predictions, evaluations to PG (psycopg3)
├── sql/
│   ├── 00_create_schemas.sql   # governance results schema
│   ├── cohort.sql
│   └── labels.sql
└── notebooks/
    └── exploration.org
```

`train.py` / `evaluate.py` are **Dagster ops / Snakemake rules**, never
user-facing entrypoints (the orchestration rule applies to Path B too).

### Problem-Specific Implementations

#### Multi-class

```python
# Decompose into one-vs-rest if beneficial, or use a native multi-class estimator.
from sklearn.multiclass import OneVsRestClassifier
from sklearn.metrics import classification_report, confusion_matrix
```

Evaluation: macro/micro/weighted F1, per-class precision/recall/F1/support,
confusion matrix. See `references/non-triage-patterns.md` for the full
`evaluate_multiclass` implementation.

#### Reinforcement Learning

```python
# Sequential-decision problems: an environment + policy, not a single scored matrix.
# Keep the SQL cohort/label discipline for the offline evaluation set and log
# every policy version + its off-policy evaluation to the governance tables.
```

Evaluation: off-policy estimators (IPS / doubly-robust) on the held-out
temporal slice, plus the operational ranking metric at capacity where the
policy induces a ranking.

#### Deep Learning

```python
# When tabular features aren't enough (images, text, sequences).
import torch
from torch.utils.data import DataLoader

# Still use:
# - temporal cross-validation from temporal.py
# - cohort/label logic from SQL
# - evaluation at k% from evaluate.py
# - bias audit from bias_audit.py
# - governance logging to PostgreSQL (psycopg3)
```

### Governance logging (psycopg3)

Every model, prediction, and evaluation is logged to a PostgreSQL results
schema — the Path-B analogue of triage-pg's `triage.*` tables. Use psycopg3
(`import psycopg`, `from psycopg.rows import dict_row`), parameterized SQL, and
env-first credentials:

```python
import os
import psycopg
from psycopg.rows import dict_row

conninfo = os.environ.get("DATABASE_URL")
if not conninfo:
    raise RuntimeError(
        "DATABASE_URL not set — verify direnv loaded .envrc in this directory "
        "(or set PGHOST/PGDATABASE/PGUSER/PGPASSWORD)."
    )

with psycopg.connect(conninfo, row_factory=dict_row) as conn:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO results.model_registry
                (model_type, hyperparameters, split_id, metrics,
                 experiment_config_hash, trained_at)
            VALUES (%(model_type)s, %(hyperparams)s, %(split_id)s, %(metrics)s,
                    %(config_hash)s, now())
            RETURNING model_id
            """,
            params,
        )
        model_id = cur.fetchone()["model_id"]
    conn.commit()
```

The full custom-pipeline patterns (temporal CV, multi-class evaluation,
governance, bias audit) live in `references/non-triage-patterns.md`.

## Validation Checklist

- [ ] Formalization document exists and is referenced
- [ ] Problem type routed correctly — classification/regression/survival →
      Path A (triage-pg); multi-class/RL/deep-learning → Path B (custom)
- [ ] Source data is in `raw → clean → ontology` before Path A runs
- [ ] triage-pg pinned to a release tag in `pyproject.toml`, with only the
      extras the problem needs (`survival`, `baselines`, …)
- [ ] `experiment.yaml` authored from the formalization + `pg-ml-pipeline` mapping
- [ ] `grid_config` carries a baseline floor for its `problem_type`
- [ ] Time-series floors (if any) have `target_history_lags` and, for the
      raw-series family, a `history_query` filtered to
      `knowledge_date < {as_of_date}`
- [ ] `triage analyze-config` run as a dry-run before `triage run` (grid size
      sane, no unknown-key warnings)
- [ ] Temporal config prevents feature/label leakage
- [ ] Features use the knowledge date; labels use the label window
- [ ] Cohort excludes entities not eligible at the as-of date
- [ ] `triage run` executed with `--project-path` and `--profile local`
- [ ] Results read from `triage.*` via `/ml-evaluate` (in-PG eval + bias)
- [ ] For Path B: evaluation at k%, bias audit over protected attributes,
      governance logging to PostgreSQL (psycopg3)
- [ ] The `triage run` invocation (or Path-B training) runs as a Dagster op /
      Snakemake rule, not a bare `python` entrypoint

## References

- `references/non-triage-patterns.md` — custom-pipeline patterns for the
  multi-class / RL / deep-learning residue (temporal CV, evaluation, governance,
  bias audit)
- `~/projects/triage/example/dirtyduck/experiment.yaml` — canonical experiment
  config (classification); see the `-regression` / `-survival` / `-eis` /
  `-visits` siblings for the other problem types and framings
- `~/projects/triage/docs-site/src/content/docs/reference/configuration.md` —
  authoritative top-level-key reference (drift-guarded by a test)
- `~/projects/triage/docs-site/src/content/docs/reference/baselines.md` — the
  baseline catalog and the floor-vs-model reading guide
- `~/projects/triage/docs-site/src/content/docs/concepts/target-history.md` —
  the point-in-time contract behind the time-series floors
