# Claude Code Skills & Agents — CCD-IA

Curated collection of Claude Code skills for our PostgreSQL-first data pipelines, ML/OR methodology, and document workflows.

## Installation

Copy the skills you need into your project's `.claude/skills/` directory:

```bash
# Single skill
cp -r skills/pg-data-discovery /path/to/your/project/.claude/skills/

# All pipeline skills
cp -r skills/pg-* skills/ml-* skills/or-* /path/to/your/project/.claude/skills/

# Agents
cp agents/*.md /path/to/your/project/.claude/agents/
```

Or symlink them (updates automatically when you pull):

```bash
ln -s "$PWD/skills/pg-data-discovery" /path/to/your/project/.claude/skills/
```

## What's included

### Pipeline skills (use in order)

| Stage | Skill | Purpose |
|-------|-------|---------|
| 1 | `pg-data-discovery` | Ingest partner data into PostgreSQL |
| 2 | `pg-data-stabilize` | Harden pipeline for production |
| 3 | `pg-domain-model` | Model the problem domain before data arrives |
| 4 | `pg-domain-synth` | Generate synthetic data from domain model |
| 5 | `ml-formalization` | Define the ML problem (what, for whom, when) |
| 6 | `ml-implement` | Implement the ML pipeline (Triage/sklearn) |
| 7 | `ml-evaluate` | Evaluate models (audition, bias, interpretability) |
| 8 | `pg-ml-pipeline` | Full ML pipeline in PostgreSQL |
| 9 | `pg-post-model` | Deep single-model diagnostics |

### OR skills

| Skill | Purpose |
|-------|---------|
| `or-formalization` | Convert problem descriptions to math formulations |
| `or-implement` | Implement formulations with HiGHS/Pyomo |
| `dialectical-or` | Make political content of systems design visible |

### Methodology & review

| Skill | Purpose |
|-------|---------|
| `metodologia` | Write methodology documents (why & how) |
| `pipeline-check` | Audit which pipeline stages have been completed |
| `review` | OR-focused code review |
| `tdd` | Test-driven development with red-green-refactor |

### Document workflows

| Skill | Purpose |
|-------|---------|
| `org-notebook` | Create org-mode literate programming notebooks |
| `org-export` | Export org-mode to PDF (beamer, handout, notes) |
| `report-export` | Export to corporate white papers |
| `diagram` | Generate SVG diagrams |

### Reference

| Skill | Purpose |
|-------|---------|
| `supabase-postgres-best-practices` | Postgres performance rules (from Supabase) |
