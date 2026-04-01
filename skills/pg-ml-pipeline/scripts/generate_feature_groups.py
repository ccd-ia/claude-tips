#!/usr/bin/env python3
"""
Generate feature group definitions from experiment_config.yaml and register
them in ml.feature_registry.

Reads the feature_groups section of the config and generates SQL definitions
for standard feature types (counts, rates, recency, trends, durations).

Usage:
    python3 generate_feature_groups.py \
        --config experiment_config.yaml \
        --database-url "$DATABASE_URL"
"""

import argparse

import yaml

try:
    import psycopg
except ImportError:
    import psycopg2 as psycopg


INTERVAL_MAP = {
    "30d": "30 days",
    "90d": "90 days",
    "180d": "180 days",
    "1y": "1 year",
    "all": None,  # no interval filter
}


def load_config(config_path: str) -> dict:
    """Load experiment config YAML."""
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def generate_count_sql(event_type: str, interval_key: str) -> str:
    """Generate SQL for a count feature from collate table."""
    col = f"count_{interval_key}"
    return (
        f"select c.entity_id, c.as_of_date, "
        f"coalesce(col.{col}, 0) as {event_type}_count_{interval_key} "
        f"from ml.cohort c "
        f"left join ml.collate col "
        f"on c.entity_id = col.entity_id "
        f"and c.as_of_date = col.as_of_date "
        f"and col.event_type = '{event_type}'"
    )


def generate_rate_sql(event_type: str, interval_key: str) -> str:
    """Generate SQL for a rate feature (event_count / total_count)."""
    col = f"count_{interval_key}"
    return (
        f"select c.entity_id, c.as_of_date, "
        f"coalesce(ev.{col}, 0)::numeric "
        f"/ nullif(total.{col}, 0) as {event_type}_rate_{interval_key} "
        f"from ml.cohort c "
        f"left join ml.collate ev "
        f"on c.entity_id = ev.entity_id "
        f"and c.as_of_date = ev.as_of_date "
        f"and ev.event_type = '{event_type}' "
        f"left join ("
        f"select entity_id, as_of_date, sum({col}) as {col} "
        f"from ml.collate group by entity_id, as_of_date"
        f") total on c.entity_id = total.entity_id "
        f"and c.as_of_date = total.as_of_date"
    )


def generate_recency_sql(event_type: str) -> str:
    """Generate SQL for days-since-last-event feature."""
    return (
        f"select c.entity_id, c.as_of_date, "
        f"extract(epoch from (c.as_of_date - max(ev.occurred_at))) / 86400.0 "
        f"as {event_type}_days_since "
        f"from ml.cohort c "
        f"left join ontology.events ev "
        f"on ev.entity_id = c.entity_id "
        f"and ev.event_type = '{event_type}' "
        f"and ev.knowledge_date < c.as_of_date "
        f"group by c.entity_id, c.as_of_date"
    )


