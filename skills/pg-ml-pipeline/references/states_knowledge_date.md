> **Methodology reference — the concepts here are substrate-agnostic and fully
> current.** Where examples below show `ml.cohort` / `ml.temporal_splits` DDL,
> that is the pre-triage-pg hand-rolled substrate: in a triage-pg project the
> same point-in-time discipline is expressed in the `experiment.yaml` config
> blocks and enforced inside `triage run` — do NOT create `ml.*` objects.

# States, Knowledge Date, and Point-in-Time Correctness

This is the most important reference document in the ML pipeline skill.
Getting temporal boundaries wrong is the most common source of label
leakage in applied ML — and the most difficult to detect because the
model still "works," it just works much worse in production than in
evaluation.

## The Two Temporal Problems

### Problem 1: When did it happen vs. when did we know?

An event has two timestamps:

- **`occurred_at`**: when the event actually happened in the world.
  The container was inspected on March 5th.
- **`knowledge_date`**: when the information system recorded the event.
  The inspection result was entered into the database on March 8th.

The gap between these two dates varies by domain:

| Domain | Typical gap | Example |
|---|---|---|
| Container terminal | Hours to days | Inspection happens at dock, result entered later |
| Legal/judicial | Days to weeks | Hearing happens in court, ruling filed days later |
| Electoral | Days to months | Irregularity occurs on election day, investigation report filed months later |
| Health/epidemiology | Days to weeks | Symptom onset vs. lab result entry |
| Financial | Seconds to days | Transaction occurs vs. settlement/reporting |

**Why this matters for ML**: features must only use information that was
*actually available* at prediction time. If a container was inspected on
March 5th but the result wasn't entered until March 8th, a prediction
made on March 6th cannot use that inspection result — even though the
inspection "happened" before the prediction date.

**Rule**: features must filter on `knowledge_date < as_of_date`, not
`occurred_at < as_of_date`.

Labels, conversely, use `occurred_at` — we want to know if the outcome
actually happened within the label window, regardless of when it was recorded.

```
Timeline:
    March 5         March 6         March 8
    │               │               │
    inspection      prediction      result entered
    occurred_at     as_of_date      knowledge_date
    │               │               │
    ├── label: yes, inspection occurred before label window end
    └── feature: NO, knowledge_date > as_of_date
                     we didn't know about it yet
```

### Problem 2: What was the entity's state at prediction time?

Entity attributes change over time. A person moves districts. A facility
changes its risk classification. A container's shipper gets flagged.

If you use the *current* attributes when computing features for a historical
as-of date, you're leaking future information into the past. The person
was in Oaxaca in 2022 — using their 2024 CDMX address for a 2022
prediction is wrong.

**Rule**: entity attribute features must use the attribute values that were
valid *at the as-of date*, not the current values.

## The Event Sourcing → Materialized States Pattern

### Design principle

Events are the **source of truth**. Every change to an entity's state is
recorded as an event. The states table is a **derived, materialized view**
that provides fast point-in-time lookups by pre-computing validity windows.

```
                    Source of truth
                         │
                         ▼
            ┌─────────────────────────┐
            │   ontology.events       │
            │                         │
            │  event_type =           │
            │    'arrival'            │  ← domain events
            │    'inspection'         │
            │    'departure'          │
            │    'state_change'       │  ← attribute change events
            │                         │
            │  occurred_at            │  ← when it happened
            │  knowledge_date         │  ← when we learned about it
            │  attributes (JSONB)     │  ← event payload
            └──────────┬──────────────┘
                       │
                       │  materialized from events
                       ▼
            ┌─────────────────────────┐
            │   ontology.states       │
            │   (materialized view)   │
            │                         │
            │  entity_id              │
            │  state (JSONB)          │  ← full attribute snapshot
            │  valid_from             │  ← when this state became true
            │  valid_to               │  ← when next state replaced it
            │  knowledge_date         │  ← when we knew about this state
            └─────────────────────────┘
```

### Recording attribute changes as events

When an entity's attributes change, record it as an event with
`event_type = 'state_change'`:

```sql
-- Example: person moves from Oaxaca to CDMX
insert into ontology.events
    (entity_id, event_type, occurred_at, knowledge_date, attributes)
values (
    'abc-123',
    'state_change',
    '2023-06-01'::timestamptz,       -- when the move happened
    '2023-06-15'::timestamptz,       -- when we learned about it
    '{
        "attribute": "district",
        "old_value": "OAX-01",
        "new_value": "CMX-05",
        "reason": "address_update"
    }'::jsonb
);

-- Example: facility risk classification changed
insert into ontology.events
    (entity_id, event_type, occurred_at, knowledge_date, attributes)
values (
    'facility-789',
    'state_change',
    '2024-01-15'::timestamptz,
    '2024-01-15'::timestamptz,       -- learned immediately
    '{
        "attribute": "risk_level",
        "old_value": "low",
        "new_value": "high",
        "reason": "violation_history"
    }'::jsonb
);
```

### The state_change event structure

For `state_change` events, the `attributes` JSONB should contain:

```json
{
    "attribute": "name_of_attribute_that_changed",
    "old_value": "previous value (for audit trail)",
    "new_value": "new value",
    "reason": "optional: why the change happened"
}
```

For cases where multiple attributes change at once (e.g., a full profile
update), you can either record multiple `state_change` events or use a
bulk format:

```json
{
    "changes": [
        {"attribute": "district", "old_value": "OAX-01", "new_value": "CMX-05"},
        {"attribute": "phone", "old_value": "951...", "new_value": "55..."}
    ],
    "reason": "annual_address_verification"
}
```

### Initial state

When an entity is first created, its initial attributes should also be
recorded as a `state_change` event (with `old_value` as null). This
ensures the states materialized view has a complete history:

```sql
-- When creating an entity, also record its initial state
with new_entity as (
    insert into ontology.entities
        (entity_type, source_id, attributes)
    values ('person', 'CURP-123', '{"district": "OAX-01", "risk": "low"}'::jsonb)
    returning entity_id, created_at, attributes
)
insert into ontology.events
    (entity_id, event_type, occurred_at, knowledge_date, attributes)
select
    entity_id,
    'state_change',
    created_at,
    created_at,
    jsonb_build_object(
        'snapshot', attributes,
        'reason', 'initial_state'
    )
from new_entity;
```

### Materializing the states view

The states table reconstructs validity windows from the event stream.
For each entity, it chains state_change events into (valid_from, valid_to)
intervals.

**For single-attribute tracking** (most common — each state_change modifies
one attribute at a time):

```sql
create materialized view ontology.entity_attribute_history as
with attribute_changes as (
    select
        entity_id,
        occurred_at,
        knowledge_date,
        attributes->>'attribute' as attribute_name,
        attributes->>'new_value' as attribute_value,
        lead(occurred_at) over (
            partition by entity_id, attributes->>'attribute'
            order by occurred_at
        ) as next_change_at,
        lead(knowledge_date) over (
            partition by entity_id, attributes->>'attribute'
            order by occurred_at
        ) as next_knowledge_date
    from ontology.events
    where event_type = 'state_change'
      and attributes ? 'attribute'  -- single-attribute format
)
select
    entity_id,
    attribute_name,
    attribute_value,
    occurred_at as valid_from,
    next_change_at as valid_to,         -- null = still current
    knowledge_date,
    next_knowledge_date as knowledge_valid_to
from attribute_changes;

create index idx_attr_history_lookup
    on ontology.entity_attribute_history
    (entity_id, attribute_name, valid_from);

create index idx_attr_history_knowledge
    on ontology.entity_attribute_history
    (entity_id, attribute_name, knowledge_date);
```

**For full-snapshot tracking** (when you record the entire entity state):

```sql
create materialized view ontology.entity_state_history as
with snapshots as (
    select
        entity_id,
        occurred_at,
        knowledge_date,
        attributes->'snapshot' as state,
        lead(occurred_at) over (
            partition by entity_id order by occurred_at
        ) as next_change_at,
        lead(knowledge_date) over (
            partition by entity_id order by occurred_at
        ) as next_knowledge_date
    from ontology.events
    where event_type = 'state_change'
      and attributes ? 'snapshot'  -- full snapshot format
)
select
    entity_id,
    state,
    occurred_at as valid_from,
    next_change_at as valid_to,
    knowledge_date,
    next_knowledge_date as knowledge_valid_to
from snapshots;

create index idx_state_history_lookup
    on ontology.entity_state_history
    (entity_id, valid_from);
```

