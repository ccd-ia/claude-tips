> **triage-pg now owns this step** (`cohort_config` in `experiment.yaml` — one
> `{as_of_date}`-parameterized SELECT; temporal fan-out and materialization
> happen inside `triage run`). The `ml.cohort` / `ml.temporal_splits` DDL below
> is the pre-triage-pg hand-rolled substrate, kept for methodology background
> only — do NOT create these objects in a triage-pg project.

# Cohort Patterns Reference

The cohort defines **who is eligible for prediction at each as-of date**.
Not every entity qualifies at every point in time — a container that hasn't
arrived yet, a case that has already been resolved, or a patient who has
been discharged are not in the cohort for their respective prediction tasks.

Getting the cohort right prevents two critical errors:
1. **Label leakage**: including entities whose outcome is already known
2. **Impossible predictions**: including entities that couldn't have been
   predicted at the time (e.g., they didn't exist yet)

## Core Structure

Every cohort query produces rows of `(entity_id, as_of_date)` — the set
of entities eligible for prediction at each temporal split point.

```sql
create materialized view ml.cohort as
select
    e.entity_id,
    s.as_of_date,
    e.entity_type,
    e.attributes
from ontology.entities e
cross join ml.temporal_splits s
where <eligibility_condition>
  and <exclusion_condition>;
```

## Common Cohort Patterns

### 1. Arrival-based (logistics, customs)

Entity enters the cohort when it arrives and leaves when it departs.

```sql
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
)
```

### 2. Enrollment-based (social services, health)

Entity enters when enrolled, exits when the program ends or they are discharged.

```sql
where exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'enrollment'
      and ev.occurred_at <= s.as_of_date
)
and not exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.event_type in ('discharge', 'program_end')
      and ev.occurred_at <= s.as_of_date
)
```

### 3. Geographic (electoral, spatial)

Entity is eligible if it belongs to a geographic area under analysis.

```sql
where e.entity_type = 'electoral_section'
  and e.attributes->>'state_code' = any(array['OAX', 'VER', 'TAB', 'CHI'])
```

### 4. Recurrence (repeat interactions)

Entity must have at least N prior events to be eligible (enough history
for meaningful features).

```sql
where (
    select count(*) from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.knowledge_date < s.as_of_date
) >= 3
```

## Exclusion Patterns

### Already-labeled entities

Exclude entities whose outcome is already known at the as-of date.
Without this exclusion, you train on entities whose future you already know.

```sql
and not exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'extended_inspection'
      and ev.occurred_at <= s.as_of_date
)
```

### Too-recent entities

Exclude entities that arrived so recently they haven't had enough time
for the label window to complete. This prevents right-censoring bias.

```sql
and exists (
    select 1 from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'arrival'
      and ev.occurred_at <= s.as_of_date - interval '7 days'
)
```

### Insufficient history

Exclude entities with too few prior events for reliable feature computation.

```sql
and (
    select count(*) from ontology.events ev
    where ev.entity_id = e.entity_id
      and ev.knowledge_date < s.as_of_date
) >= 2
```

## Cohort Definitions Table

Register cohort definitions for reproducibility and experimentation with
different eligibility criteria.

```sql
insert into ml.cohort_definitions
    (cohort_name, description, cohort_query)
values (
    'active_containers',
    'Containers that have arrived but not departed',
    $cohort$
    select e.entity_id, '{as_of_date}'::timestamptz as as_of_date
    from ontology.entities e
    where e.entity_type = 'container'
    and exists (
        select 1 from ontology.events ev
        where ev.entity_id = e.entity_id
          and ev.event_type = 'arrival'
          and ev.occurred_at <= '{as_of_date}'
    )
    and not exists (
        select 1 from ontology.events ev
        where ev.entity_id = e.entity_id
          and ev.event_type = 'departure'
          and ev.occurred_at <= '{as_of_date}'
    )
    $cohort$
);
```

The `{as_of_date}` placeholder is filled by the cohort materialization
function when iterating over temporal splits.

## Cohort Validation

After materializing the cohort, check:

```sql
-- Cohort size per as-of date (should be stable or growing)
select as_of_date, count(*) as cohort_size
from ml.cohort
group by as_of_date
order by as_of_date;

-- No entity appears twice at the same as-of date
select entity_id, as_of_date, count(*)
from ml.cohort
group by entity_id, as_of_date
having count(*) > 1;

-- Cohort members all have at least one event before as-of date
select count(*) as orphan_count
from ml.cohort c
where not exists (
    select 1 from ontology.events ev
    where ev.entity_id = c.entity_id
      and ev.knowledge_date < c.as_of_date
);
```

If the cohort size drops sharply at certain as-of dates, investigate
whether an exclusion criterion is too aggressive or whether the data has
temporal gaps.
