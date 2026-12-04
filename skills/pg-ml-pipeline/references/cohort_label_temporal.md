> **triage-pg now owns this step** (`cohort_config` / `label_config` /
> `temporal_config` in `experiment.yaml`; splits, materialization, and
> evaluation run inside `triage run`). Any `ml.temporal_splits` / `ml.cohort` /
> `results.evaluations` / `results.model_registry` DDL or queries below are
> the pre-triage-pg hand-rolled substrate, kept for methodology background
> only — do NOT create these objects in a triage-pg project. The temporal
> discipline (knowledge_date vs occurred_at, split geometry) is the part
> that transfers.

# Cohort, Label, and Temporal CV Patterns

**IMPORTANT**: All feature queries filter on `knowledge_date < as_of_date`,
not `occurred_at`. Labels filter on `occurred_at` (ground truth). Cohort
queries use `knowledge_date` when cohort eligibility depends on recorded
events, or `occurred_at` when the event itself (e.g., arrival) determines
eligibility and has no reporting delay. See `states_knowledge_date.md`.

The cohort defines **who is eligible for prediction at each as-of date**.
Without a cohort, you risk:
- Predicting about entities that don't exist yet (future leakage)
- Predicting about entities for which the outcome has already occurred
- Inflating metrics with trivial negatives

## Standard Cohort Patterns

### Active entities: had a specific event before as-of date

```sql
-- Entities that arrived before the as-of date
select e.entity_id, s.as_of_date
from ontology.entities e
cross join ml.temporal_splits s
where exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'arrival'
      and ev.occurred_at <= s.as_of_date
);
```

### Active and not yet resolved: entered but not exited

```sql
-- Containers that arrived but haven't departed
select e.entity_id, s.as_of_date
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

### Entities active within a recency window

```sql
-- Entities with any event in last 6 months
select e.entity_id, s.as_of_date
from ontology.entities e
cross join ml.temporal_splits s
where exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.occurred_at <= s.as_of_date
      and ev.occurred_at > s.as_of_date - interval '6 months'
);
```

### Entities not already positive (for prevention models)

```sql
-- Entities that haven't already had the adverse outcome
select e.entity_id, s.as_of_date
from ontology.entities e
cross join ml.temporal_splits s
where e.entity_type = 'person'
and not exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'adverse_outcome'
      and ev.occurred_at <= s.as_of_date
);
```

## Cohort Validation

After defining the cohort, check:

```sql
-- Size per as-of date (should be stable, not wildly fluctuating)
select as_of_date, count(*) as cohort_size
from ml.cohort
group by as_of_date
order by as_of_date;

-- Entity overlap between consecutive splits (should be high for stable cohorts)
select
    a.as_of_date as date_a,
    b.as_of_date as date_b,
    count(distinct a.entity_id) as size_a,
    count(distinct b.entity_id) as size_b,
    count(distinct case when a.entity_id = b.entity_id then a.entity_id end) as overlap
from ml.cohort a
join ml.cohort b on a.entity_id = b.entity_id
    and b.as_of_date = a.as_of_date + interval '3 months'
group by a.as_of_date, b.as_of_date;
```

---

# Label Patterns

Labels encode the outcome. They must use only events that occur **strictly
after** the as-of date, within the label window.

## Binary labels

```sql
-- Did outcome happen within N days?
case when exists (
    select 1 from ontology.events ev
    where ev.entity_id = c.entity_id
      and ev.event_type = 'outcome'
      and ev.occurred_at > c.as_of_date
      and ev.occurred_at <= c.as_of_date + interval '30 days'
) then 1 else 0 end as label
```

## Multiclass labels

```sql
-- Which outcome occurred first?
(select ev.event_type
 from ontology.events ev
 where ev.entity_id = c.entity_id
   and ev.event_type in ('resolved', 'escalated', 'dismissed')
   and ev.occurred_at > c.as_of_date
   and ev.occurred_at <= c.as_of_date + interval '6 months'
 order by ev.occurred_at
 limit 1
) as label_multiclass
```

## Regression / continuous labels

```sql
-- Time to event (for survival analysis or regression)
(select extract(epoch from min(ev.occurred_at) - c.as_of_date) / 86400.0
 from ontology.events ev
 where ev.entity_id = c.entity_id
   and ev.event_type = 'departure'
   and ev.occurred_at > c.as_of_date
) as days_to_departure
```

## Label validation

```sql
-- Base rate per as-of date (should be relatively stable)
select as_of_date, count(*) as n, sum(label) as n_positive,
       round(avg(label)::numeric, 4) as base_rate
from ml.labels
group by as_of_date
order by as_of_date;

-- Watch for: base rate suddenly jumping (data issue) or dropping to zero
```

---

# Temporal Cross-Validation Reference

## Why not random splits?

Random train/test splits on temporal data create label leakage: the model
trains on future events and validates on past events. This inflates metrics
dramatically — a model that looks like 90% precision in random CV might
actually be 50% in production.

Temporal CV simulates deployment: the model sees only past data and is
evaluated on future data, exactly as it would operate in production.

## The temporal split structure

```
time →

|========= train =========|=== label ===|    split 1 (as_of_date = t1)
     |========= train =========|=== label ===|    split 2 (as_of_date = t2)
          |========= train =========|=== label ===|    split 3 (as_of_date = t3)

                                   ↑ as_of_date
                         features use    labels use
                         events before   events after
```

### Key parameters

- **model_update_frequency**: how often we retrain (e.g., 3 months)
  → determines spacing between as-of dates
- **training_histories**: how much past data to use (e.g., 2 years, all)
  → determines train_start relative to as_of_date
- **label_timespan**: outcome window (e.g., 7 days, 3 months)
  → determines label_end relative to as_of_date
- **test_duration**: validation window length
  → determines how long we evaluate predictions

### Example configuration

```
first_as_of: 2020-01-01, last_as_of: 2024-06-01
frequency: 3 months → 19 as-of dates
histories: [2 years, all] → 38 train splits
label: 7 days, test: 3 months
```

## Evaluating across time

The key diagnostic: **are metrics stable across as-of dates?**

```sql
select
    e.as_of_date,
    mr.training_history,
    e.metrics->>'precision_at_10_pct' as p10,
    e.metrics->>'recall_at_10_pct' as r10,
    e.metrics->>'auc_roc' as auc
from results.evaluations e
join results.model_registry mr using (model_id)
where mr.model_group_id = <group_id>
order by e.as_of_date;
```

If precision drops significantly in recent splits, the model may be
degrading — the world changed and the model hasn't adapted.

## Model selection across time (Audition)

Don't pick the model with the best average metric. Pick the model that
performs *consistently well* across the most recent splits.

triage-pg formalizes this **natively**: run `triage audition` (or call
`triage.audition_pick()` in SQL) over the `triage.evaluations` /
`triage.audition` views — see `ml-evaluate` §4.0. Do not hand-roll model
selection in a triage-pg project. The query below shows the equivalent logic
against the old hand-rolled governance schema, kept only to make the
worst-case/consistency idea concrete:

```sql
-- Models ranked by worst-case performance in last 4 splits
select
    mr.model_type, mr.training_history,
    jsonb_agg(mr.hyperparameters) as hp,
    min((e.metrics->>'precision_at_10_pct')::numeric) as worst_p10,
    avg((e.metrics->>'precision_at_10_pct')::numeric) as avg_p10,
    stddev((e.metrics->>'precision_at_10_pct')::numeric) as std_p10
from results.evaluations e
join results.model_registry mr using (model_id)
where e.as_of_date >= '2023-06-01'
group by mr.model_type, mr.training_history
order by worst_p10 desc;
```
