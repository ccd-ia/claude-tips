# Operationalization — triage-pg experiment.yaml mapping

## What is triage-pg?

triage-pg (`github.com/ccd-ia/triage-pg`) is the ground-up, PostgreSQL-native
rewrite of DSSG Triage. It runs the full lifecycle — temporal cross-validation,
featurizer-generated features, model training, top-k evaluation, and in-PG bias
audit — from a single `experiment.yaml` config via one CLI:
`uv run triage run <experiment.yaml> --project-path <dir>`. uv / psycopg3 /
Python 3.12; results land in a per-project `triage.*` schema. Features come from
`featurizer` **through the config's `feature_config` block** (see the
`featurizer-dfs` skill) — you do not run featurizer standalone in a triage-pg run.

New projects pin it in `pyproject.toml`
(`triage @ git+https://github.com/ccd-ia/triage-pg.git@v1.1.0` — match the tag
to the current `version` in triage-pg's `pyproject.toml`), pulling extras only
as the problem needs them: `survival` (scikit-survival), `baselines`
(statsmodels, for the exponential-smoothing time-series floors), `dashboard`,
`oidc`, `cloud` (awscrt / botocore[crt]).

## Which problem types are triage-pg-native

triage-pg's `problem_type` ∈ {classification, regression_ranking, regression,
survival} — one ranking spine, all four fully runnable (survival included:
scikit-survival estimators, C-index evaluated in-PG). So:

| Problem Type | triage-pg | Notes |
|---|---|---|
| Binary classification | native | `problem_type: classification` |
| Early warning | native | classification, long label window; `task_framing: early_warning` |
| Resource prioritization | native | classification / regression_ranking, precision@k = capacity; `task_framing: resource_prioritization` |
| Visit-level prediction | native | classification, entity = visit; `task_framing: visit_level` |
| Regression | native | `problem_type: regression` (pure) or `regression_ranking` (rank by predicted value — the primary continuous path) |
| Survival / time-to-event | native | `problem_type: survival` (survival-ready labels) |
| Multi-class | residue | custom sklearn (one-vs-rest) |
| Reinforcement learning | residue | custom RL framework |
| Deep learning (images/text/seq) | residue | custom; featurizer is tabular DFS |

Only multi-class, RL, and deep learning fall outside triage-pg — a much smaller
residue than upstream Triage, which was binary-only.

## experiment.yaml block mapping

For a native problem, map the formalization directly onto the config blocks.
Canonical example: `~/projects/triage/example/dirtyduck/experiment.yaml`
(regression / survival / EIS / visit-level / deep-grid variants live alongside
it). The authoritative key-by-key reference is
`~/projects/triage/docs-site/src/content/docs/reference/configuration.md`
(drift-guarded by a test — trust it over older docs).

| Formalization section | experiment.yaml block |
|---|---|
| Problem type | `problem_type` |
| Problem framing (early warning / prioritization / visit-level) | `task_framing` (identity-neutral tag) |
| Temporal structure (horizon, label window, update freq) | `temporal_config` |
| Cohort definition | `cohort_config` (name + SQL, `{as_of_date}` placeholder) |
| Label definition | `label_config` (name + SQL, `{as_of_date}` / `{label_timespan}`) |
| Feature families | `feature_config` (featurizer ER-graph) |
| Model grid | `grid_config` (sklearn class-path → hyperparameter lists) |
| Baselines (the "without ML" floor) | `grid_config` entries from the baseline catalog (`triage.component.catwalk.baselines.*`, `sklearn.dummy.*`) — opt-in, at least one per problem_type |
| Target history (time-series floors only) | `history_query` / `target_history_lags` / `history_series_width` — a point-in-time leakage boundary |
| Evaluation metrics | `evaluation` (e.g. regression default `[rmse, mae, r2, pinball@0.5, pinball@0.8, pinball@0.95]`; `pinball@τ` is a loss — audition ranks it ascending) |
| Source tables | `sources` (with static `version_label` pins) |
| Imputation | `imputation_config` (fit-free vs fit-based) |
| Bias audit | `bias_config` — computed in-PG during the run, read from `triage.*` |

Source data must already be in the `raw → clean → ontology` schemas (the
`pg-data-discovery` methodology); cohort/label SQL reads from `ontology.*`.

The **Baselines** section of the formalization is not prose-only: every
"Common Sense / Current Practice" heuristic should become a runnable
`grid_config` entry (`BaselineRankMultiFeature`, `SimpleThresholder`,
`DummyClassifier(prior)`, the time-series floors, the marginal survival
baselines) so the floor lands on the same leaderboard as the models. See
`~/projects/triage/docs-site/src/content/docs/reference/baselines.md`.

## When it's residue (custom)

If the problem is multi-class, RL, or deep learning, still preserve these
principles from the methodology (they are why the pipeline is trustworthy):

1. Temporal cross-validation — never train on future data
2. As-of date structure — predictions tied to specific points in time
3. Evaluation at k% — if capacity-constrained, evaluate at the operating point
4. Bias audit — subgroup analysis at the operating threshold
5. Model governance — log every model, prediction, and evaluation to the DB
6. A baseline floor — even a custom pipeline reports its trivial-model floor

## Run recipe (for reference; `ml-implement` owns the details)

```bash
uv sync                                         # install the pinned triage-pg (+ extras)
triage db upgrade                               # create triage.* (alembic)
triage analyze-config experiment.yaml           # dry-run: split counts + grid size
uv run triage run experiment.yaml --project-path /tmp/run --profile local
```
