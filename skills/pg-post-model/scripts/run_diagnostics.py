"""
run_diagnostics.py — Orchestrator for the full post-model diagnostic battery.

This is the main entry point. Runs all SQL queries, trains error trees,
generates plots, and assembles the org-mode report.

Usage:
    python run_diagnostics.py \
        --db-url postgresql://user:pass@host:port/dbname \
        --model-id 42 \
        --as-of-date 2024-01-01 \
        --threshold-k 0.10 \
        --features-schema features \
        --features-table my_features \
        --output-dir ./diagnostics_output \
        --project-name "DERFE Electoral Intelligence" \
        [--compare-model-id 43]

Dependencies: psycopg2, scikit-learn, matplotlib, scipy, numpy
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.extras
from scipy import stats

from error_tree import run_analysis as run_error_tree
from visualizations import generate_all_plots
from report_generator import generate_report

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _execute_query(db_url: str, query: str, params: dict | None = None) -> list[dict]:
    with psycopg2.connect(db_url) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params or {})
            return [dict(r) for r in cur.fetchall()]


def _get_feature_columns(
    db_url: str, features_schema: str, features_table: str,
) -> tuple[list[str], list[str]]:
    """Get numeric and categorical feature columns from information_schema."""
    query = """
    SELECT column_name, data_type
    FROM information_schema.columns
    WHERE table_schema = %(schema)s AND table_name = %(table)s
      AND column_name NOT IN ('entity_id', 'as_of_date')
    ORDER BY ordinal_position
    """
    rows = _execute_query(db_url, query, {"schema": features_schema, "table": features_table})

    numeric_types = {"real", "double precision", "integer", "bigint", "numeric", "smallint"}
    numeric_cols = [r["column_name"] for r in rows if r["data_type"] in numeric_types]
    cat_cols = [r["column_name"] for r in rows if r["data_type"] not in numeric_types]

    logger.info("Found %d numeric and %d categorical feature columns", len(numeric_cols), len(cat_cols))
    return numeric_cols, cat_cols


# ---------------------------------------------------------------------------
# Cross-tabs with statistical tests
# ---------------------------------------------------------------------------
def run_crosstabs(
    db_url: str,
    model_id: int,
    as_of_date: str,
    threshold_k: float,
    features_schema: str,
    features_table: str,
) -> list[dict[str, Any]]:
    """Run cross-tab analysis for all numeric features with t-test p-values."""
    numeric_cols, _ = _get_feature_columns(db_url, features_schema, features_table)
    threshold_k_pct = threshold_k * 100

    # Get prioritized vs not-prioritized feature values
    base_query = f"""
    SELECT
        CASE WHEN p.rank_pct <= %(threshold_k_pct)s THEN 1 ELSE 0 END AS prioritized,
        {{col}} AS feature_value
    FROM results.predictions p
    JOIN {features_schema}.{features_table} f
        ON p.entity_id = f.entity_id
        AND f.as_of_date = %(as_of_date)s
    WHERE p.model_id = %(model_id)s
      AND p.as_of_date = %(as_of_date)s
      AND p.label_value IS NOT NULL
      AND {{col}} IS NOT NULL
    """
    params = {
        "model_id": model_id,
        "as_of_date": as_of_date,
        "threshold_k_pct": threshold_k_pct,
    }

    results: list[dict[str, Any]] = []
    for col in numeric_cols:
        try:
            rows = _execute_query(db_url, base_query.format(col=col), params)
            if not rows:
                continue

            prioritized_vals = [r["feature_value"] for r in rows if r["prioritized"] == 1 and r["feature_value"] is not None]
            rest_vals = [r["feature_value"] for r in rows if r["prioritized"] == 0 and r["feature_value"] is not None]

            if not prioritized_vals or not rest_vals:
                continue

            mean_p = sum(prioritized_vals) / len(prioritized_vals)
            mean_r = sum(rest_vals) / len(rest_vals)
            ratio = mean_p / mean_r if mean_r != 0 else None

            # Welch's t-test (unequal variances)
            t_stat, p_value = stats.ttest_ind(prioritized_vals, rest_vals, equal_var=False)

            results.append({
                "feature_name": col,
                "mean_prioritized": float(mean_p),
                "mean_not_prioritized": float(mean_r),
                "ratio": float(ratio) if ratio is not None else None,
                "p_value": float(p_value),
                "t_statistic": float(t_stat),
                "n_prioritized": len(prioritized_vals),
                "n_not_prioritized": len(rest_vals),
            })
        except Exception as e:
            logger.warning("Error processing feature %s: %s", col, e)
            continue

    results.sort(key=lambda r: abs((r["ratio"] or 1) - 1), reverse=True)
    logger.info("Computed cross-tabs for %d features", len(results))
    return results


# ---------------------------------------------------------------------------
# Near-miss analysis
# ---------------------------------------------------------------------------
def run_near_miss(
    db_url: str,
    model_id: int,
    as_of_date: str,
    threshold_k: float,
) -> list[dict]:
    """Run near-miss zone analysis."""
    threshold_k_pct = threshold_k * 100
    near_miss_band = 5  # percentage points above threshold

    query = f"""
    WITH scored AS (
        SELECT
            p.entity_id, p.score, p.label_value, p.rank_pct,
            CASE
                WHEN p.rank_pct <= %(threshold_k_pct)s THEN 'prioritized'
                WHEN p.rank_pct <= %(threshold_k_pct)s + {near_miss_band} THEN 'near_miss'
                ELSE 'population'
            END AS zone
        FROM results.predictions p
        WHERE p.model_id = %(model_id)s
          AND p.as_of_date = %(as_of_date)s
          AND p.label_value IS NOT NULL
    )
    SELECT zone,
           AVG(label_value::float) AS base_rate,
           AVG(score) AS mean_score,
           COUNT(*) AS n
    FROM scored
    GROUP BY zone
    ORDER BY CASE zone WHEN 'prioritized' THEN 1 WHEN 'near_miss' THEN 2 ELSE 3 END
    """
    return _execute_query(db_url, query, {
        "model_id": model_id,
        "as_of_date": as_of_date,
        "threshold_k_pct": threshold_k_pct,
    })


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------
def run_full_diagnostics(
    db_url: str,
    model_id: int,
    as_of_date: str,
    threshold_k: float,
    features_schema: str,
    features_table: str,
    output_dir: Path,
    project_name: str = "Post-Model Diagnostics",
    compare_model_id: int | None = None,
) -> Path:
    """Run the complete diagnostic battery and generate org-mode report."""
    output_dir.mkdir(parents=True, exist_ok=True)
    logger.info("=" * 60)
    logger.info("Post-Model Diagnostics: model=%d, date=%s, k=%.0f%%",
                model_id, as_of_date, threshold_k * 100)
    logger.info("=" * 60)

    # 1. Cross-tabs
    logger.info("--- Step 1/7: Cross-tabs ---")
    crosstab_results = run_crosstabs(
        db_url, model_id, as_of_date, threshold_k, features_schema, features_table,
    )

    # 2. Visualizations (PRK, score dist, calibration, temporal, Jaccard)
    logger.info("--- Step 2/7: Visualizations ---")
    plots = generate_all_plots(
        db_url, model_id, as_of_date, threshold_k, output_dir,
        compare_model_id=compare_model_id,
        crosstab_ratios=crosstab_results,
    )

    # 3. Error tree
    logger.info("--- Step 3/7: Error tree ---")
    error_results = run_error_tree(
        db_url, model_id, as_of_date, threshold_k,
        features_schema, features_table, output_dir,
    )

    # 4. Near-miss analysis
    logger.info("--- Step 4/7: Near-miss analysis ---")
    near_miss_data = run_near_miss(db_url, model_id, as_of_date, threshold_k)

    # 5-7. Generate report
    logger.info("--- Step 5/7: Generating report ---")
    report_path = generate_report(
        model_id=model_id,
        as_of_date=as_of_date,
        threshold_k=threshold_k,
        output_dir=output_dir,
        project_name=project_name,
        crosstab_results=crosstab_results,
        near_miss_data=near_miss_data,
        plots=plots,
    )

    logger.info("=" * 60)
    logger.info("DONE. Report at: %s", report_path)
    logger.info("=" * 60)
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run full post-model diagnostic battery",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example:
    python run_diagnostics.py \\
        --db-url postgresql://localhost:5432/triage \\
        --model-id 42 \\
        --as-of-date 2024-01-01 \\
        --threshold-k 0.10 \\
        --features-schema features \\
        --features-table inspections_aggregation \\
        --output-dir ./diagnostics_model42 \\
        --project-name "Lead Inspections"
        """,
    )
    parser.add_argument("--db-url", required=True, help="PostgreSQL connection URL")
    parser.add_argument("--model-id", type=int, required=True)
    parser.add_argument("--as-of-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--threshold-k", type=float, required=True, help="Top k fraction, e.g. 0.10")
    parser.add_argument("--features-schema", default="features")
    parser.add_argument("--features-table", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--project-name", default="Post-Model Diagnostics")
    parser.add_argument("--compare-model-id", type=int, default=None,
                        help="Second model_id for Jaccard comparison")
    args = parser.parse_args()

    run_full_diagnostics(
        db_url=args.db_url,
        model_id=args.model_id,
        as_of_date=args.as_of_date,
        threshold_k=args.threshold_k,
        features_schema=args.features_schema,
        features_table=args.features_table,
        output_dir=args.output_dir,
        project_name=args.project_name,
        compare_model_id=args.compare_model_id,
    )


if __name__ == "__main__":
    main()
