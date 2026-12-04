---
name: pg-data-discovery
description: >
  Set up a PostgreSQL-first ingestion and exploration project from data an
  external partner, client or government agency sent, or migrate a Pydantic +
  Parquet project to PostgreSQL-first (inventory, schemas, data reload,
  archiving, CLAUDE.md update, cleanup report). Triggers on "I received data
  from the partner", "set up ingestion", "new project from client data", "load
  these files", "the client sent CSVs/Excel", "set up the database for this
  project", "create the schemas for partner data", even "let's explore this"
  over dropped files; any loading of external files into PostgreSQL; an ML
  setup with entities/events, ontology tables, temporal cross-validation or
  Triage/DSSG methodology; and "migrate to PostgreSQL-first", "switch to
  pg-first", "drop the Pydantic approach", "stop using Parquet", "migrate this
  project". Data already in PostgreSQL that needs production hardening is
  pg-data-stabilize.
effort: high
---

# PostgreSQL Data Discovery Pipeline

This skill scaffolds a complete data exploration project following a PostgreSQL-first
methodology. The philosophy: load data into PostgreSQL as fast as possible with zero
transformations, then explore, validate, and clean using SQL — not Python.

Why this matters: partner data (especially from government agencies and institutional
clients) is messy, inconsistent, and poorly documented. Defining schemas or contracts
before seeing the data wastes time. PostgreSQL is a better exploration environment than
pandas because SQL is more expressive for data profiling, and the data is immediately
queryable by anyone on the team.

## Pipeline Orchestration (hard requirement)

All loading, transformation, and computation code this skill produces must run inside a pipeline orchestrator — **Dagster** (default, asset-based, Python-native) or **Snakemake** (rule-based, Make-like) — with **dbt** as the SQL transformation layer. Even the initial partner-data load belongs in a Dagster asset or a Snakemake rule, not in a hand-run `psql -c "\copy ..."` one-liner. Manual `python script.py` / `psql -f file.sql` / shell loops are forbidden for anything re-runnable; `pg_cron` is reserved for tiny in-database housekeeping that does not touch external systems. See `pipeline-check/references/orchestration-standard.md` for the full contract, exemptions, and audit checklist.

## When to use this skill

- Partner/client sends data files (CSV, Excel, JSON, shapefiles, etc.)
- Starting a new analytical or ML project from external data
- User wants to set up schemas, lineage tracking, and data profiling
- User mentions ontology tables, entities/events, or Triage
- **User says "migrate to PostgreSQL-first"** or similar (see migration section)

## Migration from Pydantic + Parquet

Trigger phrases: "migrate this project", "switch to PostgreSQL-first",
"drop the Pydantic/Parquet approach", "convert to pg-first",
"use the PostgreSQL pipeline instead"

When the user triggers a migration, execute this full sequence autonomously.
Do not stop and ask for confirmation at each step — run the whole thing,
report at the end.

### Step 0: Inventory what exists

Scan the project and report what you find:

```bash
python3 scripts/migrate_to_pg_first.py --project-dir . --dry-run --output migration_report.txt
```

Show the user a brief summary: how many Pydantic models, how many data files,
any custom validators that need manual review.

### Step 1: Set up PostgreSQL schemas

```bash
psql "$DATABASE_URL" -f scripts/setup_schemas.sql
```

If the project involves ML (user mentioned it, or Pydantic models suggest
predictive features):

```bash
psql "$DATABASE_URL" -f scripts/create_ontology_tables.sql
```

Do **not** create a local model-governance schema here. Model governance
(model registry, predictions, evaluations) lives in triage-pg's per-project
`triage.*` schema, created by `triage db upgrade` when the ML phase starts —
see the `ml-implement` skill.

### Step 2: Load source data to raw

Find the original data files (CSV, Excel, JSON — not the generated Parquet
files). Load them to `raw.*` using the ingestion script:

```bash
python3 scripts/ingest_file.py --file <source-file> --database-url "$DATABASE_URL"
```

If only Parquet files exist (the original source files were deleted), load
the Parquet files to raw instead — they become the source of truth.

### Step 3: Profile

```bash
python3 scripts/profile_table.py --all-raw --database-url "$DATABASE_URL"
```

### Step 4: Build clean schema

Use the types discovered from the Pydantic models (the migration script
extracts them) as a starting point for the clean schema DDL. Review
`migration_preview/clean_schema.sql`, adjust, and execute.

### Step 5: Archive old artifacts

Create an `archive/` directory and move — do NOT delete — the old stack:

