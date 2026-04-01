"""
visualizations.py — Generate all post-model diagnostic plots.

Reads query results from PostgreSQL and produces matplotlib figures
saved as PNG for embedding in the org-mode report.

Usage:
    python visualizations.py \
        --db-url postgresql://user:pass@host:port/dbname \
        --model-id 42 \
        --as-of-date 2024-01-01 \
        --threshold-k 0.10 \
        --features-schema features \
        --features-table my_features \
        --output-dir /path/to/output

All plots use a clean, muted style suitable for org-mode export to PDF.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # Non-interactive backend
import matplotlib.pyplot as plt
import psycopg2
import psycopg2.extras
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Style
# ---------------------------------------------------------------------------
COLORS = {
    "primary": "#2c5f7c",
    "secondary": "#c0392b",
    "tertiary": "#27ae60",
    "neutral": "#7f8c8d",
    "light": "#ecf0f1",
}

def apply_style() -> None:
    """Apply clean matplotlib style."""
    plt.rcParams.update({
        "figure.figsize": (10, 6),
        "figure.dpi": 150,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "font.size": 11,
        "axes.labelsize": 12,
        "axes.titlesize": 13,
        "legend.frameon": False,
    })


def _execute_query(db_url: str, query: str, params: dict) -> list[dict]:
    """Execute a query and return list of dicts."""
    with psycopg2.connect(db_url) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]


# ---------------------------------------------------------------------------
# 1. Precision-Recall-k Curve
# ---------------------------------------------------------------------------
PRK_SQL = """
WITH scored AS (
    SELECT
        p.entity_id, p.score, p.label_value,
        ntile(100) OVER (ORDER BY p.score DESC) AS pct_bucket
    FROM results.predictions p
    WHERE p.model_id = %(model_id)s
      AND p.as_of_date = %(as_of_date)s
      AND p.label_value IS NOT NULL
)
SELECT
    k_pct,
    SUM(CASE WHEN pct_bucket <= k_pct THEN label_value ELSE 0 END)::float
        / NULLIF(SUM(CASE WHEN pct_bucket <= k_pct THEN 1 ELSE 0 END), 0) AS precision_at_k,
    SUM(CASE WHEN pct_bucket <= k_pct THEN label_value ELSE 0 END)::float
        / NULLIF(SUM(label_value), 0) AS recall_at_k
FROM scored
CROSS JOIN generate_series(1, 100) AS k_pct
GROUP BY k_pct
ORDER BY k_pct
"""


def plot_precision_recall_k(
    db_url: str, model_id: int, as_of_date: str, threshold_k: float, output_dir: Path,
) -> Path:
    """Plot precision and recall vs population percentage k."""
    rows = _execute_query(db_url, PRK_SQL, {"model_id": model_id, "as_of_date": as_of_date})
    k_vals = [r["k_pct"] for r in rows]
    precision = [r["precision_at_k"] or 0 for r in rows]
    recall = [r["recall_at_k"] or 0 for r in rows]

    fig, ax = plt.subplots()
    ax.plot(k_vals, precision, color=COLORS["primary"], linewidth=2, label="Precision")
    ax.plot(k_vals, recall, color=COLORS["secondary"], linewidth=2, label="Recall")
    ax.axvline(x=threshold_k * 100, color=COLORS["neutral"], linestyle="--", linewidth=1,
               label=f"Operational k = {threshold_k:.0%}")
    ax.set_xlabel("Population % (k)")
    ax.set_ylabel("Metric Value")
    ax.set_title("Precision & Recall vs Population k%")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 1.05)
    ax.legend(loc="center right")

    path = output_dir / "prk_curve.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    logger.info("Saved precision-recall-k curve to %s", path)
    return path


# ---------------------------------------------------------------------------
# 2. Score Distributions
# ---------------------------------------------------------------------------
SCORE_DIST_SQL = """
WITH scored AS (
    SELECT p.score, p.label_value,
           width_bucket(p.score, 0, 1, 50) AS score_bin
    FROM results.predictions p
    WHERE p.model_id = %(model_id)s
      AND p.as_of_date = %(as_of_date)s
      AND p.label_value IS NOT NULL
)
SELECT score_bin,
       (score_bin - 1)::float / 50 AS bin_lower,
       score_bin::float / 50 AS bin_upper,
       COUNT(CASE WHEN label_value = 1 THEN 1 END) AS count_positive,
       COUNT(CASE WHEN label_value = 0 THEN 1 END) AS count_negative
