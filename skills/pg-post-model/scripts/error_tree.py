"""
error_tree.py — Train shallow decision trees on model error classes.

Trains two trees:
  1. FP vs rest: "why does the model over-predict here?"
  2. FN vs rest: "why does the model miss these?"

Extracts human-readable rules for the org-mode report.

Usage:
    python error_tree.py \
        --db-url postgresql://user:pass@host:port/dbname \
        --model-id 42 \
        --as-of-date 2024-01-01 \
        --threshold-k 0.10 \
        --features-schema features \
        --features-table my_features \
        --output-dir /path/to/output
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.extras
from sklearn.tree import DecisionTreeClassifier, export_text

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# SQL: extract error-classified entities with features
# ---------------------------------------------------------------------------
ERROR_EXTRACT_SQL = """
SELECT
    p.entity_id,
    p.score,
    p.label_value,
    p.rank_pct,
    CASE
        WHEN p.rank_pct <= %(threshold_k)s AND p.label_value = 1 THEN 'TP'
        WHEN p.rank_pct <= %(threshold_k)s AND p.label_value = 0 THEN 'FP'
        WHEN p.rank_pct >  %(threshold_k)s AND p.label_value = 1 THEN 'FN'
        WHEN p.rank_pct >  %(threshold_k)s AND p.label_value = 0 THEN 'TN'
    END AS error_class,
    f.*
FROM results.predictions p
JOIN {features_schema}.{features_table} f
    ON p.entity_id = f.entity_id
    AND f.as_of_date = %(as_of_date)s
WHERE p.model_id = %(model_id)s
  AND p.as_of_date = %(as_of_date)s
  AND p.label_value IS NOT NULL
"""

# Columns to exclude from features (metadata, not predictors)
EXCLUDE_COLS = {"entity_id", "as_of_date", "score", "label_value", "rank_pct", "error_class"}


def fetch_error_data(
    db_url: str,
    model_id: int,
    as_of_date: str,
    threshold_k: float,
    features_schema: str,
    features_table: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Fetch error-classified data with features from Triage DB."""
    query = ERROR_EXTRACT_SQL.format(
        features_schema=features_schema,
        features_table=features_table,
    )
    params = {
        "model_id": model_id,
        "as_of_date": as_of_date,
        "threshold_k": threshold_k * 100,  # rank_pct is 0-100 in Triage
    }
    with psycopg2.connect(db_url) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params)
            rows = [dict(r) for r in cur.fetchall()]

    if not rows:
        raise ValueError("No rows returned. Check model_id, as_of_date, threshold_k.")

    # Identify feature columns (everything not in EXCLUDE_COLS)
    all_cols = set(rows[0].keys())
    feature_cols = sorted(all_cols - EXCLUDE_COLS)
    logger.info("Fetched %d rows with %d feature columns", len(rows), len(feature_cols))
    return rows, feature_cols


def prepare_matrices(
    rows: list[dict[str, Any]],
    feature_cols: list[str],
    target_class: str,
) -> tuple[list[list[float]], list[int]]:
    """Build X, y for binary classification: target_class vs rest.

    Handles missing values by replacing None with 0.0 (conservative imputation).
    """
    X: list[list[float]] = []
    y: list[int] = []
    for row in rows:
        features = [float(row[c]) if row[c] is not None else 0.0 for c in feature_cols]
        label = 1 if row["error_class"] == target_class else 0
        X.append(features)
        y.append(label)
    n_positive = sum(y)
    logger.info("Target class '%s': %d positive out of %d total", target_class, n_positive, len(y))
    return X, y


def train_error_tree(
    X: list[list[float]],
    y: list[int],
    feature_cols: list[str],
    max_depth: int = 4,
    min_samples_leaf: int = 50,
) -> tuple[DecisionTreeClassifier, str]:
    """Train a shallow decision tree and extract text rules."""
    tree = DecisionTreeClassifier(
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        class_weight="balanced",  # handle imbalanced error classes
        random_state=42,
    )
    tree.fit(X, y)
    rules_text = export_text(tree, feature_names=feature_cols, max_depth=max_depth)
    return tree, rules_text


