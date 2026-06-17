---
name: featurizer-dfs
description: >
  Drive Featurizer — the PostgreSQL-native Deep Feature Synthesis (DFS) engine
  (https://github.com/dssg/featurizer) — to synthesize a point-in-time-correct
  feature matrix from a relational schema. Use this skill whenever the user wants to generate features
  with Featurizer, author or fix a Featurizer `config.yaml`, model an entity graph
  for automated feature engineering, set up as-of (temporal) joins, choose
  aggregation/transformation primitives and intervals, render or execute the
  generated SQL, or visualize the resulting matrix. Triggers on "featurizer",
  "deep feature synthesis", "DFS", "automate feature engineering", "write a
  featurizer config", "generate features from the entity graph", "as-of feature
  join", "feature matrix from relational data", "list-primitives", "featurizer
  config.yaml". This is the AUTOMATED-breadth feature layer; for hand-crafted
  bespoke SQL features and the cohort/label/temporal-CV scaffolding, use
  `pg-ml-pipeline` instead — the two compose. Do NOT use for model training
  (`ml-implement`), evaluation (`ml-evaluate`), or problem formalization
  (`ml-formalization`).
user-invocable: true
effort: high
---

<!-- Vendored copy of the featurizer-dfs skill that ships with the Featurizer
     repo (https://github.com/dssg/featurizer). Re-sync when Featurizer's config
     schema, CLI, or primitive set changes. -->

# Featurizer — Deep Feature Synthesis (PostgreSQL)

Featurizer implements Deep Feature Synthesis for relational PostgreSQL data with
first-class temporal semantics. You declare an entity graph once; it traverses
relationships, applies aggregations across them, and emits **pure SQL** that
computes a point-in-time-correct feature matrix indexed by `(as_of_date,
<entity_id>)`. No data movement — features are computed where the data lives.

The Python API is trivial (`Featurizer("config.yaml").query` → SQL string;
`.to_dataframe()` → matrix). **All the difficulty is in `config.yaml`**, which is
convention-heavy and leakage-prone. This skill's job is to get that config right.

## When Featurizer vs `pg-ml-pipeline`

| Use Featurizer (this skill) | Use `pg-ml-pipeline` |
|---|---|
| Automated *breadth*: hundreds of features from a clean entity graph | Hand-crafted *bespoke* domain features |
| You have well-modeled entities + relationships + event timestamps | You need the cohort, label, temporal-split, governance scaffolding |
| "Throw the kitchen sink, then prune" | "I know exactly the 12 features that matter" |

They **compose**: Featurizer's matrix joins onto `pg-ml-pipeline`'s cohort/label
tables, then feeds `ml-implement`. Featurizer does **not** build cohorts, labels,
temporal splits, or train models — keep those in `pg-ml-pipeline` / `ml-implement`.

## Mental model: entity graph + temporal semantics

- **Entities** are tables: either a *dimension/target* (one row per id) or an
  *event source* (many timestamped rows, often `id: ~` because it has no own key).
- **Relationships** connect a `parent` (the "one" side / lookup) to a `child`
  (the "many" side / event source). Direction is the #1 thing LLMs get wrong:
  - **Aggregation flows child → parent.** Many child rows roll up to one parent
    via the primitives (`SUM`, `COUNT`, `recency`, …). If your `target` is the
    parent, its event children get aggregated onto it.
  - **As-of lookup flows parent → child.** A `temporal: {mode: as_of}` block lets
    the child pull the *latest parent row as of the child's timestamp*. The
    lookup/dimension table is declared `parent`, the timestamped target is
    `child`. (In the repo's `featurizer/featurizer.yaml`, `care_plans` is the
    *parent* of `patients` with `mode: as_of, grace: P21D` — counterintuitive but
    correct: each patient row pulls its most-recent care plan.)

## Authoring `config.yaml`

**Required top-level keys:** `target`, `max_depth`, `intervals`, `entities`
(validation rejects a config missing any). `relationships` is required whenever
`max_depth > 1`.

```yaml
target: patients          # the entity the feature matrix is indexed by
max_depth: 2              # traversal depth — see "feature-count budget" below
intervals: [P7D, P1M]    # ISO-8601 durations; global default windows

# Primitive selection (optional). Omit → curated active set (count, mean, sum,
# stddev, min, max, median, nunique, recency, tenure + default transformers).
# These TOP-LEVEL lists are the real selection mechanism (config.get(...)).
aggregations:    [sum, mean, recency, gap_cv, entropy]
transformations: [identity, lag_1, rolling_mean_7]

entities:
  - alias: patients              # referenced by relationships
    id: patient                  # primary key column; `~` for keyless event tables
    table: semantic.patients     # schema-qualified source table
    temporal_ix: registered_at   # event-time column — drives ALL interval windows
    variables:
      gender: { type: categorical }
  - alias: measurements
    id: ~                        # event source: no own id
    table: semantic.measurements_view
    temporal_ix: measured_at
    variables:
      peso:
        type: numeric
        intervals: [P1D, P3D, P1W]   # per-variable windows override the global

relationships:
  - parent: { entity: patients,   key: patient }   # one side
    child:  { entity: measurements, key: patient }  # many side → aggregated up
  - parent: { entity: care_plans, key: patient }   # as-of lookup
    child:  { entity: patients,   key: patient }
    temporal: { mode: as_of, grace: P21D }          # latest care_plan as of patient ts
```

**The gotchas, in priority order:**

1. **`temporal_ix` is the event-time column.** Wrong column → wrong windows →
   silent leakage. An as-of join validates only if `temporal_ix` is set on *both*
   sides of the relationship (else it falls back to a static key join).
2. **Parent/child direction** — see the mental model. Aggregation = child→parent;
   as-of lookup = parent→child.
3. **`grace`** (e.g. `P21D`) on an as-of join widens how stale a parent row may be
   and still match. Set it to the real domain validity window; default is exact.
4. **`child_timestamp`** overrides the source entity's timestamp column for a
   relationship when it differs from the entity's declared `temporal_ix`.
5. **`variables[*].type`** ∈ {`numeric`, `categorical`, `text`}; it gates which
   primitives apply (entropy/hhi need categorical, lexical transforms need text).
6. **Per-variable `intervals`** override the global `intervals` for that column.

## Feature-count budget (the explosion governor)

Feature count ≈ `entities × variables × primitives × intervals`, compounded by
`max_depth` traversal. There are **43 aggregations + 71 transformers (114
primitives)** registered — requesting all of them at `max_depth: 3` across several
intervals yields *thousands* of columns and an unusable matrix.

- Start from the curated active set (omit `aggregations:`/`transformations:`).
- Add primitives deliberately; run `python -m featurizer list-primitives -c` to
  see them grouped by category before choosing.
- Treat `max_depth` as expensive: depth 2 is the common case; depth 3 (the retail
  example) is a deliberate choice, not a default.
- Keep `intervals` to the windows the model actually needs (e.g. `[P7D, P1M]`),
  not one of every duration.

## Workflow

```bash
# 1. Validate the config BEFORE touching the DB (catches schema/key errors offline)
uv run python -m featurizer validate config.yaml

# 2. Inspect the generated SQL — read it; confirm the as-of joins are LATERAL and
#    every window filters occurred_at < as_of_date (no future leakage)
uv run python -c 'from featurizer import Featurizer; print(Featurizer("config.yaml").query)'

# 3. Discover primitives when choosing
uv run python -m featurizer list-primitives --type all --category   # add -s for example SQL
```

```python
from featurizer import Featurizer

f = Featurizer("config.yaml")
print(f.query)            # the pure-SQL feature query
df = f.to_dataframe()     # execute against the live DB → matrix
```

- **Validate → read SQL → execute.** Never run `.to_dataframe()` against a large
  DB before reading `.query` once — depth/interval mistakes are obvious in the SQL
  and expensive in the executor.
- Debug traversal with `FEATURIZER_DEBUG=1` (or `Featurizer(..., debug=True)`):
  it mirrors traversal depth, aggregation counts, and transformation totals.

## Leakage discipline (the whole point of DFS-with-time)

Point-in-time correctness is *why* Featurizer exists over a naive join. Guard it:

- Every aggregation window must reference the row's `as_of_date` and only look
  **backward**. Confirm in the rendered SQL.
- As-of joins must materialize as `LEFT JOIN LATERAL` pulling exactly one
  (nearest, within `grace`) parent row — verify, don't assume.
- The matrix is `(as_of_date, <entity_id>)`-indexed. **NULLs are signal**
  (no events in window), not errors — do not blanket-impute upstream.

## Integration with the ML catalog

Featurizer produces the **feature matrix**; the rest of the problem lives in the
existing skills:

1. `ml-formalization` / `pg-ml-pipeline` define entity, cohort, label, as-of dates,
   temporal splits. Featurizer's `target` + `as_of_dates` must match the cohort's.
2. Featurizer emits the `(as_of_date, entity_id)` matrix → join onto the
   cohort/label tables from `pg-ml-pipeline` on the same key + date.
3. Hand the joined matrix to `ml-implement` for training; evaluate with
   `ml-evaluate` (and the survival/forecasting auditions there if the label is
   time-to-event or a level forecast).

## Diagnostics: `FeaturizerViz`

After materializing, `FeaturizerViz.from_featurizer(f)` gives feature-quality
plots (optional extra: `uv sync --extra viz`): `feature_summary_table`,
`plot_missing_heatmap`, `plot_correlation_clustermap` (redundancy),
`plot_feature_importance(target_col=...)`, entity embeddings, per-entity time
series. Use it to prune the explosion *after* synthesis — drop high-missing,
high-redundancy, low-importance features before training.

## Anti-patterns

- ❌ Requesting all 114 primitives "to be safe" → thousands of useless columns.
  Start curated, add deliberately.
- ❌ Inverting parent/child → empty or wrong features. Aggregation is child→parent.
- ❌ Missing/incorrect `temporal_ix` → leakage or no windowed features.
- ❌ Regressing/aggregating without confirming the SQL only looks backward.
- ❌ Executing on a large DB before validating + reading the rendered SQL.
- ❌ Rebuilding cohorts/labels/splits here — that's `pg-ml-pipeline`'s job.
- ❌ Imputing NULLs at synthesis time — they carry "no activity" signal.

## Quick reference

| Action | Command |
|---|---|
| Validate config | `uv run python -m featurizer validate config.yaml` |
| List primitives (by category) | `uv run python -m featurizer list-primitives -c` |
| List with example SQL | `uv run python -m featurizer list-primitives -s` |
| Render SQL | `Featurizer("config.yaml").query` |
| Execute → DataFrame | `Featurizer("config.yaml").to_dataframe()` |
| Debug traversal | `FEATURIZER_DEBUG=1 …` or `Featurizer(..., debug=True)` |
| Register a primitive | `register_aggregation("name", obj)` / `register_transformer(...)` |

Core modules for bespoke workflows: `featurizer/planner.py` (traversal),
`featurizer/sql.py` (rendering), `featurizer/executor.py` (execution),
`featurizer/validation.py` (config checks).