FROM scored GROUP BY score_bin ORDER BY score_bin
"""


def plot_score_distributions(
    db_url: str, model_id: int, as_of_date: str, output_dir: Path,
) -> Path:
    """Overlapping histograms of scores for positives and negatives."""
    rows = _execute_query(db_url, SCORE_DIST_SQL, {"model_id": model_id, "as_of_date": as_of_date})
    bin_centers = [(r["bin_lower"] + r["bin_upper"]) / 2 for r in rows]
    pos_counts = [r["count_positive"] for r in rows]
    neg_counts = [r["count_negative"] for r in rows]
    bin_width = 1.0 / 50

    fig, ax = plt.subplots()
    ax.bar(bin_centers, neg_counts, width=bin_width, alpha=0.6,
           color=COLORS["primary"], label="Negative (label=0)")
    ax.bar(bin_centers, pos_counts, width=bin_width, alpha=0.7,
           color=COLORS["secondary"], label="Positive (label=1)")
    ax.set_xlabel("Model Score")
    ax.set_ylabel("Count")
    ax.set_title("Score Distribution by True Label")
    ax.legend()

    path = output_dir / "score_distributions.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    logger.info("Saved score distributions to %s", path)
    return path


# ---------------------------------------------------------------------------
# 3. Calibration (Reliability Diagram)
# ---------------------------------------------------------------------------
CALIBRATION_SQL = """
WITH scored AS (
    SELECT p.score, p.label_value,
           ntile(10) OVER (ORDER BY p.score) AS score_decile
    FROM results.predictions p
    WHERE p.model_id = %(model_id)s
      AND p.as_of_date = %(as_of_date)s
      AND p.label_value IS NOT NULL
)
SELECT score_decile,
       AVG(score) AS mean_predicted,
       AVG(label_value::float) AS observed_rate,
       COUNT(*) AS n_in_decile
FROM scored GROUP BY score_decile ORDER BY score_decile
"""


def plot_calibration(
    db_url: str, model_id: int, as_of_date: str, output_dir: Path,
) -> Path:
    """Reliability diagram: predicted vs observed positive rate."""
    rows = _execute_query(db_url, CALIBRATION_SQL, {"model_id": model_id, "as_of_date": as_of_date})
    predicted = [r["mean_predicted"] for r in rows]
    observed = [r["observed_rate"] for r in rows]

    fig, ax = plt.subplots()
    ax.plot([0, 1], [0, 1], color=COLORS["neutral"], linestyle="--", linewidth=1,
            label="Perfect calibration")
    ax.scatter(predicted, observed, color=COLORS["primary"], s=80, zorder=5)
    ax.plot(predicted, observed, color=COLORS["primary"], linewidth=1.5, alpha=0.7)
    ax.set_xlabel("Mean Predicted Probability")
    ax.set_ylabel("Observed Positive Rate")
    ax.set_title("Calibration (Reliability Diagram)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_aspect("equal")
    ax.legend()

    path = output_dir / "calibration.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    logger.info("Saved calibration diagram to %s", path)
    return path


# ---------------------------------------------------------------------------
# 4. Temporal Stability
# ---------------------------------------------------------------------------
TEMPORAL_SQL = """
SELECT
    p.as_of_date,
    SUM(CASE WHEN p.rank_pct <= %(threshold_k_pct)s THEN p.label_value ELSE 0 END)::float
        / NULLIF(SUM(CASE WHEN p.rank_pct <= %(threshold_k_pct)s THEN 1 ELSE 0 END), 0)
        AS precision_at_k,
    SUM(CASE WHEN p.rank_pct <= %(threshold_k_pct)s THEN p.label_value ELSE 0 END)::float
        / NULLIF(SUM(p.label_value), 0) AS recall_at_k,
    AVG(p.label_value::float) AS base_rate,
    COUNT(*) AS cohort_size
