# EDA SQL templates (ontology-aware, temporal)

Parameterized queries for the report spine. Source data is unchanged
(`ontology.entities` / `ontology.events`, or the project's `clean.*`
equivalents). Cohort + labels come from triage-pg's `triage.*` schema:

- `triage.cohorts(cohort_hash, entity_id, as_of_date)` — cohort membership.
- `triage.labels(label_hash, entity_id, as_of_date, label_timespan, outcome,
  duration, event_observed, …)` — the realized target is `outcome` (0/1 for
  classification, continuous for regression); `label_timespan` is the label
  window as an `interval` (there is no free-string `label` / `label_window`
  column). The as-of dates are the distinct `as_of_date` values in these tables
  (triage-pg has no separate `as_of_dates` table).

All queries assume an entity key `entity_id` and an event timestamp
`occurred_at`. Keep the skill substrate-agnostic: any project whose cohort/label
tables share the `(entity_id, as_of_date)` grain works — swap the schema names.

Each query returns a tidy frame to plot with matplotlib. Period grain is a
parameter — `{grain}` ∈ `month | quarter | year`; pick the one that has enough
events per bucket to be non-noisy. Where a query needs the label window, pass it
as `{label_timespan}` (an interval literal, e.g. `3 months`).

---

## 1. Entities over time

```sql
-- 1a. Active entities per period
SELECT date_trunc('{grain}', occurred_at) AS period,
       count(DISTINCT entity_id)          AS active_entities
FROM ontology.events
GROUP BY 1 ORDER BY 1;
```

```sql
-- 1b. Entity-type / category mix per period (share)
SELECT date_trunc('{grain}', e.occurred_at) AS period,
       n.entity_category,
       count(DISTINCT e.entity_id) AS n,
       round(100.0 * count(DISTINCT e.entity_id)
             / sum(count(DISTINCT e.entity_id))
                 OVER (PARTITION BY date_trunc('{grain}', e.occurred_at)), 1) AS pct
FROM ontology.events e
JOIN ontology.entities n USING (entity_id)
GROUP BY 1, 2 ORDER BY 1, 2;
```

```sql
-- 1c. Typical-entity behavior per period (events per active entity)
SELECT date_trunc('{grain}', occurred_at) AS period,
       count(*)::numeric / NULLIF(count(DISTINCT entity_id), 0) AS events_per_entity
FROM ontology.events
GROUP BY 1 ORDER BY 1;
```

---

## 2. Events over time

```sql
-- 2a. Volume per event type per period
SELECT date_trunc('{grain}', occurred_at) AS period,
       event_type,
       count(*) AS n
FROM ontology.events
GROUP BY 1, 2 ORDER BY 1, 2;
```

```sql
-- 2b. Event-type mix per period (share) — watch for label-definition drift
SELECT date_trunc('{grain}', occurred_at) AS period,
       event_type,
       round(100.0 * count(*)
             / sum(count(*)) OVER (PARTITION BY date_trunc('{grain}', occurred_at)), 1) AS pct
FROM ontology.events
GROUP BY 1, 2 ORDER BY 1, 2;
```

---

## 3. Outcome over time

Outcome = realized result of an action already taken. Compute the rate among
**actioned** entities only (denominator = actions taken, not the cohort).

```sql
-- e.g. action = inspection (an event), result of interest = 'found_violation'
SELECT date_trunc('{grain}', occurred_at) AS period,
       count(*) FILTER (WHERE outcome = 'found_violation') AS positive,
       count(*)                                            AS actions,
       round(100.0 * count(*) FILTER (WHERE outcome = 'found_violation')
             / NULLIF(count(*), 0), 2)                     AS outcome_rate_pct
FROM ontology.events
WHERE event_type = 'inspection'      -- the action event type
GROUP BY 1 ORDER BY 1;
```

---

## 4. Label over time (with maturity flag)

Label = forward-looking target over `triage.labels(entity_id, as_of_date,
label_timespan, outcome, …)`. The realized target is `outcome`; the window is the
`label_timespan` interval. Flag immature dates so they can be shaded/dropped.

```sql
-- {max_event_date} = max(occurred_at) in the data; {label_timespan} e.g. '3 months'.
-- Filter to one label definition when several coexist (label_timespan pins the window;
-- if multiple label_hash values share it, add AND l.label_hash = '{label_hash}').
SELECT l.as_of_date,
       count(*)                                   AS cohort_n,
       avg((l.outcome = 1)::int)::numeric         AS base_rate,   -- = §5 base rate
       count(*) FILTER (WHERE l.outcome IS NULL)  AS null_labels,
       -- immature: the label window has not fully elapsed yet
       (l.as_of_date + l.label_timespan > DATE '{max_event_date}') AS immature
FROM triage.labels l
WHERE l.label_timespan = INTERVAL '{label_timespan}'
GROUP BY l.as_of_date
ORDER BY l.as_of_date;
```

For a continuous (`regression` / `regression_ranking`) target, `outcome` is not
0/1 — replace `avg((l.outcome = 1)::int)` with `avg(l.outcome)` to chart the mean
target over time instead of a base rate.

Plot the base-rate series; **shade/drop rows where `immature` is true** (right
edge). To overlay outcome vs label (§3 vs §4), align both on the period axis and
plot two lines — expect, and explain, a gap.

---

## 5. Baselines over time

The base-rate series is column `base_rate` from §4 (the Prior baseline: predict
the base rate for everyone). Add the **Common-Sense** baseline from the
formalization — here, "rank by most recent prior outcome" scored at the cohort's
operational top-`k%`:

```sql
-- Common-sense baseline: precision@k of "rank by last outcome" per as_of_date.
-- Replace the score expression with the formalization's actual common-sense rule.
WITH scored AS (
    SELECT l.as_of_date, l.entity_id, l.outcome,
           -- naive score: 1 if the entity's last action before as_of_date was positive
           COALESCE((
               SELECT (e.outcome = 'found_violation')::int
               FROM ontology.events e
               WHERE e.entity_id = l.entity_id
                 AND e.event_type = 'inspection'
                 AND e.occurred_at < l.as_of_date
               ORDER BY e.occurred_at DESC LIMIT 1
           ), 0) AS naive_score,
           ntile(100) OVER (PARTITION BY l.as_of_date
                            ORDER BY /* same naive ordering */ random()) AS rank_pct
    FROM triage.labels l
    WHERE l.label_timespan = INTERVAL '{label_timespan}'
)
SELECT as_of_date,
       avg(outcome::numeric) AS prior_base_rate,
       avg(outcome::numeric) FILTER (WHERE naive_score = 1) AS commonsense_precision
FROM scored
GROUP BY as_of_date
ORDER BY as_of_date;
```

(The `rank_pct` window is a stub — substitute the formalization's exact
common-sense ordering; the point is to draw the **bar the model must clear**,
per period, on the same axes as the base rate.)

---

## 6. Support EDA (mostly Python)

```sql
-- 6a. Missingness per column of the feature/attribute table
SELECT 'col_x' AS column, round(100.0 * count(*) FILTER (WHERE col_x IS NULL) / count(*), 1) AS pct_null
FROM features.entity_attributes
UNION ALL
SELECT 'col_y', round(100.0 * count(*) FILTER (WHERE col_y IS NULL) / count(*), 1)
FROM features.entity_attributes;
-- In practice generate this dynamically from information_schema.columns.
```

Distributions and the clustered correlation heatmap are computed in Python
(pandas `.describe()`, matplotlib hist/violin, `df.corr()` + a clustermap). A
feature whose correlation with the label is near ±1 is a **leakage** suspect —
investigate before treating it as signal.
