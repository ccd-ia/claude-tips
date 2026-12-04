> **triage-pg now owns this step** (featurizer feature_config). Kept for methodology background.

# Feature Patterns Reference

All features are computed from the **collate table** (`ml.collate`), which
pre-aggregates events using `knowledge_date < as_of_date`. This two-tier
design means individual feature queries are fast — the expensive event scan
happened once during the collate build step.

Read `references/states_knowledge_date.md` for the full explanation of why
`knowledge_date` matters and how the states materialized views work.

## The Two-Tier Pattern

```
Tier 1: Build collate (one expensive pass over ontology.events)
    ontology.events  →  ml.collate
    Filter: knowledge_date < as_of_date  (NOT occurred_at)

Tier 2: Compute features (fast reads from pre-aggregated data)
    ml.collate                              →  count, rate, trend features
    ontology.entity_attribute_history       →  entity attribute features
    Both use knowledge_date filtering.
```

## 1. Count Features (from collate)

The collate table already has counts pre-computed for standard intervals.

```sql
-- Count features: direct read from collate, no computation needed
select
    c.entity_id, c.as_of_date,
    coalesce(col.count_30d, 0) as arrival_count_30d,
    coalesce(col.count_90d, 0) as arrival_count_90d,
    coalesce(col.count_180d, 0) as arrival_count_180d,
    coalesce(col.count_1y, 0) as arrival_count_1y,
    coalesce(col.count_all, 0) as arrival_count_all
from ml.cohort c
left join ml.collate col
    on c.entity_id = col.entity_id
    and c.as_of_date = col.as_of_date
    and col.event_type = 'arrival';
```

## 2. Rate / Proportion Features (from collate)

```sql
select
    c.entity_id, c.as_of_date,
    coalesce(insp.count_90d, 0)::numeric
        / nullif(total.count_90d, 0) as inspection_rate_90d,
    coalesce(viol.count_90d, 0)::numeric
        / nullif(total.count_90d, 0) as violation_rate_90d
from ml.cohort c
left join ml.collate total
    on c.entity_id = total.entity_id and c.as_of_date = total.as_of_date
    and total.event_type = 'all_events'
left join ml.collate insp
    on c.entity_id = insp.entity_id and c.as_of_date = insp.as_of_date
    and insp.event_type = 'inspection'
left join ml.collate viol
    on c.entity_id = viol.entity_id and c.as_of_date = viol.as_of_date
    and viol.event_type = 'violation';
```

## 3. Recency Features (from collate)

```sql
select
    c.entity_id, c.as_of_date,
    coalesce(insp.days_since_last, -1) as days_since_inspection,
    coalesce(viol.days_since_last, -1) as days_since_violation,
    least(
        coalesce(insp.days_since_last, 999999),
        coalesce(viol.days_since_last, 999999)
    ) as days_since_any_event
from ml.cohort c
left join ml.collate insp
    on c.entity_id = insp.entity_id and c.as_of_date = insp.as_of_date
    and insp.event_type = 'inspection'
left join ml.collate viol
    on c.entity_id = viol.entity_id and c.as_of_date = viol.as_of_date
    and viol.event_type = 'violation';
```

## 4. Trend Features (from collate)

```sql
select
    c.entity_id, c.as_of_date,
    -- Recent 30 days vs previous 150 days (normalized)
    (coalesce(col.count_30d, 0)::numeric / 30.0)
    / nullif(
        (coalesce(col.count_180d, 0) - coalesce(col.count_30d, 0))::numeric / 150.0,
    0) as event_trend_30d_vs_180d,
    -- Recent 90 days vs previous 275 days
    (coalesce(col.count_90d, 0)::numeric / 90.0)
    / nullif(
        (coalesce(col.count_1y, 0) - coalesce(col.count_90d, 0))::numeric / 275.0,
    0) as event_trend_90d_vs_1y
from ml.cohort c
left join ml.collate col
    on c.entity_id = col.entity_id and c.as_of_date = col.as_of_date
    and col.event_type = 'arrival';
```

## 5. Duration / Time-Between Features (requires events scan)

These cannot be pre-computed in the collate table because they need
individual event timestamps. Filter on `knowledge_date`.

```sql
with event_gaps as (
    select
        ev.entity_id,
        ev.occurred_at,
        ev.occurred_at - lag(ev.occurred_at)
            over (partition by ev.entity_id order by ev.occurred_at)
            as gap
    from ontology.events ev
    where ev.knowledge_date < (select max(as_of_date) from ml.temporal_splits)
      and ev.event_type != 'state_change'
)
select
    c.entity_id, c.as_of_date,
    avg(extract(epoch from g.gap) / 86400.0) as avg_days_between_events,
    min(extract(epoch from g.gap) / 86400.0) as min_days_between_events,
    max(extract(epoch from g.gap) / 86400.0) as max_days_between_events,
    stddev(extract(epoch from g.gap) / 86400.0) as std_days_between_events
from ml.cohort c
left join event_gaps g
    on c.entity_id = g.entity_id
    and g.occurred_at < c.as_of_date
group by c.entity_id, c.as_of_date;
```

