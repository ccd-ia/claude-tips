# Scheduling & Archival Patterns

## pg_cron Scheduling

pg_cron runs jobs inside PostgreSQL. No external orchestrator needed for
linear pipelines.

### Common Patterns

```sql
-- Ensure pg_cron is loaded
create extension if not exists pg_cron;

-- Weekly validation + promotion (Monday 6 AM)
select cron.schedule(
    'weekly_validate_contenedores',
    '0 6 * * 1',
    $$select contracts.validate_and_promote(
        'raw.contenedores_latest', 'clean.contenedores', true
    )$$
);

-- Daily materialized view refresh (2 AM)
select cron.schedule(
    'daily_refresh_features',
    '0 2 * * *',
    $$refresh materialized view concurrently features.container_features$$
);

-- Monthly column profiling of raw tables (1st of month, 3 AM)
select cron.schedule(
    'monthly_profile_raw',
    '0 3 1 * *',
    $$select profile_all_raw_tables()$$
);

-- Hourly monitoring refresh
select cron.schedule(
    'hourly_monitoring',
    '0 * * * *',
    $$select contracts.refresh_monitoring()$$
);

-- List active jobs
select * from cron.job;

-- Remove a job
select cron.unschedule('weekly_validate_contenedores');
```

### Pipeline Chaining

For multi-step pipelines, chain steps within a single function:

```sql
create or replace function run_weekly_pipeline()
returns void language plpgsql as $$
declare
    v_result record;
begin
    -- Step 1: Validate and promote
    select * into v_result from contracts.validate_and_promote(
        'raw.contenedores_latest', 'clean.contenedores', true
    );

    raise notice 'Validation: % passed, % failed', v_result.rows_passed, v_result.rows_failed;

    -- Step 2: Update ontology (if ML project)
    perform refresh_ontology_from_clean();

    -- Step 3: Refresh feature store
    refresh materialized view concurrently features.container_features;

    -- Step 4: Log pipeline completion
    insert into lineage.transform_log
        (source_table, target_table, transform_description, rows_in, rows_out)
    values
        ('raw.contenedores_latest', 'features.*', 'Weekly pipeline run',
         v_result.rows_passed + v_result.rows_failed, v_result.rows_passed);
end;
$$;

select cron.schedule('weekly_pipeline', '0 6 * * 1', $$select run_weekly_pipeline()$$);
```

### When to Use Airflow/Prefect Instead

pg_cron is sufficient for:
- Linear pipelines (A → B → C)
- Simple scheduling (cron syntax)
- PostgreSQL-only operations

Introduce Airflow or Prefect when you need:
- Complex DAG dependencies (fan-out, fan-in, conditional branches)
- External API calls as pipeline steps
- Long-running Python ML training jobs
- Cross-system orchestration (PostgreSQL + S3 + external APIs)
- Retry logic with exponential backoff
- Web UI for pipeline monitoring (beyond SQL views)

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
