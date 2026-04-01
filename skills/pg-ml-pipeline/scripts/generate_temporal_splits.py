#!/usr/bin/env python3
"""
Generate temporal cross-validation splits and populate ml.split_definitions.

Usage:
    python3 generate_temporal_splits.py \
        --config experiment_config.yaml \
        --database-url "$DATABASE_URL"

    # Or with explicit parameters:
    python3 generate_temporal_splits.py \
        --first-as-of "2020-01-01" \
        --last-as-of "2024-06-01" \
        --update-frequency "3 months" \
        --training-histories "2 years" "5 years" "all" \
        --label-timespan "7 days" \
        --test-duration "3 months" \
        --database-url "$DATABASE_URL"
"""

import argparse
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

import yaml

try:
    import psycopg
except ImportError:
    import psycopg2 as psycopg


def parse_interval(s: str) -> relativedelta:
    """Parse a human-readable interval into a relativedelta."""
    s = s.strip().lower()
    parts = s.split()
    if len(parts) != 2:
        raise ValueError(f"Cannot parse interval: {s}")
    n = int(parts[0])
    unit = parts[1].rstrip('s')  # '3 months' → 'month'
    if unit == 'day':
        return relativedelta(days=n)
    elif unit == 'week':
        return relativedelta(weeks=n)
    elif unit == 'month':
        return relativedelta(months=n)
    elif unit == 'year':
        return relativedelta(years=n)
    else:
        raise ValueError(f"Unknown interval unit: {unit}")


def generate_splits(first_as_of: str, last_as_of: str,
                    update_frequency: str, training_histories: list,
                    label_timespan: str, test_duration: str) -> list:
    """Generate temporal split definitions."""
    first = datetime.fromisoformat(first_as_of)
    last = datetime.fromisoformat(last_as_of)
    freq = parse_interval(update_frequency)
    label_span = parse_interval(label_timespan)
    test_span = parse_interval(test_duration)

    splits = []
    split_num = 0

    # Generate as-of dates
    current = first
    while current <= last:
        for history_str in training_histories:
            if history_str.lower() == 'all':
                train_start = first  # use all available data
            else:
                history_delta = parse_interval(history_str)
                train_start = current - history_delta
                if train_start < first:
                    train_start = first

            split_num += 1
            split_name = f"split_{current.strftime('%Y%m%d')}_{history_str.replace(' ', '')}"

            # Training split
            splits.append({
                'split_name': split_name,
                'as_of_date': current.isoformat(),
                'train_start': train_start.isoformat(),
                'train_end': current.isoformat(),
                'label_start': current.isoformat(),
                'label_end': (current + label_span).isoformat(),
                'test_start': None,
                'test_end': None,
                'split_role': 'train',
                'training_history': history_str,
            })

            # Validation/test split (the window after the label period)
            test_start = current + label_span
            test_end = test_start + test_span
            if test_end <= last + label_span + test_span:
                splits.append({
                    'split_name': split_name,
                    'as_of_date': current.isoformat(),
                    'train_start': train_start.isoformat(),
                    'train_end': current.isoformat(),
                    'label_start': current.isoformat(),
                    'label_end': (current + label_span).isoformat(),
                    'test_start': test_start.isoformat(),
                    'test_end': test_end.isoformat(),
                    'split_role': 'validate',
                    'training_history': history_str,
                })

        current = current + freq

    return splits


def insert_splits(splits: list, database_url: str):
    """Insert splits into ml.split_definitions."""
    conn = psycopg.connect(database_url)
    cur = conn.cursor()

    # Clear existing splits
    cur.execute("delete from ml.split_definitions")

    for s in splits:
        cur.execute("""
            insert into ml.split_definitions
                (split_name, as_of_date, train_start, train_end,
                 label_start, label_end, test_start, test_end,
                 split_role, training_history)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            s['split_name'], s['as_of_date'],
            s['train_start'], s['train_end'],
            s['label_start'], s['label_end'],
            s['test_start'], s['test_end'],
            s['split_role'], s['training_history'],
        ))

    conn.commit()

    # Report
    cur.execute("""
        select split_role, count(*), count(distinct as_of_date)
        from ml.split_definitions
        group by split_role
    """)
    print("Temporal splits created:")
    for role, count, dates in cur.fetchall():
        print(f"  {role}: {count} splits across {dates} as-of dates")

    cur.execute("""
        select min(as_of_date), max(as_of_date)
        from ml.split_definitions
    """)
    row = cur.fetchone()
    print(f"  Range: {row[0]} to {row[1]}")

    conn.close()


def main():
    parser = argparse.ArgumentParser(description='Generate temporal CV splits')
    parser.add_argument('--config', help='Path to experiment_config.yaml')
    parser.add_argument('--first-as-of')
    parser.add_argument('--last-as-of')
    parser.add_argument('--update-frequency', default='3 months')
    parser.add_argument('--training-histories', nargs='+', default=['2 years', 'all'])
    parser.add_argument('--label-timespan', default='7 days')
    parser.add_argument('--test-duration', default='3 months')
    parser.add_argument('--database-url', required=True)
    parser.add_argument('--dry-run', action='store_true')

    args = parser.parse_args()

    if args.config:
        with open(args.config) as f:
            config = yaml.safe_load(f)
        tc = config['temporal_config']
        first = tc['first_as_of_date']
        last = tc['last_as_of_date']
        freq = tc['model_update_frequency']
        histories = tc['training_histories']
        label = tc['label_timespan']
        test_dur = tc['test_duration']
    else:
        if not args.first_as_of or not args.last_as_of:
            print("ERROR: --first-as-of and --last-as-of required (or use --config)")
            return
        first = args.first_as_of
        last = args.last_as_of
        freq = args.update_frequency
        histories = args.training_histories
        label = args.label_timespan
        test_dur = args.test_duration

    splits = generate_splits(first, last, freq, histories, label, test_dur)

    print(f"Generated {len(splits)} split definitions")
    print(f"  As-of dates: {first} to {last} every {freq}")
    print(f"  Training histories: {histories}")
    print(f"  Label timespan: {label}")
    print(f"  Test duration: {test_dur}")

    if args.dry_run:
        print("\n[DRY RUN] Would insert into ml.split_definitions:")
        for s in splits[:5]:
            print(f"  {s['split_name']} | as_of={s['as_of_date']} | "
                  f"role={s['split_role']} | history={s['training_history']}")
        if len(splits) > 5:
            print(f"  ... and {len(splits) - 5} more")
    else:
        insert_splits(splits, args.database_url)


if __name__ == '__main__':
    main()
