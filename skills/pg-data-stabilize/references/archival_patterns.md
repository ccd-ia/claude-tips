# Archival Patterns Reference

After raw data has been validated and promoted to clean, the raw tables
can be archived to Parquet for space-efficient cold storage. This is a
storage optimization — the active pipeline always reads from PostgreSQL.

## When to Archive

Archive a raw table when:
1. All rows have been validated (contracts passed or violations logged)
2. The clean table is populated and verified
3. The load_log entry confirms successful ingestion
4. At least one backup exists (pg_dump or Parquet)

Never archive raw tables that have unresolved violations — you may need
to re-examine the raw data during debugging.

## Export Methods

### pg_duckdb (recommended if available)

```sql
-- Install extension once
create extension if not exists duckdb;

-- Export to Parquet
select duckdb.execute($ddb$
    COPY (SELECT * FROM postgres_scan('dbname=mydb', 'raw', 'contenedores_2024_q1'))
    TO '/archive/contenedores/2024-01-15_batch_1.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD)
$ddb$);
```

### Python script with pyarrow

```python
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import create_engine

engine = create_engine(database_url)

df = pd.read_sql("select * from raw.contenedores_2024_q1", engine)
table = pa.Table.from_pandas(df)
pq.write_table(
    table,
    '/archive/contenedores/2024-01-15_batch_1.parquet',
    compression='zstd',
)
```

### DuckDB CLI (external, no extension needed)

```bash
duckdb -c "
    ATTACH 'dbname=mydb' AS pg (TYPE postgres);
    COPY pg.raw.contenedores_2024_q1
    TO '/archive/contenedores/2024-01-15_batch_1.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD);
"
```

## Naming Convention

```
archive/
  {table_name}/
    {YYYY-MM-DD}_batch_{N}.parquet
    {YYYY-MM-DD}_batch_{N}.metadata.json
```

The metadata JSON records:
- Original table name and schema
- Row count and column count
- Source file checksum (from lineage.load_log)
- Archive timestamp
- Compression method

## Compression Options

| Method | Ratio | Speed | Use case |
|---|---|---|---|
| snappy | ~3-4x | Fast | Warm archive, may re-read |
| zstd | ~5-8x | Moderate | Cold storage, rarely accessed |
| gzip | ~4-6x | Slow | Maximum compatibility |

For cold archival of raw tables, **zstd** is the right default — better
compression than snappy, widely supported by modern tools.

## Verification Before Cleanup

Always verify the archive before dropping the raw table:

```python
import pyarrow.parquet as pq

# Read back and verify row count
archived = pq.read_table('/archive/contenedores/2024-01-15_batch_1.parquet')
assert archived.num_rows == expected_row_count

# Verify checksum of a sample column
sample = archived.column('container_id').to_pylist()[:10]
assert len(sample) == 10  # basic sanity check
```

```sql
-- Verify against load_log
select rows_loaded from lineage.load_log
where target_table = 'contenedores_2024_q1'
  and target_schema = 'raw';
-- Must match archived.num_rows
```

## Cleanup

```sql
-- Only after verification passes
drop table if exists raw.contenedores_2024_q1;

-- Update load_log with archive path
update lineage.load_log
set notes = concat(notes, ' | archived to /archive/contenedores/2024-01-15_batch_1.parquet')
where target_table = 'contenedores_2024_q1'
  and target_schema = 'raw';
```

## Restore

If archived data needs to be reloaded (debugging, reprocessing):

```sql
-- Via DuckDB
select duckdb.execute($ddb$
    INSERT INTO postgres_scan('dbname=mydb', 'raw', 'contenedores_2024_q1')
    SELECT * FROM read_parquet('/archive/contenedores/2024-01-15_batch_1.parquet')
$ddb$);
```

```bash
# Via Python
python3 -c "
import pandas as pd
from sqlalchemy import create_engine
df = pd.read_parquet('/archive/contenedores/2024-01-15_batch_1.parquet')
engine = create_engine('$DATABASE_URL')
df.to_sql('contenedores_2024_q1', engine, schema='raw', if_exists='replace', index=False)
"
```

## Retention Policy

Define per-project in the project CLAUDE.md:
- **Hot** (PostgreSQL raw): current + 1 previous delivery
- **Warm** (Parquet, local disk): last 6 months
- **Cold** (NAS/S3): everything older
