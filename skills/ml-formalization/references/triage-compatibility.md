# Triage Compatibility Assessment

## What is Triage?

[Triage](https://github.com/dssg/triage) is the DSSG/CMU ML pipeline framework
that implements the full lifecycle: temporal cross-validation, feature generation
(collate/spacetime aggregations), model training, evaluation at top-k, and bias
audits. It runs from a single experiment config YAML.

## Triage-Compatible Problem Checklist

A problem is Triage-compatible if ALL of the following are true:

- [ ] **Binary classification** — label is 0 or 1 (not regression, multi-class, or survival)
- [ ] **Entity-based** — predictions are about discrete entities with stable IDs
- [ ] **Temporal** — events have timestamps, predictions happen at as-of dates
- [ ] **Label window** — outcome is observed within a fixed time window after as-of date
- [ ] **Tabular features** — features are aggregations of entity events (not images, text, sequences)
- [ ] **Batch scoring** — predictions produced in batches (not real-time)
- [ ] **Evaluation at k%** — success measured by precision/recall at top-k (capacity-constrained)

## Problem Types and Triage Compatibility

| Problem Type | Triage? | Notes |
|---|---|---|
| Binary classification | Yes | Core use case |
| Early warning | Yes | Binary with long label window + lead time analysis |
| Resource prioritization | Yes | Binary with hard capacity constraint |
| Visit-level prediction | Yes | Entity = visit (not person/facility) |
| Regression | **No** | Triage only supports binary labels |
| Multi-class | **No** | Can decompose into one-vs-rest binary problems |
| Survival / time-to-event | **No** | Use lifelines; can approximate with binary at time horizons |
| Reinforcement learning | **No** | Fundamentally different paradigm |
| Deep learning (images/text) | **No** | Feature generation doesn't fit collate pattern |

## When Triage Doesn't Fit

If the problem is NOT Triage-compatible, the implementation should still
preserve these Triage principles:

1. **Temporal cross-validation** — never train on future data
2. **As-of date structure** — predictions tied to specific points in time
3. **Evaluation at k%** — if capacity-constrained, evaluate at operating point
4. **Bias audit** — subgroup analysis at operating threshold
5. **Experiment config** — single YAML defining the full problem
6. **Model governance** — log every model, prediction, and evaluation to database

## Triage Experiment Config Mapping

When a problem IS Triage-compatible, map formalization to Triage config:

| Formalization Section | Triage Config Key |
|---|---|
| Entity definition | `temporal_config.entity_type` |
| Outcome event | `label_config.query` |
| Decision point | Implicit in cohort query |
| Label window | `temporal_config.label_timespans` |
| Cohort definition | `cohort_config.query` |
| Feature families | `feature_aggregations` |
| Temporal CV | `temporal_config` (timechop) |
| Model grid | `grid_config` |
| Evaluation metrics | `scoring` |
| Bias audit | `bias_audit_config` |

## Triage Docker Setup

There is **no official Triage Docker image**. Build a custom image from
`python:3.10-slim` + `uv`. See `ml-implement/templates/Dockerfile.triage`
for the template.

```bash
# Build the Triage image
docker build -f Dockerfile.triage -t triage:local .

# Start database + run experiment
docker compose up -d db
docker compose --profile triage run --rm triage experiment /app/experiment_config.yaml
```

See `ml-implement/templates/docker-compose.yaml` for the full Compose setup
(PostgreSQL + Triage + custom pipeline profiles).
