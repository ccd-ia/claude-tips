---
name: pg-ml-pipeline
description: >
  Set up a complete ML problem definition and pipeline following the Triage/DSSG
  methodology, entirely in PostgreSQL. Use this skill whenever the user wants to
  define an ML problem on data that already lives in PostgreSQL — including defining
  entities, events, cohorts, labels, temporal features, as-of dates, temporal
  cross-validation, and model governance. Triggers include: "set up the ML pipeline",
  "define the prediction problem", "create the ontology", "set up temporal
  cross-validation", "define entities and events", "what am I predicting",
  "set up features", "configure Triage", "create the experiment config", "define
  the label", "define the cohort", "set up model governance", "bias audit",
  "as-of date", "temporal splits", "feature store", or any indication the user
  wants to formalize an ML problem on existing data. Also trigger when the user
  has clean data in PostgreSQL (from pg-data-discovery) and says "now let's do ML"
  or "build a model for this". This skill assumes data is already in PostgreSQL
  (at minimum in clean.* tables). If the user hasn't loaded data yet, suggest
  pg-data-discovery first. If the user wants to harden a pipeline for production,
  suggest pg-data-stabilize.
effort: high
---

# PostgreSQL ML Pipeline

This skill sets up a complete ML problem definition and execution pipeline
following the Triage/DSSG methodology, implemented entirely in PostgreSQL
with Python only at the model training boundary.

The philosophy: an ML problem is not "train a model." It is a precise
definition of *who* you're predicting about (entities), *what* happened to
them (events), *when* you're making predictions (as-of dates), *what* you're
predicting (labels), *who* qualifies for prediction (cohorts), and *what*
information you're allowed to use (temporal features). Getting this right
matters more than model selection.

## Prerequisites

- Data loaded in PostgreSQL (at minimum `clean.*` tables from pg-data-discovery)
- PostgreSQL extensions: `uuid-ossp`, `postgis` (if spatial), `pg_trgm`
- Understanding of the domain: what decision will the model support?

## Step-by-step workflow

The workflow mirrors the problem definition process used in DSSG projects
and codified in Triage. Each step produces concrete SQL artifacts.

### Step 1: Define the problem statement

Before writing any code, answer these questions with the user. These are
the most important decisions in the entire ML pipeline — everything else
follows from them.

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
   - The moment when someone must act on the prediction
   - Example: "at the moment the container arrives at port"

4. **Action**: What will someone do differently with the prediction?
   - This determines whether the model is useful at all
   - Example: "prioritize high-risk containers for immediate inspection"

5. **Time horizon**: How far into the future are we predicting?
   - The label window — how long after the decision point do we observe the outcome?
   - Example: "within 7 days of arrival"

Generate the experiment config from these answers:

```bash
python3 scripts/generate_experiment_config.py \
    --entity "container" \
    --event "extended_inspection" \
    --decision-point "arrival" \
    --action "prioritize for inspection" \
    --horizon "7 days" \
    --output experiment_config.yaml
```

### Step 2: Set up the ontology

Run the schema setup:

```bash
psql "$DATABASE_URL" -f scripts/setup_ml_schemas.sql
```

Then populate entities and events from clean data. Read
`references/ontology_patterns.md` for domain-specific patterns.

```sql
-- Populate entities from clean data
insert into ontology.entities (entity_type, source_id, source_table, attributes)
select
    'container',
    container_id::text,
    'clean.containers',
    jsonb_build_object(
        'origin_port', origin_port,
        'commodity_code', commodity_code,
        'carrier', carrier_name
    )
from clean.containers;

-- Populate events
insert into ontology.events (entity_id, event_type, occurred_at, location, attributes)
select
    e.entity_id,
    'arrival',
    c.arrival_time,
    ST_SetSRID(ST_MakePoint(c.lon, c.lat), 4326),
    jsonb_build_object(
        'weight_kg', c.weight_kg,
        'container_type', c.container_type,
        'seal_number', c.seal_number
    )
from clean.containers c
join ontology.entities e
  on e.entity_type = 'container'
  and e.source_id = c.container_id::text;
```