### Querying entity state at a point in time

**Using occurred_at** (what was the state at this real-world moment?):

```sql
-- What district was person abc-123 in on 2022-06-01?
select attribute_value
from ontology.entity_attribute_history
where entity_id = 'abc-123'
  and attribute_name = 'district'
  and valid_from <= '2022-06-01'
  and (valid_to is null or valid_to > '2022-06-01');
```

**Using knowledge_date** (what state did we *know about* at prediction time?):
This is what features must use.

```sql
-- What district did we believe person abc-123 was in on 2022-06-01?
-- We might have known about a move that hadn't been recorded yet,
-- or we might not yet know about a move that already happened.
select attribute_value
from ontology.entity_attribute_history
where entity_id = 'abc-123'
  and attribute_name = 'district'
  and knowledge_date <= '2022-06-01'
  and (knowledge_valid_to is null or knowledge_valid_to > '2022-06-01');
```

### Feature computation using states

When computing entity attribute features, use the states view with
knowledge_date filtering:

```sql
-- CORRECT: point-in-time entity attribute using knowledge_date
select
    c.entity_id,
    c.as_of_date,
    ah.attribute_value as district
from ml.cohort c
left join ontology.entity_attribute_history ah
    on c.entity_id = ah.entity_id
    and ah.attribute_name = 'district'
    and ah.knowledge_date <= c.as_of_date
    and (ah.knowledge_valid_to is null or ah.knowledge_valid_to > c.as_of_date);

-- WRONG: using current entity attributes (future leakage)
select
    c.entity_id,
    c.as_of_date,
    e.attributes->>'district' as district  -- THIS IS WRONG
from ml.cohort c
join ontology.entities e on c.entity_id = e.entity_id;
```

### Refreshing the states view

After loading new events, refresh the materialized views:

```sql
refresh materialized view concurrently ontology.entity_attribute_history;
refresh materialized view concurrently ontology.entity_state_history;
```

Schedule this in the pipeline — it should run after any event ingestion.

### When to use which view

| Pattern | Use `entity_attribute_history` | Use `entity_state_history` |
|---|---|---|
| Few attributes change independently | ✓ | |
| Many attributes change together | | ✓ |
| Need to query one attribute at a time | ✓ | |
| Need full entity snapshot | | ✓ |
| Mixed | ✓ (primary) | ✓ (supplementary) |

You can create both views — they read from the same events. Use whichever
is more convenient for the feature query.

## Cohort Implications

If entity state affects cohort eligibility (e.g., "only active facilities"),
the cohort query must also use point-in-time state:

```sql
-- Cohort: entities that were 'active' at the as-of date
-- (using knowledge_date for what we knew)
select e.entity_id, s.as_of_date
from ontology.entities e
cross join ml.temporal_splits s
join ontology.entity_attribute_history ah
    on e.entity_id = ah.entity_id
    and ah.attribute_name = 'status'
    and ah.attribute_value = 'active'
    and ah.knowledge_date <= s.as_of_date
    and (ah.knowledge_valid_to is null or ah.knowledge_valid_to > s.as_of_date)
where e.entity_type = 'facility';
```

This is essentially the Triage `states` table pattern, but derived from events
rather than maintained as a separate table.

## Summary of Temporal Rules

| What | Filter by | Rationale |
|---|---|---|
| Features from events | `knowledge_date < as_of_date` | Only use info we actually had |
| Features from entity attributes | `knowledge_date <= as_of_date` via states view | Point-in-time attribute values |
| Labels | `occurred_at > as_of_date AND occurred_at <= label_end` | Did it actually happen? |
| Cohort (event-based) | `occurred_at <= as_of_date` or `knowledge_date <= as_of_date` | Depends on whether arrival itself has reporting delay |
| Cohort (state-based) | `knowledge_date <= as_of_date` via states view | Was entity in eligible state? |

The key asymmetry: **features use knowledge_date** (what did we know?),
**labels use occurred_at** (what actually happened?). This asymmetry is
intentional — it simulates real deployment where you make predictions with
imperfect information but evaluate against ground truth.
