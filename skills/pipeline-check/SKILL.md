---
name: pipeline-check
description: >
  Audit an OR/ML project to check which pipeline skills (pg-*, ml-*, or-*)
  have been run, report completion status, and recommend next steps. Triggers
  on "pipeline check", "project health", "which skills have been run",
  "what stage is this project", "pipeline status", "audit pipeline",
  "check pipeline stages". Do NOT use for running any pipeline skill (use
  the specific skill directly), for reviewing code quality (use review or
  simplify), or for checking justfile conventions (use just skill).
user-invocable: true
effort: medium
---

# Pipeline Check

Diagnostic audit of an OR/ML project's pipeline stage completion. Scans for
artifacts produced by each skill in the pg-*/ml-*/or-* family and reports
what's done, what's missing, and what to run next.

## Pipeline Stages

The full pipeline has 12 stages across 4 tracks. Not every project uses all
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
ml-formalization → pg-ml-pipeline → ml-implement → ml-evaluate → pg-post-model
```

### Track D: Optimization Pipeline

```
or-formalization → or-implement
```

### Cross-cutting

```
dialectical-or (can apply at any stage)
```

## Detection Strategy

### Filesystem Checks

For each stage, glob for the expected artifacts:

| Stage | Skill | File Artifacts to Check |
|---|---|---|
| Domain model | `pg-domain-model` | `**/domain_model.org` |
| Synthetic data | `pg-domain-synth` | `src/simulation/**` or `src/synthesis/**` |
| Data discovery | `pg-data-discovery` | `docs/data_receipt.md`, `sql/0*_*.sql` |
| Data stabilize | `pg-data-stabilize` | (DB-only — no filesystem artifacts) |
| ML formalization | `ml-formalization` | `**/problem_formalization.org` |
| ML pipeline | `pg-ml-pipeline` | `**/experiment_config.yaml`, `sql/**ontology**` |
| ML implementation | `ml-implement` | `Dockerfile.triage` or `src/experiment.py` |
| ML evaluation | `ml-evaluate` | `**/evaluation_report.org` |
| Post-model | `pg-post-model` | `**/*post-model*.org` or `**/*diagnostic*.org` |
| OR formalization | `or-formalization` | `**/optimization_model.org` |
| OR implementation | `or-implement` | `src/model.py` + `src/solve.py`, or `pyproject.toml` with highspy/pyomo/ortools |
| Dialectical | `dialectical-or` | `**/*dialectical*`, `**/*contradiction*` |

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

-- Stage: pg-ml-pipeline
SELECT schema_name FROM information_schema.schemata
WHERE schema_name IN ('ontology', 'features');

-- Stage: ml-implement (Triage)
SELECT COUNT(*) FROM triage_metadata.models;

-- Stage: ml-evaluate
SELECT COUNT(*) FROM test_results.evaluations;

-- Stage: pg-domain-synth
SELECT schema_name FROM information_schema.schemata
WHERE schema_name = 'synthetic_data';
```

**Connection logic**:
1. Check for `DATABASE_URL` env var first
2. If not set, check for `PGHOST` + `PGDATABASE` (minimum required)
3. If neither available, skip DB checks and report filesystem-only results
4. Use `psql` for queries (available via Guix postgresql package)

## Workflow

### Step 1: Detect Project Type

Scan the project root for type indicators:

| Indicator | Project Type |
|---|---|
| `*.org` files with `#+TITLE:` | org/teaching/research |
| `pyproject.toml` with ML deps (scikit-learn, triage, etc.) | ML |
| `pyproject.toml` with OR deps (highspy, pyomo, ortools) | OR |
| `docker-compose.yaml` with postgres service | Data pipeline |
| `experiment_config.yaml` | Triage/ML |
| `domain_model.org` | Domain modeling |

A project can be multiple types (hybrid).

### Step 2: Run Detection Checks

1. Run all filesystem checks (glob for artifacts)
2. If PG env vars available, run database checks
3. Classify each stage as: DONE / PARTIAL / NOT STARTED / N/A

### Step 3: Build Dependency Graph

For each track, check if upstream dependencies are met:

```
ml-implement requires: ml-formalization OR pg-ml-pipeline
ml-evaluate requires: ml-implement
pg-post-model requires: ml-evaluate
or-implement requires: or-formalization
pg-data-stabilize requires: pg-data-discovery
pg-domain-synth requires: pg-domain-model
```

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

### Track C: ML Pipeline
| Stage | Status | Evidence |
|-------|--------|----------|
| ml-formalization | DONE | problem_formalization.org found |
| pg-ml-pipeline | DONE | experiment_config.yaml + ontology schema |
| ml-implement | DONE | Dockerfile.triage + 12 models trained |
| ml-evaluate | PARTIAL | evaluation_report.org exists but no bias audit |
| pg-post-model | NOT STARTED | no diagnostic report |

### Track D: Optimization
| Stage | Status | Evidence |
|-------|--------|----------|
| or-formalization | N/A | no OR dependencies detected |
| or-implement | N/A | — |

## Recommended Next Steps

1. **Run `ml-evaluate` bias audit** — evaluation report exists but Aequitas audit is missing
2. **Run `pg-post-model`** — model selected but no deep diagnostics yet
3. **Run `pg-data-stabilize`** — data pipeline works but no contracts for production

## Blockers

- pg-post-model blocked by: ml-evaluate (partially complete)
```

### Step 5: Suggest Actions

Based on the dependency graph and completion status:
- Identify the **next runnable skill** (all upstream dependencies met)
- Identify **blockers** (upstream dependencies not met)
- Flag **partial completions** that need finishing

## Integration with Other Skills

| Related Skill | Relationship |
|---|---|
| `pg-data-discovery` | Stage: data ingestion and exploration |
| `pg-data-stabilize` | Stage: production hardening |
| `pg-domain-model` | Stage: pre-data domain formalization |
| `pg-domain-synth` | Stage: synthetic data generation |
| `pg-ml-pipeline` | Stage: ML problem in SQL |
| `ml-formalization` | Stage: ML problem definition |
| `ml-implement` | Stage: pipeline implementation |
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
4. **Report inline** — output directly in the conversation, not to a file.
5. **N/A is valid** — not every project uses every track. Mark unused tracks as N/A.
6. **Partial is nuanced** — a stage can be partially complete (e.g., ml-evaluate without bias audit). Report what's present and what's missing.
