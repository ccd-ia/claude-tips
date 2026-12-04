> **triage-pg now owns this step** (triage run). Kept for methodology background.

# Training Patterns Reference

Training is where Python enters the pipeline. Everything before this
point (ontology, cohort, labels, features) is SQL. Training pulls the
materialized feature matrix from PostgreSQL, fits models in Python, and
logs everything back to PostgreSQL.

## Pulling Data from PostgreSQL

```python
import pandas as pd
from sqlalchemy import create_engine

engine = create_engine(database_url)

def get_split_data(split_name: str, split_role: str) -> tuple:
    """Pull feature matrix + labels for one split/role."""
    query = f"""
    select fm.*, l.label
    from ml.feature_matrix fm
    join ml.labels l using (entity_id, as_of_date)
    join ml.split_definitions sd using (as_of_date)
    where sd.split_name = '{split_name}'
      and sd.split_role = '{split_role}'
    """
    df = pd.read_sql(query, engine)
    y = df.pop('label')
    entity_ids = df.pop('entity_id')
    as_of_dates = df.pop('as_of_date')
    return df, y, entity_ids, as_of_dates
```

## Handling Missing Values

Features may be null when an entity has no events of a given type.
Imputation strategy depends on the feature:

```python
# Zero-fill for count features (no events = 0 events)
count_cols = [c for c in X.columns if '_count_' in c]
X[count_cols] = X[count_cols].fillna(0)

# Mean-fill for recency features
recency_cols = [c for c in X.columns if 'days_since' in c]
X[recency_cols] = X[recency_cols].fillna(X[recency_cols].mean())

# Mode-fill for categorical features
cat_cols = [c for c in X.columns if X[c].dtype == 'object']
for col in cat_cols:
    X[col] = X[col].fillna(X[col].mode().iloc[0])
```

Imputation parameters must be computed on training data only, then
applied to validation data.

## Training Loop

Train across all temporal splits and model configurations:

```python
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
import json
import uuid

model_configs = [
    ('RandomForest', RandomForestClassifier, {'n_estimators': 500, 'max_depth': 10}),
    ('GBM', GradientBoostingClassifier, {'n_estimators': 200, 'max_depth': 5}),
]

splits = pd.read_sql(
    "select distinct split_name from ml.split_definitions",
    engine
)['split_name'].tolist()

for split_name in splits:
    X_train, y_train, _, _ = get_split_data(split_name, 'train')
    X_val, y_val, val_ids, val_dates = get_split_data(split_name, 'validate')

    # Impute (fit on train, transform both)
    imputer = SimpleImputer(strategy='median')
    X_train_imp = pd.DataFrame(
        imputer.fit_transform(X_train),
        columns=X_train.columns
    )
    X_val_imp = pd.DataFrame(
        imputer.transform(X_val),
        columns=X_val.columns
    )

    for model_name, model_class, params in model_configs:
        model = model_class(**params)
        model.fit(X_train_imp, y_train)

        scores = model.predict_proba(X_val_imp)[:, 1]

        # Log model to registry
        model_id = str(uuid.uuid4())
        log_model(engine, model_id, model_name, params, split_name)

        # Log predictions
        log_predictions(engine, model_id, val_ids, val_dates, scores, y_val)

        # Log evaluation metrics
        metrics = compute_metrics(y_val, scores)
        log_evaluation(engine, model_id, split_name, metrics)
```

## Logging to PostgreSQL

### Model registry

```python
def log_model(engine, model_id, model_type, hyperparameters, split_name,
              label_id=None, model_group=None):
    with engine.begin() as conn:
        conn.execute(text("""
            insert into results.model_registry
                (model_id, model_group, model_type, hyperparameters,
                 train_split, label_id)
            values (:mid, :group, :type, :params, :split, :label)
        """), {
            'mid': model_id,
            'group': model_group or model_type,
            'type': model_type,
            'params': json.dumps(hyperparameters),
            'split': split_name,
            'label': label_id,
        })
```

### Predictions

```python
def log_predictions(engine, model_id, entity_ids, as_of_dates, scores, labels):
    pred_df = pd.DataFrame({
        'model_id': model_id,
        'entity_id': entity_ids.values,
        'as_of_date': as_of_dates.values,
        'score': scores,
        'label': labels.values,
    })
    # Rank within this model's predictions
    pred_df['rank_pct'] = pred_df['score'].rank(pct=True, ascending=False)
    pred_df.to_sql('predictions', engine, schema='results',
                   if_exists='append', index=False)
```

### Evaluation metrics

```python
from sklearn.metrics import precision_score, recall_score, roc_auc_score

def compute_metrics(y_true, scores, thresholds_pct=[1, 5, 10, 25]):
    metrics = {
        'auc_roc': float(roc_auc_score(y_true, scores)),
        'n_positive': int(y_true.sum()),
        'n_total': int(len(y_true)),
        'base_rate': float(y_true.mean()),
    }

    n = len(scores)
    sorted_idx = scores.argsort()[::-1]

    for pct in thresholds_pct:
        k = max(1, int(n * pct / 100))
        top_k = sorted_idx[:k]
        top_labels = y_true.iloc[top_k]
        metrics[f'precision_at_{pct}_pct'] = float(top_labels.mean())
        metrics[f'recall_at_{pct}_pct'] = float(
            top_labels.sum() / max(1, y_true.sum())
        )

    return metrics

def log_evaluation(engine, model_id, split_name, metrics):
    with engine.begin() as conn:
        conn.execute(text("""
            insert into results.evaluations
                (model_id, split_name, metrics)
            values (:mid, :split, :metrics)
        """), {
            'mid': model_id,
            'split': split_name,
            'metrics': json.dumps(metrics),
        })
```

## Model Selection (Audition)

Triage's Audition pattern: instead of picking the single best model on
one metric, select models that are consistently good across temporal
splits.

```sql
-- Step 1: Best precision@10% per split per model group
select distinct on (mr.model_group, e.split_name)
    mr.model_group,
    mr.model_id,
    e.split_name,
    (e.metrics->>'precision_at_10_pct')::numeric as p10
from results.evaluations e
join results.model_registry mr using (model_id)
order by mr.model_group, e.split_name,
         (e.metrics->>'precision_at_10_pct')::numeric desc;

-- Step 2: Models that are in top 3 across ALL splits
with ranked as (
    select model_id, model_group,
        rank() over (partition by split_name
                     order by (metrics->>'precision_at_10_pct')::numeric desc) as rnk
    from results.evaluations e
    join results.model_registry mr using (model_id)
)
select model_id, model_group, max(rnk) as worst_rank
from ranked
group by model_id, model_group
having max(rnk) <= 3
order by max(rnk), model_group;
```

This selects models that never fall below rank 3 on any split — they
are reliably good, not just lucky on one fold.

## Bias Audit

After model selection, evaluate fairness across subgroups:

```sql
-- Per-subgroup metrics
select
    mr.model_id,
    p.subgroup_column,
    p.subgroup_value,
    count(*) as n,
    avg(p.label::numeric) as base_rate,
    avg(case when p.rank_pct <= 0.10 then p.label else null end) as precision_top_10
from results.predictions p
join results.model_registry mr using (model_id)
cross join lateral (
    select 'origin_port' as subgroup_column,
           e.attributes->>'origin_port' as subgroup_value
    from ontology.entities e
    where e.entity_id = p.entity_id
) sub
where mr.model_id = '<selected_model>'
group by mr.model_id, p.subgroup_column, p.subgroup_value
order by base_rate desc;
```

If precision varies significantly across subgroups, investigate whether
the disparity reflects real risk differences or training data bias.
