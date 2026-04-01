-- pg-ml-pipeline: Complete ML schema setup
-- Creates ontology, ml, features, and results schemas.
-- Run after pg-data-discovery's setup_schemas.sql.

begin;

-- ============================================================
-- Extensions
-- ============================================================

create extension if not exists "uuid-ossp";
create extension if not exists "postgis";

-- ============================================================
-- Ontology Schema: Entities + Events
-- ============================================================

create schema if not exists ontology;
comment on schema ontology is 'Semantic layer: entities and events.';

create table if not exists ontology.entities (
    entity_id       uuid primary key default uuid_generate_v4(),
    entity_type     text not null,
    source_id       text not null,
    source_table    text,
    created_at      timestamptz not null default now(),
    attributes      jsonb not null default '{}'::jsonb
);

comment on table ontology.entities is
    'Things we predict about. Stable ID, original source_id, slowly-changing attributes.';

create index if not exists idx_entities_type on ontology.entities(entity_type);
create index if not exists idx_entities_source on ontology.entities(source_id);
create index if not exists idx_entities_attrs on ontology.entities using gin(attributes);
create unique index if not exists idx_entities_type_source
    on ontology.entities(entity_type, source_id);

create table if not exists ontology.events (
    event_id        uuid primary key default uuid_generate_v4(),
    entity_id       uuid not null references ontology.entities(entity_id),
    event_type      text not null,
    occurred_at     timestamptz not null,
    knowledge_date  timestamptz not null default now(),  -- when the system learned about this event
    location        geometry(Point, 4326),
    attributes      jsonb not null default '{}'::jsonb,
    source_table    text,
    created_at      timestamptz not null default now()
);

comment on table ontology.events is
    'Things that happen to entities in space and time. '
    'occurred_at = when it happened in the world. '
    'knowledge_date = when the information system learned about it. '
    'Features must filter on knowledge_date < as_of_date (not occurred_at). '
    'Labels filter on occurred_at (ground truth, regardless of reporting delay).';

create index if not exists idx_events_entity on ontology.events(entity_id);
create index if not exists idx_events_time on ontology.events(occurred_at);
create index if not exists idx_events_knowledge on ontology.events(knowledge_date);
create index if not exists idx_events_type on ontology.events(event_type);
create index if not exists idx_events_entity_time on ontology.events(entity_id, occurred_at);
create index if not exists idx_events_entity_knowledge
    on ontology.events(entity_id, knowledge_date);
create index if not exists idx_events_entity_type_time
    on ontology.events(entity_id, event_type, occurred_at);
create index if not exists idx_events_entity_type_knowledge
    on ontology.events(entity_id, event_type, knowledge_date);
create index if not exists idx_events_attrs on ontology.events using gin(attributes);
create index if not exists idx_events_location on ontology.events using gist(location);

-- Summary view
create or replace view ontology.entity_summary as
select
    e.entity_id, e.entity_type, e.source_id, e.attributes,
    count(ev.event_id) as total_events,
    min(ev.occurred_at) as first_event,
    max(ev.occurred_at) as last_event,
    array_agg(distinct ev.event_type order by ev.event_type) as event_types
from ontology.entities e
left join ontology.events ev on e.entity_id = ev.entity_id
group by e.entity_id;

-- Event type summary
create or replace view ontology.event_type_summary as
select
    event_type,
    count(*) as total_events,
    count(distinct entity_id) as distinct_entities,
    min(occurred_at) as earliest,
    max(occurred_at) as latest,
    count(location) as events_with_location,
    avg(extract(epoch from knowledge_date - occurred_at) / 86400.0)
        as avg_reporting_delay_days,
    max(extract(epoch from knowledge_date - occurred_at) / 86400.0)
        as max_reporting_delay_days
from ontology.events
group by event_type;

-- ============================================================
-- Entity Attribute History (Materialized States)
-- ============================================================
-- Derived from state_change events. Provides fast point-in-time
-- attribute lookups with validity windows.
--
-- Source of truth: ontology.events where event_type = 'state_change'
-- This view: convenience layer for feature computation.
--
-- See references/states_knowledge_date.md for full documentation.

