# Scheduling & Archival Patterns

> **Important — read this first.** This document was written when `pg_cron`
> was the default pipeline scheduler. That guidance is **no longer
> current**. The pipeline DAG (loading, validation, promotion, archival,
> ML training, etc.) now lives in **Dagster** (default) or **Snakemake**,
> with **dbt** as the SQL transformation layer. `pg_cron` is reserved for
> tiny in-database housekeeping that does not touch external systems.
>
> See `../../pipeline-check/references/orchestration-standard.md` for the
> full contract and the audit checklist. The `pg_cron` patterns below
> remain valid **only** for the specific housekeeping cases listed — not
> for pipeline orchestration.

## pg_cron Scheduling (housekeeping only)

`pg_cron` is the right tool for tiny in-database tasks that do not leave
the database: `VACUUM`, `ANALYZE`, `REFRESH MATERIALIZED VIEW` on a single
view, `REINDEX` on a hot table, purging old rows from an audit table.
These are things the database can do to itself without depending on
another system.

### Common Housekeeping Patterns

```sql
-- Ensure pg_cron is loaded
create extension if not exists pg_cron;

-- Daily VACUUM + ANALYZE of a hot table (2 AM)
select cron.schedule(
    'daily_vacuum_events',
    '0 2 * * *',
    $$vacuum (analyze) events$$
);

-- Daily materialized view refresh (non-pipeline — a view the database owns
-- for its own query planning, e.g., a pre-aggregated monitoring view)
select cron.schedule(
    'daily_refresh_pg_stat_monitoring',
    '0 3 * * *',
    $$refresh materialized view concurrently pg_stat_monitoring$$
);

-- Monthly REINDEX of a bloated index
select cron.schedule(
    'monthly_reindex_events_pkey',
    '0 4 1 * *',
    $$reindex index concurrently events_pkey$$
);

-- Weekly audit-log purge (retention policy enforcement)
select cron.schedule(
    'weekly_audit_purge',
    '0 5 * * 0',
    $$delete from audit_log where created_at < now() - interval '90 days'$$
);

-- List active jobs
select * from cron.job;

-- Remove a job
select cron.unschedule('daily_vacuum_events');
```

### What NOT to schedule with pg_cron

The following belong in Dagster or Snakemake, **not** in `pg_cron`, even if
you can technically express them with `cron.schedule()`:

- **Validation + promotion pipelines.** These have dependencies (raw →
  validated → clean), external observability needs (who owns the failure
  when validation drops 30% of rows?), retry semantics, and alerting
  requirements. Dagster/Snakemake handle all of these as first-class
  concerns.
- **Feature store refreshes** that downstream consumers depend on. These
  are pipeline assets with upstream dependencies — put them in Dagster as
  assets, not in pg_cron.
- **Monitoring refreshes** that feed external dashboards. The dashboard is
  an external system; by definition the refresh is not "database
  housekeeping" anymore.
- **Any pipeline that chains multiple steps via a plpgsql wrapper
  function.** If you're writing `run_weekly_pipeline()` as a plpgsql
  function that orchestrates multiple logical steps, you're reinventing
  an orchestrator. Move the steps to Dagster assets (or Snakemake rules)
  and let the orchestrator handle the ordering, failure, and logging.
- **Anything with external HTTP calls, Python processing, or cross-system
  coordination.** `pg_cron` cannot leave the database; forcing it to via
  `plpython3u` or `dblink` creates a maintenance nightmare.

### Migrating Legacy `cron.schedule()` Pipeline Jobs

If a project currently has pipeline jobs in `pg_cron` (validation,
promotion, multi-step plpgsql functions), migrate them to Dagster:

1. **Inventory** — `select jobname, schedule, command from cron.job;` and
   classify each entry as "housekeeping" (stays) or "pipeline" (migrates).
2. **Port the SQL** — every pipeline step becomes a dbt model. The
   `validate_and_promote()` plpgsql wrapper becomes a dbt model with
   tests; `refresh_ontology_from_clean()` becomes a dbt model; feature
   refreshes become dbt models with `materialized='materialized_view'`.
3. **Wrap in Dagster** — each dbt model becomes a Dagster asset via
   `dagster-dbt`. Define a `ScheduleDefinition` with the same cron
   expression, pointing at the selection you want to run at that cadence.
4. **Unschedule the old jobs** — `select cron.unschedule('weekly_pipeline');`
   once the Dagster version is running in parallel and producing the same
   results.
5. **Keep pg_cron only for the housekeeping patterns shown above.**

### Why not just keep using pg_cron?

The short answer: observability, lineage, and partial reruns. The long
answer is in the orchestration standard. The one-line summary:
**pg_cron can tell you WHEN a job ran; it cannot tell you WHY it failed,
WHAT it depends on, or HOW to rerun just the affected parts.** For
anything non-trivial, those three questions dominate debugging time.

## Archival Patterns

### Parquet Cold Storage

Once raw data has been validated and promoted, archive old raw tables
to Parquet for space-efficient cold storage on the NAS.

```python
#!/usr/bin/env python3
"""Archive a raw table to Parquet and optionally drop it."""

import argparse
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine


def archive_to_parquet(database_url: str, table: str, output_dir: str,
                       drop_after: bool = False):
    engine = create_engine(database_url)

    # Read in chunks for large tables
    chunks = pd.read_sql_table(
        table.split('.')[1],
        engine,
        schema=table.split('.')[0],
        chunksize=100_000
    )

    output_path = Path(output_dir) / f"{table.replace('.', '_')}.parquet"

    # Write first chunk, append rest
    first = True
    for chunk in chunks:
        if first:
            chunk.to_parquet(output_path, engine='pyarrow', compression='snappy')
            first = False
        else:
            chunk.to_parquet(output_path, engine='pyarrow', compression='snappy',
                             append=True)

    print(f"Archived {table} → {output_path}")

    if drop_after:
        with engine.connect() as conn:
            conn.execute(f"drop table if exists {table}")
            conn.commit()
        print(f"Dropped {table}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--table', required=True)
    parser.add_argument('--database-url', required=True)
    parser.add_argument('--output-dir', default='./archive')
    parser.add_argument('--drop', action='store_true')
    args = parser.parse_args()
    archive_to_parquet(args.database_url, args.table, args.output_dir, args.drop)
```

### TimescaleDB Compression

For time-series data that stays in PostgreSQL but needs compression:

```sql
-- Convert to hypertable first (if not already)
select create_hypertable('clean.sensor_readings', 'timestamp',
    migrate_data => true);

-- Enable compression
alter table clean.sensor_readings set (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'sensor_id',
    timescaledb.compress_orderby = 'timestamp desc'
);

-- Compress data older than 30 days automatically
select add_compression_policy('clean.sensor_readings', interval '30 days');
```

### Archival Policy Table

Track what's been archived:

```sql
create table if not exists lineage.archival_log (
    id              serial primary key,
    source_table    text not null,
    archive_path    text not null,      -- e.g. '/nas/archive/raw_contenedores_2023.parquet'
    archive_format  text default 'parquet',
    rows_archived   integer,
    original_size   bigint,             -- bytes in PostgreSQL
    archive_size    bigint,             -- bytes in Parquet
    compression_ratio numeric(5,2),
    archived_at     timestamptz default now(),
    table_dropped   boolean default false
);
```