### Step 3: Define the cohort

The cohort determines *who is eligible for prediction at each as-of date*.
Not every entity is eligible at every time point — a container that hasn't
arrived yet is not in the cohort.

```bash
psql "$DATABASE_URL" -f scripts/create_cohort.sql
```

Then define the cohort query. Read `references/cohort_patterns.md` for
common patterns.

```sql
-- Cohort: entities that had an arrival event at or before the as-of date
-- and have not yet departed
create materialized view ml.cohort as
select
    e.entity_id,
    s.as_of_date,
    e.entity_type,
    e.attributes
from ontology.entities e
cross join ml.temporal_splits s
where exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'arrival'
      and ev.occurred_at <= s.as_of_date
)
and not exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'departure'
      and ev.occurred_at <= s.as_of_date
);
```

### Step 4: Define the label

The label encodes the outcome we're predicting. It must respect temporal
boundaries: the label is computed from events that occur *after* the as-of
date, within the label window.

```sql
-- Label: did this entity have an extended_inspection event
-- within 7 days after the as-of date?
create materialized view ml.labels as
select
    c.entity_id,
    c.as_of_date,
    case when exists (
        select 1 from ontology.events ev
        where ev.entity_id = c.entity_id
          and ev.event_type = 'extended_inspection'
          and ev.occurred_at > c.as_of_date
          and ev.occurred_at <= c.as_of_date + interval '7 days'
    ) then 1 else 0 end as label
from ml.cohort c;
```

Read `references/label_patterns.md` for binary, multiclass, regression,
and survival-time label definitions.

### Step 5: Define temporal cross-validation splits

Generate the as-of dates and train/validation boundaries:

```bash
python3 scripts/generate_temporal_splits.py \
    --first-as-of "2020-01-01" \
    --last-as-of "2024-06-01" \
    --update-frequency "3 months" \
    --training-histories "2 years" "5 years" "all" \
    --label-timespan "7 days" \
    --test-duration "3 months" \
    --database-url "$DATABASE_URL"
```

This populates `ml.temporal_splits` and `ml.split_definitions`.

Read `references/temporal_cv.md` for the full explanation of temporal
cross-validation theory and configuration.

### Step 6: Define feature groups

Features are organized into groups, each defined by:
- Source event type(s)
- Aggregation function(s)
- Time interval(s)
- Optional spatial/entity-type grouping

```bash
python3 scripts/generate_feature_groups.py \
    --config experiment_config.yaml \
    --database-url "$DATABASE_URL"
```

Or define manually. Read `references/feature_patterns.md` for the full
pattern library.

```sql
-- Register a feature group
insert into ml.feature_registry
    (feature_group, feature_name, description,
     source_event_types, temporal_window, aggregation, sql_definition)
values
    ('arrival_history', 'arrival_count_30d',
     'Number of arrivals in last 30 days for same origin port',
     array['arrival'], '30 days', 'count',
     $sql$
     select entity_id, as_of_date,
         count(*) filter (
             where event_type = 'arrival'
             and occurred_at >= as_of_date - interval '30 days'
             and occurred_at < as_of_date
         ) as arrival_count_30d
     from ontology.events
     cross join ml.temporal_splits
     group by entity_id, as_of_date
     $sql$
    );
```

**Standard feature templates** (applied automatically by the generation script):

| Category | Features | Intervals |
|---|---|---|
| Counts | count of each event type | 30d, 90d, 180d, 1y, all |
| Rates | event type / total events | 30d, 90d, 180d, 1y |
| Recency | days since last event of type | — |
| Trends | ratio of recent / historical | 30d vs 180d, 90d vs 1y |
| Durations | avg/min/max time between events | 90d, 1y, all |
| Spatial | distance to ref point, nearby events | 1km, 5km, 10km |
| Entity attrs | static attributes from entity table | — |
| JSONB attrs | extracted from event attributes | per event type |

### Step 7: Build the feature matrix

Materialize all features for all cohort members at all as-of dates:

```bash
python3 scripts/build_feature_matrix.py \
    --config experiment_config.yaml \
    --database-url "$DATABASE_URL"
```

This creates `ml.feature_matrix` — a wide table with one row per
(entity_id, as_of_date) and one column per feature.

### Step 8: Set up model governance

```bash
psql "$DATABASE_URL" -f scripts/create_model_governance.sql
```

This creates:
- `results.model_registry` — every trained model
- `results.predictions` — every prediction with model provenance
- `results.evaluations` — per-split metrics with subgroup breakdowns
- `results.model_groups` — logical groupings for model selection

### Step 9: Train models

This is where Python enters. Read `references/training_patterns.md`.

```python
# Pull feature matrix and labels from PostgreSQL
# Train in Python, log everything back to PostgreSQL

import pandas as pd
from sqlalchemy import create_engine

engine = create_engine(database_url)

# Get one temporal split
X = pd.read_sql("""
    select fm.*, l.label
    from ml.feature_matrix fm
    join ml.labels l using (entity_id, as_of_date)
    join ml.split_definitions sd on fm.as_of_date = sd.as_of_date
    where sd.split_name = 'split_1'
      and sd.split_role = 'train'
""", engine)

y = X.pop('label')
entity_ids = X.pop('entity_id')
as_of_dates = X.pop('as_of_date')

# Train
model.fit(X, y)

# Score validation set
X_val = pd.read_sql("""...""", engine)  # same but split_role = 'validate'
scores = model.predict_proba(X_val)[:, 1]

# Log to results
# (see references/training_patterns.md for full logging code)
```

### Step 10: Evaluate and audit

