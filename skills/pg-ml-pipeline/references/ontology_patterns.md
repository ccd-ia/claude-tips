# Ontology Patterns Reference

The ontology layer (`ontology.entities` + `ontology.events`) provides
the semantic abstraction between raw/clean data and ML features. Clean
tables hold domain-specific columns; the ontology normalizes everything
into entities (things) and events (things that happen to things in time).

## Why the Ontology Matters

1. **Temporal boundaries enforceable**: features filter on `knowledge_date`,
   labels filter on `occurred_at` — both columns live on the events table
2. **Feature reuse**: the same feature computation works across domains
   because it reads from a uniform schema
3. **Interpretability**: feature names like `arrival_count_90d` are meaningful
   because event types are named, not column indices

## Entity Extraction

### Identifying the entity

The entity is the thing we predict about. It must have:
- A **stable identifier** across time (doesn't change between events)
- A **type** (container, person, case, section, facility)
- **Attributes** that describe it (can change over time — use `entity_attribute_history`)

### From clean tables

```sql
-- Logistics: containers
insert into ontology.entities (entity_type, source_id, source_table, attributes)
select
    'container',
    container_id::text,
    'clean.containers',
    jsonb_build_object(
        'origin_port', origin_port,
        'commodity_code', commodity_code,
        'carrier', carrier_name,
        'container_type', container_type
    )
from clean.containers
on conflict (entity_type, source_id) do update
    set attributes = excluded.attributes;

-- Legal: cases
insert into ontology.entities (entity_type, source_id, source_table, attributes)
select
    'case',
    case_number::text,
    'clean.cases',
    jsonb_build_object(
        'case_type', case_type,
        'jurisdiction', jurisdiction,
        'filing_date', filing_date::text
    )
from clean.cases
on conflict (entity_type, source_id) do update
    set attributes = excluded.attributes;

-- Electoral: sections
insert into ontology.entities (entity_type, source_id, source_table, attributes)
select
    'electoral_section',
    section_id::text,
    'clean.secciones',
    jsonb_build_object(
        'state_code', state_code,
        'district', district,
        'municipality', municipality
    )
from clean.secciones
on conflict (entity_type, source_id) do update
    set attributes = excluded.attributes;
```

### Deduplication

If the same entity appears in multiple source tables, use
`on conflict (entity_type, source_id) do update` to merge attributes
rather than creating duplicates.

## Event Extraction

### From clean tables

Events are timestamped facts about entities. Each event has:
- **entity_id**: FK to the entity it happened to
- **event_type**: what happened (arrival, inspection, filing, vote)
- **occurred_at**: when it happened in the world
- **knowledge_date**: when the system learned about it (defaults to now())
- **attributes**: event-specific details as JSONB

```sql
-- Logistics: arrivals
insert into ontology.events
    (entity_id, event_type, occurred_at, knowledge_date, location, attributes, source_table)
select
    e.entity_id,
    'arrival',
    c.arrival_time,
    coalesce(c.reported_at, c.arrival_time),  -- knowledge_date if available
    ST_SetSRID(ST_MakePoint(c.lon, c.lat), 4326),
    jsonb_build_object(
        'weight_kg', c.weight_kg,
        'seal_number', c.seal_number,
        'vessel_name', c.vessel_name
    ),
    'clean.movements'
from clean.movements c
join ontology.entities e
    on e.entity_type = 'container'
    and e.source_id = c.container_id::text
where c.movement_type = 'arrival';

-- Legal: hearings
insert into ontology.events
    (entity_id, event_type, occurred_at, attributes, source_table)
select
    e.entity_id,
    'hearing',
    h.hearing_date,
    jsonb_build_object(
        'hearing_type', h.hearing_type,
        'judge', h.judge_name,
        'outcome', h.outcome
    ),
    'clean.hearings'
from clean.hearings h
join ontology.entities e
    on e.entity_type = 'case'
    and e.source_id = h.case_number::text;

-- Electoral: votes
insert into ontology.events
    (entity_id, event_type, occurred_at, attributes, source_table)
select
    e.entity_id,
    'vote_count',
    v.election_date,
    jsonb_build_object(
        'party', v.party,
        'votes', v.vote_count,
        'turnout_pct', v.turnout_pct
    ),
    'clean.resultados'
from clean.resultados v
join ontology.entities e
    on e.entity_type = 'electoral_section'
    and e.source_id = v.section_id::text;
```

## Domain-Specific Mappings

### Logistics (container terminals, ports)

| Clean table | Entity type | Event types |
|---|---|---|
| containers | container | — (entity attributes only) |
| movements | container | arrival, departure, transshipment |
| inspections | container | inspection, extended_inspection |
| customs_declarations | container | customs_clearance, customs_hold |

### Legal (case management)

| Clean table | Entity type | Event types |
|---|---|---|
| cases | case | — (entity attributes only) |
| filings | case | filing, amendment |
| hearings | case | hearing, ruling |
| resolutions | case | resolution, appeal |

### Electoral (monitoring)

| Clean table | Entity type | Event types |
|---|---|---|
| secciones | electoral_section | — (entity attributes only) |
| resultados | electoral_section | vote_count |
| incidencias | electoral_section | incident |
| observadores | electoral_section | observation |

## Knowledge Date

When the source data includes a reporting timestamp (distinct from the
event timestamp), map it to `knowledge_date`. This enables realistic
feature computation — features should only use information the system
actually had at the time of prediction.

```sql
-- If reported_at exists in source data
knowledge_date = coalesce(c.reported_at, c.event_time)

-- If not, default to occurred_at (assumes instant reporting)
knowledge_date = c.event_time
```

Read `references/states_knowledge_date.md` for the full explanation.

## Post-Load Checklist

After loading entities and events, verify:

```sql
-- All events reference valid entities
select count(*) from ontology.events ev
where not exists (
    select 1 from ontology.entities e where e.entity_id = ev.entity_id
);

-- Event type distribution
select event_type, count(*), min(occurred_at), max(occurred_at)
from ontology.events
group by event_type
order by count(*) desc;

-- Refresh materialized views
refresh materialized view concurrently ontology.entity_attribute_history;
refresh materialized view concurrently ontology.entity_state_history;
```