FROM results.predictions p
WHERE p.model_id = %(model_id)s
  AND p.label_value IS NOT NULL
GROUP BY p.as_of_date
ORDER BY p.as_of_date
"""


def plot_temporal_stability(
    db_url: str, model_id: int, threshold_k: float, output_dir: Path,
) -> Path | None:
    """Plot precision and recall across as_of_dates for a fixed model."""
    rows = _execute_query(db_url, TEMPORAL_SQL, {
        "model_id": model_id, "threshold_k_pct": threshold_k * 100,
    })
    if len(rows) < 2:
        logger.info("Only %d as_of_date(s), skipping temporal stability plot", len(rows))
        return None

    dates = [r["as_of_date"] for r in rows]
    precision = [r["precision_at_k"] or 0 for r in rows]
    recall = [r["recall_at_k"] or 0 for r in rows]
    base_rate = [r["base_rate"] or 0 for r in rows]

    fig, ax = plt.subplots()
    ax.plot(dates, precision, color=COLORS["primary"], marker="o", linewidth=2, label="Precision@k")
    ax.plot(dates, recall, color=COLORS["secondary"], marker="s", linewidth=2, label="Recall@k")
    ax.plot(dates, base_rate, color=COLORS["neutral"], linestyle=":", linewidth=1, label="Base rate")
    ax.set_xlabel("as_of_date")
    ax.set_ylabel("Metric Value")
    ax.set_title("Temporal Stability (Fixed Model)")
    ax.legend()
    fig.autofmt_xdate(rotation=45)

    path = output_dir / "temporal_stability.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    logger.info("Saved temporal stability plot to %s", path)
    return path


# ---------------------------------------------------------------------------
# 5. Jaccard vs k curve (if comparing two models)
# ---------------------------------------------------------------------------
JACCARD_K_SQL = """
WITH pa AS (
    SELECT entity_id, rank_pct FROM results.predictions
    WHERE model_id = %(model_id_a)s AND as_of_date = %(as_of_date)s
),
pb AS (
    SELECT entity_id, rank_pct FROM results.predictions
    WHERE model_id = %(model_id_b)s AND as_of_date = %(as_of_date)s
)
SELECT
    k_pct,
    COUNT(DISTINCT CASE WHEN pa.rank_pct <= k_pct AND pb.rank_pct <= k_pct
                        THEN COALESCE(pa.entity_id, pb.entity_id) END)::float
    / NULLIF(
        COUNT(DISTINCT CASE WHEN pa.rank_pct <= k_pct OR pb.rank_pct <= k_pct
                            THEN COALESCE(pa.entity_id, pb.entity_id) END), 0)
    AS jaccard_at_k