```bash
mkdir -p archive/pre_migration

# Move Pydantic models
find . -name "*.py" -exec grep -l "BaseModel" {} \; | while read f; do
    mkdir -p "archive/pre_migration/$(dirname "$f")"
    mv "$f" "archive/pre_migration/$f"
done

# Move Parquet files
find . -name "*.parquet" -not -path "./archive/*" | while read f; do
    mkdir -p "archive/pre_migration/$(dirname "$f")"
    mv "$f" "archive/pre_migration/$f"
done

# Move Great Expectations config if present
[ -d "great_expectations" ] && mv great_expectations archive/pre_migration/

# Move data contract JSON/YAML files
find . -name "*contract*" -o -name "*schema*.json" -o -name "*schema*.yaml" \
    | grep -v archive | grep -v node_modules | while read f; do
    mkdir -p "archive/pre_migration/$(dirname "$f")"
    mv "$f" "archive/pre_migration/$f"
done
```

Important: archive, never delete. The Pydantic models are documentation
of what was learned about the schema. The Parquet files are valid backups.

### Step 6: Save contracts for later

The migration script generates `migration_preview/contracts.sql` from the
Pydantic validators. Do NOT apply these contracts now — they belong to the
stabilization phase. Move them to a reference location:

```bash
mkdir -p docs/
mv migration_preview/contracts.sql docs/future_contracts.sql
```

### Step 7: Update the project CLAUDE.md

Replace the project's CLAUDE.md with one that follows the PostgreSQL-first
methodology. The new CLAUDE.md should:

1. Remove any references to Pydantic, Parquet, or Great Expectations
2. Include the schema architecture (raw, clean, lineage, + ontology if ML)
3. List the entity types and event types (if ML)
4. Include the anti-patterns list
5. Reference the archived materials in `archive/pre_migration/`

Add this block at the top until the migration is fully verified:

```markdown
## Migration Note
Migrated from Pydantic + Parquet to PostgreSQL-first on [DATE].
Previous artifacts archived in archive/pre_migration/.
Extracted contracts saved in docs/future_contracts.sql for
future use with pg-data-stabilize.
```

### Step 8: Clean up imports and dependencies

Scan remaining Python files for imports that reference the old stack:

```bash
# Find files still importing old dependencies
grep -rn "from pydantic" --include="*.py" . | grep -v archive
grep -rn "import pyarrow\|import parquet\|read_parquet\|to_parquet" --include="*.py" . | grep -v archive
grep -rn "import great_expectations\|import ge" --include="*.py" . | grep -v archive
grep -rn "import geopandas\|import gpd" --include="*.py" . | grep -v archive
```

For each file found:
- If it's a data pipeline script → rewrite to use SQL / psycopg
- If it's a utility that uses geopandas → rewrite to use PostGIS queries
- If it's unrelated to data (e.g., API validation) → leave it, Pydantic
  for API input validation is fine, the rule only applies to data pipelines

### Step 9: Report

Print a summary:

```
Migration complete:
  - Schemas created: raw, clean, lineage [, ontology, features, results]
  - Files loaded to raw: N files, M total rows
  - Profiles generated: K columns across N tables
  - Archived to archive/pre_migration/:
      - N Pydantic model files
      - N Parquet files
      - Great Expectations config: yes/no
  - Future contracts saved: docs/future_contracts.sql (N contracts)
  - CLAUDE.md updated
  - Remaining cleanup needed: [list any files still importing old deps]
```

## Step-by-step workflow

### 1. Create the project scaffold

Run the schema setup script. It creates three base schemas and all lineage
tracking tables:

```bash
psql "$DATABASE_URL" -f scripts/setup_schemas.sql
```

If the project involves ML, also run:

```bash
psql "$DATABASE_URL" -f scripts/create_ontology_tables.sql
```

Model governance (registry, predictions, evaluations) is **not** created here —
it lives in triage-pg's per-project `triage.*` schema, provisioned by
`triage db upgrade` when the ML phase starts (see `ml-implement`).

Read `references/ml_pipeline.md` for how discovery's `clean.*`/`ontology.*`
tables feed the ML phase, and pointers into the `ml-*` skills that own the
methodology (temporal cross-validation, feature synthesis, model governance).

### 1b. Produce a data receipt for the partner

After receiving files from the partner, generate a short data receipt document
before any technical exploration. This is a communication artifact — it confirms
what was received and surfaces gaps early, before the team invests time in loading.

Create `docs/data_receipt.md` (or a shared spreadsheet) with:

```markdown
# Data Receipt — [Partner Name]

| # | File | Received | Rows | Columns | Size | Notes |
|---|------|----------|------|---------|------|-------|
| 1 | incidents_2019_2024.csv | 2026-03-15 | 84,201 | 23 | 42MB | Contains PII columns |
| 2 | facilities.xlsx (Sheet1) | 2026-03-15 | 1,204 | 15 | 1.2MB | Missing geocodes |

## Known gaps (data we need but don't have yet)

| Data needed | Why | Priority | Status |
|-------------|-----|----------|--------|
| Inspection outcomes | Label definition | Critical | Requested 2026-03-16 |
| Census tract demographics | Equity analysis | Nice to have | Not yet requested |
```

