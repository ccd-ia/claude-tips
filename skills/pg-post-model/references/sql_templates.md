# SQL Templates for Post-Model Diagnostics

All queries are parameterized with:
- `{model_id}` — integer, from `results.models`
- `{as_of_date}` — date, from `results.predictions`
- `{threshold_k}` — float between 0 and 1 (e.g., 0.10 for top 10%)
- `{features_schema}` — schema name where feature matrices live
- `{features_table}` — table name for the feature matrix
- `{compare_model_id}` — second model_id for Jaccard comparisons

---

## 1. Cross-tabs: razones entre priorizados vs no priorizados

```sql
-- Cross-tab for a single continuous feature
-- Repeat per feature or generate dynamically
WITH scored AS (
    SELECT
        p.entity_id,
        p.score,
        p.label_value,
        p.rank_pct,
        CASE WHEN p.rank_pct <= {threshold_k} THEN 1 ELSE 0 END AS prioritized
    FROM results.predictions p
    WHERE p.model_id = {model_id}
      AND p.as_of_date = '{as_of_date}'
),
with_features AS (
    SELECT
        s.entity_id,
        s.prioritized,
        f.*
    FROM scored s
    JOIN {features_schema}.{features_table} f
        ON s.entity_id = f.entity_id
        AND f.as_of_date = '{as_of_date}'
)
SELECT
    '{feature_column}' AS feature_name,
    AVG(CASE WHEN prioritized = 1 THEN {feature_column} END) AS mean_prioritized,
    AVG(CASE WHEN prioritized = 0 THEN {feature_column} END) AS mean_not_prioritized,
    CASE
        WHEN AVG(CASE WHEN prioritized = 0 THEN {feature_column} END) = 0 THEN NULL
        ELSE AVG(CASE WHEN prioritized = 1 THEN {feature_column} END)
           / AVG(CASE WHEN prioritized = 0 THEN {feature_column} END)
    END AS ratio,
    COUNT(CASE WHEN prioritized = 1 THEN 1 END) AS n_prioritized,
    COUNT(CASE WHEN prioritized = 0 THEN 1 END) AS n_not_prioritized
FROM with_features;
```

### Dynamic version: all numeric features at once

```sql
-- Uses information_schema to iterate over all numeric columns
-- Generate this query programmatically in Python:
--   for each numeric column in the features table,
--   emit a UNION ALL block with the query above
-- The Python script should:
--   1. Query information_schema.columns for the features table
--   2. Filter to numeric types (real, double precision, integer, numeric)
--   3. Exclude entity_id, as_of_date, and any metadata columns
--   4. Build the UNION ALL query
--   5. Execute and collect results
```

### Cross-tab for categorical features (proportions)

```sql
WITH scored AS (
    SELECT
        p.entity_id,
        CASE WHEN p.rank_pct <= {threshold_k} THEN 1 ELSE 0 END AS prioritized
    FROM results.predictions p
    WHERE p.model_id = {model_id}
      AND p.as_of_date = '{as_of_date}'
),
with_features AS (
    SELECT s.entity_id, s.prioritized, f.{cat_feature_column}
    FROM scored s
    JOIN {features_schema}.{features_table} f
        ON s.entity_id = f.entity_id
        AND f.as_of_date = '{as_of_date}'
)
SELECT
    '{cat_feature_column}' AS feature_name,
    {cat_feature_column} AS category_value,
    -- Proportion of this category among prioritized
    COUNT(CASE WHEN prioritized = 1 THEN 1 END)::float
        / NULLIF(SUM(COUNT(CASE WHEN prioritized = 1 THEN 1 END)) OVER (), 0)
        AS prop_prioritized,
    -- Proportion of this category among not prioritized
    COUNT(CASE WHEN prioritized = 0 THEN 1 END)::float
        / NULLIF(SUM(COUNT(CASE WHEN prioritized = 0 THEN 1 END)) OVER (), 0)
        AS prop_not_prioritized,
    -- Ratio
    CASE
        WHEN COUNT(CASE WHEN prioritized = 0 THEN 1 END)::float
            / NULLIF(SUM(COUNT(CASE WHEN prioritized = 0 THEN 1 END)) OVER (), 0) = 0
        THEN NULL
        ELSE (COUNT(CASE WHEN prioritized = 1 THEN 1 END)::float
            / NULLIF(SUM(COUNT(CASE WHEN prioritized = 1 THEN 1 END)) OVER (), 0))
            / (COUNT(CASE WHEN prioritized = 0 THEN 1 END)::float
            / NULLIF(SUM(COUNT(CASE WHEN prioritized = 0 THEN 1 END)) OVER (), 0))
    END AS ratio
FROM with_features
GROUP BY {cat_feature_column}
ORDER BY ratio DESC NULLS LAST;
```

