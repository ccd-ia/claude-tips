---
name: ml-implement
description: >
  Implement an ML problem formulation as a runnable pipeline using Triage (via
  Docker) or a custom sklearn/lifelines pipeline. Use this skill when (1) an
  ml-formalization document exists and it's time to build the implementation,
  (2) setting up Triage experiment config YAML and Docker infrastructure
  (Dockerfile.triage, docker-compose), (3) building a custom pipeline for problems
  Triage doesn't support — regression, survival analysis, multi-class, RL, deep
  learning, (4) generating experiment configs from problem definitions, (5) running
  Triage experiments end-to-end via Docker, (6) implementing bias audits with
  Aequitas on trained models. Triggers on "implement the ML problem", "set up
  Triage", "run the experiment", "build the pipeline", "train the model", "generate
  experiment config", "Docker for ML", "Triage experiment", "custom sklearn
  pipeline", "lifelines survival", "bias audit", "run the Triage experiment". Do
  NOT trigger when the user wants to define or formalize the problem (use
  ml-formalization), write SQL feature queries (use pg-ml-pipeline), or implement
  optimization models (use or-implement). This skill produces CODE and INFRASTRUCTURE,
  not problem definition documents.
effort: high
---

# ML Implementation

Take an ML problem formulation (from `/ml-formalization`) and implement it as
a runnable pipeline. This is the ML equivalent of `/or-implement`.

## Decision Flow

```
ml-formalization document exists?
├── No → Run /ml-formalization first
└── Yes → Check Triage compatibility
    ├── Compatible → Path A: Triage (Docker)
    └── Not compatible → Path B: Custom pipeline (Triage-like)
```

## Path A: Triage Implementation (Default)

Use when the formalization says "Triage compatible: Yes". This is the preferred
path for binary classification, early warning, resource prioritization, and
visit-level prediction problems.

### Step 1: Read the formalization

Load the org-mode formalization document. Extract:
- Problem type, entity, outcome, decision point, label window
- Cohort criteria
- Feature families
- Temporal validation parameters
- Evaluation metrics and capacity constraints
- Bias audit plan

### Step 2: Set up infrastructure

Create project structure:

```
project/
├── docker-compose.yaml         # Triage + PostgreSQL
├── experiment_config.yaml      # Triage experiment config
├── Makefile                    # Common operations
├── data/
│   └── raw/                    # Source data files
├── sql/
│   ├── 00_create_schemas.sql   # raw, clean, ontology schemas
│   ├── 01_load_raw.sql         # Load raw data
│   ├── 02_clean.sql            # Raw → clean transformations
│   └── 03_ontology.sql         # Clean → ontology (entities + events)
├── src/
│   ├── __init__.py
│   ├── experiment.py           # Custom experiment runner (if needed)
│   └── postmodeling/
│       ├── bias_audit.py       # Aequitas integration
│       └── model_selection.py  # Audition-style selection
└── notebooks/
    └── exploration.org         # EDA and results analysis
```

### Step 3: Generate Triage experiment config

Map the formalization to Triage's config format. Use the template at
`templates/triage-experiment-config.yaml`.

Key mappings:
- Entity → `config.entity_type`
- Label definition → `label_config.query` (parameterized SQL with `{as_of_date}`)
- Cohort definition → `cohort_config.query`
- Feature families → `feature_aggregations` (collate format)
- Temporal CV → `temporal_config` (timechop parameters)
- Model grid → `grid_config` (sklearn estimators + hyperparameters)
- Metrics → `scoring` (precision/recall at k%)

### Step 4: Docker setup

Use `templates/docker-compose.yaml` as base. Customize:
- PostgreSQL version and extensions
- Triage image version
- Volume mounts for data and config
- Environment variables (DATABASE_URL)

```bash
# Start database
docker compose up -d db

# Load data pipeline
docker compose run --rm triage bash -c "
  psql \$DATABASE_URL -f /sql/00_create_schemas.sql
  psql \$DATABASE_URL -f /sql/01_load_raw.sql
  psql \$DATABASE_URL -f /sql/02_clean.sql
  psql \$DATABASE_URL -f /sql/03_ontology.sql
"

# Run experiment
docker compose run --rm triage triage experiment /experiment_config.yaml

# Or run with specific matrices only (faster iteration)
docker compose run --rm triage triage experiment /experiment_config.yaml --matrix-only
```

### Step 5: Evaluate and iterate

After experiment completes:

```bash
# Quick results
docker compose run --rm triage psql $DATABASE_URL -c "
  select model_group_id, model_type,
         avg((metrics->>'precision@10_pct')::float) as avg_p10
  from triage_metadata.models m
  join test_results.evaluations e using (model_id)
  group by 1,2
  order by avg_p10 desc
  limit 10;
"
```

### Step 6: Bias audit

