-- Invariant 1: the conserved quantity must be identical before and after a
-- merge pass. Counts of master entities will move — that is the point of the
-- pass. The mass attached to those entities must not.
--
-- Wire this as a pipeline gate that FAILS the run, not as a notebook cell. It
-- costs seconds and it catches the entire class of errors where a merge drops
-- or double-counts an entity's history — the class that silently corrupts every
-- number downstream and that no aggregate test will notice, because the
-- aggregate is exactly what changed.
--
-- Replace the placeholders for your domain:
--   {{fact_table}}        the transaction/event table carrying the mass
--   {{amount}}            the conserved column (money, tonnes, count...)
--   {{record_fk}}         its FK to clean.records
--   {{entity_type}}       the type being resolved this pass
--
-- Usage:
--   psql -v ON_ERROR_STOP=1 -f conservation_check.sql
-- Connection comes from PG* / DATABASE_URL loaded by direnv. Never hardcode it.

\set ON_ERROR_STOP on

-- ---------------------------------------------------------------------------
-- 1. Snapshot BEFORE the merge pass runs.
-- ---------------------------------------------------------------------------
create schema if not exists validation;

create table if not exists validation.conservation_snapshot (
    taken_at      timestamptz not null default now(),
    stage         text        not null,          -- 'before' | 'after'
    entity_type   text        not null,
    n_records     bigint      not null,
    n_masters     bigint      not null,
    total_amount  numeric     not null
);

insert into validation.conservation_snapshot (stage, entity_type, n_records, n_masters, total_amount)
select
    'before',
    '{{entity_type}}',
    count(distinct r.id),
    count(distinct m.master_id),
    coalesce(sum(f.{{amount}}), 0)
from clean.records r
left join lineage.entity_memberships m
       on m.record_id = r.id
      and m.valid_to is null
left join {{fact_table}} f
       on f.{{record_fk}} = r.id
where r.entity_type = '{{entity_type}}';

-- ---------------------------------------------------------------------------
-- 2. ... the merge pass runs here ...
-- 3. Snapshot AFTER, then assert.
-- ---------------------------------------------------------------------------

with before as (
    select * from validation.conservation_snapshot
     where stage = 'before' and entity_type = '{{entity_type}}'
     order by taken_at desc limit 1
),
after as (
    select * from validation.conservation_snapshot
     where stage = 'after' and entity_type = '{{entity_type}}'
     order by taken_at desc limit 1
)
select
    b.total_amount                         as amount_before,
    a.total_amount                         as amount_after,
    a.total_amount - b.total_amount        as delta,
    b.n_masters                            as masters_before,
    a.n_masters                            as masters_after,
    -- The pass is expected to reduce master count and leave mass untouched.
    -- A tolerance of zero is correct for integers and for money stored as
    -- numeric; use a small epsilon only if the column is a float, and say so.
    case
        when a.total_amount = b.total_amount then 'PASS'
        else 'FAIL — resolution moved the conserved quantity'
    end                                    as verdict
from before b, after a;

-- ---------------------------------------------------------------------------
-- 4. Fail the run. A gate that only prints is not a gate.
-- ---------------------------------------------------------------------------
do $$
declare
    v_before numeric;
    v_after  numeric;
begin
    select total_amount into v_before
      from validation.conservation_snapshot
     where stage = 'before' and entity_type = '{{entity_type}}'
     order by taken_at desc limit 1;

    select total_amount into v_after
      from validation.conservation_snapshot
     where stage = 'after' and entity_type = '{{entity_type}}'
     order by taken_at desc limit 1;

    if v_before is null or v_after is null then
        raise exception
            'Conservation check has no % snapshot for entity type %. The gate '
            'did not run — treat this as a failure, not as a pass.',
            case when v_before is null then 'before' else 'after' end,
            '{{entity_type}}';
    end if;

    if v_after <> v_before then
        raise exception
            'Conservation violated for %: % before, % after (delta %). A '
            'resolution that moves the conserved quantity is wrong even when '
            'the entity counts look better.',
            '{{entity_type}}', v_before, v_after, v_after - v_before;
    end if;
end $$;

-- ---------------------------------------------------------------------------
-- 5. Companion check for the published/derived store.
--    The headline figure gets checked twice: equal to the source of truth, and
--    above a hard floor. It is the number the partner reads first.
-- ---------------------------------------------------------------------------
-- select
--     (select sum({{amount}}) from {{fact_table}})            as source_of_truth,
--     (select sum(amount) from graph_export.donations)        as derived_store,
--     {{hard_floor}}                                          as floor;
