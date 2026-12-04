# Custom-Pipeline Patterns (the residue triage-pg can't do)

triage-pg natively runs classification, regression_ranking, regression, and
survival. All four problem types are fully runnable. These patterns are for the **residue only** — the problem
types triage-pg cannot express: **multi-class, reinforcement learning, deep
learning**. They are not an "upstream Triage alternative"; they are the small
custom layer for what the substrate can't do.

Even off the triage-pg spine, keep its discipline: temporal cross-validation
with no feature/label leakage, cohort and label defined in SQL, evaluation at
k% (or the problem-appropriate ranking metric), a bias audit over the protected
attributes from the formalization, and governance logging to PostgreSQL.

> Regression and survival are **not** here anymore — they are triage-pg-native
> (Path A). If you reach for lifelines / scikit-survival / a GradientBoosting
> regressor to model a continuous or time-to-event target, stop and author a
> `experiment.yaml` instead.

The data layer is **psycopg3** (`import psycopg`,
`from psycopg.rows import dict_row`), parameterized SQL, env-first credentials.

## Shared Infrastructure

All custom pipelines share this temporal cross-validation logic (the same
no-leakage split discipline triage-pg's `temporal_config` enforces, expressed
in Python for the residue path):

```python
"""temporal.py — temporal cross-validation for the residue problem types."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterator


@dataclass
class TemporalSplit:
    split_id: int
    train_start: date
    train_end: date  # = as_of_date
    test_start: date
    test_end: date
    label_timespan: timedelta


def generate_splits(
    first_as_of: date,
    last_as_of: date,
    update_frequency: timedelta,
    training_histories: list[timedelta | None],  # None = all
    label_timespan: timedelta,
    test_duration: timedelta,
) -> Iterator[TemporalSplit]:
    """Generate temporal cross-validation splits with a feature/label gap."""
    split_id = 0
    as_of = first_as_of
    while as_of <= last_as_of:
        for history in training_histories:
            train_start = (as_of - history) if history else date.min
            yield TemporalSplit(
                split_id=split_id,
                train_start=train_start,
                train_end=as_of,
                test_start=as_of + label_timespan,  # gap = label window (no leakage)
                test_end=as_of + label_timespan + test_duration,
                label_timespan=label_timespan,
            )
            split_id += 1
        as_of += update_frequency
```

## Multi-class Pipeline

```python
"""train_multiclass.py"""
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.multiclass import OneVsRestClassifier
from sklearn.metrics import (
    classification_report, confusion_matrix,
    f1_score, precision_recall_fscore_support,
)


def evaluate_multiclass(y_true, y_pred, y_prob, classes):
    """Evaluate a multi-class model."""
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=classes, zero_division=0
    )
    return {
        'macro_f1': f1_score(y_true, y_pred, average='macro'),
        'micro_f1': f1_score(y_true, y_pred, average='micro'),
        'weighted_f1': f1_score(y_true, y_pred, average='weighted'),
        'per_class': {
            cls: {'precision': p, 'recall': r, 'f1': f, 'support': int(s)}
            for cls, p, r, f, s in zip(classes, precision, recall, f1, support)
        },
        'confusion_matrix': confusion_matrix(y_true, y_pred, labels=classes).tolist(),
    }


# Model grid (same shape as a triage-pg grid_config, kept in Python for the residue).
MODEL_GRID = {
    'RandomForestClassifier': {
        'class': RandomForestClassifier,
        'params': [
            {'n_estimators': 500, 'max_depth': 10, 'class_weight': 'balanced'},
            {'n_estimators': 1000, 'max_depth': 20, 'class_weight': 'balanced'},
        ],
    },
    'GradientBoostingClassifier': {
        'class': GradientBoostingClassifier,
        'params': [
            {'n_estimators': 500, 'max_depth': 5, 'learning_rate': 0.01},
        ],
    },
}
```

## Reinforcement Learning Pipeline

RL problems are sequential-decision (an environment + a policy), not a single
scored matrix — so the "train a grid, score at k%" shape does not apply
directly. Keep the discipline that still makes sense:

- **Offline evaluation set from SQL.** Build the held-out temporal slice with
  the same cohort/label SQL as the other paths, so the evaluation is
  point-in-time honest.
- **Off-policy evaluation.** Estimate the learned policy's value with
  inverse-propensity-scoring (IPS) or a doubly-robust estimator on that slice,
  rather than only reporting in-simulator return.
- **Ranking metric where a policy induces a ranking.** If the policy scores or
  prioritizes entities, report the operational metric at capacity (precision@k)
  alongside the RL return.
- **Governance.** Log every policy version, its hyperparameters, and its
  off-policy evaluation to the governance tables (below), exactly as a model
  row.