## 6. Aggregation Over JSONB Attributes (from collate or events)

If numeric JSONB attributes were pre-aggregated into the collate table
(sum_amount, avg_amount, etc.), use those. Otherwise, scan events with
`knowledge_date` filtering.

```sql
-- From collate (if pre-aggregated)
select
    c.entity_id, c.as_of_date,
    coalesce(col.avg_amount_90d, 0) as avg_weight_90d,
    coalesce(col.max_amount_90d, 0) as max_weight_90d
from ml.cohort c
left join ml.collate col
    on c.entity_id = col.entity_id and c.as_of_date = col.as_of_date
    and col.event_type = 'arrival';

-- From events directly (if not in collate)
select
    c.entity_id, c.as_of_date,
    avg((ev.attributes->>'risk_score')::numeric) as avg_risk_score_90d
from ml.cohort c
left join ontology.events ev
    on ev.entity_id = c.entity_id
    and ev.knowledge_date < c.as_of_date              -- KNOWLEDGE DATE
    and ev.knowledge_date >= c.as_of_date - interval '90 days'
    and ev.event_type = 'inspection'
group by c.entity_id, c.as_of_date;
```

## 7. Spatial Features (from collate + PostGIS)

```sql
select
    c.entity_id, c.as_of_date,
    -- Distance from last known location to nearest port
    (select min(ST_Distance(col.last_location::geography, p.geom::geography))
     from ref.ports p
    ) as dist_to_nearest_port_m,
    -- Nearby events by OTHER entities in last 30 days
    (select count(*)
     from ml.collate col2
     where col2.entity_id != c.entity_id
       and col2.as_of_date = c.as_of_date
       and col2.last_location is not null
       and ST_DWithin(col.last_location::geography, col2.last_location::geography, 5000)
    ) as nearby_entities_5km
from ml.cohort c
left join ml.collate col
    on c.entity_id = col.entity_id and c.as_of_date = col.as_of_date
    and col.event_type = 'arrival';
```

## 8. Entity Attribute Features (from states view — point-in-time)

**CRITICAL**: entity attributes must use the states materialized view with
`knowledge_date` filtering, not the current `entities.attributes`. Using
current attributes leaks future information.

```sql
-- CORRECT: point-in-time attribute via states view
select
    c.entity_id, c.as_of_date,
    district.attribute_value as district,
    risk.attribute_value as risk_level
from ml.cohort c
left join ontology.entity_attribute_history district
    on c.entity_id = district.entity_id
    and district.attribute_name = 'district'
    and district.knowledge_date <= c.as_of_date
    and (district.knowledge_valid_to is null
         or district.knowledge_valid_to > c.as_of_date)
left join ontology.entity_attribute_history risk
    on c.entity_id = risk.entity_id
    and risk.attribute_name = 'risk_level'
    and risk.knowledge_date <= c.as_of_date
    and (risk.knowledge_valid_to is null
         or risk.knowledge_valid_to > c.as_of_date);

-- WRONG: using current entity attributes
-- select e.attributes->>'district' as district  -- FUTURE LEAKAGE
-- from ontology.entities e;
```

## 9. Network / Graph Features (from collate)

```sql
-- How many other entities with same origin_port had violations recently?
-- Uses collate table for the peer count (fast), and states view for
-- the attribute lookup (point-in-time correct)
select
    c.entity_id, c.as_of_date,
    (select count(distinct col2.entity_id)
     from ml.collate col2
     join ontology.entity_attribute_history ah2
         on col2.entity_id = ah2.entity_id
         and ah2.attribute_name = 'origin_port'
         and ah2.knowledge_date <= c.as_of_date
         and (ah2.knowledge_valid_to is null or ah2.knowledge_valid_to > c.as_of_date)
     where col2.event_type = 'violation'
       and col2.as_of_date = c.as_of_date
       and col2.count_90d > 0
       and col2.entity_id != c.entity_id
       and ah2.attribute_value = my_port.attribute_value
    ) as peer_violations_90d
from ml.cohort c
left join ontology.entity_attribute_history my_port
    on c.entity_id = my_port.entity_id
    and my_port.attribute_name = 'origin_port'
    and my_port.knowledge_date <= c.as_of_date
    and (my_port.knowledge_valid_to is null or my_port.knowledge_valid_to > c.as_of_date);
```

## Imputation Strategies

| Strategy | When to use | SQL |
|---|---|---|
| `zero_noflag` | Counts, rates (absence = zero) | `coalesce(value, 0)` |
| `zero_flag` | When zero vs missing is meaningful | `coalesce(value, 0)` + `is_missing` column |
| `mean` | Continuous features (recency, duration) | `coalesce(value, avg(value) over ())` |
| `median` | Skewed continuous features | `coalesce(value, percentile_cont(0.5) within group (order by value) over ())` |

Imputation happens at feature matrix assembly time, not at feature definition time.
