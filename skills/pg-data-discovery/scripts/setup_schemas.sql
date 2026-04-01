-- pg-data-discovery: Schema and lineage table setup
-- Run once at project initialization.
--
-- Creates three schemas:
--   raw.*      — Partner data loaded as-is, all columns text
--   clean.*    — Typed, renamed, unified, no imputations
--   lineage.*  — Load tracking, transform logs, quality stats

begin;

-- ============================================================
-- Schemas
-- ============================================================

create schema if not exists raw;
comment on schema raw is 'Partner data loaded exactly as received. One file = one table. All columns text.';

create schema if not exists clean;
comment on schema clean is 'Typed, renamed, unified data. No imputations. Nulls preserved.';

create schema if not exists lineage;
comment on schema lineage is 'Data provenance: load logs, transform history, quality metrics.';

-- ============================================================
-- Extensions (idempotent)
-- ============================================================

create extension if not exists "uuid-ossp";
create extension if not exists "pg_trgm";
create extension if not exists "unaccent";

-- Geospatial — enable if PostGIS is available
-- Uncomment as needed per project:
-- create extension if not exists "postgis";
-- create extension if not exists "postgis_topology";
-- create extension if not exists "pgrouting";

-- Vector search — enable if pgvector is available
-- create extension if not exists "vector";

-- Time-series — enable if TimescaleDB is available
-- create extension if not exists "timescaledb";

-- Scheduling
-- create extension if not exists "pg_cron";

-- ============================================================
-- Lineage: Load Log
-- ============================================================
-- Tracks every file ingestion into the raw schema.

create table if not exists lineage.load_log (
    id              serial primary key,
    source_file     text not null,
    target_schema   text not null default 'raw',
    target_table    text not null,
    rows_loaded     integer,
    columns_loaded  integer,
    file_size_bytes bigint,
    file_checksum   text,           -- md5 or sha256
    loaded_at       timestamptz not null default now(),
    loaded_by       text default current_user,
    notes           text
);

comment on table lineage.load_log is 'One row per file ingestion. Tracks what was loaded, when, and basic stats.';

-- ============================================================
-- Lineage: Transform Log
-- ============================================================
-- Tracks every raw → clean transformation step.

create table if not exists lineage.transform_log (
    id                      serial primary key,
    source_table            text not null,          -- e.g. 'raw.contenedores_2024'
    target_table            text not null,          -- e.g. 'clean.contenedores'
    transform_description   text not null,          -- human-readable: what was done
    transform_sql           text,                   -- optional: the actual SQL executed
    rows_in                 integer,
    rows_out                integer,
    rows_rejected           integer default 0,
    executed_at             timestamptz default now(),
    executed_by             text default current_user,
    notes                   text
);

comment on table lineage.transform_log is 'Documents every transformation from raw to clean. Captures row counts and the SQL used.';

-- ============================================================
-- Lineage: Validation Errors
-- ============================================================
-- Per-row validation failures captured during raw → clean.
-- Bad rows stay in raw; this table explains why they didn't move to clean.

create table if not exists lineage.validation_errors (
    id                  serial primary key,
    source_table        text not null,
    source_row_ctid     tid,                -- physical row location in source table
    source_row_id       text,               -- logical row identifier if available
    column_name         text,
    raw_value           text,
    expected_type       text,
    error_description   text not null,
    detected_at         timestamptz default now()
);

comment on table lineage.validation_errors is 'Per-row validation failures. Enables per-row rejection without aborting the entire load.';

create index if not exists idx_val_errors_source
    on lineage.validation_errors(source_table);

-- ============================================================
-- Lineage: Column Profile
-- ============================================================
-- Stores profiling results for raw tables: null rates, distinct counts, type guesses.

create table if not exists lineage.column_profile (
    id              serial primary key,
    table_schema    text not null,
    table_name      text not null,
    column_name     text not null,
    total_rows      integer,
    non_null_count  integer,
    null_count      integer,
    null_pct        numeric(5,2),
    distinct_count  integer,
    min_length      integer,
    max_length      integer,
    sample_values   text[],             -- first 5 distinct values
    looks_integer   integer default 0,
    looks_numeric   integer default 0,
    looks_date      integer default 0,
    looks_boolean   integer default 0,
    looks_empty     integer default 0,
    inferred_type   text,               -- best guess: integer, numeric, date, boolean, text
    profiled_at     timestamptz default now()
);

comment on table lineage.column_profile is 'Per-column profiling results. Helps decide type casts for raw → clean.';

create unique index if not exists idx_col_profile_unique
    on lineage.column_profile(table_schema, table_name, column_name);

commit;
