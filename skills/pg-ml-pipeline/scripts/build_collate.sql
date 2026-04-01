-- pg-ml-pipeline: Build the collate table
-- Pre-aggregates events into building blocks for feature computation.
--
-- CRITICAL: All temporal filters use knowledge_date < as_of_date.
-- This ensures features only use information that was actually available
-- at prediction time.
--
-- Run after:
--   1. ontology.events is populated (with knowledge_date)
--   2. ml.split_definitions is populated (as-of dates exist)
--
-- For large datasets, run build_collate_chunked.py instead to process
-- one as-of date at a time.

begin;

-- Clear existing collate data (full rebuild)
truncate ml.collate;

-- Get distinct event types for reference
-- select distinct event_type from ontology.events where event_type != 'state_change';

-- ============================================================
-- Populate collate: one row per (entity, as_of_date, event_type)
-- ============================================================
-- This is the expensive step: it scans the full events table once.
-- After this, all feature groups read from ml.collate (fast).

insert into ml.collate (
    entity_id, as_of_date, event_type,
    count_all, count_30d, count_90d, count_180d, count_1y,
    last_occurred, first_occurred, days_since_last,
    last_location
)
select
    c.entity_id,
    s.as_of_date,
    ev.event_type,

    -- Count aggregates (all use knowledge_date < as_of_date)
    count(*) as count_all,

    count(*) filter (
        where ev.knowledge_date >= s.as_of_date - interval '30 days'
    ) as count_30d,

    count(*) filter (
        where ev.knowledge_date >= s.as_of_date - interval '90 days'
    ) as count_90d,

    count(*) filter (
        where ev.knowledge_date >= s.as_of_date - interval '180 days'
    ) as count_180d,

    count(*) filter (
        where ev.knowledge_date >= s.as_of_date - interval '1 year'
    ) as count_1y,

    -- Temporal aggregates
    max(ev.occurred_at) as last_occurred,
    min(ev.occurred_at) as first_occurred,
    extract(epoch from s.as_of_date - max(ev.occurred_at)) / 86400.0
        as days_since_last,

    -- Last known location
    (array_agg(ev.location order by ev.knowledge_date desc)
        filter (where ev.location is not null))[1] as last_location

from
    -- Cohort: all entities eligible at each as-of date
    -- Replace this subquery with your actual cohort definition
    (select distinct entity_id from ontology.entities) c
cross join
    (select distinct as_of_date from ml.split_definitions) s
inner join
    ontology.events ev
    on ev.entity_id = c.entity_id
    and ev.knowledge_date < s.as_of_date           -- TEMPORAL BOUNDARY: knowledge_date
    and ev.event_type != 'state_change'             -- state changes handled separately
group by
    c.entity_id, s.as_of_date, ev.event_type;

-- ============================================================
-- Add numeric attribute aggregates
-- ============================================================
-- If your events have numeric attributes in JSONB that you want to
-- aggregate (e.g., weight_kg, amount, risk_score), add them here.
--
-- This is project-specific. Uncomment and adapt:

/*
-- Example: aggregate weight_kg from arrival events
update ml.collate col
set
    sum_amount_30d = sub.sum_30d,
    sum_amount_90d = sub.sum_90d,
    avg_amount_90d = sub.avg_90d,
    max_amount_90d = sub.max_90d,
    min_amount_90d = sub.min_90d
from (
    select
        ev.entity_id,
        s.as_of_date,
        ev.event_type,
        sum((ev.attributes->>'weight_kg')::numeric)
            filter (where ev.knowledge_date >= s.as_of_date - interval '30 days')
            as sum_30d,
        sum((ev.attributes->>'weight_kg')::numeric)
            filter (where ev.knowledge_date >= s.as_of_date - interval '90 days')
            as sum_90d,
        avg((ev.attributes->>'weight_kg')::numeric)
            filter (where ev.knowledge_date >= s.as_of_date - interval '90 days')
            as avg_90d,
        max((ev.attributes->>'weight_kg')::numeric)
            filter (where ev.knowledge_date >= s.as_of_date - interval '90 days')
            as max_90d,
        min((ev.attributes->>'weight_kg')::numeric)
            filter (where ev.knowledge_date >= s.as_of_date - interval '90 days')
            as min_90d
    from ontology.events ev
    cross join (select distinct as_of_date from ml.split_definitions) s
    where ev.knowledge_date < s.as_of_date
      and ev.event_type = 'arrival'
    group by ev.entity_id, s.as_of_date, ev.event_type
) sub
where col.entity_id = sub.entity_id
  and col.as_of_date = sub.as_of_date
  and col.event_type = sub.event_type;
*/

-- ============================================================
-- Verify collate table
-- ============================================================

-- Row count per as-of date (should be ~ n_entities × n_event_types)
-- select as_of_date, count(*), count(distinct entity_id), count(distinct event_type)
-- from ml.collate group by as_of_date order by as_of_date;

-- Spot check: verify no future events leaked
-- This should return 0 rows:
-- select * from ml.collate c
-- join ontology.events ev on c.entity_id = ev.entity_id
--   and ev.event_type = c.event_type
--   and ev.knowledge_date >= c.as_of_date
-- limit 10;

analyze ml.collate;

commit;
