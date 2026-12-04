> **triage-pg now owns this step** (temporal_config). Kept for methodology background.

# Temporal Cross-Validation Reference

## Why Not Random Splits?

Random train/test splits leak future information into training data. If
the training set contains events from 2024 and the test set contains
events from 2023, the model has seen the future. In any domain where
data arrives over time, random splits produce overoptimistic metrics
that do not reflect real deployment performance.

Temporal cross-validation enforces a strict ordering: training data
always comes before validation data. This simulates how the model will
be used in production — trained on the past, predicting the future.

## Core Concepts

### As-of date

The moment in time when the prediction is made. Everything the model
knows must come from before this date. Everything it predicts must happen
after this date.

### Training window

How much historical data the model can use for features and training.
Configured as `training_histories` — you can test multiple histories
(e.g., "2 years", "5 years", "all") to find the right balance between
recency and data volume.

### Label window

How far into the future we observe the outcome. The label is computed
from events where `occurred_at > as_of_date AND occurred_at <= as_of_date + label_timespan`.

### Test duration

How long the validation period lasts. During this period, the model is
evaluated on entities in the cohort at each as-of date.

### Update frequency

How often we retrain and produce a new set of predictions. This
determines the spacing between as-of dates.

## Temporal Split Diagram

```
                training window         label     test duration
              |<----------------->|<----------->|<----------->|
  ────────────[train_start]──[as_of_date]──────[test_end]─────

  Split 1:    |====TRAIN====|  L  |===TEST===|
  Split 2:         |====TRAIN====|  L  |===TEST===|
  Split 3:              |====TRAIN====|  L  |===TEST===|
                                ↑
                         update_frequency
                         (spacing between splits)
```

Each split produces:
- **Training set**: cohort members at as-of dates within the training window
- **Validation set**: cohort members at as-of dates within the test duration
- The label window `L` separates training from validation to prevent leakage

## Configuration Parameters

| Parameter | Description | Example |
|---|---|---|
| `first_as_of_date` | Earliest as-of date to consider | 2020-01-01 |
| `last_as_of_date` | Latest as-of date | 2024-06-01 |
| `model_update_frequency` | Time between consecutive as-of dates | 3 months |
| `training_histories` | How far back to look for training data | [2 years, 5 years, all] |
| `label_timespan` | How far forward to observe outcome | 7 days |
| `test_duration` | How long to evaluate after each as-of date | 3 months |

## generate_temporal_splits.py

The script populates two tables:

### ml.temporal_splits

One row per as-of date. Used in cross joins to build the cohort.

```sql
select * from ml.temporal_splits order by as_of_date;
-- as_of_date
-- 2020-01-01
-- 2020-04-01
-- 2020-07-01
-- ...
```

### ml.split_definitions

Detailed metadata per split, including train/validate boundaries.

```sql
select split_name, as_of_date, split_role,
       train_start, train_end, test_start, test_end,
       training_history
from ml.split_definitions
order by split_name, split_role;
```

## Multiple Training Histories

Testing with different history lengths helps answer: does more data help,
or does older data hurt? For rapidly evolving domains (fraud, social media),
shorter histories may outperform. For slow-moving domains (infrastructure,
demographics), longer histories win.

```yaml
training_histories:
  - "2 years"   # recent patterns only
  - "5 years"   # moderate history
  - "all"        # everything available
```

Each history length creates a separate model group in `triage.model_groups`,
enabling direct comparison of performance across history lengths.

## Common Mistakes

### Overlapping label windows with training data

If `label_timespan > update_frequency`, labels from one as-of date's
training set can extend into the next as-of date's feature window. The
split generator handles this by ensuring a gap of at least `label_timespan`
between the last training as-of date and the first validation as-of date.

### Too-short training history

If the training window is shorter than the label window, some training
examples won't have complete labels (right-censoring). Ensure
`training_history >> label_timespan`.

### Too-infrequent updates

If `update_frequency` is much longer than `label_timespan`, you waste
labeled data between splits. A good rule of thumb:
`update_frequency ≈ label_timespan` to `3 × label_timespan`.

### Too few splits

Fewer than 3-4 temporal splits makes it impossible to assess model
stability over time. Prefer more splits with shorter test durations
over fewer splits with long test durations.

## Validation

After generating splits:

```sql
-- Number of splits
select count(distinct split_name) from ml.split_definitions;

-- Check no train/test overlap within a split
select sd.*
from ml.split_definitions sd
where split_role = 'train'
  and exists (
    select 1 from ml.split_definitions v
    where v.split_name = sd.split_name
      and v.split_role = 'validate'
      and v.as_of_date <= sd.as_of_date
  );
-- Should return 0 rows

-- Cohort size stability across splits
select s.as_of_date, count(distinct c.entity_id) as cohort_size
from ml.temporal_splits s
join ml.cohort c using (as_of_date)
group by s.as_of_date
order by s.as_of_date;
```
