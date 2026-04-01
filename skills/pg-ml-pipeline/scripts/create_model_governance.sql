-- pg-ml-pipeline: Model governance schema
-- Creates results tables for model registry, predictions, evaluations,
-- and model groups.
-- Run after setup_ml_schemas.sql.

begin;

\echo 'Creating model governance schema...'

create schema if not exists results;
comment on schema results is 'Model outputs: registry, predictions, evaluations, groups.';

-- ============================================================
-- Model Registry
-- ============================================================

create table if not exists results.model_registry (
    model_id        text primary key,
    model_group     text not null,
    model_type      text not null,
    hyperparameters jsonb not null default '{}'::jsonb,
    train_split     text not null,
    label_id        integer,
    training_history text,
    feature_list    text[],
    n_train_rows    integer,
    n_features      integer,
    created_at      timestamptz not null default now()
);

comment on table results.model_registry is
    'Every trained model. model_group clusters models by type+config for Audition. '
    'hyperparameters stored as JSONB for queryable comparison.';

create index if not exists idx_model_group on results.model_registry(model_group);
create index if not exists idx_model_split on results.model_registry(train_split);
create index if not exists idx_model_type on results.model_registry(model_type);

-- ============================================================
-- Predictions
-- ============================================================

create table if not exists results.predictions (
    prediction_id   bigserial primary key,
    model_id        text not null references results.model_registry(model_id),
    entity_id       uuid not null,
    as_of_date      timestamptz not null,
    score           numeric not null,
    label           integer,
    rank_pct        numeric,
    rank_abs        integer
);

comment on table results.predictions is
    'Every prediction with model provenance. '
    'rank_pct = percentile rank (0-1, lower = higher risk). '
    'label stored alongside for evaluation convenience.';

create index if not exists idx_pred_model on results.predictions(model_id);
create index if not exists idx_pred_entity on results.predictions(entity_id);
create index if not exists idx_pred_date on results.predictions(as_of_date);
create index if not exists idx_pred_score on results.predictions(model_id, score desc);

-- ============================================================
-- Evaluations
-- ============================================================

create table if not exists results.evaluations (
    eval_id         bigserial primary key,
    model_id        text not null references results.model_registry(model_id),
    split_name      text not null,
    metrics         jsonb not null default '{}'::jsonb,
    subgroup_metrics jsonb,
    evaluated_at    timestamptz not null default now()
);

comment on table results.evaluations is
    'Per-split metrics for each model. '
    'metrics: {precision_at_10_pct, recall_at_10_pct, auc_roc, ...}. '
    'subgroup_metrics: {column: {value: {metric: val}}} for bias audit.';

create index if not exists idx_eval_model on results.evaluations(model_id);
create index if not exists idx_eval_split on results.evaluations(split_name);
create index if not exists idx_eval_metrics on results.evaluations using gin(metrics);

-- ============================================================
-- Model Groups (for Audition)
-- ============================================================

create table if not exists results.model_groups (
    group_id        serial primary key,
    group_name      text not null unique,
    description     text,
    selection_rule  text,
    selected_model  text references results.model_registry(model_id),
    selected_at     timestamptz,
    created_at      timestamptz not null default now()
);

comment on table results.model_groups is
    'Logical groupings for model selection (Audition). '
    'selection_rule describes how the winning model was chosen. '
    'selected_model points to the production model for this group.';

-- ============================================================
-- Label Definitions
-- ============================================================

create table if not exists ml.label_definitions (
    label_id        serial primary key,
    label_name      text not null unique,
    description     text,
    label_query     text not null,
    label_timespan  interval,
    created_at      timestamptz not null default now()
);

comment on table ml.label_definitions is
    'Registered label formulations. Different labeling strategies can be '
    'compared by training models with different label_id values.';

-- ============================================================
-- Useful views
-- ============================================================

create or replace view results.model_comparison as
select
    mr.model_group,
    mr.model_type,
    mr.train_split,
    e.split_name,
    (e.metrics->>'auc_roc')::numeric as auc_roc,
    (e.metrics->>'precision_at_10_pct')::numeric as p10,
    (e.metrics->>'recall_at_10_pct')::numeric as r10,
    (e.metrics->>'base_rate')::numeric as base_rate,
    (e.metrics->>'n_total')::integer as n_total
from results.evaluations e
join results.model_registry mr using (model_id)
order by mr.model_group, e.split_name;

comment on view results.model_comparison is
    'Quick comparison of key metrics across models and splits.';

\echo 'Model governance schema created.'

commit;