-- Per-attribute history (for when attributes change independently)
create materialized view if not exists ontology.entity_attribute_history as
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
      and attributes ? 'attribute'
)
select
    entity_id,
    attribute_name,
    attribute_value,
    occurred_at as valid_from,
    next_change_at as valid_to,
    knowledge_date,
    next_knowledge_date as knowledge_valid_to
from attribute_changes;

create unique index if not exists idx_attr_history_pk
    on ontology.entity_attribute_history
    (entity_id, attribute_name, valid_from);

create index if not exists idx_attr_history_lookup
    on ontology.entity_attribute_history
    (entity_id, attribute_name, knowledge_date);

comment on materialized view ontology.entity_attribute_history is
    'Point-in-time entity attribute values derived from state_change events. '
    'Use knowledge_date filtering for features, valid_from for labels/cohort. '
    'Refresh after loading new events: REFRESH MATERIALIZED VIEW CONCURRENTLY ontology.entity_attribute_history;';

-- Full-snapshot history (for when entire state is recorded at once)
create materialized view if not exists ontology.entity_state_history as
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
      and attributes ? 'snapshot'
)
select
    entity_id,
    state,
    occurred_at as valid_from,
    next_change_at as valid_to,
    knowledge_date,
    next_knowledge_date as knowledge_valid_to
from snapshots;

create unique index if not exists idx_state_history_pk
    on ontology.entity_state_history
    (entity_id, valid_from);

create index if not exists idx_state_history_lookup
    on ontology.entity_state_history
    (entity_id, knowledge_date);

comment on materialized view ontology.entity_state_history is
    'Full entity state snapshots derived from state_change events with snapshot payload. '
    'Refresh after loading new events.';

-- ============================================================
-- ML Schema: Problem Definition
-- ============================================================

create schema if not exists ml;
comment on schema ml is 'ML problem definition: splits, cohorts, labels, collate, feature matrix.';

-- Temporal split definitions
create table if not exists ml.split_definitions (
    split_id        serial primary key,
    split_name      text not null,
    as_of_date      timestamptz not null,
    train_start     timestamptz not null,
    train_end       timestamptz not null,
    label_start     timestamptz not null,
    label_end       timestamptz not null,
    test_start      timestamptz,
    test_end        timestamptz,
    split_role      text not null default 'train',
    training_history text,
    as_of_date_type text not null default 'calendar',  -- 'calendar' or 'event_driven'
    created_at      timestamptz default now()
);

comment on table ml.split_definitions is
    'Temporal cross-validation splits. as_of_date_type indicates whether '
    'the prediction point is calendar-driven (e.g., every Monday) or '
    'event-driven (e.g., at the moment of arrival).';

create index if not exists idx_splits_as_of on ml.split_definitions(as_of_date);
create index if not exists idx_splits_role on ml.split_definitions(split_role);

create or replace view ml.temporal_splits as
select distinct as_of_date from ml.split_definitions order by as_of_date;

-- ============================================================
-- Multiple Label Definitions
-- ============================================================
-- Supports running the same experiment with different label
-- formulations to compare which is most useful for the action.

create table if not exists ml.label_definitions (
    label_id        serial primary key,
    label_name      text not null unique,   -- e.g. 'inspection_7d', 'inspection_30d'
    label_type      text not null default 'binary',  -- 'binary', 'multiclass', 'regression'
    outcome_event   text not null,          -- event_type that defines the outcome
    label_timespan  text not null,          -- e.g. '7 days', '30 days'
    description     text not null,
    label_query     text not null,          -- SQL template with {as_of_date}, {entity_id}
    created_at      timestamptz default now(),
    is_active       boolean default true
);

comment on table ml.label_definitions is
    'Multiple label formulations for the same experiment. Each defines a different '
    'way to measure the outcome. Labels filter on occurred_at (ground truth), '
    'not knowledge_date.';

