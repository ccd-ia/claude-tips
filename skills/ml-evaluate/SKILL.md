---
name: ml-evaluate
description: >
  Evaluate trained ML models: cohort/label validation, temporal performance,
  model selection (audition), global interpretability (Rayid curves, feature
  importance), bias audit (Aequitas), and crosstabs analysis. Use this skill
  after ml-implement has trained models and results exist in PostgreSQL
  (triage_metadata or custom governance tables). Produces evaluation reports as
  org-mode documents with embedded SQL queries, matplotlib plots, and actionable
  summary tables. Triggers on "evaluate the models", "show model results",
  "audition", "model selection", "bias audit", "fairness audit", "crosstabs",
  "feature importance", "Rayid curve", "precision over time", "cohort and label
  results", "interpret the model", "which model is best", "compare models",
  "model performance", "postmodeling analysis", "are the labels right",
  "check the cohort". Also use when the user has Triage results and wants to
  understand them. Do NOT trigger for problem formalization (use ml-formalization),
  pipeline building (use ml-implement), SQL feature engineering (use
  pg-ml-pipeline), or deep single-model diagnostics after selection —
  error trees, near-miss, calibration, score distributions, prototype
  identification (use pg-post-model).
user-invocable: true
effort: high
---

# ML Model Evaluation

Evaluate trained models from a Triage experiment or custom pipeline. Produces
an org-mode evaluation report with queries, plots, and actionable recommendations.

This skill sits between `ml-implement` (train models) and deployment decisions.

**Handoff to pg-post-model**: After model selection, use `pg-post-model` for
deep single-model diagnostics — error trees on FP/FN, near-miss analysis,
calibration diagrams, score distributions, Jaccard similarity, and prototype
entity identification.

## Prerequisites

- Models trained via Triage or custom pipeline (from `/ml-implement`)
- Results in PostgreSQL: `triage_metadata.models`, `test_results.evaluations`,
  `test_results.predictions`, or equivalent custom tables
- The `ml-formalization` document (for baselines, metrics, capacity constraints)

## Evaluation Report Structure

Generate each section in order. Each section produces both a **query/code block**
and a **filled results table** in the org document.

### 1. Cohort and Label Results

Validate that cohort and labels were generated correctly before interpreting models.

```org
** Cohort and Label Results

Run the experiment with the configuration file, find the cohort and labels tables
in =triage_metadata.triage_runs=, and fill the table for the three most recent =as_of_dates=:

#+NAME: cohort-label-results
| as_of_date | label_timespan | Total # Rows | Distinct # entity_ids | Count label=1 | Count label=0 | Count NULL label |
|------------+----------------+--------------+-----------------------+---------------+---------------+------------------|
| [date] | [span] | [n] | [n] | [n] | [n] | [n] |
| [date] | [span] | [n] | [n] | [n] | [n] | [n] |
| [date] | [span] | [n] | [n] | [n] | [n] | [n] |
```

**SQL to generate** (for Triage):

```sql
SELECT
  as_of_date,
  label_timespan,
  count(*) as total_rows,
  count(distinct entity_id) as distinct_entities,
  sum(case when label = 1 then 1 else 0 end) as label_1,
  sum(case when label = 0 then 1 else 0 end) as label_0,
  sum(case when label is null then 1 else 0 end) as label_null
FROM public.labels  -- or find table name from triage_metadata.triage_runs
GROUP BY as_of_date, label_timespan
ORDER BY as_of_date DESC
LIMIT 3;
```

**What to check:**
- Base rate (label=1 / total) should be consistent across dates
- NULL labels indicate cohort/label mismatch — investigate if > 5%
- Distinct entities should match expected cohort size
- Compare base rate to the Prior baseline from the formalization

### 2. Model Grid Status

Update the model grid table from the formalization with actual results.

```org
** Model Grid Status

| Algorithm | Grid | Status | # Models Trained | Best precision@k |
|-----------+------+--------+------------------+------------------|
| DT | [from config] | Completed | [n] | [x%] |
| RF | [from config] | Completed | [n] | [x%] |
| ET | [from config] | Completed | [n] | [x%] |
| LR | [from config] | Completed | [n] | [x%] |
| XGB | [from config] | Failed | [n] | — |
```