def extract_leaf_rules(
    tree: DecisionTreeClassifier,
    feature_cols: list[str],
) -> list[dict[str, Any]]:
    """Extract leaf-level rules with class probabilities for structured output."""
    from sklearn.tree import _tree

    tree_ = tree.tree_
    rules: list[dict[str, Any]] = []

    def recurse(node: int, path: list[str]) -> None:
        if tree_.feature[node] != _tree.TREE_UNDEFINED:
            name = feature_cols[tree_.feature[node]]
            threshold = round(float(tree_.threshold[node]), 4)
            recurse(tree_.children_left[node], path + [f"{name} <= {threshold}"])
            recurse(tree_.children_right[node], path + [f"{name} > {threshold}"])
        else:
            # Leaf node
            value = tree_.value[node][0]
            total = sum(value)
            prob_target = round(float(value[1]) / total, 4) if total > 0 else 0.0
            rules.append({
                "conditions": path,
                "n_samples": int(total),
                "prob_target_class": prob_target,
            })

    recurse(0, [])
    # Sort by probability descending — most error-prone leaves first
    rules.sort(key=lambda r: r["prob_target_class"], reverse=True)
    return rules


def run_analysis(
    db_url: str,
    model_id: int,
    as_of_date: str,
    threshold_k: float,
    features_schema: str,
    features_table: str,
    output_dir: Path,
    max_depth: int = 4,
    min_samples_leaf: int = 50,
) -> dict[str, Any]:
    """Run full error tree analysis for FP and FN."""
    output_dir.mkdir(parents=True, exist_ok=True)
    rows, feature_cols = fetch_error_data(
        db_url, model_id, as_of_date, threshold_k, features_schema, features_table,
    )

    results: dict[str, Any] = {}
    for target_class in ("FP", "FN"):
        logger.info("=== Training error tree for %s ===", target_class)
        X, y = prepare_matrices(rows, feature_cols, target_class)

        if sum(y) < min_samples_leaf:
            logger.warning(
                "Only %d %s cases — too few for reliable tree. Skipping.", sum(y), target_class,
            )
            results[target_class] = {"status": "skipped", "reason": "too_few_cases", "n": sum(y)}
            continue

        tree, rules_text = train_error_tree(X, y, feature_cols, max_depth, min_samples_leaf)
        leaf_rules = extract_leaf_rules(tree, feature_cols)

        # Save outputs
        rules_path = output_dir / f"error_tree_{target_class}_rules.txt"
        rules_path.write_text(rules_text)

        json_path = output_dir / f"error_tree_{target_class}_leaves.json"
        json_path.write_text(json.dumps(leaf_rules, indent=2))

        # Feature importances from the tree
        importances = {
            col: round(float(imp), 4)
            for col, imp in zip(feature_cols, tree.feature_importances_)
            if imp > 0
        }
        importances_sorted = dict(sorted(importances.items(), key=lambda x: x[1], reverse=True))

        results[target_class] = {
            "status": "ok",
            "n_target": sum(y),
            "n_total": len(y),
            "rules_text_path": str(rules_path),
            "leaves_json_path": str(json_path),
            "tree_depth": tree.get_depth(),
            "n_leaves": tree.get_n_leaves(),
            "top_features": dict(list(importances_sorted.items())[:10]),
            "top_error_rules": leaf_rules[:5],  # Top 5 most error-prone leaves
        }
        logger.info(
            "%s tree: depth=%d, leaves=%d, top features: %s",
            target_class, tree.get_depth(), tree.get_n_leaves(),
            list(importances_sorted.keys())[:5],
        )

    # Save combined results
    summary_path = output_dir / "error_tree_summary.json"
    summary_path.write_text(json.dumps(results, indent=2))
    logger.info("Summary written to %s", summary_path)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Error tree analysis for Triage models")
    parser.add_argument("--db-url", required=True, help="PostgreSQL connection URL")
    parser.add_argument("--model-id", type=int, required=True)
    parser.add_argument("--as-of-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--threshold-k", type=float, required=True, help="Top k fraction, e.g. 0.10")
    parser.add_argument("--features-schema", default="features")
    parser.add_argument("--features-table", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--max-depth", type=int, default=4)
    parser.add_argument("--min-samples-leaf", type=int, default=50)
    args = parser.parse_args()

    run_analysis(
        db_url=args.db_url,
        model_id=args.model_id,
        as_of_date=args.as_of_date,
        threshold_k=args.threshold_k,
        features_schema=args.features_schema,
        features_table=args.features_table,
        output_dir=args.output_dir,
        max_depth=args.max_depth,
        min_samples_leaf=args.min_samples_leaf,
    )


if __name__ == "__main__":
    main()
