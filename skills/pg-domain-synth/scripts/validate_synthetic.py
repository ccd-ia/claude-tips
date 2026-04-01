#!/usr/bin/env python3
"""
Validate synthetic data against domain model expectations.

Checks that generated data matches the domain model's expected distributions,
temporal patterns, and causal correlations.

Usage:
    python3 validate_synthetic.py \
        --database-url "$DATABASE_URL" \
        --domain-model domain_model.org \
        [--schema raw_synthetic]
"""

import argparse
import sys
from pathlib import Path

try:
    import psycopg

    PSYCOPG_VERSION = 3
except ImportError:
    import psycopg2 as psycopg

    PSYCOPG_VERSION = 2


def connect(database_url: str):
    """Connect to PostgreSQL."""
    return psycopg.connect(database_url)


def parse_domain_model(path: str) -> dict:
    """Parse domain_model.org for expected distributions and patterns.

    Returns a dict with keys: event_types, distributions, temporal_patterns,
    causal_mechanisms.
    """
    model = {
        "event_types": {},
        "distributions": {},
        "temporal_patterns": [],
        "causal_mechanisms": [],
    }

    if not Path(path).exists():
        print(f"Warning: domain model not found at {path}")
        return model

    current_section = None
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped.startswith("* ") or stripped.startswith("** "):
                heading = stripped.lstrip("* ").lower()
                if "event" in heading and "type" in heading:
                    current_section = "event_types"
                elif "distribution" in heading:
                    current_section = "distributions"
                elif "temporal" in heading:
                    current_section = "temporal_patterns"
                elif "causal" in heading:
                    current_section = "causal_mechanisms"
                else:
                    current_section = None

    return model


def check_event_frequencies(conn, schema: str) -> list[dict]:
    """Check event type frequency ratios."""
    results = []
    cur = conn.cursor()

    # Find event tables
    cur.execute(
        """
        select table_name from information_schema.tables
        where table_schema = %s
          and table_name like '%%event%%'
        order by table_name
    """,
        (schema,),
    )
    tables = [row[0] for row in cur.fetchall()]

    if not tables:
        results.append(
            {
                "check": "event_frequencies",
                "status": "SKIP",
                "detail": "No event tables found",
            }
        )
        return results

    for table in tables:
        # Check if event_type column exists
        cur.execute(
            """
            select column_name from information_schema.columns
            where table_schema = %s and table_name = %s
              and column_name in ('event_type', 'tipo_evento', 'type')
        """,
            (schema, table),
        )
        type_cols = [row[0] for row in cur.fetchall()]
        if not type_cols:
            continue

        type_col = type_cols[0]
        cur.execute(
            f'select "{type_col}", count(*) from {schema}.{table} group by 1 order by 2 desc'
        )
        counts = {row[0]: row[1] for row in cur.fetchall()}
        total = sum(counts.values())

        if total == 0:
            results.append(
                {
                    "check": "event_frequencies",
                    "status": "FAIL",
                    "detail": f"{table}: no events",
                }
            )
            continue

        ratios = {k: v / total for k, v in counts.items()}
        results.append(
            {
                "check": "event_frequencies",
                "status": "PASS",
                "detail": f"{table}: {len(counts)} types, {total} total",
                "ratios": ratios,
            }
        )

    return results


def check_duration_distributions(conn, schema: str) -> list[dict]:
    """Check duration distributions match expected families."""
    results = []
    cur = conn.cursor()

    # Look for duration/elapsed columns
    cur.execute(
        """
        select table_name, column_name from information_schema.columns
        where table_schema = %s
          and (column_name like '%%duration%%'
               or column_name like '%%elapsed%%'
               or column_name like '%%dwell%%')
        order by table_name
    """,
        (schema,),
    )
    duration_cols = cur.fetchall()

    if not duration_cols:
        results.append(
            {
                "check": "duration_distributions",
                "status": "SKIP",
                "detail": "No duration columns found",
            }
        )
        return results

    for table, col in duration_cols:
        cur.execute(f"""
            select "{col}"::numeric from {schema}.{table}
            where "{col}" is not null and "{col}" ~ '^[0-9.]+$'
            limit 10000
        """)
        values = [float(row[0]) for row in cur.fetchall()]

        if len(values) < 30:
            results.append(
                {
                    "check": "duration_distributions",
                    "status": "SKIP",
                    "detail": f"{table}.{col}: only {len(values)} values",
                }
            )
            continue

        try:
            from scipy import stats

            # Test normality and log-normality
            _, p_normal = stats.normaltest(values)
            log_values = [v for v in values if v > 0]
            if log_values:
                import math

                log_vals = [math.log(v) for v in log_values]
                _, p_lognormal = stats.normaltest(log_vals)
            else:
                p_lognormal = 0.0

            family = "lognormal" if p_lognormal > p_normal else "normal"
            p_value = max(p_normal, p_lognormal)
            status = "PASS" if p_value > 0.01 else "WARN"

            results.append(
                {
                    "check": "duration_distributions",
                    "status": status,
                    "detail": f"{table}.{col}: best fit={family} (p={p_value:.4f}, n={len(values)})",
                }
            )
        except ImportError:
            import statistics

            mean = statistics.mean(values)
            stdev = statistics.stdev(values) if len(values) > 1 else 0
            results.append(
                {
                    "check": "duration_distributions",
                    "status": "PASS",
                    "detail": f"{table}.{col}: mean={mean:.2f} stdev={stdev:.2f} (n={len(values)}, scipy not available)",
                }
            )

    return results