FROM generate_series(1, 100) AS k_pct
LEFT JOIN pa ON pa.rank_pct <= k_pct
FULL OUTER JOIN pb ON pa.entity_id = pb.entity_id AND pb.rank_pct <= k_pct
GROUP BY k_pct
ORDER BY k_pct
"""


def plot_jaccard_k(
    db_url: str,
    model_id_a: int,
    model_id_b: int,
    as_of_date: str,
    output_dir: Path,
) -> Path:
    """Plot Jaccard similarity between two models across k values."""
    rows = _execute_query(db_url, JACCARD_K_SQL, {
        "model_id_a": model_id_a, "model_id_b": model_id_b, "as_of_date": as_of_date,
    })
    k_vals = [r["k_pct"] for r in rows]
    jaccard = [r["jaccard_at_k"] or 0 for r in rows]

    fig, ax = plt.subplots()
    ax.plot(k_vals, jaccard, color=COLORS["primary"], linewidth=2)
    ax.axhline(y=1.0, color=COLORS["neutral"], linestyle="--", linewidth=0.8)
    ax.set_xlabel("Population % (k)")
    ax.set_ylabel("Jaccard Index")
    ax.set_title(f"Jaccard Similarity: Model {model_id_a} vs {model_id_b}")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 1.05)

    path = output_dir / "jaccard_k_curve.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    logger.info("Saved Jaccard-k curve to %s", path)
    return path


# ---------------------------------------------------------------------------
# 6. Cross-tab ratio barplot (top N features by ratio magnitude)
# ---------------------------------------------------------------------------
def plot_crosstab_ratios(
    ratios: list[dict], output_dir: Path, top_n: int = 20,
) -> Path:
    """Horizontal bar plot of cross-tab ratios, sorted by magnitude.

    Args:
        ratios: list of dicts with keys 'feature_name' and 'ratio'
                (output of the cross-tab SQL query, collected in Python)
    """
    # Sort by absolute distance from 1.0 (most differentiated first)
    sorted_ratios = sorted(ratios, key=lambda r: abs((r["ratio"] or 1) - 1), reverse=True)[:top_n]
    sorted_ratios.reverse()  # For bottom-to-top display

    names = [r["feature_name"] for r in sorted_ratios]
    values = [r["ratio"] or 1.0 for r in sorted_ratios]
    colors = [COLORS["secondary"] if v > 1 else COLORS["primary"] for v in values]

    fig, ax = plt.subplots(figsize=(10, max(6, len(names) * 0.35)))
    ax.barh(names, values, color=colors, height=0.7)
    ax.axvline(x=1.0, color=COLORS["neutral"], linestyle="--", linewidth=1)
    ax.set_xlabel("Ratio (prioritized / not prioritized)")
    ax.set_title("Cross-tab Ratios: Top Differentiating Features")

    path = output_dir / "crosstab_ratios.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    logger.info("Saved cross-tab ratios plot to %s", path)
    return path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def generate_all_plots(
    db_url: str,
    model_id: int,
    as_of_date: str,
    threshold_k: float,
    output_dir: Path,
    compare_model_id: int | None = None,
    crosstab_ratios: list[dict] | None = None,
) -> dict[str, Path | None]:
    """Generate all diagnostic plots. Returns dict of plot name → file path."""
    apply_style()
    output_dir.mkdir(parents=True, exist_ok=True)

    plots: dict[str, Path | None] = {}
    plots["prk_curve"] = plot_precision_recall_k(db_url, model_id, as_of_date, threshold_k, output_dir)
    plots["score_dist"] = plot_score_distributions(db_url, model_id, as_of_date, output_dir)
    plots["calibration"] = plot_calibration(db_url, model_id, as_of_date, output_dir)
    plots["temporal"] = plot_temporal_stability(db_url, model_id, threshold_k, output_dir)

    if compare_model_id is not None:
        plots["jaccard_k"] = plot_jaccard_k(db_url, model_id, compare_model_id, as_of_date, output_dir)

    if crosstab_ratios:
        plots["crosstab_ratios"] = plot_crosstab_ratios(crosstab_ratios, output_dir)

    logger.info("Generated %d plots in %s", len([v for v in plots.values() if v]), output_dir)
    return plots


def main() -> None:
    parser = argparse.ArgumentParser(description="Post-model diagnostic visualizations")
    parser.add_argument("--db-url", required=True)
    parser.add_argument("--model-id", type=int, required=True)
    parser.add_argument("--as-of-date", required=True)
    parser.add_argument("--threshold-k", type=float, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--compare-model-id", type=int, default=None)
    args = parser.parse_args()

    generate_all_plots(
        db_url=args.db_url,
        model_id=args.model_id,
        as_of_date=args.as_of_date,
        threshold_k=args.threshold_k,
        output_dir=args.output_dir,
        compare_model_id=args.compare_model_id,
    )


if __name__ == "__main__":
    main()