Read `references/evaluation_patterns.md` for:
- Precision/recall at various thresholds (top k%, top n)
- Metrics across temporal splits (stability over time)
- Subgroup fairness analysis (bias audit)
- Model selection across model groups (Triage's Audition logic)

```sql
-- Quick evaluation view: precision@10% across all splits
select
    mr.model_group,
    mr.model_type,
    e.split_name,
    e.metrics->>'precision_at_10_pct' as precision_10,
    e.metrics->>'recall_at_10_pct' as recall_10
from results.evaluations e
join results.model_registry mr using (model_id)
order by mr.model_group, e.split_name;
```

## Configuration file: experiment_config.yaml

The experiment config captures the full problem definition in a single
YAML file, inspired by Triage's experiment config. The generation scripts
read this file.

```yaml
# Autogenerated by generate_experiment_config.py
# Edit as needed.

problem_definition:
  entity_type: container
  outcome_event: extended_inspection
  decision_point: arrival
  action: "prioritize for immediate inspection"
  label_timespan: "7 days"

temporal_config:
  first_as_of_date: "2020-01-01"
  last_as_of_date: "2024-06-01"
  model_update_frequency: "3 months"
  training_histories:
    - "2 years"
    - "5 years"
    - "all"
  label_timespan: "7 days"
  test_duration: "3 months"

cohort:
  query: |
    select entity_id, '{as_of_date}'::timestamptz as as_of_date
    from ontology.entities e
    where entity_type = 'container'
    and exists (
        select 1 from ontology.events ev
        where ev.entity_id = e.entity_id
          and ev.event_type = 'arrival'
          and ev.occurred_at <= '{as_of_date}'
    )

label:
  query: |
    select entity_id, '{as_of_date}'::timestamptz as as_of_date,
    case when exists (
        select 1 from ontology.events ev
        where ev.entity_id = cohort.entity_id
          and ev.event_type = 'extended_inspection'
          and ev.occurred_at > '{as_of_date}'
          and ev.occurred_at <= '{as_of_date}'::timestamptz + interval '7 days'
    ) then 1 else 0 end as label
    from ({cohort_query}) cohort

feature_groups:
  - prefix: "event_counts"
    from_events: ["arrival", "inspection", "customs_hold"]
    aggregations: ["count"]
    intervals: ["30d", "90d", "180d", "1y", "all"]
    imputation: "zero_noflag"

  - prefix: "event_rates"
    from_events: ["inspection", "customs_hold"]
    aggregations: ["rate"]
    intervals: ["90d", "1y"]
    imputation: "zero_noflag"

  - prefix: "recency"
    from_events: ["inspection", "customs_hold", "violation"]
    aggregations: ["days_since"]
    imputation: "mean"

  - prefix: "attr"
    from_entity_attributes: ["origin_port", "commodity_code", "carrier"]
    encoding: "categorical"

  - prefix: "spatial"
    from_events: ["arrival"]
    aggregations: ["dist_to_ref", "nearby_count"]
    reference_points: "ref.ports"
    radius_meters: [1000, 5000]

model_grid:
  sklearn.ensemble.RandomForestClassifier:
    n_estimators: [100, 500, 1000]
    max_depth: [5, 10, 20, null]
    min_samples_split: [10, 50]

  sklearn.ensemble.GradientBoostingClassifier:
    n_estimators: [100, 500]
    max_depth: [3, 5, 10]
    learning_rate: [0.01, 0.1]

  xgboost.XGBClassifier:
    n_estimators: [100, 500]
    max_depth: [3, 5, 10]
    learning_rate: [0.01, 0.1]
    scale_pos_weight: ["auto"]

evaluation:
  metrics:
    - precision_at_pct: [1, 5, 10, 25]
    - recall_at_pct: [1, 5, 10, 25]
    - auc_roc
    - average_precision
  bias_audit:
    subgroup_columns: ["origin_port", "commodity_code"]
    metrics: ["precision_at_10_pct", "recall_at_10_pct"]
```

## Critical rules

- **knowledge_date, not occurred_at, for features.** Events have two timestamps:
  `occurred_at` (when it happened) and `knowledge_date` (when the system learned
  about it). Features must filter on `knowledge_date < as_of_date`. Labels filter
  on `occurred_at`. This asymmetry is intentional — it simulates real deployment.
  Read `references/states_knowledge_date.md` for full documentation.

- **Ontology before features.** Never compute features directly from clean tables.
  The ontology (entities + events) provides the semantic layer that makes features
  interpretable and temporal boundaries enforceable.

- **Build collate before features.** Run `build_collate.sql` or
  `build_collate_chunked.py` to pre-aggregate events into `ml.collate`. Then
  feature queries read from the collate table (fast) instead of scanning the
  full events table for every feature group.

- **Entity attributes via states view.** Never use `entities.attributes` directly
  for features — it contains current values, not point-in-time values. Use
  `ontology.entity_attribute_history` with `knowledge_date` filtering.
  Read `references/states_knowledge_date.md`.

- **Cohort before labels.** The cohort defines who is eligible for prediction at
  each as-of date. Without a cohort, you get label leakage from entities that
  couldn't possibly have been predicted at that time.

- **Multiple label definitions.** Register label formulations in
  `ml.label_definitions`. Run experiments with different labels to compare which
  formulation is most useful for the action. Every model in `results.model_registry`
  references which `label_id` it was trained with.

- **Temporal boundaries are sacred.** Every feature must use only events where
  `knowledge_date < as_of_date`. Every label must use only events where
  `occurred_at > as_of_date` (within the label window). No exceptions.

- **Features in SQL, training in Python.** Feature engineering happens in
  PostgreSQL (collate table + materialized views). Python touches the data only
  at `model.fit()` and `model.predict()`.

- **Log everything to PostgreSQL.** Model metadata, predictions, evaluations,
  and bias audits are stored in `results.*` tables, not in MLflow, W&B, or
  flat files. One system to query.

- **The experiment config is the source of truth.** If someone asks "what did
  this model predict, and how?" — the answer is in the YAML file and the
  `results.model_registry` entry, not in a Jupyter notebook.

- **Refresh states views after loading events.** After any event ingestion, run:
  `REFRESH MATERIALIZED VIEW CONCURRENTLY ontology.entity_attribute_history;`
  `REFRESH MATERIALIZED VIEW CONCURRENTLY ontology.entity_state_history;`