---

## 2. Precision-Recall-k Curve

```sql
WITH scored AS (
    SELECT
        p.entity_id,
        p.score,
        p.label_value,
        p.rank_pct,
        -- Generate k values from 1% to 100%
        ntile(100) OVER (ORDER BY p.score DESC) AS percentile_bucket
    FROM results.predictions p
    WHERE p.model_id = {model_id}
      AND p.as_of_date = '{as_of_date}'
      AND p.label_value IS NOT NULL
)
SELECT
    k_pct,
    -- Precision at k: proportion of positives in top k%
    SUM(CASE WHEN percentile_bucket <= k_pct THEN label_value ELSE 0 END)::float
        / NULLIF(SUM(CASE WHEN percentile_bucket <= k_pct THEN 1 ELSE 0 END), 0)
        AS precision_at_k,
    -- Recall at k: proportion of all positives captured in top k%
    SUM(CASE WHEN percentile_bucket <= k_pct THEN label_value ELSE 0 END)::float
        / NULLIF(SUM(label_value), 0)
        AS recall_at_k,
    -- Count at k
    SUM(CASE WHEN percentile_bucket <= k_pct THEN 1 ELSE 0 END) AS n_at_k
FROM scored
CROSS JOIN generate_series(1, 100) AS k_pct
GROUP BY k_pct
ORDER BY k_pct;
```

### Interpretation signals to look for:
- **Flattening point**: where precision stops decreasing meaningfully →
  model's discriminative capacity is exhausted
- **Recall plateau**: where recall stops increasing → remaining positives
  are indistinguishable from negatives with current features
- **Crossover point**: where precision drops below base rate →
  model is worse than random beyond this k

---

## 3. Score Distributions

```sql
WITH scored AS (
    SELECT
        p.score,
        p.label_value,
        -- Bin scores into 50 buckets
        width_bucket(p.score, 0, 1, 50) AS score_bin
    FROM results.predictions p
    WHERE p.model_id = {model_id}
      AND p.as_of_date = '{as_of_date}'
      AND p.label_value IS NOT NULL
)
SELECT
    score_bin,
    -- Bin boundaries for plotting
    (score_bin - 1)::float / 50 AS bin_lower,
    score_bin::float / 50 AS bin_upper,
    COUNT(CASE WHEN label_value = 1 THEN 1 END) AS count_positive,
    COUNT(CASE WHEN label_value = 0 THEN 1 END) AS count_negative
FROM scored
GROUP BY score_bin
ORDER BY score_bin;
```

### Interpretation signals:
- **High overlap** between distributions → low separability ceiling,
  no threshold will work well. Action: need better features.
- **Bimodality in either distribution** → subpopulations with distinct behavior.
  Action: investigate what drives the modes, consider separate models.
- **Long tail in negatives toward high scores** → systematic FP subgroup.
  Action: feed into error tree analysis.

---

## 4. Calibration (Reliability Diagram)

```sql
WITH scored AS (
    SELECT
        p.score,
        p.label_value,
        ntile(10) OVER (ORDER BY p.score) AS score_decile
    FROM results.predictions p
    WHERE p.model_id = {model_id}
      AND p.as_of_date = '{as_of_date}'
      AND p.label_value IS NOT NULL
)
SELECT
    score_decile,
    AVG(score) AS mean_predicted_prob,
    AVG(label_value::float) AS observed_positive_rate,
    COUNT(*) AS n_in_decile,
    -- Deviation from perfect calibration
    AVG(score) - AVG(label_value::float) AS calibration_gap
FROM scored
GROUP BY score_decile
ORDER BY score_decile;
```