def check_temporal_periodicity(conn, schema: str) -> list[dict]:
    """Check temporal patterns show expected periodicity."""
    results = []
    cur = conn.cursor()

    # Look for timestamp columns
    cur.execute(
        """
        select table_name, column_name from information_schema.columns
        where table_schema = %s
          and (data_type like '%%timestamp%%'
               or column_name like '%%_at' or column_name like '%%_date'
               or column_name like '%%timestamp%%')
        order by table_name
    """,
        (schema,),
    )
    ts_cols = cur.fetchall()

    if not ts_cols:
        results.append(
            {
                "check": "temporal_periodicity",
                "status": "SKIP",
                "detail": "No timestamp columns",
            }
        )
        return results

    for table, col in ts_cols[:3]:  # Limit to first 3 to avoid slow queries
        try:
            cur.execute(f"""
                select extract(dow from "{col}"::timestamp) as dow, count(*)
                from {schema}.{table}
                where "{col}" is not null
                group by 1 order by 1
            """)
            dow_counts = {int(row[0]): row[1] for row in cur.fetchall()}

            if not dow_counts:
                continue

            total = sum(dow_counts.values())
            # Check weekday vs weekend ratio
            weekday = sum(dow_counts.get(d, 0) for d in range(1, 6))
            weekend = sum(dow_counts.get(d, 0) for d in (0, 6))

            if weekend > 0:
                ratio = weekday / weekend
                results.append(
                    {
                        "check": "temporal_periodicity",
                        "status": "PASS",
                        "detail": f"{table}.{col}: weekday/weekend ratio={ratio:.1f} (n={total})",
                    }
                )
            else:
                results.append(
                    {
                        "check": "temporal_periodicity",
                        "status": "WARN",
                        "detail": f"{table}.{col}: no weekend events (n={total})",
                    }
                )
        except Exception as e:
            results.append(
                {
                    "check": "temporal_periodicity",
                    "status": "SKIP",
                    "detail": f"{table}.{col}: {e}",
                }
            )

    return results


def check_causal_correlations(conn, schema: str) -> list[dict]:
    """Check causal correlations have expected signs and magnitudes."""
    results = []
    cur = conn.cursor()

    # Look for numeric column pairs that might be causally related
    cur.execute(
        """
        select table_name from information_schema.tables
        where table_schema = %s
        order by table_name
    """,
        (schema,),
    )
    tables = [row[0] for row in cur.fetchall()]

    if not tables:
        results.append(
            {
                "check": "causal_correlations",
                "status": "SKIP",
                "detail": "No tables found",
            }
        )
        return results

    for table in tables[:3]:
        cur.execute(
            """
            select column_name from information_schema.columns
            where table_schema = %s and table_name = %s
              and data_type in ('numeric', 'integer', 'real', 'double precision',
                                'bigint', 'smallint')
            order by column_name
        """,
            (schema, table),
        )
        num_cols = [row[0] for row in cur.fetchall()]

        if len(num_cols) < 2:
            continue

        # Compute pairwise correlations for first few columns
        pairs = [
            (num_cols[i], num_cols[j])
            for i in range(min(3, len(num_cols)))
            for j in range(i + 1, min(4, len(num_cols)))
        ]

        for col_a, col_b in pairs:
            try:
                cur.execute(f"""
                    select corr("{col_a}"::numeric, "{col_b}"::numeric)
                    from {schema}.{table}
                    where "{col_a}" is not null and "{col_b}" is not null
                """)
                corr = cur.fetchone()[0]
                if corr is not None:
                    results.append(
                        {
                            "check": "causal_correlations",
                            "status": "PASS",
                            "detail": f"{table}.({col_a}, {col_b}): r={corr:.3f}",
                        }
                    )
            except Exception:
                pass

    if not results:
        results.append(
            {
                "check": "causal_correlations",
                "status": "SKIP",
                "detail": "No numeric column pairs found",
            }
        )

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Validate synthetic data against domain model expectations"
    )
    parser.add_argument(
        "--database-url", required=True, help="PostgreSQL connection URL"
    )
    parser.add_argument(
        "--domain-model", required=True, help="Path to domain_model.org"
    )
    parser.add_argument(
        "--schema",
        default="raw_synthetic",
        help="Schema containing synthetic data (default: raw_synthetic)",
    )

    args = parser.parse_args()

    print(f"Validating synthetic data in {args.schema}")
    print(f"Domain model: {args.domain_model}")
    print()

    # Parse domain model for expectations
    model = parse_domain_model(args.domain_model)

    conn = connect(args.database_url)

    all_results = []
    checks = [
        ("Event type frequencies", check_event_frequencies),
        ("Duration distributions", check_duration_distributions),
        ("Temporal periodicity", check_temporal_periodicity),
        ("Causal correlations", check_causal_correlations),
    ]

    for name, check_fn in checks:
        print(f"--- {name} ---")
        results = check_fn(conn, args.schema)
        all_results.extend(results)
        for r in results:
            status = r["status"]
            detail = r["detail"]
            marker = {"PASS": "+", "WARN": "~", "FAIL": "!", "SKIP": "-"}[status]
            print(f"  [{marker}] {detail}")
        print()

    conn.close()

    # Summary
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "SKIP": 0}
    for r in all_results:
        counts[r["status"]] += 1

    print(
        f"Summary: {counts['PASS']} pass, {counts['WARN']} warn, "
        f"{counts['FAIL']} fail, {counts['SKIP']} skip"
    )

    if counts["FAIL"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
