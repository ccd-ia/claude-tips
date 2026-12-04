> **triage-pg now owns this step** (ml-evaluate + triage-pg in-PG eval). Kept for methodology background.

# Evaluation & Bias Audit Patterns

## Metrics That Matter

For resource-constrained decisions (most real-world ML deployments),
you cannot inspect/intervene on every prediction. The relevant metrics
are precision and recall **at the operational threshold**, not AUC.

### Precision at k%

"Of the top k% we flagged, what fraction were actually positive?"

```python
def precision_at_k_pct(y_true, y_score, k_pct):
    n = len(y_true)
    k = max(1, int(n * k_pct / 100))
    top_k_idx = y_score.argsort()[-k:]
    return y_true.iloc[top_k_idx].mean()
```

Use this when the action is "inspect the top N%" — it tells you
how often your inspections find something.

### Recall at k%

"Of all actual positives, what fraction did we catch in the top k%?"

```python
def recall_at_k_pct(y_true, y_score, k_pct):
    n = len(y_true)
    k = max(1, int(n * k_pct / 100))
    top_k_idx = set(y_score.argsort()[-k:])
    n_positive = y_true.sum()
    if n_positive == 0:
        return 0.0
    caught = sum(1 for i in top_k_idx if y_true.iloc[i] == 1)
    return caught / n_positive
```

### Standard metric thresholds to compute

Always compute precision and recall at: 1%, 5%, 10%, 25%, 50%.
The operational threshold (which k% actually gets acted on) depends
on the client's capacity — but having all thresholds lets you
discuss tradeoffs.

### Storing in PostgreSQL

```python
import json

metrics = {
    'auc_roc': float(roc_auc_score(y_true, y_score)),
    'average_precision': float(average_precision_score(y_true, y_score)),
    'precision_at_1_pct': float(precision_at_k_pct(y_true, y_score, 1)),
    'precision_at_5_pct': float(precision_at_k_pct(y_true, y_score, 5)),
    'precision_at_10_pct': float(precision_at_k_pct(y_true, y_score, 10)),
    'precision_at_25_pct': float(precision_at_k_pct(y_true, y_score, 25)),
    'recall_at_1_pct': float(recall_at_k_pct(y_true, y_score, 1)),
    'recall_at_5_pct': float(recall_at_k_pct(y_true, y_score, 5)),
    'recall_at_10_pct': float(recall_at_k_pct(y_true, y_score, 10)),
    'recall_at_25_pct': float(recall_at_k_pct(y_true, y_score, 25)),
    'base_rate': float(y_true.mean()),
    'n_entities': len(y_true),
    'n_positive': int(y_true.sum()),
}

cur.execute("""
    insert into results.evaluations
        (model_id, split_id, split_name, as_of_date,
         n_entities, n_positive, base_rate, metrics)
    values (%s, %s, %s, %s, %s, %s, %s, %s)
""", (model_id, split_id, split_name, as_of_date,
      len(y_true), int(y_true.sum()), float(y_true.mean()),
      json.dumps(metrics)))
```

## Bias Audit

Bias auditing is not optional for government and institutional deployments.
Evaluate model performance across relevant subgroups to detect systematic
disparities.

### What to check

For each subgroup column (e.g., origin_port, district, commodity_type):
- Base rate per subgroup (is the outcome evenly distributed?)
- Precision@10% per subgroup (are we equally accurate across groups?)
- False positive rate per subgroup (are some groups unfairly flagged?)
- Recall per subgroup (are we missing positives in some groups?)

### Implementation

```python
def bias_audit(y_true, y_score, subgroup_col, subgroup_values,
               model_id, split_id, conn):
    """Compute and store per-subgroup metrics."""
    for value in subgroup_values:
        mask = subgroup_col == value
        if mask.sum() == 0:
            continue

        y_true_sub = y_true[mask]
        y_score_sub = y_score[mask]

        sub_metrics = {
            'precision_at_10_pct': precision_at_k_pct(y_true_sub, y_score_sub, 10),
            'recall_at_10_pct': recall_at_k_pct(y_true_sub, y_score_sub, 10),
            'base_rate': float(y_true_sub.mean()),
            'auc_roc': roc_auc_score(y_true_sub, y_score_sub)
                if y_true_sub.nunique() > 1 else None,
        }

        cur = conn.cursor()
        cur.execute("""
            insert into results.bias_audits
                (model_id, split_id, subgroup_column, subgroup_value,
                 n_entities, n_positive, base_rate, metrics)
            values (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            model_id, split_id, subgroup_col.name, str(value),
            int(mask.sum()), int(y_true_sub.sum()),
            float(y_true_sub.mean()), json.dumps(sub_metrics)
        ))
    conn.commit()
```

### Querying bias results

```sql
-- Disparity ratio: worst subgroup vs best subgroup
select
    subgroup_column,
    min((metrics->>'precision_at_10_pct')::numeric) as min_p10,
    max((metrics->>'precision_at_10_pct')::numeric) as max_p10,
    min((metrics->>'precision_at_10_pct')::numeric)
        / nullif(max((metrics->>'precision_at_10_pct')::numeric), 0)
        as disparity_ratio
from results.bias_audits
where model_id = '<model_id>'
group by subgroup_column;
-- Disparity ratio close to 1.0 = fair; close to 0 = large disparity
```

### Fairness criteria

There is no single "correct" fairness metric. The appropriate criterion
depends on the context:

| Criterion | Meaning | When to use |
|---|---|---|
| Equal precision | Same accuracy across groups | When false positives harm people equally |
| Equal recall | Same catch rate across groups | When missing a positive is equally bad |
| Equal FPR | Same false positive rate | When being falsely flagged is the main harm |
| Demographic parity | Same selection rate | Rarely appropriate; mostly for legal compliance |

For government deployments, **document the fairness criterion chosen and why**.
This is governance, not just engineering.

## Stability Over Time

A model that's great on one split but terrible on the next is worse than
a model that's consistently mediocre.

```sql
-- Coefficient of variation of precision across time splits
select
    mr.model_type,
    mr.training_history,
    count(*) as n_splits,
    avg((e.metrics->>'precision_at_10_pct')::numeric) as mean_p10,
    stddev((e.metrics->>'precision_at_10_pct')::numeric) as std_p10,
    stddev((e.metrics->>'precision_at_10_pct')::numeric)
        / nullif(avg((e.metrics->>'precision_at_10_pct')::numeric), 0)
        as cv_p10
from results.evaluations e
join results.model_registry mr using (model_id)
group by mr.model_type, mr.training_history
order by cv_p10 asc;
-- Lower CV = more stable
```