Share this with the partner within 48 hours of receiving data. It catches
mismatches early ("we sent you 3 files, you only list 2") and documents the
gap between what you have and what you need — before the team builds assumptions
on incomplete data.

### 2. Inspect partner files

Before loading anything, inspect the files to understand what we're working with.
For each file:

```bash
# CSV: check encoding, delimiter, row count, headers
file <filename>
head -5 <filename>
wc -l <filename>

# Excel: list sheets and dimensions
python3 -c "
import openpyxl
wb = openpyxl.load_workbook('<filename>', read_only=True)
for s in wb.sheetnames:
    ws = wb[s]
    print(f'{s}: {ws.max_row} rows x {ws.max_column} cols')
"
```

### 3. Generate raw tables and load data

For each file, run the ingestion script. It will:
- Create a `raw.*` table named after the file (sanitized)
- Define every column as `text` (never varchar, never infer types)
- Add `_source_file` and `_loaded_at` metadata columns
- Load data via `COPY` (CSV) or pandas-to-SQL with `dtype=str` (Excel)
- Log the load to `lineage.load_log`

```bash
python3 scripts/ingest_file.py \
    --file <path-to-file> \
    --database-url "$DATABASE_URL" \
    --schema raw
```

The reason every column is `text`: nothing fails at ingestion. A date column with
one malformed entry doesn't abort the load. A numeric column with a stray comma
doesn't cause a type error. We fix all of this later in SQL, where we can see the
full picture.

### 4. Profile the raw data

After loading, profile each table to understand its contents. Run exploratory
queries like:

```sql
-- Row count and null rates per column
select
    count(*) as total_rows,
    count(col) as non_null,
    count(*) - count(col) as nulls,
    round(100.0 * (count(*) - count(col)) / count(*), 1) as null_pct
from raw.tablename;

-- Distinct values (for categorical detection)
select col, count(*) as freq
from raw.tablename
group by col
order by freq desc
limit 20;

-- Type detection patterns
select
    col,
    count(*) filter (where col ~ '^\d+$') as looks_integer,
    count(*) filter (where col ~ '^\d+\.\d+$') as looks_numeric,
    count(*) filter (where col ~ '^\d{4}-\d{2}-\d{2}') as looks_date,
    count(*) filter (where col is null or col = '') as empty
from raw.tablename
group by ();
```

### 4b. Check temporal stability

Before building the clean schema, check whether distributions shift over time.
Temporal instability is one of the top silent killers of deployed models — if
the entity population or event rates change across years, a model trained on
old data may not generalize to the present.

Run these for every table that has a date column:

```sql
-- Entity population over time (are entities appearing/disappearing?)
select date_trunc('month', event_date::date) as month,
       count(distinct entity_id) as active_entities
from raw.tablename
where event_date ~ '^\d{4}-\d{2}-\d{2}'
group by 1 order by 1;

-- Event volume over time (seasonality? regime changes? data collection gaps?)
select date_trunc('month', event_date::date) as month,
       count(*) as events
from raw.tablename
where event_date ~ '^\d{4}-\d{2}-\d{2}'
group by 1 order by 1;

-- Distribution shift: does the mix of event types change over time?
select date_trunc('year', event_date::date) as year,
       event_type,
       count(*) as n,
       round(100.0 * count(*) / sum(count(*)) over (partition by date_trunc('year', event_date::date)), 1) as pct
from raw.tablename
where event_date ~ '^\d{4}-\d{2}-\d{2}'
group by 1, 2 order by 1, 2;
```

Red flags to document:
- Sudden drops in volume (data collection changed, not reality)
- Entity population growing/shrinking dramatically (cohort drift)
- Event type proportions shifting across years (label definition may be unstable)
- Gaps with zero data (holidays? system outages? or missing data?)

Document findings in the technical logbook. These directly inform `ml-formalization`'s
temporal validation strategy — if there's a regime change in 2022, training on
2019–2021 data to predict 2023 may be unreliable.

### 4c. Write entity data stories

Pick 2–3 concrete entities and narrate their lifecycle through the data. This
builds intuition with the partner and catches data quality issues that aggregate
statistics miss.

```sql
-- "Tell me everything about entity 4821"
select * from clean.events
where entity_id = 4821
order by event_date;
```

Write a short narrative for each:

