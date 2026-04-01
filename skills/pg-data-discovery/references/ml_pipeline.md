# ML Pipeline Reference

Read this document when the project involves machine learning, predictive models,
or when the user mentions Triage, DSSG, temporal cross-validation, or feature stores.

## Architecture Overview

```
clean.*  →  ontology.entities + ontology.events
                    ↓
            features.* (SQL materialized views)
                    ↓
            temporal cross-validation splits
                    ↓
            model training (Python: sklearn, xgboost, lightgbm)
                    ↓
            results.predictions + results.model_registry
                    ↓
            evaluation + bias audit
```

The key principle: everything before `model.fit()` happens in SQL.
Python only touches the data at the training and prediction boundary.

## Temporal Cross-Validation

Never use random train/test splits on temporal data. This is the single most
common source of label leakage in applied ML projects.

Define temporal splits that simulate real deployment: train on the past,
validate on the future. Each split has:

- `feature_end_time`: the "as-of date" — only events before this time feed features
- `label_start_time`: when the prediction window opens
- `label_end_time`: when the prediction window closes
- `prediction_date`: the simulated deployment date

```
  |===== features =====|###### label ######|     split 1
       |===== features =====|###### label ######|     split 2
            |===== features =====|###### label ######|     split 3
                                              ^ as-of date
```

Typical configuration:

```sql
-- Example: 6-month training windows, 3-month label windows, 3-month stride
with splits as (
    select generate_series(
        '2020-01-01'::date,
        '2024-01-01'::date,
        interval '3 months'
    ) as prediction_date
)
select
    prediction_date,
    prediction_date - interval '18 months' as feature_start,
    prediction_date as feature_end,
    prediction_date as label_start,
    prediction_date + interval '3 months' as label_end
from splits;
```

## Feature Engineering Patterns

Features are computed from the ontology using SQL. Every feature must respect
temporal boundaries — it can only use events that occurred *before* the as-of date.

### Aggregation Features

```sql
-- Count of events in last N days
create materialized view features.event_count_30d as
select
    e.entity_id,
    s.prediction_date as as_of_date,
    count(ev.event_id) as event_count_30d
from ontology.entities e
cross join splits s
left join ontology.events ev
    on e.entity_id = ev.entity_id
    and ev.occurred_at >= s.prediction_date - interval '30 days'
    and ev.occurred_at < s.prediction_date
group by e.entity_id, s.prediction_date;
```

### Rate / Ratio Features

```sql
-- Inspection rate in last 90 days
select
    entity_id,
    as_of_date,
    count(*) filter (where event_type = 'inspection')::numeric
        / nullif(count(*), 0) as inspection_rate_90d
from ontology.events
where occurred_at >= as_of_date - interval '90 days'
  and occurred_at < as_of_date
group by entity_id, as_of_date;
```

### Recency Features

```sql
-- Days since last event of each type
select
    entity_id,
    as_of_date,
    as_of_date - max(occurred_at) filter (where event_type = 'inspection')
        as days_since_inspection,
    as_of_date - max(occurred_at) filter (where event_type = 'complaint')
        as days_since_complaint
from ontology.events
where occurred_at < as_of_date
group by entity_id, as_of_date;
```

### Trend Features

```sql
-- Comparing recent vs historical rates
select
    entity_id,
    as_of_date,
    count(*) filter (
        where occurred_at >= as_of_date - interval '30 days'
    )::numeric / nullif(
        count(*) filter (
            where occurred_at >= as_of_date - interval '180 days'
              and occurred_at < as_of_date - interval '30 days'
        ), 0
    ) as event_trend_30d_vs_180d
from ontology.events
where occurred_at < as_of_date
group by entity_id, as_of_date;
```

### Spatial Features (PostGIS)

