---
name: pipeline-check
description: >
  Audit an OR/ML project to check which pipeline skills (pg-*, ml-*, or-*)
  have been run, report completion status, and recommend next steps. Triggers
  on "pipeline check", "project health", "which skills have been run",
  "what stage is this project", "pipeline status", "audit pipeline",
  "check pipeline stages". Do NOT use for running any pipeline skill (use
  the specific skill directly), for reviewing code quality (use code-review or
  simplify), or for checking justfile conventions (use just skill).
user-invocable: true
effort: medium
---

# Pipeline Check

Diagnostic audit of an OR/ML project's pipeline stage completion. Scans for
artifacts produced by each skill in the pg-*/ml-*/or-* family and reports
what's done, what's missing, and what to run next.

## Pipeline Stages

The full pipeline has 13 stages across 4 tracks. Not every project uses all
tracks — the skill detects which tracks are relevant.

### Track A: Domain Modeling (pre-data)

```
pg-domain-model → pg-domain-synth
```

### Track B: Data Pipeline

```
pg-data-discovery → pg-data-stabilize
```

### Track C: ML Pipeline

```
ml-formalization → pg-ml-pipeline (+ featurizer-dfs) → eda → ml-implement → ml-evaluate → pg-post-model
```

The operational substrate is **triage-pg** (the PostgreSQL-native Triage
rewrite at `~/projects/triage`): `pg-ml-pipeline` authors the `experiment.yaml`
config, `ml-implement` runs `triage run` wrapped as a single Dagster op, and
results land in the per-project `triage.*` schema. Only the multi-class /
RL / deep-learning residue (Path B in `ml-implement`) builds outside it.

### Track D: Optimization Pipeline

```
or-formalization → or-implement
```

### Cross-cutting

```
dialectical-or (can apply at any stage)
```

### Orchestration Standard (spans all tracks)

Every project is also audited against the pipeline orchestration standard
in `references/orchestration-standard.md`:

- **Orchestrator present?** Dagster (default) or Snakemake, not both.
- **dbt present?** `dbt_project.yml` at the repo root.
- **Manual scripts in README/Makefile/justfile?** Flagged as violations.
- **`triage run` wrapped, not bare?** triage-pg's `triage run` is an *internal*
  orchestrator (like dbt): the pipeline entrypoint must be the Dagster op /
  Snakemake rule that wraps it, not a bare `triage run` in the README.
- **Embedded transformation SQL in Python?** Flagged.
- **pg_cron misuse?** Flagged if `pg_cron` jobs do external HTTP or Python.
- **Experiment / run tracking present?** ml-* projects must log runs to a
  governance store — triage-pg's per-project `triage.*` schema
  (`triage.experiments`/`runs`/`models`/`evaluations`) or, for the Path-B
  residue only, `results.model_registry`/`predictions`/`evaluations`; or-*
  projects must log every solve to `results.or_runs`. A pipeline with an
  orchestrator but no run tracking is reproducible-to-run but not
  comparable-across-runs — flagged.

The audit produces a separate "Orchestration Compliance" section in the
report (see Step 4).

## Detection Strategy

### Filesystem Checks

For each stage, glob for the expected artifacts:

