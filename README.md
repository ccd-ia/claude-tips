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
| 6 | `eda` | Profile entity/event/outcome/label/base-rate over time (with plots) before modeling |
| 7 | `ml-implement` | Implement the ML pipeline (Triage/sklearn) |
| 8 | `ml-evaluate` | Evaluate models (audition, bias, interpretability) |
| 9 | `pg-ml-pipeline` | Full ML pipeline in PostgreSQL |
| 10 | `featurizer-dfs` | Automated point-in-time feature synthesis (DFS) — composes with `pg-ml-pipeline` |
| 11 | `pg-post-model` | Deep single-model diagnostics |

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

### Research skills

Domain skills and slash commands for academic research workflows (economics, political science, public policy).

#### Domain skills

| Skill | Purpose |
|-------|---------|
| `research/academic-writing` | Manuscript prose conventions (intros, empirical strategy, results) |
| `research/causal-inference` | DiD, RDD, IV, synthetic control implementations |
| `research/data-management` | Data cleaning, merges, panel data, reproducibility |
| `research/replication-package` | AEA-aligned replication package standards |

#### Slash commands

| Skill | Invocation | Purpose |
|-------|-----------|---------|
| `research/check-bib` | `/check-bib [path]` | Audit BibTeX files for errors and inconsistencies |
| `research/draft-abstract` | `/draft-abstract [path]` | Draft 3 abstract variants from a paper/notes |
| `research/lit-search` | `/lit-search [topic]` | Search academic literature (top journals, working papers) |
| `research/make-table` | `/make-table [path]` | Generate publication-ready LaTeX regression tables |
| `research/project-status` | `/project-status` | Quick dashboard of a research project directory |
| `research/respond-referees` | `/respond-referees [path]` | Draft structured responses to referee reports |
| `research/review-pipeline` | `/review-pipeline [path]` | Audit a data/analysis pipeline for reproducibility |
| `research/robustness-plan` | `/robustness-plan [path]` | Propose prioritized robustness checks for a paper |

### Reference

| Skill | Purpose |
|-------|---------|
| `supabase-postgres-best-practices` | Postgres performance rules (from Supabase) |