```python
"""train_rl.py — sketch; the framework (SB3, RLlib, custom) is problem-specific."""
# env = build_offline_env(train_slice)          # from the SQL cohort/labels
# policy = train_policy(env, seed=0)
# ope_value = doubly_robust_estimate(policy, holdout_slice)
# log_model(conn, model_type='policy:ppo', hyperparams=cfg,
#           split_id=split.split_id, metrics={'ope_value': ope_value}, config_hash=h)
```

## Deep Learning Pipeline

```python
"""train_dl.py — when tabular features aren't enough (images, text, sequences)."""
import torch
from torch.utils.data import DataLoader

# Still use:
# - temporal cross-validation from temporal.py (no feature/label leakage)
# - cohort/label logic from SQL
# - evaluation at k% from evaluate.py
# - bias audit from bias_audit.py
# - governance logging to PostgreSQL (psycopg3)
#
# The only thing that changes vs the classification residue is the model layer:
# a torch module + DataLoader instead of an sklearn estimator. The scoring and
# evaluation surface (score per entity → rank → metric at capacity) is identical.
```

## Governance (All Residue Problem Types)

```python
"""governance.py — log everything to PostgreSQL (psycopg3)."""
import json
import os

import psycopg
from psycopg.rows import dict_row


def _connect():
    conninfo = os.environ.get("DATABASE_URL")
    if not conninfo:
        raise RuntimeError(
            "DATABASE_URL not set — verify direnv loaded .envrc in this "
            "directory (or set PGHOST/PGDATABASE/PGUSER/PGPASSWORD)."
        )
    return psycopg.connect(conninfo, row_factory=dict_row)


def log_model(conn, model_type, hyperparams, split_id, metrics, config_hash):
    """Register a trained model, return its model_id."""
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO results.model_registry
                (model_type, hyperparameters, split_id, metrics,
                 experiment_config_hash, trained_at)
            VALUES (%(model_type)s, %(hyperparams)s, %(split_id)s, %(metrics)s,
                    %(config_hash)s, now())
            RETURNING model_id
            """,
            {
                "model_type": model_type,
                "hyperparams": json.dumps(hyperparams),
                "split_id": split_id,
                "metrics": json.dumps(metrics),
                "config_hash": config_hash,
            },
        )
        model_id = cur.fetchone()["model_id"]
    conn.commit()
    return model_id


def log_predictions(conn, model_id, rows):
    """Append per-entity predictions with provenance.

    `rows` is an iterable of dicts: {entity_id, as_of_date, score, label}.
    """
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO results.predictions
                (model_id, entity_id, as_of_date, score, label, scored_at)
            VALUES (%(model_id)s, %(entity_id)s, %(as_of_date)s,
                    %(score)s, %(label)s, now())
            """,
            [{"model_id": model_id, **r} for r in rows],
        )
    conn.commit()
```

## Bias Audit (All Residue Problem Types)

Subgroup analysis at the operating threshold — the Path-B analogue of the in-PG
SQL bias metrics triage-pg computes for Path A. Same definitions
(per-group selection_rate, precision, recall, FPR; disparities vs a reference
group), computed in pandas here because the residue predictions do not live in
the `triage.*` schema.

```python
"""bias_audit.py — subgroup analysis at the operating threshold."""
import numpy as np
import pandas as pd


def bias_audit(predictions_df, label_col, score_col, protected_attrs,
               threshold_type='top_pct', threshold_value=10):
    """Run a bias audit across protected attributes."""
    results = []

    if threshold_type == 'top_pct':
        cutoff = np.percentile(predictions_df[score_col], 100 - threshold_value)
    else:
        cutoff = threshold_value

    predictions_df['predicted_positive'] = predictions_df[score_col] >= cutoff

    for attr in protected_attrs:
        for group, group_df in predictions_df.groupby(attr):
            tp = ((group_df['predicted_positive']) & (group_df[label_col] == 1)).sum()
            fp = ((group_df['predicted_positive']) & (group_df[label_col] == 0)).sum()
            fn = ((~group_df['predicted_positive']) & (group_df[label_col] == 1)).sum()
            tn = ((~group_df['predicted_positive']) & (group_df[label_col] == 0)).sum()

            precision = tp / (tp + fp) if (tp + fp) > 0 else 0
            recall = tp / (tp + fn) if (tp + fn) > 0 else 0
            fpr = fp / (fp + tn) if (fp + tn) > 0 else 0

            results.append({
                'attribute': attr,
                'group': group,
                'n': len(group_df),
                'base_rate': group_df[label_col].mean(),
                'selection_rate': group_df['predicted_positive'].mean(),
                'precision': precision,
                'recall': recall,
                'fpr': fpr,
            })

    return pd.DataFrame(results)
```