```sql
-- Distance to nearest port, number of events within 5km
select
    e.entity_id,
    ev.occurred_at as as_of_date,
    ST_Distance(ev.location::geography, port.geom::geography) as dist_to_port,
    (
        select count(*)
        from ontology.events ev2
        where ST_DWithin(ev.location::geography, ev2.location::geography, 5000)
          and ev2.occurred_at < ev.occurred_at
          and ev2.occurred_at >= ev.occurred_at - interval '30 days'
    ) as nearby_events_30d
from ontology.entities e
join ontology.events ev on e.entity_id = ev.entity_id
cross join lateral (
    select geom from ref.ports
    order by geom <-> ev.location limit 1
) port;
```

## Label Definition

Labels are computed from the ontology, not from the original data. Define
them as SQL queries with explicit temporal boundaries:

```sql
-- Example: did this entity have an "adverse_outcome" event within 3 months?
create materialized view features.labels as
select
    e.entity_id,
    s.prediction_date as as_of_date,
    case when exists (
        select 1 from ontology.events ev
        where ev.entity_id = e.entity_id
          and ev.event_type = 'adverse_outcome'
          and ev.occurred_at >= s.prediction_date
          and ev.occurred_at < s.prediction_date + interval '3 months'
    ) then 1 else 0 end as label
from ontology.entities e
cross join splits s;
```

## Model Governance

Every model training run must log to `results.model_registry`:

```python
import uuid, json
from datetime import datetime

model_id = str(uuid.uuid4())
cur.execute("""
    insert into results.model_registry
        (model_id, model_group, model_type, hyperparameters,
         feature_list, label_definition, temporal_config,
         train_start, train_end, validation_start, validation_end,
         metrics, n_train_rows, n_validation_rows, trained_at)
    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
""", (
    model_id, 'dwell_time_v1', 'xgboost',
    json.dumps(model.get_params()),
    json.dumps(feature_names),
    'Container dwell > 7 days within 3 months',
    json.dumps(temporal_config),
    train_start, train_end, val_start, val_end,
    json.dumps({'precision_5pct': 0.72, 'recall_5pct': 0.15, 'auc': 0.81}),
    len(X_train), len(X_val),
    datetime.now()
))
```

## Bias Audit

Evaluate model performance across relevant subgroups. This is not optional —
government and institutional deployments require fairness analysis.

```python
subgroups = ['origin_port', 'commodity_type', 'district']
for col in subgroups:
    for group_val, group_df in test_df.groupby(col):
        metrics = evaluate(model, group_df)
        # Store in results.evaluations with subgroup_column and subgroup_metrics
```

## Triage Integration

[Triage](https://github.com/dssg/triage) automates the temporal CV, feature
generation, model training, and evaluation pipeline. When using Triage:

1. Use the ontology as the semantic input layer — Triage reads from `events`
   and `states` tables that map directly to `ontology.events` and
   `ontology.entities`.
2. Configure via `experiment_config.yaml` — defines temporal splits, feature
   aggregations, label definitions, and model grid.
3. Triage manages its own results tables (model_groups, predictions, evaluations)
   in a `triage_results` schema — but cross-reference with `results.model_registry`
   for governance.
4. Use Triage's Audition module for model selection across time splits.

```yaml
# Minimal Triage experiment config structure
temporal_config:
    feature_start_time: '2018-01-01'
    feature_end_time: '2024-01-01'
    label_start_time: '2018-01-01'
    label_end_time: '2024-06-01'
    model_update_frequency: '3month'
    training_as_of_date_frequencies: '1month'
    max_training_histories: ['2y', '5y']
    training_label_timespans: ['3month']
    test_durations: ['3month']

feature_aggregations:
    - prefix: 'events'
      from_obj: 'ontology.events'
      knowledge_date_column: 'occurred_at'
      aggregates:
        - quantity: 'event_id'
          metrics: ['count']
          imputation:
            type: 'zero'
      intervals: ['30d', '90d', '180d', '1y', 'all']
      groups: ['event_type']
```