**SQL** (Triage):

```sql
SELECT
  model_type,
  count(distinct model_id) as n_models,
  round(max((value)::numeric), 4) as best_metric
FROM triage_metadata.models m
JOIN test_results.evaluations e USING (model_id)
WHERE metric = 'precision@' AND parameter = '10_pct'  -- adjust to your k%
GROUP BY model_type
ORDER BY best_metric DESC;
```

### 3. Temporal Performance (Metric Over Time)

Plot the primary metric across all temporal validation splits. This reveals
whether model performance is stable, improving, or degrading over time.

```org
** Temporal Performance

#+CAPTION: [metric]@[k] over time, by algorithm
[[file:plots/metric_over_time.png]]
```

**Python to generate:**

```python
import matplotlib.pyplot as plt
import pandas as pd
import sqlalchemy

engine = sqlalchemy.create_engine(DATABASE_URL)

query = """
SELECT
  m.model_type,
  m.train_end_time,
  e.value as metric_value
FROM triage_metadata.models m
JOIN test_results.evaluations e USING (model_id)
WHERE e.metric = 'precision@'
  AND e.parameter = '50_abs'  -- adjust: 10_pct, 50_abs, etc.
ORDER BY m.train_end_time
"""

df = pd.read_sql(query, engine)

fig, ax = plt.subplots(figsize=(14, 6))
for model_type, group in df.groupby('model_type'):
    ax.plot(group['train_end_time'], group['metric_value'],
            alpha=0.6, label=model_type, linewidth=0.8)

# Best case envelope (upper bound across all models per time)
best = df.groupby('train_end_time')['metric_value'].max()
ax.plot(best.index, best.values, 'k--', linewidth=2, label='best case', alpha=0.7)

ax.set_xlabel('train end time')
ax.set_ylabel('precision@k')
ax.set_title(f'precision@50_abs over time')
ax.legend(loc='upper right', fontsize=8)
plt.tight_layout()
plt.savefig('plots/metric_over_time.png', dpi=150)
```

**What to check:**
- Is there a clear winner or do algorithms trade positions over time?
- Is performance degrading in recent splits? (concept drift)
- Compare the "best case" envelope to the baseline from formalization
- Look for temporal anomalies (sudden drops = data quality issues)

### 4. Model Selection (Audition)

Select the best model using the **Triage Audition pattern**: prefer models that
are consistently good across all temporal splits, not just best on one split.

```org
** Model Selection (Audition)

*** Selection criteria
- Metric: [precision@k%]
- Strategy: best average performance across most recent N validation splits
- Tie-breaker: stability (lower variance across splits)

*** Top model groups

| Rank | model_group_id | Algorithm | Hyperparameters | Mean metric | Std | Worst split |
|------+----------------+-----------+-----------------+-------------+-----+-------------|
| 1 | [id] | [type] | [params] | [mean] | [std] | [min] |
| 2 | [id] | [type] | [params] | [mean] | [std] | [min] |
| 3 | [id] | [type] | [params] | [mean] | [std] | [min] |
```

**SQL** (Triage):

```sql
WITH model_perf AS (
  SELECT
    m.model_group_id,
    m.model_type,
    m.hyperparameters,
    e.value as metric_value
  FROM triage_metadata.models m
  JOIN test_results.evaluations e USING (model_id)
  WHERE e.metric = 'precision@'
    AND e.parameter = '10_pct'  -- adjust
)
SELECT
  model_group_id,
  model_type,
  hyperparameters,
  round(avg(metric_value)::numeric, 4) as mean_metric,
  round(stddev(metric_value)::numeric, 4) as std_metric,
  round(min(metric_value)::numeric, 4) as worst_split
FROM model_perf
GROUP BY model_group_id, model_type, hyperparameters
ORDER BY mean_metric DESC
LIMIT 10;
```

**Selection rules:**
- Pick the model group with highest mean metric
- If two groups are within 1% of each other, pick the more stable one (lower std)
- If a simpler model (DT, LR) is within 2% of a complex one (RF, XGB), prefer simple
- Document the chosen model group and justify

### 5. Global Interpretability

For the selected model (trained on the most recent training set), produce:

#### 5a. Rayid Curve (Precision-Recall at Population %)