-- Labels computed for each (entity, as_of_date, label_definition)
create table if not exists ml.labels (
    entity_id       uuid not null,
    as_of_date      timestamptz not null,
    label_id        integer not null references ml.label_definitions(label_id),
    label_value     integer,                -- binary: 0/1; multiclass: category int
    label_numeric   numeric,                -- regression: continuous value
    primary key (entity_id, as_of_date, label_id)
);

create index if not exists idx_labels_as_of on ml.labels(as_of_date);
create index if not exists idx_labels_label_id on ml.labels(label_id);

-- ============================================================
-- Collate Table: Pre-aggregated Event Building Blocks
-- ============================================================
-- Two-tier feature computation:
--   Tier 1: Pre-aggregate events into collate table (one expensive scan)
--   Tier 2: Compute features from collate table (fast, already aggregated)
--
-- The collate table stores, for each (entity, as_of_date, event_type),
-- the basic building blocks that all feature groups need.

create table if not exists ml.collate (
    entity_id       uuid not null,
    as_of_date      timestamptz not null,
    event_type      text not null,
    -- Count aggregates
    count_all       integer default 0,          -- all time before as_of
    count_30d       integer default 0,
    count_90d       integer default 0,
    count_180d      integer default 0,
    count_1y        integer default 0,
    -- Temporal aggregates
    last_occurred   timestamptz,                -- most recent event (by knowledge_date)
    first_occurred  timestamptz,                -- earliest event
    days_since_last numeric,                    -- as_of_date - last_occurred
    -- Numeric attribute aggregates (from JSONB, pre-extracted)
    sum_amount_30d  numeric default 0,
    sum_amount_90d  numeric default 0,
    avg_amount_90d  numeric,
    max_amount_90d  numeric,
    min_amount_90d  numeric,
    -- Spatial (if events have locations)
    last_location   geometry(Point, 4326),
    primary key (entity_id, as_of_date, event_type)
);

comment on table ml.collate is
    'Pre-aggregated event building blocks. One expensive scan of ontology.events, '
    'then all feature groups read from this small table instead. '
    'All temporal filters use knowledge_date < as_of_date (not occurred_at). '
    'Populate with scripts/build_collate_table.py or SQL in build_collate.sql.';

create index if not exists idx_collate_as_of on ml.collate(as_of_date);
create index if not exists idx_collate_entity on ml.collate(entity_id);

-- ============================================================
-- Features Schema
-- ============================================================

create schema if not exists features;
comment on schema features is 'Feature store: materialized views and tables computed from ontology.';

-- Feature registry: documentation of every feature
create table if not exists ml.feature_registry (
    feature_id          serial primary key,
    feature_group       text not null,
    feature_name        text not null unique,
    description         text not null,
    source_event_types  text[],
    temporal_window     text,
    aggregation         text,
    sql_definition      text,
    reads_from_collate  boolean default true,
    imputation_strategy text default 'zero_noflag',
    created_at          timestamptz default now(),
    is_active           boolean default true,
    notes               text
);

comment on table ml.feature_registry is
    'Documents every feature. All features must filter on knowledge_date < as_of_date. '
    'Features that read from ml.collate (reads_from_collate=true) inherit this guarantee '
    'from the collate build step.';

-- Feature matrix: wide table, one row per (entity, as_of_date)
create table if not exists ml.feature_matrix (
    entity_id       uuid not null,
    as_of_date      timestamptz not null,
    primary key (entity_id, as_of_date)
);

comment on table ml.feature_matrix is
    'Wide feature table. Columns added per feature group. Built from ml.collate '
    'and ontology.entity_attribute_history (via knowledge_date filtering).';

-- ============================================================
-- Results Schema: Model Governance
-- ============================================================

create schema if not exists results;
comment on schema results is 'Model governance: registry, predictions, evaluations, audits.';

-- Model groups
create table if not exists results.model_groups (
    model_group_id  serial primary key,
    model_group     text not null unique,
    description     text,
    entity_type     text,
    created_at      timestamptz default now()
);

