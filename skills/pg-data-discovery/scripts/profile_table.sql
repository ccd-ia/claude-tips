-- pg-data-discovery: Profile all columns in a raw table.
-- Populates lineage.column_profile with type guesses, null rates, etc.
--
-- Usage: Set the variables below, then run with psql.
--   psql "$DATABASE_URL" -v schema=raw -v tablename=contenedores_2024 -f profile_table.sql
--
-- Or call the generated SQL from the profile_table.py helper.

-- This script generates dynamic SQL. Run profile_table.py for automation.
-- Below is the template pattern for a single column:

/*
insert into lineage.column_profile
    (table_schema, table_name, column_name,
     total_rows, non_null_count, null_count, null_pct,
     distinct_count, min_length, max_length,
     sample_values,
     looks_integer, looks_numeric, looks_date, looks_boolean, looks_empty,
     inferred_type)
select
    'raw' as table_schema,
    'TABLENAME' as table_name,
    'COLNAME' as column_name,
    count(*) as total_rows,
    count("COLNAME") as non_null_count,
    count(*) - count("COLNAME") as null_count,
    round(100.0 * (count(*) - count("COLNAME")) / nullif(count(*), 0), 2) as null_pct,
    count(distinct "COLNAME") as distinct_count,
    min(length("COLNAME")) as min_length,
    max(length("COLNAME")) as max_length,
    (select array_agg(distinct val order by val)
     from (select "COLNAME" as val from raw.TABLENAME
           where "COLNAME" is not null limit 5) s) as sample_values,
    count(*) filter (where "COLNAME" ~ '^\-?\d+$') as looks_integer,
    count(*) filter (where "COLNAME" ~ '^\-?\d+\.?\d*$') as looks_numeric,
    count(*) filter (where "COLNAME" ~ '^\d{2,4}[\-/]\d{1,2}[\-/]\d{1,4}') as looks_date,
    count(*) filter (where lower("COLNAME") in ('true','false','si','no','sí','0','1','t','f')) as looks_boolean,
    count(*) filter (where "COLNAME" is null or trim("COLNAME") = '') as looks_empty,
    case
        when count(*) filter (where "COLNAME" ~ '^\-?\d+$') > 0.8 * count("COLNAME")
            then 'integer'
        when count(*) filter (where "COLNAME" ~ '^\-?\d+\.?\d*$') > 0.8 * count("COLNAME")
            then 'numeric'
        when count(*) filter (where "COLNAME" ~ '^\d{2,4}[\-/]\d{1,2}[\-/]\d{1,4}') > 0.8 * count("COLNAME")
            then 'date'
        when count(*) filter (where lower("COLNAME") in ('true','false','si','no','sí','0','1')) > 0.8 * count("COLNAME")
            then 'boolean'
        else 'text'
    end as inferred_type
from raw.TABLENAME
on conflict (table_schema, table_name, column_name)
do update set
    total_rows = excluded.total_rows,
    non_null_count = excluded.non_null_count,
    null_count = excluded.null_count,
    null_pct = excluded.null_pct,
    distinct_count = excluded.distinct_count,
    min_length = excluded.min_length,
    max_length = excluded.max_length,
    sample_values = excluded.sample_values,
    looks_integer = excluded.looks_integer,
    looks_numeric = excluded.looks_numeric,
    looks_date = excluded.looks_date,
    looks_boolean = excluded.looks_boolean,
    looks_empty = excluded.looks_empty,
    inferred_type = excluded.inferred_type,
    profiled_at = now();
*/
