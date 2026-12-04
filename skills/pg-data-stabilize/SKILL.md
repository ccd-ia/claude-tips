---
name: pg-data-stabilize
description: >
  Harden an existing PostgreSQL data pipeline for recurring production use.
  Use this skill when the user has an established data exploration project
  (set up with pg-data-discovery or equivalent) and wants to make it robust
  for repeated partner data deliveries. Triggers include phrases like "this
  pipeline is stable", "we'll receive this monthly", "harden for production",
  "set up validation gates", "data contracts", "make this recurring", "schedule
  the ingestion", "the partner will send updates weekly", "productionize this",
  "add monitoring", or any indication that the exploratory phase is over and
  the schema is understood. Also trigger when the user asks about Pydantic
  contracts, Parquet intermediate layers, or Great Expectations — the skill
  provides PostgreSQL-native alternatives to these tools. If the user hasn't
  done initial exploration yet, suggest pg-data-discovery first.
effort: high
---

# PostgreSQL Data Stabilization Pipeline

This skill hardens an exploratory data project into a production-grade
recurring pipeline. The philosophy: contracts and validation gates are
valuable, but they should be PostgreSQL-native rather than introducing
Pydantic, Parquet, or Great Expectations as external dependencies.

Why PostgreSQL-native? The discovery phase already lives in PostgreSQL.
Introducing Python-based validation adds a second system to maintain,
debug, and deploy. PostgreSQL has all the primitives needed for data
contracts: DOMAINs, CHECK constraints, validation functions, pg_cron
scheduling, and LISTEN/NOTIFY for alerting.

## Prerequisites

This skill assumes:
- The project was set up with pg-data-discovery (or equivalent)
- `raw`, `clean`, and `lineage` schemas exist
- The schema is understood: column types, valid ranges, and expected
  patterns have been established through exploration
- At least one full cycle of raw → clean has been completed successfully

## When to use this skill

- Partner will send recurring data deliveries (weekly, monthly, etc.)
- Schema is stable and understood
- User wants automated validation, scheduling, and monitoring
- User asks about data contracts, validation gates, or productionizing

## Step-by-step workflow

### 1. Create the contracts schema

Run the setup script to create the contracts infrastructure:

```bash
psql "$DATABASE_URL" -f scripts/setup_contracts.sql
```

This creates:
- `contracts` schema with contract definition and violation tables
- Validation functions for common patterns
- A monitoring views schema

### 2. Define data contracts

A contract is a set of expectations about a table. Contracts are defined
in the `contracts.definitions` table and enforced by a PL/pgSQL validation
function.

Read `references/contract_patterns.md` for the full pattern library.

Contracts capture what you learned during discovery:

```sql
-- Register a contract for a clean table
select contracts.add_contract(
    'clean.contenedores',
    'arrival_time',
    'not_null',
    '{}'::jsonb,
    'Every container must have an arrival time'
);

select contracts.add_contract(
    'clean.contenedores',
    'weight_kg',
    'range',
    '{"min": 0, "max": 50000}'::jsonb,
    'Container weight must be between 0 and 50,000 kg'
);

select contracts.add_contract(
    'clean.contenedores',
    'origin_port',
    'allowed_values',
    '{"values": ["CNSHA", "CNNGB", "KRPUS", "JPYOK"]}'::jsonb,
    'Origin port must be a known port code'
);
```

### 3. Build the validation gate

The validation gate function processes incoming raw data through contracts
before promoting to clean. Bad rows are logged to `contracts.violations`
instead of being silently dropped or aborting the load.

```sql
-- Validate a batch of raw data against contracts
select contracts.validate_and_promote(
    'raw.contenedores_2024_q2',     -- source (new delivery)
    'clean.contenedores',            -- target
    true                             -- log_violations (default true)
);

-- Returns: (rows_passed int, rows_failed int, violations_logged int)
```

This gives you per-row rejection semantics inside PostgreSQL — the same
benefit that Pydantic provides, but without leaving the database.

### 4. Schedule recurring ingestion

The pipeline DAG — ingestion → validation → promotion → archival — lives in
**Dagster** (default) or **Snakemake**, with dbt models as the SQL
transformation layer. The orchestrator owns the schedule. `pg_cron` is
only used for tiny in-database housekeeping that does not touch external
systems (VACUUM, refreshing a single materialized view).

See `pipeline-check/references/orchestration-standard.md` for the full
contract, the audit checklist, and the Dagster-vs-Snakemake decision
guide.