def generate_features_for_group(group_config: dict) -> list:
    """Generate feature definitions from a feature group config block."""
    features = []
    prefix = group_config.get("prefix", "feat")
    event_types = group_config.get("from_events", [])
    aggregations = group_config.get("aggregations", [])
    intervals = group_config.get("intervals", [])

    for event_type in event_types:
        for agg in aggregations:
            if agg == "count":
                for interval in intervals:
                    fname = f"{prefix}_{event_type}_count_{interval}"
                    features.append(
                        {
                            "feature_group": prefix,
                            "feature_name": fname,
                            "description": f"Count of {event_type} events in {interval}",
                            "source_event_types": [event_type],
                            "temporal_window": INTERVAL_MAP.get(interval, interval),
                            "aggregation": "count",
                            "sql_definition": generate_count_sql(event_type, interval),
                        }
                    )
            elif agg == "rate":
                for interval in intervals:
                    fname = f"{prefix}_{event_type}_rate_{interval}"
                    features.append(
                        {
                            "feature_group": prefix,
                            "feature_name": fname,
                            "description": f"Rate of {event_type} vs total in {interval}",
                            "source_event_types": [event_type],
                            "temporal_window": INTERVAL_MAP.get(interval, interval),
                            "aggregation": "rate",
                            "sql_definition": generate_rate_sql(event_type, interval),
                        }
                    )
            elif agg == "days_since":
                fname = f"{prefix}_{event_type}_days_since"
                features.append(
                    {
                        "feature_group": prefix,
                        "feature_name": fname,
                        "description": f"Days since last {event_type} event",
                        "source_event_types": [event_type],
                        "temporal_window": None,
                        "aggregation": "days_since",
                        "sql_definition": generate_recency_sql(event_type),
                    }
                )

    # Entity attribute features
    attr_cols = group_config.get("from_entity_attributes", [])
    if attr_cols:
        for col in attr_cols:
            fname = f"{prefix}_{col}"
            features.append(
                {
                    "feature_group": prefix,
                    "feature_name": fname,
                    "description": f"Entity attribute: {col}",
                    "source_event_types": [],
                    "temporal_window": None,
                    "aggregation": "attribute",
                    "sql_definition": (
                        f"select c.entity_id, c.as_of_date, "
                        f"e.attributes->>'{col}' as {prefix}_{col} "
                        f"from ml.cohort c "
                        f"join ontology.entities e using (entity_id)"
                    ),
                }
            )

    return features


def register_features(conn, features: list):
    """Insert feature definitions into ml.feature_registry."""
    cur = conn.cursor()

    # Ensure table exists
    cur.execute("""
        create table if not exists ml.feature_registry (
            feature_id      serial primary key,
            feature_group   text not null,
            feature_name    text not null unique,
            description     text,
            source_event_types text[],
            temporal_window text,
            aggregation     text,
            sql_definition  text,
            created_at      timestamptz not null default now()
        )
    """)
    conn.commit()

    registered = 0
    for feat in features:
        try:
            event_types_str = (
                "array[" + ",".join(f"'{e}'" for e in feat["source_event_types"]) + "]"
                if feat["source_event_types"]
                else "array[]::text[]"
            )
            cur.execute(
                f"""
                insert into ml.feature_registry
                    (feature_group, feature_name, description,
                     source_event_types, temporal_window, aggregation,
                     sql_definition)
                values (%s, %s, %s, {event_types_str}, %s, %s, %s)
                on conflict (feature_name) do update set
                    sql_definition = excluded.sql_definition,
                    description = excluded.description
            """,
                (
                    feat["feature_group"],
                    feat["feature_name"],
                    feat["description"],
                    feat["temporal_window"],
                    feat["aggregation"],
                    feat["sql_definition"],
                ),
            )
            registered += 1
        except Exception as e:
            print(f"  ERROR registering {feat['feature_name']}: {e}")
            conn.rollback()

    conn.commit()
    return registered


def main():
    parser = argparse.ArgumentParser(
        description="Generate feature groups from experiment config "
        "and register in ml.feature_registry"
    )
    parser.add_argument(
        "--config", required=True, help="Path to experiment_config.yaml"
    )
    parser.add_argument(
        "--database-url", required=True, help="PostgreSQL connection URL"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print generated features without registering",
    )

    args = parser.parse_args()

    config = load_config(args.config)
    feature_groups = config.get("feature_groups", [])

    if not feature_groups:
        print("No feature_groups found in config.")
        return

    # Generate all features
    all_features = []
    for group in feature_groups:
        features = generate_features_for_group(group)
        all_features.extend(features)
        print(f"  {group.get('prefix', '?')}: {len(features)} features")

    print(f"\nTotal: {len(all_features)} features generated")

    if args.dry_run:
        for f in all_features:
            print(f"  {f['feature_name']}: {f['description']}")
        return

    # Register in database
    conn = psycopg.connect(args.database_url)
    registered = register_features(conn, all_features)
    print(f"Registered: {registered} features in ml.feature_registry")
    conn.close()


if __name__ == "__main__":
    main()
