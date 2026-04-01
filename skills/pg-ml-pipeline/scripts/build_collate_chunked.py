#!/usr/bin/env python3
"""
Build the ml.collate table in chunks, one as-of date at a time.

For large datasets where the full cross join (entities × as_of_dates × events)
would be too expensive to run in a single query. Processes one as-of date per
iteration, appending to ml.collate incrementally.

Usage:
    python3 build_collate_chunked.py --database-url "$DATABASE_URL"
    python3 build_collate_chunked.py --database-url "$DATABASE_URL" --as-of-date "2024-01-01"
    python3 build_collate_chunked.py --database-url "$DATABASE_URL" --clear-first
"""

import argparse
import time

try:
    import psycopg
except ImportError:
    import psycopg2 as psycopg


COLLATE_SQL = """
insert into ml.collate (
    entity_id, as_of_date, event_type,
    count_all, count_30d, count_90d, count_180d, count_1y,
    last_occurred, first_occurred, days_since_last,
    last_location
)
select
    c.entity_id,
    %(as_of_date)s::timestamptz as as_of_date,
    ev.event_type,
    count(*),
    count(*) filter (where ev.knowledge_date >= %(as_of_date)s::timestamptz - interval '30 days'),
    count(*) filter (where ev.knowledge_date >= %(as_of_date)s::timestamptz - interval '90 days'),
    count(*) filter (where ev.knowledge_date >= %(as_of_date)s::timestamptz - interval '180 days'),
    count(*) filter (where ev.knowledge_date >= %(as_of_date)s::timestamptz - interval '1 year'),
    max(ev.occurred_at),
    min(ev.occurred_at),
    extract(epoch from %(as_of_date)s::timestamptz - max(ev.occurred_at)) / 86400.0,
    (array_agg(ev.location order by ev.knowledge_date desc)
        filter (where ev.location is not null))[1]
from
    (select distinct entity_id from ontology.entities) c
inner join
    ontology.events ev
    on ev.entity_id = c.entity_id
    and ev.knowledge_date < %(as_of_date)s::timestamptz
    and ev.event_type != 'state_change'
group by
    c.entity_id, ev.event_type
on conflict (entity_id, as_of_date, event_type)
do update set
    count_all = excluded.count_all,
    count_30d = excluded.count_30d,
    count_90d = excluded.count_90d,
    count_180d = excluded.count_180d,
    count_1y = excluded.count_1y,
    last_occurred = excluded.last_occurred,
    first_occurred = excluded.first_occurred,
    days_since_last = excluded.days_since_last,
    last_location = excluded.last_location;
"""


def get_as_of_dates(conn) -> list:
    """Get all distinct as-of dates from split definitions."""
    cur = conn.cursor()
    cur.execute("""
        select distinct as_of_date
        from ml.split_definitions
        order by as_of_date
    """)
    return [r[0] for r in cur.fetchall()]


def build_collate_for_date(conn, as_of_date) -> int:
    """Build collate rows for a single as-of date. Returns row count."""
    cur = conn.cursor()
    cur.execute(COLLATE_SQL, {'as_of_date': as_of_date.isoformat()})
    rows = cur.rowcount
    conn.commit()
    return rows


def main():
    parser = argparse.ArgumentParser(description='Build ml.collate in chunks')
    parser.add_argument('--database-url', required=True)
    parser.add_argument('--as-of-date', help='Process single date (ISO format)')
    parser.add_argument('--clear-first', action='store_true',
                        help='Truncate ml.collate before building')

    args = parser.parse_args()
    conn = psycopg.connect(args.database_url)

    if args.clear_first:
        print("Clearing ml.collate...")
        cur = conn.cursor()
        cur.execute("truncate ml.collate")
        conn.commit()

    if args.as_of_date:
        from datetime import datetime
        date = datetime.fromisoformat(args.as_of_date)
        print(f"Building collate for {date.date()}...")
        t0 = time.time()
        rows = build_collate_for_date(conn, date)
        elapsed = time.time() - t0
        print(f"  {rows} rows in {elapsed:.1f}s")
    else:
        dates = get_as_of_dates(conn)
        print(f"Building collate for {len(dates)} as-of dates")

        total_rows = 0
        t0_all = time.time()
        for i, date in enumerate(dates):
            t0 = time.time()
            rows = build_collate_for_date(conn, date)
            elapsed = time.time() - t0
            total_rows += rows
            print(f"  [{i+1}/{len(dates)}] {date.date()}: "
                  f"{rows} rows in {elapsed:.1f}s")

        elapsed_all = time.time() - t0_all
        print(f"\nDone: {total_rows} total rows in {elapsed_all:.1f}s")

    # Analyze for query planner
    cur = conn.cursor()
    cur.execute("analyze ml.collate")
    conn.commit()
    conn.close()


if __name__ == '__main__':
    main()
