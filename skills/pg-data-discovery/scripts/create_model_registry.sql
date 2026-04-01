-- pg-data-discovery: Model registry and governance tables
-- Run after create_ontology_tables.sql for ML projects.
--
-- Creates:
--   results.model_registry    — metadata for every trained model
--   results.predictions       — scored predictions with model provenance
--   results.evaluations       — per-split evaluation metrics
--   results.feature_registry  — documentation of every feature
--   features.*                — schema for feature store tables

begin;

create schema if not exists results;
comment on schema results is 'Model outputs: registry, predictions, evaluations, governance.';

create schema if not exists features;
comment on schema features is 'Temporal feature store. Features computed from ontology via SQL.';

-- ============================================================
-- Feature Registry
-- ============================================================
-- Documents every feature: what it measures, how it's computed,
-- what temporal window it uses. This is governance, not execution —
-- actual feature computation happens as materialized views or
-- tables in the features schema.

create table if not exists results.feature_registry (
    feature_id          serial primary key,
    feature_name        text not null unique,
    description         text not null,          -- human-readable: what this measures
    source_event_types  text[],                 -- which event types feed this feature
    temporal_window     text,                   -- e.g. '30 days', '6 months', 'all history'
    aggregation         text,                   -- e.g. 'count', 'avg', 'rate', 'last'
    sql_definition      text,                   -- the SQL that computes this feature
    created_at          timestamptz default now(),
    notes               text
);

comment on table results.feature_registry is
    'Documents every feature in the feature store. The SQL definition captures '
    'exactly how the feature is computed, enabling reproducibility and audit.';

-- ============================================================
-- Model Registry
-- ============================================================
-- One row per trained model. Tracks everything needed to reproduce
-- and audit the model.

create table if not exists results.model_registry (
    model_id            uuid primary key default uuid_generate_v4(),
    model_group         text,                   -- logical grouping (e.g. 'dwell_time_v2')
    model_type          text not null,          -- e.g. 'random_forest', 'xgboost', 'logistic'
    hyperparameters     jsonb,
    feature_list        jsonb,                  -- ordered list of feature names used
    label_definition    text,                   -- what we're predicting, in plain language
    label_sql           text,                   -- the SQL that computes the label
    -- Temporal split boundaries
    temporal_config     jsonb,                  -- full temporal CV config
    train_start         timestamptz,
    train_end           timestamptz,
    validation_start    timestamptz,
    validation_end      timestamptz,
    -- Metrics
    metrics             jsonb,                  -- precision, recall, AUC, etc.
    -- Bias audit
    bias_audit          jsonb,                  -- metrics broken by subgroup
    -- Metadata
    trained_at          timestamptz not null default now(),
    training_duration   interval,
    n_train_rows        integer,
    n_validation_rows   integer,
    model_artifact_path text,                   -- filesystem path to serialized model
    triage_model_group  integer,                -- Triage model_group_id if using Triage
    notes               text
);

comment on table results.model_registry is
    'One row per trained model. Captures hyperparameters, features, temporal split, '
    'metrics, and bias audit. Designed for full reproducibility and governance.';

create index if not exists idx_model_group
    on results.model_registry(model_group);
create index if not exists idx_model_trained
    on results.model_registry(trained_at);

-- ============================================================
-- Predictions
-- ============================================================
-- Stores every prediction with provenance back to the model
-- that generated it.

create table if not exists results.predictions (
    prediction_id       uuid primary key default uuid_generate_v4(),
    model_id            uuid not null references results.model_registry(model_id),
    entity_id           uuid not null references ontology.entities(entity_id),
    as_of_date          timestamptz not null,   -- the "prediction point" in time
    score               numeric,                -- model output (probability, regression value)
    rank_abs            integer,                -- absolute rank within this prediction batch
    rank_pct            numeric(5,4),           -- percentile rank (0.0 to 1.0)
    label_value         integer,                -- actual outcome (null until known)
    predicted_at        timestamptz not null default now()
);

comment on table results.predictions is
    'Every prediction tied to its model and entity. label_value is filled retroactively '
    'when the outcome becomes known, enabling temporal evaluation.';

create index if not exists idx_pred_model
    on results.predictions(model_id);
create index if not exists idx_pred_entity
    on results.predictions(entity_id);
create index if not exists idx_pred_date
    on results.predictions(as_of_date);
create index if not exists idx_pred_model_date
    on results.predictions(model_id, as_of_date);

-- ============================================================
-- Evaluations
-- ============================================================
-- Per-split evaluation metrics. Complements the summary metrics
-- in model_registry by storing detail per temporal fold.

create table if not exists results.evaluations (
    evaluation_id       serial primary key,
    model_id            uuid not null references results.model_registry(model_id),
    split_name          text,                   -- e.g. 'fold_1', 'fold_2', 'test'
    split_start         timestamptz,
    split_end           timestamptz,
    n_entities          integer,
    n_positive          integer,
    metrics             jsonb not null,          -- precision@k, recall@k, AUC, etc.
    -- Subgroup metrics for bias audit
    subgroup_column     text,                   -- e.g. 'district', 'origin_port'
    subgroup_metrics    jsonb,                  -- metrics per subgroup value
    evaluated_at        timestamptz default now()
);

comment on table results.evaluations is
    'Per-fold evaluation metrics with optional subgroup breakdown for bias auditing.';

create index if not exists idx_eval_model
    on results.evaluations(model_id);

-- ============================================================
-- Convenience: Latest model per group
-- ============================================================

create or replace view results.latest_models as
select distinct on (model_group)
    model_id,
    model_group,
    model_type,
    metrics,
    trained_at
from results.model_registry
where model_group is not null
order by model_group, trained_at desc;

comment on view results.latest_models is
    'Most recently trained model per model_group.';

commit;
