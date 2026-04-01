-- pg-data-discovery: Ontology schema for ML projects
-- Run after setup_schemas.sql when the project involves ML.
--
-- Creates:
--   ontology.entities — the things we predict about or want to understand
--   ontology.events   — things that happen to entities in space and time

begin;

create schema if not exists ontology;
comment on schema ontology is 'Semantic layer: entities we model and events that happen to them.';

-- Ensure PostGIS is available for spatial events
create extension if not exists "postgis";
create extension if not exists "uuid-ossp";

-- ============================================================
-- Entities
-- ============================================================
-- An entity is anything we want to predict about or understand:
-- a container, a vessel, a voter, a legal case, a geographic zone.
--
-- Attributes that change rarely go in the attributes JSONB column.
-- Things that happen to entities go in the events table.

create table if not exists ontology.entities (
    entity_id       uuid primary key default uuid_generate_v4(),
    entity_type     text not null,          -- e.g. 'container', 'vessel', 'section', 'case'
    source_id       text not null,          -- original identifier from partner data
    source_table    text,                   -- which clean.* table this came from
    created_at      timestamptz not null default now(),
    attributes      jsonb not null default '{}'::jsonb
);

comment on table ontology.entities is
    'Things we predict about or want to understand. Each entity has a stable UUID, '
    'an original source_id from partner data, and slowly-changing attributes as JSONB.';

create index if not exists idx_entities_type
    on ontology.entities(entity_type);
create index if not exists idx_entities_source
    on ontology.entities(source_id);
create index if not exists idx_entities_attrs
    on ontology.entities using gin(attributes);

-- Prevent duplicate entities from the same source
create unique index if not exists idx_entities_type_source
    on ontology.entities(entity_type, source_id);

-- ============================================================
-- Events
-- ============================================================
-- An event is something that happens to an entity at a point in time
-- and optionally at a point in space.
--
-- Examples:
--   container arrival at port, customs inspection, yard move, departure
--   legal case filing, hearing, ruling
--   electoral section registration, vote count
--
-- Event-specific data goes in the attributes JSONB column.
-- This keeps the table flexible: different event types carry different payloads
-- without requiring schema changes.

create table if not exists ontology.events (
    event_id        uuid primary key default uuid_generate_v4(),
    entity_id       uuid not null references ontology.entities(entity_id),
    event_type      text not null,          -- e.g. 'arrival', 'inspection', 'departure'
    occurred_at     timestamptz not null,
    location        geometry(Point, 4326),  -- optional: where it happened
    attributes      jsonb not null default '{}'::jsonb,
    source_table    text,                   -- which clean.* table this came from
    created_at      timestamptz not null default now()
);

comment on table ontology.events is
    'Things that happen to entities. Each event has a time, optional location, '
    'and flexible JSONB attributes. This structure enables temporal feature engineering.';

-- Primary access patterns: events for a given entity, events in time range,
-- events by type, and JSONB attribute queries
create index if not exists idx_events_entity
    on ontology.events(entity_id);
create index if not exists idx_events_time
    on ontology.events(occurred_at);
create index if not exists idx_events_type
    on ontology.events(event_type);
create index if not exists idx_events_entity_time
    on ontology.events(entity_id, occurred_at);
create index if not exists idx_events_attrs
    on ontology.events using gin(attributes);
create index if not exists idx_events_location
    on ontology.events using gist(location);

-- ============================================================
-- Entity-Event Summary View
-- ============================================================
-- Convenience view: entity with its event timeline summary.

create or replace view ontology.entity_summary as
select
    e.entity_id,
    e.entity_type,
    e.source_id,
    e.attributes as entity_attributes,
    count(ev.event_id) as total_events,
    min(ev.occurred_at) as first_event,
    max(ev.occurred_at) as last_event,
    array_agg(distinct ev.event_type order by ev.event_type) as event_types
from ontology.entities e
left join ontology.events ev on e.entity_id = ev.entity_id
group by e.entity_id, e.entity_type, e.source_id, e.attributes;

comment on view ontology.entity_summary is
    'One row per entity with event count, time range, and event type list.';

commit;
