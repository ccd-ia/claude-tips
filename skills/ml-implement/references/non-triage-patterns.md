# Non-Triage Pipeline Patterns

When a problem isn't Triage-compatible, build a custom pipeline that preserves
Triage's architecture. These patterns cover the main non-binary problem types.

## Shared Infrastructure

All custom pipelines share this temporal cross-validation logic:

```python
"""temporal.py — Triage-like timechop for any problem type."""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterator

import pandas as pd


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
    """Generate temporal cross-validation splits (timechop-like)."""
    split_id = 0
    as_of = first_as_of
    while as_of <= last_as_of:
        for history in training_histories:
            train_start = (as_of - history) if history else date.min
            yield TemporalSplit(
                split_id=split_id,
                train_start=train_start,
                train_end=as_of,
                test_start=as_of + label_timespan,  # gap = label window
                test_end=as_of + label_timespan + test_duration,
                label_timespan=label_timespan,
            )
            split_id += 1
        as_of += update_frequency
```

## Regression Pipeline

```python
"""train_regression.py"""
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
import numpy as np

def quantile_coverage(y_true, y_lower, y_upper):
    """Fraction of true values within prediction interval."""
    return np.mean((y_true >= y_lower) & (y_true <= y_upper))

def evaluate_regression(y_true, y_pred, y_lower=None, y_upper=None):
    metrics = {
        'rmse': np.sqrt(mean_squared_error(y_true, y_pred)),
        'mae': mean_absolute_error(y_true, y_pred),
        'r2': r2_score(y_true, y_pred),
        'median_ae': np.median(np.abs(y_true - y_pred)),
    }
    if y_lower is not None and y_upper is not None:
        metrics['quantile_coverage_95'] = quantile_coverage(y_true, y_lower, y_upper)
    return metrics

# Model grid (same structure as Triage)
MODEL_GRID = {
    'GradientBoostingRegressor': {
        'class': GradientBoostingRegressor,
        'params': [
            {'n_estimators': 500, 'max_depth': 5, 'learning_rate': 0.01},
            {'n_estimators': 500, 'max_depth': 10, 'learning_rate': 0.01},
        ]
    },
    'RandomForestRegressor': {
        'class': RandomForestRegressor,
        'params': [
            {'n_estimators': 500, 'max_depth': 10},
            {'n_estimators': 1000, 'max_depth': 20},
        ]
    },
}
```

## Survival Analysis Pipeline

```python
"""train_survival.py"""
from lifelines import CoxPHFitter, WeibullAFTFitter
from lifelines.utils import concordance_index
from lifelines.calibration import survival_probability_calibration
import pandas as pd
import numpy as np

def train_survival(X_train, duration_col='duration', event_col='event'):
    """Train survival models."""
    models = {}

    # Cox Proportional Hazards
    cph = CoxPHFitter(penalizer=0.01)
    cph.fit(X_train, duration_col=duration_col, event_col=event_col)
    models['cox_ph'] = cph

    # Weibull AFT
    waft = WeibullAFTFitter()
    waft.fit(X_train, duration_col=duration_col, event_col=event_col)
    models['weibull_aft'] = waft

    return models

def evaluate_survival(model, X_test, duration_col='duration', event_col='event'):
    """Evaluate survival model."""
    durations = X_test[duration_col]
    events = X_test[event_col]

    # Concordance index (equivalent to AUC for survival)
    ci = concordance_index(
        durations,
        -model.predict_partial_hazard(X_test),  # negative because higher hazard = shorter time
        events
    )

    return {
        'concordance_index': ci,
        'aic': model.AIC_ if hasattr(model, 'AIC_') else None,
    }
```

## Multi-class Pipeline

```python
"""train_multiclass.py"""
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.multiclass import OneVsRestClassifier
from sklearn.metrics import (
    classification_report, confusion_matrix,
    f1_score, precision_recall_fscore_support
)
import numpy as np

def evaluate_multiclass(y_true, y_pred, y_prob, classes):
    """Evaluate multi-class model."""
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
```

## Governance (All Problem Types)

```python
"""governance.py — Log everything to PostgreSQL (like Triage's results schema)."""
import json
from datetime import datetime
from sqlalchemy import create_engine, text

def log_model(engine, model_type, hyperparams, split_id, metrics, config_hash):
    """Register a trained model."""
    with engine.begin() as conn:
        result = conn.execute(text("""
            INSERT INTO results.model_registry
                (model_type, hyperparameters, split_id, metrics,
                 experiment_config_hash, trained_at)
            VALUES (:model_type, :hyperparams, :split_id, :metrics,
                    :config_hash, :trained_at)
            RETURNING model_id
        """), {
            'model_type': model_type,
            'hyperparams': json.dumps(hyperparams),
            'split_id': split_id,
            'metrics': json.dumps(metrics),
            'config_hash': config_hash,
            'trained_at': datetime.utcnow(),
        })
        return result.scalar()

def log_predictions(engine, model_id, predictions_df):
    """Log predictions with provenance."""
    predictions_df['model_id'] = model_id
    predictions_df['scored_at'] = datetime.utcnow()
    predictions_df.to_sql('predictions', engine, schema='results',
                          if_exists='append', index=False)
```

## Bias Audit (All Problem Types)

```python
"""bias_audit.py — Subgroup analysis at operating threshold."""
import pandas as pd
import numpy as np

def bias_audit(predictions_df, label_col, score_col, protected_attrs,
               threshold_type='top_pct', threshold_value=10):
    """Run bias audit across protected attributes."""
    results = []

    # Determine threshold
    if threshold_type == 'top_pct':
        cutoff = np.percentile(predictions_df[score_col],
                               100 - threshold_value)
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
