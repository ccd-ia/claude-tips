#!/usr/bin/env python3
"""
Build the feature matrix by materializing all registered feature groups.

Reads feature definitions from ml.feature_registry, executes each SQL
definition respecting temporal boundaries, and joins into ml.feature_matrix.

Usage:
    python3 build_feature_matrix.py \
        --config experiment_config.yaml \
        --database-url "$DATABASE_URL"
"""

import argparse

import yaml

try:
    import psycopg
except ImportError:
    import psycopg2 as psycopg


def load_config(config_path: str) -> dict:
    """Load experiment config YAML."""
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def get_feature_groups(conn) -> list:
    """Read all registered feature groups from ml.feature_registry."""
    cur = conn.cursor()
    cur.execute("""
        select feature_group, feature_name, sql_definition,
               source_event_types, temporal_window, aggregation
        from ml.feature_registry
        order by feature_group, feature_name
    """)
    columns = [desc[0] for desc in cur.description]
    rows = cur.fetchall()
    return [dict(zip(columns, row)) for row in rows]


def build_matrix(conn, feature_groups: list, drop_existing: bool = True):
    """Build ml.feature_matrix from registered feature definitions."""
    cur = conn.cursor()

    if drop_existing:
        cur.execute("drop table if exists ml.feature_matrix")
        conn.commit()

    # Start from the cohort as the base
    print("  Creating base from ml.cohort...")
    cur.execute("""
        create table ml.feature_matrix as
        select entity_id, as_of_date
        from ml.cohort
    """)
    conn.commit()

    # Group features by feature_group for batch processing
    groups = {}
    for fg in feature_groups:
        group_name = fg["feature_group"]
        if group_name not in groups:
            groups[group_name] = []
        groups[group_name].append(fg)

    # Add each feature group as columns via LEFT JOIN
    for group_name, features in groups.items():
        print(f"  Adding feature group: {group_name} ({len(features)} features)...")

        for feat in features:
            fname = feat["feature_name"]
            sql_def = feat["sql_definition"]

            if not sql_def or not sql_def.strip():
                print(f"    Skipping {fname}: no SQL definition")
                continue

            # Add column
            cur.execute(
                f"alter table ml.feature_matrix add column if not exists "
                f"{fname} numeric"
            )

            # Update from the feature SQL definition
            # The SQL definition must return (entity_id, as_of_date, <feature_name>)
            update_sql = f"""
                update ml.feature_matrix fm
                set {fname} = sub.{fname}
                from ({sql_def}) sub
                where fm.entity_id = sub.entity_id
                  and fm.as_of_date = sub.as_of_date
            """

            try:
                cur.execute(update_sql)
                conn.commit()
            except Exception as e:
                print(f"    ERROR on {fname}: {e}")
                conn.rollback()

    # Add indexes
    print("  Creating indexes...")
    cur.execute("""
        create index if not exists idx_fm_entity
            on ml.feature_matrix(entity_id);
        create index if not exists idx_fm_date
            on ml.feature_matrix(as_of_date);
        create unique index if not exists idx_fm_pk
            on ml.feature_matrix(entity_id, as_of_date);
    """)
    conn.commit()

    # Report
    cur.execute("select count(*) from ml.feature_matrix")
    n_rows = cur.fetchone()[0]

    cur.execute("""
        select count(*) from information_schema.columns
        where table_schema = 'ml' and table_name = 'feature_matrix'
          and column_name not in ('entity_id', 'as_of_date')
    """)
    n_features = cur.fetchone()[0]

    return n_rows, n_features


def main():
    parser = argparse.ArgumentParser(
        description="Build feature matrix from registered feature definitions"
    )
    parser.add_argument(
        "--config", required=True, help="Path to experiment_config.yaml"
    )
    parser.add_argument(
        "--database-url", required=True, help="PostgreSQL connection URL"
    )
    parser.add_argument(
        "--no-drop",
        action="store_true",
        help="Do not drop existing feature_matrix (add columns only)",
    )

    args = parser.parse_args()

    config = load_config(args.config)
    print(f"Experiment: {config.get('problem_definition', {}).get('entity_type', '?')}")

    conn = psycopg.connect(args.database_url)

    # Get registered features
    feature_groups = get_feature_groups(conn)
    print(f"Found {len(feature_groups)} registered features")

    if not feature_groups:
        print("No features registered. Run generate_feature_groups.py first.")
        conn.close()
        return

    # Build the matrix
    print("Building feature matrix...")
    n_rows, n_features = build_matrix(
        conn, feature_groups, drop_existing=not args.no_drop
    )

    print(f"\nDone: ml.feature_matrix")
    print(f"  Rows: {n_rows}")
    print(f"  Features: {n_features}")

    conn.close()


if __name__ == "__main__":
    main()