```org
** Global Interpretability

*** Rayid Curve

Model: [Algorithm, Hyperparameters, train_end_time]

#+CAPTION: Precision and recall as function of population fraction
[[file:plots/rayid_curve.png]]
```

**Python:**

```python
import numpy as np
import matplotlib.pyplot as plt
from sklearn.metrics import precision_score, recall_score

# Get predictions for the most recent validation set
query = """
SELECT entity_id, score, label_value
FROM test_results.predictions p
JOIN triage_metadata.models m USING (model_id)
WHERE m.model_group_id = {selected_model_group}
  AND m.train_end_time = (SELECT max(train_end_time) FROM triage_metadata.models
                          WHERE model_group_id = {selected_model_group})
ORDER BY score DESC
"""
df = pd.read_sql(query.format(selected_model_group=SELECTED_GROUP), engine)

# Compute precision and recall at each population percentage
pcts = np.arange(0.01, 1.01, 0.01)
precisions, recalls = [], []
n = len(df)
for pct in pcts:
    k = max(1, int(n * pct))
    top_k = df.head(k)
    precisions.append(top_k['label_value'].mean())
    recalls.append(top_k['label_value'].sum() / df['label_value'].sum())

fig, ax1 = plt.subplots(figsize=(8, 5))
ax2 = ax1.twinx()
ax1.plot(pcts, precisions, 'b-', label='precision')
ax2.plot(pcts, recalls, 'r-', label='recall')
ax1.set_xlabel('percent of population')
ax1.set_ylabel('precision', color='b')
ax2.set_ylabel('recall', color='r')
ax1.set_title('Precision-Recall vs Population Fraction')
plt.tight_layout()
plt.savefig('plots/rayid_curve.png', dpi=150)
```

#### 5b. Feature Importance

```org
*** Feature Importance

#+CAPTION: Top 30 feature importance scores
[[file:plots/feature_importance.png]]
```

**Python:**

```python
# For tree-based models, extract feature importances
query = """
SELECT feature, feature_importance
FROM train_results.feature_importances
WHERE model_id = {selected_model_id}
ORDER BY abs(feature_importance) DESC
LIMIT 30
"""
fi = pd.read_sql(query.format(selected_model_id=SELECTED_MODEL_ID), engine)

fig, ax = plt.subplots(figsize=(10, 8))
ax.barh(fi['feature'][::-1], fi['feature_importance'][::-1], color='#e74c3c')
ax.set_xlabel('Importance')
ax.set_title('Top Feature Importances')
plt.tight_layout()
plt.savefig('plots/feature_importance.png', dpi=150)
```

### 6. Crosstabs

Compare the mean feature values between the top-k% predicted entities and the
bottom-(100-k)% entities. This reveals what the model is actually using to
differentiate high-risk from low-risk entities.

Show 5-10 features where the difference or ratio between top-k% and bottom-(100-k)%
is most pronounced.

```org
** Crosstabs

Model: [Algorithm, Hyperparameters, Training History]

| Feature | Mean Value (top k%) | Mean Value (bottom (100-k)%) | Ratio | Diff |
|---------+---------------------+------------------------------+-------+------|
| [feat1] | [val] | [val] | [ratio] | [diff] |
| [feat2] | [val] | [val] | [ratio] | [diff] |
| ... | ... | ... | ... | ... |
```

**Python:**

```python
# Get predictions + features for most recent validation set
query = """
SELECT p.entity_id, p.score, p.label_value, m.*
FROM test_results.predictions p
JOIN test_results.prediction_metadata pm USING (model_id, as_of_date)
JOIN (
  -- Get feature matrix for this as_of_date
  SELECT * FROM public.features_entity_id  -- adjust table name
  WHERE as_of_date = '{as_of_date}'
) m ON p.entity_id = m.entity_id
WHERE p.model_id = {selected_model_id}
"""

df = pd.read_sql(query, engine)

k_pct = 0.10  # top 10%
k = max(1, int(len(df) * k_pct))
df_sorted = df.sort_values('score', ascending=False)

top_k = df_sorted.head(k)
bottom = df_sorted.tail(len(df) - k)

feature_cols = [c for c in df.columns if c not in ['entity_id', 'score', 'label_value', 'as_of_date']]

results = []
for col in feature_cols:
    top_mean = top_k[col].mean()
    bot_mean = bottom[col].mean()
    ratio = top_mean / bot_mean if bot_mean != 0 else float('inf')
    diff = abs(top_mean - bot_mean)
    results.append({'feature': col, 'top_k_mean': top_mean, 'bottom_mean': bot_mean,
                    'ratio': ratio, 'diff': diff})

ct = pd.DataFrame(results).sort_values('diff', ascending=False).head(10)
```

