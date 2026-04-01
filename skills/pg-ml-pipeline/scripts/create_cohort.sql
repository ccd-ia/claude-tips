-- pg-ml-pipeline: Cohort infrastructure
-- Creates cohort definition storage and materialization function.
-- Run after setup_ml_schemas.sql.

begin;

\echo 'Creating cohort infrastructure...'

-- ============================================================
-- Cohort Definitions Table
-- ============================================================

create table if not exists ml.cohort_definitions (
    cohort_id       serial primary key,
    cohort_name     text not null unique,
    description     text,
    cohort_query    text not null,
    created_at      timestamptz not null default now(),
    is_active       boolean not null default true
);

comment on table ml.cohort_definitions is
    'Registered cohort definitions. Each contains a parameterized SQL query '
    'with {as_of_date} placeholder. The materialization function iterates '
    'over temporal splits and fills ml.cohort.';

-- ============================================================
-- Cohort Materialized Table
-- ============================================================

create table if not exists ml.cohort (
    entity_id       uuid not null references ontology.entities(entity_id),
    as_of_date      timestamptz not null,
    entity_type     text not null,
    attributes      jsonb not null default '{}'::jsonb,
    cohort_id       integer references ml.cohort_definitions(cohort_id),
    primary key (entity_id, as_of_date)
);

comment on table ml.cohort is
    'Materialized cohort: entities eligible for prediction at each as-of date. '
    'Populated by ml.materialize_cohort().';

create index if not exists idx_cohort_date on ml.cohort(as_of_date);
create index if not exists idx_cohort_type on ml.cohort(entity_type);

-- ============================================================
-- Materialization Function
-- ============================================================

create or replace function ml.materialize_cohort(
    p_cohort_name text default null
)
returns table(as_of_date timestamptz, cohort_size bigint)
language plpgsql as $$
declare
    v_cohort record;
    v_split record;
    v_query text;
    v_count bigint;
    v_total bigint := 0;
begin
    -- Get the active cohort definition
    if p_cohort_name is not null then
        select * into v_cohort
        from ml.cohort_definitions
        where cohort_name = p_cohort_name and is_active;
    else
        select * into v_cohort
        from ml.cohort_definitions
        where is_active
        order by created_at desc
        limit 1;
    end if;

    if not found then
        raise exception 'No active cohort definition found';
    end if;

    -- Clear existing cohort data for this definition
    delete from ml.cohort where cohort_id = v_cohort.cohort_id;

    -- Iterate over temporal splits and materialize
    for v_split in select ts.as_of_date from ml.temporal_splits ts order by ts.as_of_date
    loop
        v_query := replace(v_cohort.cohort_query, '{as_of_date}',
                           v_split.as_of_date::text);

        execute format(
            'insert into ml.cohort (entity_id, as_of_date, entity_type, attributes, cohort_id)
             select q.entity_id, q.as_of_date, e.entity_type, e.attributes, %s
             from (%s) q
             join ontology.entities e using (entity_id)',
            v_cohort.cohort_id,
            v_query
        );

        get diagnostics v_count = row_count;
        v_total := v_total + v_count;

        as_of_date := v_split.as_of_date;
        cohort_size := v_count;
        return next;
    end loop;

    raise notice 'Cohort "%" materialized: % total rows across % splits',
        v_cohort.cohort_name, v_total,
        (select count(*) from ml.temporal_splits);
end;
$$;

comment on function ml.materialize_cohort(text) is
    'Materialize a cohort by running its definition query at each temporal split. '
    'Returns per-split cohort sizes for validation.';

-- ============================================================
-- Example cohort definitions (uncomment and adapt)
-- ============================================================

-- -- Active containers (arrived but not departed)
-- insert into ml.cohort_definitions (cohort_name, description, cohort_query)
-- values (
--     'active_containers',
--     'Containers that arrived at or before as-of date and have not departed',
--     $cohort$
--     select e.entity_id, '{as_of_date}'::timestamptz as as_of_date
--     from ontology.entities e
--     where e.entity_type = 'container'
--     and exists (
--         select 1 from ontology.events ev
--         where ev.entity_id = e.entity_id
--           and ev.event_type = 'arrival'
--           and ev.occurred_at <= '{as_of_date}'
--     )
--     and not exists (
--         select 1 from ontology.events ev
--         where ev.entity_id = e.entity_id
--           and ev.event_type = 'departure'
--           and ev.occurred_at <= '{as_of_date}'
--     )
--     $cohort$
-- );

\echo 'Cohort infrastructure created.'

commit;
