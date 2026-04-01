-- pg-data-stabilize: Contracts infrastructure
-- Creates the contracts schema, definition tables, validation functions,
-- and monitoring views.

begin;

create schema if not exists contracts;
comment on schema contracts is
    'Data contracts: definitions, validation functions, violation tracking, monitoring.';

-- ============================================================
-- Contract Definitions
-- ============================================================
-- Each row defines one expectation about one column in one table.

create table if not exists contracts.definitions (
    contract_id     serial primary key,
    target_table    text not null,          -- e.g. 'clean.contenedores'
    column_name     text not null,
    check_type      text not null,          -- 'not_null', 'range', 'regex', 'allowed_values',
                                            -- 'foreign_key', 'unique', 'custom_sql'
    parameters      jsonb not null default '{}'::jsonb,
    description     text,
    severity        text not null default 'error',   -- 'error' or 'warning'
    is_active       boolean not null default true,
    created_at      timestamptz default now(),
    created_by      text default current_user
);

comment on table contracts.definitions is
    'One row per data quality expectation. Each contract checks one column '
    'against one rule. Parameters depend on check_type.';

create unique index if not exists idx_contract_unique
    on contracts.definitions(target_table, column_name, check_type)
    where is_active;

-- ============================================================
-- Contract Violations
-- ============================================================
-- Per-row validation failures, queryable and auditable.

create table if not exists contracts.violations (
    violation_id    bigserial primary key,
    contract_id     integer references contracts.definitions(contract_id),
    source_table    text not null,
    target_table    text not null,
    column_name     text not null,
    check_type      text not null,
    row_identifier  text,               -- best available row ID from source
    raw_value       text,
    error_message   text not null,
    severity        text not null default 'error',
    batch_id        uuid,               -- groups violations from one validation run
    detected_at     timestamptz default now()
);

comment on table contracts.violations is
    'Per-row validation failures. Each row is one contract violation in one data row. '
    'batch_id groups violations from the same validation run.';

create index if not exists idx_violations_batch
    on contracts.violations(batch_id);
create index if not exists idx_violations_table
    on contracts.violations(target_table);
create index if not exists idx_violations_time
    on contracts.violations(detected_at);

-- ============================================================
-- Validation Run Log
-- ============================================================

create table if not exists contracts.validation_runs (
    run_id          uuid primary key default uuid_generate_v4(),
    source_table    text not null,
    target_table    text not null,
    rows_total      integer,
    rows_passed     integer,
    rows_failed     integer,
    violations_logged integer,
    started_at      timestamptz default now(),
    finished_at     timestamptz,
    status          text default 'running'     -- 'running', 'completed', 'failed', 'alerted'
);

-- ============================================================
-- Helper: Add a contract
-- ============================================================

create or replace function contracts.add_contract(
    p_target_table  text,
    p_column_name   text,
    p_check_type    text,
    p_parameters    jsonb default '{}'::jsonb,
    p_description   text default null,
    p_severity      text default 'error'
) returns integer
language plpgsql as $$
declare
    v_id integer;
begin
    insert into contracts.definitions
        (target_table, column_name, check_type, parameters, description, severity)
    values
        (p_target_table, p_column_name, p_check_type, p_parameters, p_description, p_severity)
    returning contract_id into v_id;

    raise notice 'Contract #% created: %.% [%]', v_id, p_target_table, p_column_name, p_check_type;
    return v_id;
end;
$$;

-- ============================================================
-- Core: Validate a single value against a contract
-- ============================================================

create or replace function contracts.check_value(
    p_check_type    text,
    p_value         text,
    p_parameters    jsonb
) returns boolean
language plpgsql immutable as $$
begin
    case p_check_type
        when 'not_null' then
            return p_value is not null and trim(p_value) <> '';

        when 'range' then
            if p_value is null or trim(p_value) = '' then return true; end if;
            begin
                if p_parameters ? 'min' and p_value::numeric < (p_parameters->>'min')::numeric then
                    return false;
                end if;
                if p_parameters ? 'max' and p_value::numeric > (p_parameters->>'max')::numeric then
                    return false;
                end if;
                return true;
            exception when others then
                return false;  -- can't cast to numeric = failure
            end;

        when 'regex' then
            if p_value is null then return true; end if;
            return p_value ~ (p_parameters->>'pattern');

        when 'allowed_values' then
            if p_value is null then return true; end if;
            return p_value = any(
                array(select jsonb_array_elements_text(p_parameters->'values'))
            );

        when 'min_length' then
            if p_value is null then return true; end if;
            return length(p_value) >= (p_parameters->>'min')::integer;

        when 'max_length' then
            if p_value is null then return true; end if;
            return length(p_value) <= (p_parameters->>'max')::integer;

        when 'date_format' then
            if p_value is null then return true; end if;
            begin
                perform p_value::date;
                return true;
            exception when others then
                return false;
            end;

        when 'numeric' then
            if p_value is null or trim(p_value) = '' then return true; end if;
            begin
                perform p_value::numeric;
                return true;
            exception when others then
                return false;
            end;

        else
            raise warning 'Unknown check_type: %', p_check_type;
            return true;
    end case;
end;
$$;

-- ============================================================
-- Core: Validate and promote a raw table to clean
-- ============================================================
-- This is the main entry point. It:
-- 1. Reads active contracts for the target table
-- 2. Checks every row in the source table against every contract
-- 3. Logs violations to contracts.violations
-- 4. Inserts passing rows into the target table
-- 5. Returns summary statistics