| Stage | Skill | File Artifacts to Check |
|---|---|---|
| Domain model | `pg-domain-model` | `**/domain_model.org` |
| Synthetic data | `pg-domain-synth` | `src/simulation/**` or `src/synthesis/**` |
| Data discovery | `pg-data-discovery` | `docs/data_receipt.md`, `sql/0*_*.sql` |
| Data stabilize | `pg-data-stabilize` | (DB-only — no filesystem artifacts) |
| Record linkage | `pg-record-linkage` | `**/metodologia_record_linkage.org`, or `sql/**` / `src/**` matching `*blocking*`, `*linkage*`, `*match*` (primary signal is DB-side — see below) |
| ML formalization | `ml-formalization` | `**/problem_formalization.org` |
| ML pipeline | `pg-ml-pipeline` | any `*.yaml`/`*.yml` with greenfield-format keys (`temporal_config` + `cohort_config` + `label_config` — match the config *format*, not the filename `experiment.yaml`), plus `sql/**ontology**` |
| EDA | `eda` | `**/eda-report.org` (or `**/*eda*.org`) |
| ML implementation | `ml-implement` | Dagster op wrapping `triage run` (grep for `triage run` in the Dagster assets), or Path-B `src/experiment.py` |
| ML evaluation | `ml-evaluate` | `**/evaluation_report.org` |
| Post-model | `pg-post-model` | `**/*post-model*.org` or `**/*diagnostic*.org` |
| OR formalization | `or-formalization` | `**/optimization_model.org` |
| OR implementation | `or-implement` | `src/model.py` + `src/solve.py`, or `pyproject.toml` with highspy/pyomo/ortools |
| Dialectical | `dialectical-or` | `**/*dialectical*`, `**/*contradiction*` |
| **Orchestration — Dagster** | — | `dagster.yaml`, `workspace.yaml`, or `pyproject.toml` with `dagster` in deps |
| **Orchestration — Snakemake** | — | `Snakefile` at repo root, or `workflow/Snakefile` |
| **Orchestration — dbt** | — | `dbt_project.yml` at repo root or under `dbt/` |

### PostgreSQL Checks (optional)

If PG env vars are available (`PGHOST`/`PGPORT`/`PGDATABASE`/`PGUSER` or
`DATABASE_URL`), check database state:

```sql
-- Stage: pg-data-discovery
SELECT schema_name FROM information_schema.schemata
WHERE schema_name IN ('raw', 'clean', 'lineage');

-- Stage: pg-data-discovery (load log)
SELECT COUNT(*) FROM lineage.load_log;

-- Stage: pg-data-stabilize
SELECT schema_name FROM information_schema.schemata
WHERE schema_name = 'contracts';
SELECT COUNT(*) FROM information_schema.routines
WHERE routine_schema = 'public' AND routine_name LIKE 'validate_%';

-- Stage: pg-record-linkage (N/A unless the project resolves entities)
SELECT schema_name FROM information_schema.schemata
WHERE schema_name = 'matching';
SELECT COUNT(*) FROM matching.decisions;          -- journal exists and is populated
SELECT COUNT(*) FROM lineage.entity_memberships
WHERE valid_to IS NULL;                            -- current membership resolved

-- Stage: pg-record-linkage (health, not just presence — see below)
SELECT entity_type, MAX(n) AS largest, COUNT(*) FILTER (WHERE n >= 20) AS tail
FROM (SELECT entity_type, master_id, COUNT(*) AS n
      FROM lineage.entity_memberships
      WHERE valid_to IS NULL GROUP BY 1, 2) c
GROUP BY entity_type;

-- Stage: pg-ml-pipeline
SELECT schema_name FROM information_schema.schemata
WHERE schema_name IN ('ontology', 'features');

-- Stage: ml-implement (triage-pg)
SELECT COUNT(*) FROM triage.models;

-- Stage: ml-evaluate (in-PG evaluations, ADR-0007)
SELECT COUNT(*) FROM triage.evaluations;

-- Stage: pg-domain-synth
SELECT schema_name FROM information_schema.schemata
WHERE schema_name = 'synthetic_data';

-- Cross-cutting: experiment / run tracking
-- Path-B residue governance (multi-class / RL / DL built outside triage-pg)
-- — any of these present counts as tracked. Survival is triage-pg-native
-- (ADR-0010); there is no separate survival governance table anymore.
SELECT to_regclass('results.model_registry') AS ml_registry,
       to_regclass('results.evaluations')    AS ml_evals;
-- OR solve governance
SELECT to_regclass('results.or_runs') AS or_runs;
```

For an ml-* project, tracking is present if triage-pg's `triage.models`
exists OR (Path-B residue) any `results.model_registry/evaluations` table is
non-null above. For an or-* project, tracking is present if `results.or_runs`
exists.

**Connection logic**:
1. Check for `DATABASE_URL` env var first
2. If not set, check for `PGHOST` + `PGDATABASE` (minimum required)
3. If neither available, skip DB checks and report filesystem-only results
4. Use `psql` for queries (from the PostgreSQL client package)

## Workflow

### Step 1: Detect Project Type

Scan the project root for type indicators:

| Indicator | Project Type |
|---|---|
| `*.org` files with `#+TITLE:` | org/teaching/research |
| `pyproject.toml` with ML deps (scikit-learn, triage, etc.) | ML |
| `pyproject.toml` with OR deps (highspy, pyomo, ortools) | OR |
| `docker-compose.yaml` with postgres service | Data pipeline |
| a `*.yaml` with greenfield-format keys (`temporal_config`/`cohort_config`/`label_config`) | triage-pg/ML |
| `domain_model.org` | Domain modeling |

A project can be multiple types (hybrid).

### Step 2: Run Detection Checks

1. Run all filesystem checks (glob for artifacts)
2. If PG env vars available, run database checks
3. Classify each stage as: DONE / PARTIAL / NOT STARTED / N/A

### Step 3: Build Dependency Graph

For each track, check if upstream dependencies are met:

```
eda requires: pg-ml-pipeline
ml-implement requires: ml-formalization OR pg-ml-pipeline
ml-evaluate requires: ml-implement
pg-post-model requires: ml-evaluate
or-implement requires: or-formalization
pg-data-stabilize requires: pg-data-discovery
pg-domain-synth requires: pg-domain-model
pg-record-linkage requires: pg-data-discovery
```

**The linkage gate on `pg-ml-pipeline`.** `pg-record-linkage` is N/A for projects
whose entities arrive with a trustworthy shared key, so it is not a blanket
prerequisite. But when it is *in scope* and unfinished, everything downstream is
built on the wrong unit of analysis: an unresolved id splits one entity's history
across rows, and an over-merged one fuses several entities' histories into a
single label. Neither errors — the cohort just quietly means something else.

Report it as a **WARNING on `pg-ml-pipeline`, not a hard block**, when a
`matching` schema exists but `matching.decisions` is empty, or entity ids in the
cohort query are raw source ids rather than resolved master ids.

If linkage *is* done, do not stop at "the schema exists". Run the shape query
above and report the numbers: a largest PERSON cluster in the hundreds, or a long
tail of ≥20-member clusters, means the resolution is over-merged and the stage is
**PARTIAL, not DONE** — see the shape gate in
`pg-record-linkage/references/validation.md`. Presence of a linkage stage has
never been evidence that linkage is correct.

### Step 4: Report

Present results inline (not as a file):