```python
# Dagster asset example: weekly container validation + promotion
import dagster as dg
from dagster_dbt import dbt_assets, DbtCliResource

@dg.asset(
    deps=["raw_contenedores_latest"],
    group_name="ingestion",
    auto_materialize_policy=dg.AutoMaterializePolicy.eager(),
)
def clean_contenedores(context: dg.AssetExecutionContext) -> None:
    # dbt handles the SQL transformation (models are the source of truth)
    # and contracts.validate_and_promote wraps the validation gate
    ...

# Weekly schedule, managed by Dagster (not pg_cron)
weekly_ingest = dg.ScheduleDefinition(
    job=dg.define_asset_job("weekly_ingest", selection=["clean_contenedores"]),
    cron_schedule="0 6 * * 1",  # Monday 6am
)
```

For Snakemake projects, the equivalent is a `rule clean_contenedores`
with `input:` pointing at the raw landing file and `shell: "dbt run
--select clean_contenedores"` as the action, plus a cron entry that
calls `snakemake --cores all clean_contenedores` weekly.

`references/scheduling_patterns.md` documents the `pg_cron` patterns
for in-database housekeeping — useful but NOT for the pipeline DAG.

### 5. Set up monitoring

Create materialized views that track data quality over time:

```sql
-- Refresh monitoring dashboard
select contracts.refresh_monitoring();
```

This populates views for:
- Violation trends over time
- Row counts per delivery
- Schema drift detection (new columns, missing columns)
- Value distribution changes

### 6. Configure alerts

Use LISTEN/NOTIFY for alerting when validation fails beyond thresholds:

```sql
-- Alert if more than 5% of rows fail validation
select contracts.set_alert_threshold(
    'clean.contenedores',
    0.05,  -- 5% failure rate
    'validation_alert'  -- notification channel
);
```

Application code or a monitoring daemon can LISTEN on the channel.

### 7. Optional: Parquet cold archival

Once raw data has been validated and promoted to clean, the raw tables
can be archived to Parquet for space-efficient cold storage. This is a
storage optimization, not part of the active pipeline.

```sql
-- Export old raw table to Parquet (requires pg_duckdb or external script)
-- See references/archival_patterns.md
```

### 8. Update the project CLAUDE.md

Add a "Production Pipeline" section documenting:
- Active contracts and their rationale
- Scheduled jobs and their frequency
- Alert thresholds and notification channels
- Archival policy for old raw tables

## Comparison with Pydantic + Parquet approach

The user or Claude Code may suggest using Pydantic models, Parquet files,
and Great Expectations for data validation. Here's how the PostgreSQL-native
approach compares and why it's preferred for this workflow:

| Concern | Pydantic + Parquet | PostgreSQL-native |
|---|---|---|
| **Per-row rejection** | Pydantic catches bad rows in Python | `contracts.validate_and_promote()` logs violations per row |
| **Schema definition** | Pydantic models in .py files | DOMAINs + CHECK constraints + contracts table |
| **Validation speed** | ~1-5M rows/min (Pydantic v2) | Comparable (SQL validation at INSERT time) |
| **Intermediate storage** | Parquet files (excellent compression) | raw schema (text) + optional Parquet archival |
| **Disk usage** | Parquet: 10-20% of CSV size | raw text: ~110-130% of CSV; clean typed: ~60-80% |
| **Monitoring** | Great Expectations HTML reports | Materialized views + SQL dashboards |
| **Scheduling** | Airflow / Prefect / Celery | Dagster (or Snakemake) owns the DAG + schedule; pg_cron is housekeeping only |
| **Systems to maintain** | PostgreSQL + Python env + file storage | PostgreSQL only |
| **Debugging** | Python stack traces + file inspection | SQL queries on violations table |

The PostgreSQL-native approach wins on operational simplicity: one system
to maintain, back up, and monitor. Pydantic + Parquet wins on disk
compression for archival and may feel more natural for Python-centric teams.
For institutional deployments where the system will be maintained by a DBA
or a small team, PostgreSQL-native is the right choice.

## Critical rules

- **Contracts are retroactive, not upfront.** Only define contracts after
  the schema is understood through exploration. Premature contracts cause
  false failures and wasted debugging time.

- **PostgreSQL DOMAINs over Pydantic models.** Define reusable types in
  PostgreSQL (`create domain port_code as text check (value ~ '^[A-Z]{5}$')`)
  rather than Python classes.

- **Dagster (or Snakemake) + dbt is the pipeline.** `pg_cron` is reserved
  for tiny in-database housekeeping (VACUUM, refreshing a single
  materialized view). The loading, validation, promotion, and archival DAG
  lives in Dagster (default) or Snakemake, with dbt models as the SQL
  transformation layer. See
  `pipeline-check/references/orchestration-standard.md` for the full
  contract. This supersedes earlier guidance that recommended `pg_cron`
  for linear pipelines — observability, partial reruns, and team
  handoff all win with a proper orchestrator, even for three-step
  workflows.

- **Violations table over exceptions.** Bad data should be logged and
  queryable, not thrown as Python exceptions that require log file archaeology.

- **No Parquet in the active pipeline.** Parquet is for cold archival only.
  The active data path is: partner file → raw (text) → validation gate → clean.
