> **triage-pg now owns this step** (`label_config` in `experiment.yaml` — one
> `{as_of_date}`/`{label_timespan}`-parameterized SELECT returning
> `(entity_id, outcome)`; materialization and model↔label lineage live in
> `triage.labels` / `triage.artifacts`). The `ml.labels` /
> `ml.label_definitions` / `results.model_registry` DDL below is the
> pre-triage-pg hand-rolled substrate, kept for methodology background only —
> do NOT create these objects in a triage-pg project.

# Label Patterns Reference

The label encodes **the outcome we are predicting**. It is computed from
events that occur *after* the as-of date, within the label window. This
temporal boundary is sacred — labels look into the future from the
perspective of the prediction point.

## Temporal Boundary Rule

```
          knowledge cutoff         label window
               |                |<----------->|
past ─────────[as_of_date]─────[as_of + window]───── future
               │                               │
    features use events here       label uses events here
    (knowledge_date < as_of)       (occurred_at > as_of AND
                                    occurred_at <= as_of + window)
```

Features filter on `knowledge_date < as_of_date`.
Labels filter on `occurred_at > as_of_date AND occurred_at <= as_of_date + label_window`.

This asymmetry is intentional — features simulate what the system knew at
the time; labels capture what actually happened in the world.

## 1. Binary Labels (did event occur?)

The most common pattern. "Did X happen within Y days?"

```sql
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

### Variants

- **Any-of-N events**: `ev.event_type in ('violation', 'seizure', 'fine')`
- **Threshold-based**: count of events > threshold instead of existence
- **Severity-weighted**: only events where `attributes->>'severity' = 'high'`

## 2. Multiclass Labels (which event type?)

When the outcome has distinct categories.

```sql
select
    c.entity_id,
    c.as_of_date,
    coalesce(
        (select ev.event_type
         from ontology.events ev
         where ev.entity_id = c.entity_id
           and ev.event_type in ('cleared', 'held', 'seized')
           and ev.occurred_at > c.as_of_date
           and ev.occurred_at <= c.as_of_date + interval '30 days'
         order by ev.occurred_at
         limit 1),
        'no_outcome'
    ) as label
from ml.cohort c;
```

## 3. Regression Labels (how much / how many?)

Predict a continuous quantity within the label window.

```sql
-- Count of events in window
select
    c.entity_id,
    c.as_of_date,
    (select count(*) from ontology.events ev
     where ev.entity_id = c.entity_id
       and ev.event_type = 'complaint'
       and ev.occurred_at > c.as_of_date
       and ev.occurred_at <= c.as_of_date + interval '90 days'
    ) as label
from ml.cohort c;

-- Amount/value in window
select
    c.entity_id,
    c.as_of_date,
    coalesce(
        (select sum((ev.attributes->>'amount')::numeric)
         from ontology.events ev
         where ev.entity_id = c.entity_id
           and ev.event_type = 'transaction'
           and ev.occurred_at > c.as_of_date
           and ev.occurred_at <= c.as_of_date + interval '30 days'),
        0
    ) as label
from ml.cohort c;
```

## 4. Survival-Time Labels (time to event)

Predict how long until the event occurs. Useful when timing matters, not
just occurrence.

```sql
select
    c.entity_id,
    c.as_of_date,
    extract(epoch from (
        min(ev.occurred_at) - c.as_of_date
    )) / 86400.0 as days_to_event,
    case when min(ev.occurred_at) is not null then 1 else 0 end as event_observed
from ml.cohort c
left join ontology.events ev
    on ev.entity_id = c.entity_id
    and ev.event_type = 'resolution'
    and ev.occurred_at > c.as_of_date
    and ev.occurred_at <= c.as_of_date + interval '365 days'
group by c.entity_id, c.as_of_date;
```

The `event_observed` column handles right-censoring: entities that didn't
experience the event within the window get `event_observed = 0`.

## 5. Multiple Label Definitions

Register label formulations in `ml.label_definitions` to compare which
framing best supports the decision.

```sql
insert into ml.label_definitions (label_name, description, label_query)
values
    ('inspection_7d', 'Extended inspection within 7 days',
     $$select entity_id, as_of_date,
       case when exists (...) then 1 else 0 end as label
       from ml.cohort$$),
    ('inspection_30d', 'Extended inspection within 30 days',
     $$...same but interval '30 days'...$$),
    ('any_hold_7d', 'Any type of hold within 7 days',
     $$...event_type in ('inspection', 'customs_hold', 'quarantine')...$$);
```

Every model in `results.model_registry` references which `label_id` it
was trained with, enabling comparison across label formulations.

## Common Pitfalls

### Label leakage
Using `knowledge_date` instead of `occurred_at` for labels. Labels must
use `occurred_at` — they represent ground truth, not when the system
learned about it. Only features care about `knowledge_date`.

### Right-censoring
Entities near the end of the data may not have had enough time for the
outcome to be observed. Exclude them from the cohort or handle with
survival analysis.

### Outcome rarity
If the positive rate is below 1%, consider:
- Widening the label window
- Broadening the event types
- Using a regression label (count) instead of binary
- Stratified sampling during training (not during evaluation)

### Label window overlap
If `label_window > update_frequency`, labels from adjacent as-of dates
overlap. This is acceptable — temporal CV handles it correctly because
train and validation sets use different as-of dates.