### Interpretation signals:
- **Points above diagonal**: model is underconfident (predicts lower than reality)
- **Points below diagonal**: model is overconfident
- **Systematic S-curve deviation**: common in tree ensembles, correctable
  with Platt scaling if probabilistic interpretation is needed
- If scores are only used for ranking (most Triage use cases), calibration
  is informational, not actionable

---

## 5. Jaccard Similarity Between Models

```sql
WITH model_a AS (
    SELECT entity_id
    FROM results.predictions
    WHERE model_id = {model_id}
      AND as_of_date = '{as_of_date}'
      AND rank_pct <= {threshold_k}
),
model_b AS (
    SELECT entity_id
    FROM results.predictions
    WHERE model_id = {compare_model_id}
      AND as_of_date = '{as_of_date}'
      AND rank_pct <= {threshold_k}
),
set_ops AS (
    SELECT
        COUNT(DISTINCT a.entity_id) FILTER (WHERE b.entity_id IS NOT NULL) AS intersection_size,
        COUNT(DISTINCT COALESCE(a.entity_id, b.entity_id)) AS union_size,
        COUNT(DISTINCT a.entity_id) AS size_a,
        COUNT(DISTINCT b.entity_id) AS size_b
    FROM model_a a
    FULL OUTER JOIN model_b b ON a.entity_id = b.entity_id
)
SELECT
    intersection_size,
    union_size,
    size_a,
    size_b,
    intersection_size::float / NULLIF(union_size, 0) AS jaccard_index
FROM set_ops;
```

### Jaccard across k values (sliding window)

```sql
WITH predictions_a AS (
    SELECT entity_id, rank_pct
    FROM results.predictions
    WHERE model_id = {model_id} AND as_of_date = '{as_of_date}'
),
predictions_b AS (
    SELECT entity_id, rank_pct
    FROM results.predictions
    WHERE model_id = {compare_model_id} AND as_of_date = '{as_of_date}'
)
SELECT
    k_pct,
    COUNT(DISTINCT a.entity_id) FILTER (WHERE b.entity_id IS NOT NULL)::float
        / NULLIF(COUNT(DISTINCT COALESCE(a.entity_id, b.entity_id)), 0)
        AS jaccard_at_k
FROM generate_series(1, 100) AS k_pct
LEFT JOIN predictions_a a ON a.rank_pct <= k_pct
LEFT JOIN predictions_b b ON b.rank_pct <= k_pct
    AND a.entity_id = b.entity_id
GROUP BY k_pct
ORDER BY k_pct;
```

### Interpretation:
- **Jaccard ~1.0**: models agree on who to prioritize. Choice is
  interchangeable operationally.
- **Jaccard low but metrics similar**: models achieve same aggregate
  performance via different entities. Choice has real operational
  consequences — different people get intervened.
- **Jaccard converges quickly as k grows**: disagreement is only at
  the margin. Models share a core of high-confidence entities.

---

## 6. Error Classification (input to error tree)

```sql
SELECT
    p.entity_id,
    p.score,
    p.label_value,
    p.rank_pct,
    CASE
        WHEN p.rank_pct <= {threshold_k} AND p.label_value = 1 THEN 'TP'
        WHEN p.rank_pct <= {threshold_k} AND p.label_value = 0 THEN 'FP'
        WHEN p.rank_pct >  {threshold_k} AND p.label_value = 1 THEN 'FN'
        WHEN p.rank_pct >  {threshold_k} AND p.label_value = 0 THEN 'TN'
    END AS error_class,
    f.*
FROM results.predictions p
JOIN {features_schema}.{features_table} f
    ON p.entity_id = f.entity_id
    AND f.as_of_date = '{as_of_date}'
WHERE p.model_id = {model_id}
  AND p.as_of_date = '{as_of_date}'
  AND p.label_value IS NOT NULL;
```