-- Model registry — references which label definition was used
create table if not exists results.model_registry (
    model_id            uuid primary key default uuid_generate_v4(),
    model_group_id      integer references results.model_groups(model_group_id),
    model_type          text not null,
    hyperparameters     jsonb,
    feature_list        jsonb,
    n_features          integer,
    -- Label reference (supports multiple label definitions per experiment)
    label_id            integer references ml.label_definitions(label_id),
    label_name          text,               -- denormalized for convenience
    label_timespan      text,
    -- Temporal split
    split_id            integer references ml.split_definitions(split_id),
    as_of_date          timestamptz,
    train_start         timestamptz,
    train_end           timestamptz,
    training_history    text,
    -- Training stats
    n_train_rows        integer,
    n_positive_train    integer,
    base_rate_train     numeric(6,4),
    n_validation_rows   integer,
    n_positive_val      integer,
    base_rate_val       numeric(6,4),
    -- Aggregate metrics
    metrics             jsonb,
    -- Governance
    trained_at          timestamptz not null default now(),
    training_duration   interval,
    model_artifact_path text,
    experiment_config   text,       -- path to YAML config
    random_seed         integer,
    triage_model_group  integer,    -- if using Triage
    notes               text
);

create index if not exists idx_model_group on results.model_registry(model_group_id);
create index if not exists idx_model_trained on results.model_registry(trained_at);
create index if not exists idx_model_as_of on results.model_registry(as_of_date);

-- Predictions
create table if not exists results.predictions (
    prediction_id   bigserial primary key,
    model_id        uuid not null references results.model_registry(model_id),
    entity_id       uuid not null,
    as_of_date      timestamptz not null,
    score           numeric not null,
    rank_abs        integer,
    rank_pct        numeric(7,6),
    label_value     integer,            -- filled retroactively
    predicted_at    timestamptz not null default now()
);

create index if not exists idx_pred_model on results.predictions(model_id);
create index if not exists idx_pred_entity on results.predictions(entity_id);
create index if not exists idx_pred_date on results.predictions(as_of_date);
create index if not exists idx_pred_model_date on results.predictions(model_id, as_of_date);
create index if not exists idx_pred_score on results.predictions(model_id, score desc);

-- Evaluations: per-split metrics
create table if not exists results.evaluations (
    evaluation_id   serial primary key,
    model_id        uuid not null references results.model_registry(model_id),
    split_id        integer references ml.split_definitions(split_id),
    split_name      text,
    as_of_date      timestamptz,
    n_entities      integer,
    n_positive      integer,
    base_rate       numeric(6,4),
    -- Core metrics at various thresholds
    metrics         jsonb not null,
    evaluated_at    timestamptz default now()
);

create index if not exists idx_eval_model on results.evaluations(model_id);

-- Bias audit: per-subgroup metrics
create table if not exists results.bias_audits (
    audit_id        serial primary key,
    model_id        uuid not null references results.model_registry(model_id),
    split_id        integer references ml.split_definitions(split_id),
    subgroup_column text not null,
    subgroup_value  text not null,
    n_entities      integer,
    n_positive      integer,
    base_rate       numeric(6,4),
    metrics         jsonb not null,
    audited_at      timestamptz default now()
);

create index if not exists idx_bias_model on results.bias_audits(model_id);
create index if not exists idx_bias_subgroup on results.bias_audits(subgroup_column, subgroup_value);

-- Convenience views
create or replace view results.latest_models as
select distinct on (mg.model_group)
    mr.model_id, mg.model_group, mr.model_type,
    mr.metrics, mr.as_of_date, mr.trained_at
from results.model_registry mr
join results.model_groups mg using (model_group_id)
order by mg.model_group, mr.trained_at desc;

create or replace view results.model_comparison as
select
    mg.model_group,
    mr.model_type,
    mr.as_of_date,
    mr.metrics->>'auc_roc' as auc,
    mr.metrics->>'precision_at_10_pct' as p10,
    mr.metrics->>'recall_at_10_pct' as r10,
    mr.n_train_rows,
    mr.base_rate_train,
    mr.training_history,
    mr.trained_at
from results.model_registry mr
join results.model_groups mg using (model_group_id)
order by mg.model_group, mr.as_of_date, (mr.metrics->>'auc_roc')::numeric desc;

commit;
