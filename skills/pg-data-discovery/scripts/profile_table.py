#!/usr/bin/env python3
"""
pg-data-discovery: Profile all columns in a raw table.

Generates dynamic SQL to populate lineage.column_profile with
type guesses, null rates, distinct counts, and sample values.

Usage:
    python3 profile_table.py --table raw.contenedores_2024 --database-url "$DATABASE_URL"
    python3 profile_table.py --all-raw --database-url "$DATABASE_URL"
"""

import argparse

try:
    import psycopg
    PSYCOPG_VERSION = 3
except ImportError:
    import psycopg2 as psycopg
    PSYCOPG_VERSION = 2


def get_columns(conn, schema: str, table: str) -> list[str]:
    """Get column names for a table, excluding metadata columns."""
    cur = conn.cursor()
    cur.execute("""
        select column_name
        from information_schema.columns
        where table_schema = %s
          and table_name = %s
          and column_name not like '_%'
        order by ordinal_position
    """, (schema, table))
    return [r[0] for r in cur.fetchall()]


def get_raw_tables(conn) -> list[tuple[str, str]]:
    """Get all tables in the raw schema."""
    cur = conn.cursor()
    cur.execute("""
        select table_schema, table_name
        from information_schema.tables
        where table_schema = 'raw'
          and table_type = 'BASE TABLE'
        order by table_name
    """)
    return cur.fetchall()


def generate_profile_sql(schema: str, table: str, column: str) -> str:
    """Generate profiling SQL for a single column."""
    return f"""
    insert into lineage.column_profile
        (table_schema, table_name, column_name,
         total_rows, non_null_count, null_count, null_pct,
         distinct_count, min_length, max_length,
         sample_values,
         looks_integer, looks_numeric, looks_date, looks_boolean, looks_empty,
         inferred_type)
    select
        '{schema}' as table_schema,
        '{table}' as table_name,
        '{column}' as column_name,
        count(*) as total_rows,
        count("{column}") as non_null_count,
        count(*) - count("{column}") as null_count,
        round(100.0 * (count(*) - count("{column}")) / nullif(count(*), 0), 2),
        count(distinct "{column}"),
        min(length("{column}")),
        max(length("{column}")),
        (select array_agg(distinct val order by val)
         from (select "{column}" as val from {schema}.{table}
               where "{column}" is not null limit 5) s),
        count(*) filter (where "{column}" ~ '^\\-?\\d+$'),
        count(*) filter (where "{column}" ~ '^\\-?\\d+\\.?\\d*$'),
        count(*) filter (where "{column}" ~ '^\\d{{2,4}}[\\-/]\\d{{1,2}}[\\-/]\\d{{1,4}}'),
        count(*) filter (where lower("{column}") in ('true','false','si','no','sí','0','1','t','f')),
        count(*) filter (where "{column}" is null or trim("{column}") = ''),
        case
            when count(*) filter (where "{column}" ~ '^\\-?\\d+$')
                 > 0.8 * nullif(count("{column}"), 0)
                then 'integer'
            when count(*) filter (where "{column}" ~ '^\\-?\\d+\\.?\\d*$')
                 > 0.8 * nullif(count("{column}"), 0)
                then 'numeric'
            when count(*) filter (where "{column}" ~ '^\\d{{2,4}}[\\-/]\\d{{1,2}}[\\-/]\\d{{1,4}}')
                 > 0.8 * nullif(count("{column}"), 0)
                then 'date'
            when count(*) filter (where lower("{column}") in ('true','false','si','no','sí','0','1'))
                 > 0.8 * nullif(count("{column}"), 0)
                then 'boolean'
            else 'text'
        end
    from {schema}.{table}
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
    """


def profile_table(conn, schema: str, table: str):
    """Profile all columns in a table."""
    columns = get_columns(conn, schema, table)
    print(f"Profiling {schema}.{table}: {len(columns)} columns")

    cur = conn.cursor()
    for col in columns:
        sql = generate_profile_sql(schema, table, col)
        cur.execute(sql)
        print(f"  profiled: {col}")
    conn.commit()

    # Print summary
    cur.execute("""
        select column_name, null_pct, distinct_count, inferred_type
        from lineage.column_profile
        where table_schema = %s and table_name = %s
        order by column_name
    """, (schema, table))

    print(f"\n  {'Column':<30} {'Null%':>6} {'Distinct':>8} {'Type':<10}")
    print(f"  {'-'*30} {'-'*6} {'-'*8} {'-'*10}")
    for row in cur.fetchall():
        print(f"  {row[0]:<30} {row[1]:>6} {row[2]:>8} {row[3]:<10}")


def main():
    parser = argparse.ArgumentParser(description='Profile raw tables')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--table', help='Schema-qualified table name (e.g. raw.data_2024)')
    group.add_argument('--all-raw', action='store_true',
                       help='Profile all tables in the raw schema')
    parser.add_argument('--database-url', required=True)

    args = parser.parse_args()

    if PSYCOPG_VERSION == 3:
        conn = psycopg.connect(args.database_url)
    else:
        conn = psycopg.connect(args.database_url)

    if args.table:
        parts = args.table.split('.')
        schema, table = (parts[0], parts[1]) if len(parts) == 2 else ('raw', parts[0])
        profile_table(conn, schema, table)
    elif args.all_raw:
        tables = get_raw_tables(conn)
        print(f"Found {len(tables)} tables in raw schema\n")
        for schema, table in tables:
            profile_table(conn, schema, table)
            print()

    conn.close()


if __name__ == '__main__':
    main()