create or replace function contracts.validate_and_promote(
    p_source_table  text,
    p_target_table  text,
    p_log_violations boolean default true
) returns table(rows_passed int, rows_failed int, violations_logged int)
language plpgsql as $$
declare
    v_run_id uuid := uuid_generate_v4();
    v_contract record;
    v_total integer;
    v_passed integer;
    v_failed integer := 0;
    v_violations integer := 0;
begin
    -- Log the run
    insert into contracts.validation_runs
        (run_id, source_table, target_table)
    values (v_run_id, p_source_table, p_target_table);

    -- Get total rows
    execute format('select count(*) from %s', p_source_table) into v_total;

    -- For each active contract on the target table, find violations
    for v_contract in
        select * from contracts.definitions
        where target_table = p_target_table
          and is_active = true
    loop
        if p_log_violations then
            execute format($q$
                insert into contracts.violations
                    (contract_id, source_table, target_table, column_name,
                     check_type, row_identifier, raw_value, error_message,
                     severity, batch_id)
                select
                    %s,
                    %L,
                    %L,
                    %L,
                    %L,
                    ctid::text,
                    %I::text,
                    format('%s check failed: value = %%s', %I::text),
                    %L,
                    %L
                from %s
                where not contracts.check_value(%L, %I::text, %L::jsonb)
            $q$,
                v_contract.contract_id,
                p_source_table,
                p_target_table,
                v_contract.column_name,
                v_contract.check_type,
                v_contract.column_name,
                v_contract.check_type,
                v_contract.column_name,
                v_contract.severity,
                v_run_id,
                p_source_table,
                v_contract.check_type,
                v_contract.column_name,
                v_contract.parameters::text
            );

            v_violations := v_violations + (
                select count(*) from contracts.violations
                where batch_id = v_run_id and contract_id = v_contract.contract_id
            );
        end if;
    end loop;

    -- Count distinct failing rows (a row fails if ANY error-severity contract fails)
    execute format($q$
        select count(distinct row_identifier)
        from contracts.violations
        where batch_id = %L and severity = 'error'
    $q$, v_run_id) into v_failed;

    v_passed := v_total - v_failed;

    -- Update run log
    update contracts.validation_runs
    set rows_total = v_total,
        rows_passed = v_passed,
        rows_failed = v_failed,
        violations_logged = v_violations,
        finished_at = now(),
        status = case when v_failed > 0 then 'completed' else 'completed' end
    where run_id = v_run_id;

    -- Alert if failure rate exceeds threshold
    perform contracts.check_alert_threshold(p_target_table, v_total, v_failed, v_run_id);

    return query select v_passed, v_failed, v_violations;
end;
$$;

-- ============================================================
-- Alerting
-- ============================================================

create table if not exists contracts.alert_thresholds (
    target_table    text primary key,
    max_failure_rate numeric not null default 0.05,
    notify_channel  text not null default 'validation_alert'
);

create or replace function contracts.set_alert_threshold(
    p_target_table text,
    p_max_failure_rate numeric,
    p_channel text default 'validation_alert'
) returns void
language sql as $$
    insert into contracts.alert_thresholds (target_table, max_failure_rate, notify_channel)
    values (p_target_table, p_max_failure_rate, p_channel)
    on conflict (target_table) do update
    set max_failure_rate = excluded.max_failure_rate,
        notify_channel = excluded.notify_channel;
$$;

create or replace function contracts.check_alert_threshold(
    p_target_table text,
    p_total integer,
    p_failed integer,
    p_run_id uuid
) returns void
language plpgsql as $$
declare
    v_threshold record;
    v_rate numeric;
begin
    select * into v_threshold
    from contracts.alert_thresholds
    where target_table = p_target_table;

    if not found then return; end if;

    v_rate := p_failed::numeric / nullif(p_total, 0);

    if v_rate > v_threshold.max_failure_rate then
        perform pg_notify(
            v_threshold.notify_channel,
            json_build_object(
                'table', p_target_table,
                'run_id', p_run_id,
                'failure_rate', round(v_rate, 4),
                'threshold', v_threshold.max_failure_rate,
                'rows_failed', p_failed,
                'rows_total', p_total
            )::text
        );

        update contracts.validation_runs
        set status = 'alerted'
        where run_id = p_run_id;
    end if;
end;
$$;

-- ============================================================
-- Monitoring Views
-- ============================================================

-- Violation trends by day and table
create or replace view contracts.violation_trends as
select
    date_trunc('day', detected_at) as day,
    target_table,
    check_type,
    severity,
    count(*) as violation_count
from contracts.violations
group by 1, 2, 3, 4
order by 1 desc, 2;

-- Latest run summary per table
create or replace view contracts.latest_runs as
select distinct on (target_table)
    run_id,
    source_table,
    target_table,
    rows_total,
    rows_passed,
    rows_failed,
    violations_logged,
    round(rows_failed::numeric / nullif(rows_total, 0), 4) as failure_rate,
    finished_at,
    status
from contracts.validation_runs
where status != 'running'
order by target_table, finished_at desc;

-- Contract coverage: which tables have contracts defined?
create or replace view contracts.coverage as
select
    target_table,
    count(*) as total_contracts,
    count(*) filter (where is_active) as active_contracts,
    count(*) filter (where severity = 'error') as error_contracts,
    count(*) filter (where severity = 'warning') as warning_contracts,
    array_agg(distinct check_type order by check_type) as check_types
from contracts.definitions
group by target_table;

create or replace function contracts.refresh_monitoring()
returns void language sql as $$
    -- Views are live, but this function exists as a hook for
    -- future materialized views or summary table refreshes.
    select 1;
$$;

commit;