> **Facility 4821** (Restaurante La Esquina): Opened 2019-03-12. First inspection
> 2019-05-01 — no violations. Second inspection 2020-01-15 — 3 critical violations.
> Follow-up 2020-02-01 — 1 violation remaining. No inspections since 2020-02-01
> (4+ year gap — closed? Or missing data?).

A distribution chart shows "15% of facilities have no inspections in the last
2 years." The data story shows *why* — and whether it's a data problem or a
real-world pattern. Prefer sharing entity stories over summary tables in partner
status updates — concrete cases land better.

Pick entities that represent different trajectories: one "normal," one with many
events, one with suspicious gaps. Include the narratives in the technical logbook
or share directly with the partner.

> **After the ontology + cohort/label exist**, the plotted, ontology-aware
> successor to this SQL profiling is the `eda` skill — entity/event/outcome/label
> and base-rate-over-time charts as an org report. This section is raw-table,
> pre-ontology, SQL-only; `eda` is the next pass once entities/events/labels are
> defined and before `ml-implement`.

### 5. Build the clean schema

Move validated data from `raw` to `clean`:

- Fix column types (text → appropriate types using explicit casts)
- Standardize column names (lowercase, snake_case)
- Unify tables from different files that contain the same entities
- Log every transformation to `lineage.transform_log`
- **No imputations.** Nulls stay null. Document missing data, don't invent it.

The reason we don't impute here: imputation is a modeling decision, not a data
cleaning decision. It depends on the analytical context. The clean schema should
represent the data as faithfully as possible.

```sql
-- Example: raw → clean with explicit casts and logging
insert into lineage.transform_log
    (source_table, target_table, transform_description, rows_in)
select 'raw.file_2024', 'clean.entities', 'Type casting and column rename',
       count(*) from raw.file_2024;

create table clean.entities as
select
    folio::integer as entity_id,
    nullif(trim(nombre), '')  as name,
    nullif(fecha, '')::date   as event_date,
    nullif(monto, '')::numeric as amount,
    _source_file
from raw.file_2024
where folio is not null and folio ~ '^\d+$';

-- Log rows_out
update lineage.transform_log
set rows_out = (select count(*) from clean.entities),
    executed_at = now()
where source_table = 'raw.file_2024'
  and target_table = 'clean.entities'
  and rows_out is null;
```

### 6. Build the ontology (ML projects)

If this is an ML project, the discovery skill's job ends at clean/ontology
tables. Hand off along the ML track:

1. **`ml-formalization`** — formalize the problem (cohort, label, outcome,
   temporal validity) and operationalize it into a greenfield-format config.
2. **`pg-ml-pipeline`** — author the config's `cohort_config` / `label_config`
   / feature blocks against the `clean.*`/`ontology.*` tables discovery built.
3. **`ml-implement`** — run it on triage-pg (`triage run <config>`), which
   provisions the per-project `triage.*` governance schema.

The clean/ontology tables are exactly what triage-pg's `sources:` block
declares — that seam is documented in `references/ml_pipeline.md`. Model
governance, training, and evaluation are owned by the `ml-*` skills and
triage-pg, never by this skill.

### 7. Generate the project CLAUDE.md

After the schemas are set up and data is loaded, generate a project-specific
CLAUDE.md that documents:

- Which extensions are enabled
- Entity types and event types (for ML projects)
- Schema contents and table descriptions
- Project-specific anti-patterns or conventions

This file lives in the project root and guides all subsequent Claude Code
sessions working on this project.

## Critical rules

These exist because Claude Code has a strong tendency to reach for Python
libraries instead of PostgreSQL. Understanding why helps apply them correctly:

- **PostGIS over geopandas/shapely.** If data is in PostgreSQL with geometry
  columns, spatial operations (joins, buffers, distances) happen in SQL using
  `ST_*` functions. Loading data into Python just to do a spatial join defeats
  the purpose of having PostGIS. Only extract to Python for final visualization.

- **SQL aggregations over pandas groupby.** PostgreSQL has window functions,
  CTEs, lateral joins, and `percentile_cont` — these are more powerful and
  faster than pandas equivalents on data that's already in the database.

- **`text` over `varchar`.** In PostgreSQL, `varchar(n)` provides no performance
  benefit over `text` and adds an arbitrary constraint that causes ingestion
  failures. Always use `text`.

- **No Parquet or Pydantic at the ingestion stage.** Defining schemas before
  seeing the data is premature. Load raw, explore in SQL, let the schema emerge
  from the data. Contracts come later (see pg-data-stabilize skill).

- **No SQLite, not even for "small" or "temporary" data.** Use PostgreSQL
  schemas and `TEMPORARY` tables. One database to back up, monitor, and query.

- **No CSV files as intermediate exchange between scripts.** Write to a
  PostgreSQL staging table; read from it in the next step.