```
# Pipeline Status: {project-name}

**Project type:** {ML | OR | Data | Hybrid | Teaching}
**Database:** {connected | not configured}

## Stage Completion

### Track A: Domain Modeling
| Stage | Status | Evidence |
|-------|--------|----------|
| pg-domain-model | DONE | domain_model.org found |
| pg-domain-synth | NOT STARTED | no synthetic data artifacts |

### Track B: Data Pipeline
| Stage | Status | Evidence |
|-------|--------|----------|
| pg-data-discovery | DONE | raw.*, clean.* schemas exist |
| pg-data-stabilize | NOT STARTED | no contracts schema |
| pg-record-linkage | PARTIAL | matching.decisions populated, but largest PERSON cluster = 175 (32 clusters ≥20) — over-merged, see shape gate |

### Track C: ML Pipeline
| Stage | Status | Evidence |
|-------|--------|----------|
| ml-formalization | DONE | problem_formalization.org found |
| pg-ml-pipeline | DONE | experiment.yaml + ontology schema |
| eda | DONE | eda-report.org found |
| ml-implement | DONE | `triage run` Dagster op + 12 models in triage.models |
| ml-evaluate | PARTIAL | evaluation_report.org exists but no bias audit |
| pg-post-model | NOT STARTED | no diagnostic report |

### Track D: Optimization
| Stage | Status | Evidence |
|-------|--------|----------|
| or-formalization | N/A | no OR dependencies detected |
| or-implement | N/A | — |

## Orchestration Compliance

| Check | Status | Evidence / Violation |
|-------|--------|----------------------|
| Orchestrator present | PASS | Dagster detected (`dagster.yaml` + dep) |
| dbt present | FAIL | no `dbt_project.yml` found |
| Single orchestrator | PASS | only Dagster (no Snakefile) |
| No manual entrypoints | FAIL | `README.md:23` says "run `python src/train.py`" |
| No embedded transformation SQL | WARN | 2 `.execute("SELECT ...)` strings in src/features.py |
| pg_cron used correctly | PASS | only `VACUUM`/`REFRESH MATERIALIZED VIEW` jobs |
| Experiment / run tracking | FAIL | ml-* project, no `triage.models` / `results.model_registry` / `results.evaluations` found |

See `references/orchestration-standard.md` for the full contract.

## Recommended Next Steps

1. **Add dbt project** — create `dbt/dbt_project.yml`, port feature engineering from `src/features.py` into dbt models. Orchestration compliance is blocking production.
2. **Remove manual entrypoint from README** — replace `python src/train.py` with `dagster asset materialize --select 'train_*'` (or the project's equivalent).
3. **Run `ml-evaluate` bias audit** — evaluation report exists but Aequitas audit is missing.
4. **Run `pg-post-model`** — model selected but no deep diagnostics yet.
5. **Run `pg-data-stabilize`** — data pipeline works but no contracts for production.

## Blockers

- pg-post-model blocked by: ml-evaluate (partially complete)
- Production deploy blocked by: orchestration compliance (no dbt, manual entrypoint in README)
```

### Step 5: Suggest Actions

Based on the dependency graph and completion status:
- Identify the **next runnable skill** (all upstream dependencies met)
- Identify **blockers** (upstream dependencies not met)
- Flag **partial completions** that need finishing

## HTML dashboard output (`--html`, optional)

By default this skill reports inline (Reminder 4). When invoked with `--html`
(or the user asks for an HTML dashboard / shareable status page), ALSO render
the status via the `html-report` skill in **dashboard mode**:

- One `.card` per stage across the 4 tracks, class `done|partial|missing|na`,
  with the one-line evidence detail.
- A header line with overall state per track (e.g. "Track C: ML — 4/5 done").
- A small bar chart of completion by track.
- The Recommended Next Steps as the **next-steps table** (what / why / command).
- export `prompt` = "Run the next steps: …" so the dashboard drives the work.
- File: `/tmp/cc_report_dashboard_pipeline-<project>_<ts>.html` (auto-opens).

This AUGMENTS the inline report; it never replaces it, and the skill stays
read-only over the project — the only file it writes is the throwaway `/tmp`
artifact.

## Integration with Other Skills

| Related Skill | Relationship |
|---|---|
| `pg-data-discovery` | Stage: data ingestion and exploration |
| `pg-data-stabilize` | Stage: production hardening |
| `pg-record-linkage` | Stage: entity resolution — requires `pg-data-discovery`; warns on `pg-ml-pipeline` when in scope and unfinished |
| `pg-domain-model` | Stage: pre-data domain formalization |
| `pg-domain-synth` | Stage: synthetic data generation |
| `pg-ml-pipeline` | Stage: triage-pg config authoring (cohort/label/features) |
| `featurizer-dfs` | Composes with `pg-ml-pipeline`: automated DFS feature layer (via `feature_config`) |
| `eda` | Stage: pre-modeling exploratory gate |
| `ml-formalization` | Stage: ML problem definition |
| `ml-implement` | Stage: pipeline implementation (triage-pg CLI in a Dagster op) |
| `ml-evaluate` | Stage: model selection and evaluation |
| `pg-post-model` | Stage: deep model diagnostics |
| `or-formalization` | Stage: optimization formulation |
| `or-implement` | Stage: solver implementation |
| `dialectical-or` | Cross-cutting: political analysis |
| `just` | **Complementary** — `pipeline-check` recipe in justfile |

## Critical Reminders

1. **Read-only** — this skill only checks status. It never runs pipeline skills or modifies files.
2. **Graceful DB degradation** — if no PG env vars, report filesystem-only. Never fail because DB is unavailable.
3. **PG env vars** — check `PGHOST`/`PGDATABASE` or `DATABASE_URL`. Do not hardcode connection strings.
4. **Report inline** — output directly in the conversation, not to a file. The
   only exception is the optional `--html` dashboard written to `/tmp/`.
5. **N/A is valid** — not every project uses every track. Mark unused tracks as N/A.
6. **Partial is nuanced** — a stage can be partially complete (e.g., ml-evaluate without bias audit). Report what's present and what's missing.
