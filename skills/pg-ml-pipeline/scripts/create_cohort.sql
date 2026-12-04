-- pg-ml-pipeline: worked cohort example (activity-window pattern)
--
-- This is a TEMPLATE for the SQL you drop into the `cohort_config.query:`
-- field of experiment.yaml — it is NOT executed as a pipeline step, and it
-- creates nothing. triage-pg owns materialization: `triage run` executes this
-- query once per as_of_date (substituting the {as_of_date} placeholder) and
-- writes the results to triage.cohorts.
--
-- Pattern: "active containers" — arrived at or before the as-of date and not
-- yet departed. Adapt entity_type / event_type / the two EXISTS conditions to
-- the project's ontology. The query must return the eligible entity_id set;
-- one column, no duplicates.
--
-- Temporal discipline: eligibility here keys on occurred_at because the
-- arrival/departure events themselves determine presence and have no
-- reporting delay. When eligibility depends on *recorded knowledge* (e.g.
-- "has an open case on file"), filter on knowledge_date instead — see
-- references/states_knowledge_date.md.

select e.entity_id
from ontology.entities as e
where e.entity_type = 'container'
  and exists (
    select 1
    from ontology.events as ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'arrival'
      and ev.occurred_at <= '{as_of_date}'
  )
  and not exists (
    select 1
    from ontology.events as ev
    where ev.entity_id = e.entity_id
      and ev.event_type = 'departure'
      and ev.occurred_at <= '{as_of_date}'
  );