> This result feeds into `scripts/error_tree.py`.
> The Python script trains two separate trees:
> 1. FP vs rest → "why does the model over-predict here?"
> 2. FN vs rest → "why does the model miss these?"

---

## 7. Near-Miss Analysis

```sql
WITH scored AS (
    SELECT
        p.entity_id,
        p.score,
        p.label_value,
        p.rank_pct,
        CASE WHEN p.rank_pct <= {threshold_k} THEN 'prioritized'
             WHEN p.rank_pct <= {threshold_k} + 5 THEN 'near_miss'
             ELSE 'population'
        END AS zone
    FROM results.predictions p
    WHERE p.model_id = {model_id}
      AND p.as_of_date = '{as_of_date}'
      AND p.label_value IS NOT NULL
),
zone_stats AS (
    SELECT
        zone,
        AVG(label_value::float) AS base_rate,
        AVG(score) AS mean_score,
        COUNT(*) AS n
    FROM scored
    GROUP BY zone
)
SELECT * FROM zone_stats ORDER BY
    CASE zone WHEN 'prioritized' THEN 1 WHEN 'near_miss' THEN 2 ELSE 3 END;
```

### Feature comparison for near-misses

```sql
-- Same structure as cross-tabs but comparing prioritized vs near_miss
-- (instead of prioritized vs all-non-prioritized)
-- Use the cross-tab template above with the zone CTE as base
```

### Interpretation:
- **Near-miss base rate ≈ prioritized base rate** → threshold is fragile,
  small perturbations change who gets intervened. Consider expanding k.
- **Near-miss base rate ≈ population base rate** → threshold is in a
  good separation zone. Model is confident about the boundary.
- **Near-miss features ≈ prioritized features** → entities just below the
  cut are substantively similar. Consider if operational capacity allows
  expanding.

---

## 8. Prototype Identification

```sql
-- Most "typical" entity in each error class
-- Uses distance to class centroid in score + top-feature space
-- Best done in Python (see scripts/visualizations.py prototype section)
-- SQL provides the data extract:
SELECT
    p.entity_id,
    p.score,
    p.label_value,
    CASE
        WHEN p.rank_pct <= {threshold_k} AND p.label_value = 1 THEN 'TP'
        WHEN p.rank_pct <= {threshold_k} AND p.label_value = 0 THEN 'FP'
        WHEN p.rank_pct >  {threshold_k} AND p.label_value = 1 THEN 'FN'
        WHEN p.rank_pct >  {threshold_k} AND p.label_value = 0 THEN 'TN'
    END AS error_class,
    f.*
FROM results.predictions p
JOIN {features_schema}.{features_table} f
    ON p.entity_id = f.entity_id
    AND f.as_of_date = '{as_of_date}'
WHERE p.model_id = {model_id}
  AND p.as_of_date = '{as_of_date}'
  AND p.label_value IS NOT NULL;
```

---

## 9. Temporal Stability

```sql
-- Performance of a fixed model across multiple as_of_dates
SELECT
    p.as_of_date,
    -- Precision at k
    SUM(CASE WHEN p.rank_pct <= {threshold_k} THEN p.label_value ELSE 0 END)::float
        / NULLIF(SUM(CASE WHEN p.rank_pct <= {threshold_k} THEN 1 ELSE 0 END), 0)
        AS precision_at_k,
    -- Recall at k
    SUM(CASE WHEN p.rank_pct <= {threshold_k} THEN p.label_value ELSE 0 END)::float
        / NULLIF(SUM(p.label_value), 0)
        AS recall_at_k,
    -- Base rate
    AVG(p.label_value::float) AS base_rate,
    COUNT(*) AS cohort_size
FROM results.predictions p
WHERE p.model_id = {model_id}
  AND p.label_value IS NOT NULL
GROUP BY p.as_of_date
ORDER BY p.as_of_date;
```

### Interpretation:
- **Monotonic decline in precision** → concept drift, model is aging
- **Sudden drop at a specific date** → structural break in data or
  labeling process. Investigate what changed.
- **Base rate shift without precision shift** → population drift that
  the model is handling well
- **Base rate stable but precision drops** → concept drift, features
  are losing predictive power