```python
# Using Aequitas
from aequitas.group import Group
from aequitas.bias import Bias
from aequitas.fairness import Fairness

g = Group()
bias_df = g.get_crosstabs(predictions_df, score_column='score',
                          label_column='label',
                          protected_attributes=['origin_port'])
b = Bias()
bias_results = b.get_disparity_predefined_groups(bias_df)
```

## Path B: Custom Pipeline (Triage-like)

Use when formalization says "Triage compatible: No" — typically regression,
multi-class, survival, or RL problems.

**Principle**: Even when Triage can't run the problem directly, preserve its
architecture. The pipeline should feel like Triage with a different model layer.

### Structure

Same project structure as Path A, but replace Triage with custom Python:

```
project/
├── docker-compose.yaml         # PostgreSQL only (no Triage container)
├── experiment_config.yaml      # Same format, extended for problem type
├── pyproject.toml              # uv project with ML deps
├── src/
│   ├── __init__.py
│   ├── temporal.py             # Temporal cross-validation (timechop-like)
│   ├── cohort.py               # Cohort generation
│   ├── labels.py               # Label generation
│   ├── features.py             # Feature generation (collate-like)
│   ├── matrix.py               # Feature matrix assembly
│   ├── train.py                # Model training
│   ├── evaluate.py             # Evaluation at k% + standard metrics
│   ├── bias_audit.py           # Subgroup analysis
│   └── governance.py           # Log models, predictions, evaluations to PG
├── sql/
│   └── [same as Path A]
└── notebooks/
    └── exploration.org
```

### Problem-Specific Implementations

#### Regression
```python
# experiment_config.yaml additions:
# label_config:
#   type: regression
#   target_column: clearance_days
# scoring:
#   - rmse
#   - mae
#   - r2
#   - quantile_loss_95

from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
```

#### Multi-class
```python
# Decompose into one-vs-rest if beneficial
# Or use native multi-class estimators

from sklearn.multiclass import OneVsRestClassifier
from sklearn.metrics import classification_report, confusion_matrix
```

#### Survival / Time-to-Event
```python
from lifelines import CoxPHFitter, WeibullAFTFitter
from lifelines.utils import concordance_index

# Features same as Triage (collate aggregations)
# Label = (duration, event_observed) tuple
# Evaluation = concordance index, calibration curves
```

#### Deep Learning
```python
# When tabular features aren't enough (images, text, sequences)
import torch
from torch.utils.data import DataLoader

# Still use:
# - Temporal cross-validation from temporal.py
# - Cohort/label logic from SQL
# - Evaluation at k% from evaluate.py
# - Bias audit from bias_audit.py
# - Governance logging to PostgreSQL
```

### Docker for Custom Pipeline

```yaml
# docker-compose.yaml
services:
  pipeline:
    build: .
    volumes:
      - .:/app
    environment:
      - DATABASE_URL=postgresql://user:pass@db:5432/project
    command: python -m src.train --config /app/experiment_config.yaml
    depends_on:
      - db

  db:
    image: postgis/postgis:16-3.4
    environment:
      - POSTGRES_DB=project
      - POSTGRES_USER=user
      - POSTGRES_PASSWORD=pass
    volumes:
      - pgdata:/var/lib/postgresql/data
    ports:
      - "5432:5432"

volumes:
  pgdata:
```

## Experiment Config Extensions

For non-Triage problems, extend the experiment config:

```yaml
# Standard Triage fields...
problem_definition:
  type: regression  # or multi-class, survival, rl
  entity_type: shipment
  # ...

# Extended fields for non-Triage
regression_config:
  target_column: clearance_days
  prediction_intervals: [0.05, 0.95]

survival_config:
  duration_column: time_to_failure
  event_column: failure_observed
  model: cox_ph  # or weibull_aft, random_survival_forest

multiclass_config:
  classes: [no_violation, minor, major, critical]
  strategy: native  # or one_vs_rest

scoring:
  # Replace Triage's precision@k% with appropriate metrics
  - rmse
  - mae
  - r2
  - quantile_coverage_95
```

## Validation Checklist

- [ ] Formalization document exists and is referenced
- [ ] Triage compatibility assessed correctly
- [ ] Temporal cross-validation prevents label leakage
- [ ] Features use knowledge_date, labels use occurred_at
- [ ] Cohort excludes entities not eligible at prediction time
- [ ] Evaluation uses operationally relevant metric (precision@capacity)
- [ ] Bias audit covers all protected attributes from formalization
- [ ] All models, predictions, evaluations logged to PostgreSQL
- [ ] Experiment config is the single source of truth
- [ ] Docker setup allows reproducible runs
- [ ] Pipeline can run end-to-end with `docker compose run`

## References

- `references/triage-docker.md` — Triage Docker patterns and troubleshooting
- `references/non-triage-patterns.md` — Custom pipeline patterns for each problem type
- `templates/triage-experiment-config.yaml` — Triage config template
- `templates/docker-compose.yaml` — Docker Compose template