**What to check:**
- Do the top features make domain sense?
- Are any protected attributes showing high separation? (→ bias concern)
- Are proxy features (correlated with protected attrs) dominant?

### 7. Bias Audit

Using Aequitas or manual subgroup analysis, evaluate fairness across protected
attributes defined in the formalization.

```org
** Bias Audit

*** Disparate Impact Analysis

Protected attribute: [attribute from formalization]
Reference group: [majority group]

| Group | # Entities | Precision@k | FPR | Selection Rate | Disparate Impact |
|-------+------------+-------------+-----+----------------+------------------|
| [ref] | [n] | [val] | [val] | [val] | 1.0 (reference) |
| [grp1] | [n] | [val] | [val] | [val] | [ratio] |
| [grp2] | [n] | [val] | [val] | [val] | [ratio] |
```

**Python (Aequitas):**

```python
from aequitas.group import Group
from aequitas.bias import Bias
from aequitas.fairness import Fairness

# Prepare predictions with protected attributes
pred_df = pd.DataFrame({
    'entity_id': predictions['entity_id'],
    'score': predictions['score'],
    'label_value': predictions['label_value'],
    'attribute_name': predictions['protected_attr'],
    'model_id': SELECTED_MODEL_ID
})

# Threshold at k%
k = int(len(pred_df) * 0.10)
pred_df['score_binary'] = 0
pred_df.loc[pred_df.nlargest(k, 'score').index, 'score_binary'] = 1

g = Group()
xtab, _ = g.get_crosstabs(pred_df, score_column='score_binary',
                           label_column='label_value')
b = Bias()
bdf = b.get_disparity_predefined_groups(
    xtab, original_df=pred_df,
    ref_groups_dict={'attribute_name': 'reference_group'})

f = Fairness()
fdf = f.get_group_value_fairness(bdf)
```

**Fairness criteria** (from formalization):
- [ ] Disparate impact ratio > 0.8 for all groups
- [ ] FPR difference < 0.05 across groups
- [ ] Precision parity within 10% across groups
- [ ] If criteria fail: document mitigation plan (threshold adjustment, feature removal, etc.)

## Report Output Format

The complete evaluation report should be a single org-mode file:

```
evaluation-report.org
├── Cohort and Label Results (table)
├── Model Grid Status (table)
├── Temporal Performance (plot + commentary)
├── Model Selection / Audition (table + justification)
├── Global Interpretability
│   ├── Rayid Curve (plot)
│   └── Feature Importance (plot)
├── Crosstabs (table)
├── Bias Audit (table + pass/fail)
└── Recommendations (narrative)
```

Place plots in `plots/` directory relative to the org file.

## Adaptation for Custom Pipelines

If models were trained via Path B (custom pipeline from ml-implement), adapt:
- Replace `triage_metadata.*` queries with the project's governance tables
- Feature importance: use `model.feature_importances_` (sklearn) or `model.coef_` (LR)
- Predictions: load from the custom predictions table
- Aequitas input format is the same regardless of pipeline

## Critical Reminders

- **Baselines first.** Before celebrating precision@10% = 40%, compare to the Prior (base rate) and Common Sense baselines from the formalization. If base rate is 35%, the model barely helps.
- **Temporal stability > peak performance.** A model with 38% average and 2% std is better than one with 42% average and 15% std. The latter will surprise you in production.
- **Crosstabs reveal the model's "theory."** If the top feature is zip_code and your protected attribute is race, you have a proxy problem even if Aequitas says "fair."
- **The Rayid curve is for stakeholders.** It answers "if we can only act on N cases, what precision do we get?" in one picture.
- **NULL labels in cohort results = data pipeline bug.** Fix before interpreting models.
- **Audition pattern**: pick the model that's *consistently good*, not *occasionally great*.
