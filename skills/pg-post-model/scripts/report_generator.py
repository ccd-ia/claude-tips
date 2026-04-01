"""
report_generator.py — Assemble org-mode post-model diagnostic report.

Reads SQL results, error tree output, and plot paths to produce a
comprehensive .org file with embedded images and structured findings.

Usage:
    python report_generator.py \
        --model-id 42 \
        --as-of-date 2024-01-01 \
        --threshold-k 0.10 \
        --output-dir /path/to/output \
        --project-name "DERFE Electoral Intelligence"
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _org_table(headers: list[str], rows: list[list[str]]) -> str:
    """Generate an org-mode table from headers and rows."""
    lines = []
    header_line = "| " + " | ".join(headers) + " |"
    separator = "|" + "+".join(["-" * (len(h) + 2) for h in headers]) + "|"
    lines.append(header_line)
    lines.append(separator)
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def _org_image_attrs(
    width: str = "0.7\\textwidth",
    caption: str = "",
    name: str = "",
) -> list[str]:
    """Return org-mode image attribute lines."""
    return [
        f"#+attr_latex: :width {width} :placement [H] :float nil",
        "#+attr_org: :width 800",
        "#+attr_html: :width 600px",
        f"#+caption: {caption}",
        f"#+name: fig:{name}",
    ]


def _org_table_attrs(
    align: str,
    caption: str = "",
    name: str = "",
) -> list[str]:
    """Return org-mode table attribute lines."""
    return [
        "#+latex: \\rowcolors[]{1}{}{gray!10}",
        "#+attr_latex: :placement [H]",
        f"#+attr_latex: :environment tabular :font \\small :center t :booktabs t :rmlines t :align {align}",
        f"#+caption: {caption}",
        f"#+name: tbl:{name}",
    ]


def _section_crosstabs(crosstab_results: list[dict], threshold_k: float) -> str:
    """Format cross-tab results as org-mode section."""
    lines = [
        f"** Cross-tabs (k = {threshold_k:.0%})",
        "",
        "Ratio = mean(feature | prioritized) / mean(feature | not prioritized).",
        "Ratio > 1 means the model over-represents this feature among prioritized entities.",
        "",
    ]
    if not crosstab_results:
        lines.append("/No cross-tab results available./")
        return "\n".join(lines)

    lines.extend(
        _org_table_attrs(
            align="L{0.25\\textwidth}|R{0.12\\textwidth}|R{0.12\\textwidth}|R{0.10\\textwidth}|R{0.10\\textwidth}|C{0.08\\textwidth}",
            caption="Cross-tab ratios between prioritized and non-prioritized entities",
            name="crosstabs",
        )
    )
    lines.append("")

    # Sort by ratio distance from 1
    sorted_results = sorted(
        crosstab_results,
        key=lambda r: abs((r.get("ratio") or 1) - 1),
        reverse=True,
    )

    headers = ["Feature", "Mean (prior.)", "Mean (rest)", "Ratio", "p-value", "Signal"]
    rows = []
    for r in sorted_results[:30]:  # Top 30
        ratio = r.get("ratio")
        ratio_str = f"{ratio:.2f}x" if ratio else "N/A"
        p_val = r.get("p_value")
        p_str = f"{p_val:.4f}" if p_val is not None else "—"
        signal = ""
        if ratio and p_val is not None:
            if abs(ratio - 1) > 1 and p_val < 0.05:
                signal = "***"
            elif abs(ratio - 1) > 0.5 and p_val < 0.05:
                signal = "**"
            elif p_val < 0.05:
                signal = "*"
        rows.append(
            [
                r.get("feature_name", "?"),
                f"{r.get('mean_prioritized', 0):.4f}",
                f"{r.get('mean_not_prioritized', 0):.4f}",
                ratio_str,
                p_str,
                signal,
            ]
        )
    lines.append(_org_table(headers, rows))
    lines.append("")
    lines.append(
        "Signal: *** ratio > 2x & p < 0.05, ** ratio > 1.5x & p < 0.05, * p < 0.05"
    )
    return "\n".join(lines)


def _section_prk(plots: dict[str, Path | None], threshold_k: float) -> str:
    """Format precision-recall-k section."""
    lines = [
        f"** Precision-Recall vs k (operational k = {threshold_k:.0%})",
        "",
    ]
    prk_path = plots.get("prk_curve")
    if prk_path and prk_path.exists():
        lines.extend(
            _org_image_attrs(
                caption="Precision and recall as a function of population percentage k",
                name="prk-curve",
            )
        )
        lines.append(f"[[file:{prk_path}]]")
    else:
        lines.append("/Plot not available./")
    lines.append("")
    lines.append("*** Interpretation notes")
    lines.append("- Flattening point: where the model stops discriminating")
    lines.append("- Vertical line: operational intervention capacity")
    lines.append(
        "- If recall plateaus before k, remaining positives are invisible to the model"
    )
    return "\n".join(lines)


def _section_score_dist(plots: dict[str, Path | None]) -> str:
    lines = ["** Score Distributions", ""]
    path = plots.get("score_dist")
    if path and path.exists():
        lines.extend(
            _org_image_attrs(
                caption="Score distributions by true label (positive vs negative)",
                name="score-distributions",
            )
        )
        lines.append(f"[[file:{path}]]")
    else:
        lines.append("/Plot not available./")
    lines.append("")
    lines.append("*** What to look for")
    lines.append("- High overlap → low separability ceiling")
    lines.append("- Bimodality → distinct subpopulations")
    lines.append("- Long tail of negatives in high scores → systematic FP group")
    return "\n".join(lines)


def _section_calibration(plots: dict[str, Path | None]) -> str:
    lines = ["** Calibration", ""]
    path = plots.get("calibration")
    if path and path.exists():
        lines.extend(
            _org_image_attrs(
                width="0.5\\textwidth",
                caption="Calibration reliability diagram (predicted vs observed rate)",
                name="calibration",
            )
        )
        lines.append(f"[[file:{path}]]")
    else:
        lines.append("/Plot not available./")
    lines.append("")
    lines.append("*** Note")
    lines.append("If scores are used only for ranking (most Triage use cases),")
    lines.append("calibration is informational. Only actionable if scores are")
    lines.append("communicated as probabilities to decision-makers.")
    return "\n".join(lines)


def _section_error_tree(output_dir: Path) -> str:
    """Format error tree findings."""
    lines = ["** Error Analysis (Decision Trees)", ""]

    summary_path = output_dir / "error_tree_summary.json"
    if not summary_path.exists():
        lines.append("/Error tree results not found./")
        return "\n".join(lines)

    summary = json.loads(summary_path.read_text())

    for target_class in ("FP", "FN"):
        result = summary.get(target_class, {})
        label = "False Positives" if target_class == "FP" else "False Negatives"
        lines.append(f"*** {label} ({target_class})")
        lines.append("")

        if result.get("status") == "skipped":
            lines.append(
                f"/Skipped: {result.get('reason', 'unknown')} (n={result.get('n', '?')})/"
            )
            lines.append("")
            continue

        lines.append(
            f"- n_{target_class} = {result.get('n_target', '?')} of {result.get('n_total', '?')} total"
        )
        lines.append(
            f"- Tree depth = {result.get('tree_depth', '?')}, leaves = {result.get('n_leaves', '?')}"
        )
        lines.append("")

        # Top features by importance in the error tree
        top_feats = result.get("top_features", {})
        if top_feats:
            lines.append("**** Features most predictive of this error class")
            headers = ["Feature", "Importance"]
            rows = [[k, f"{v:.4f}"] for k, v in top_feats.items()]
            lines.append(_org_table(headers, rows))
            lines.append("")

        # Top error-prone rules
        top_rules = result.get("top_error_rules", [])
        if top_rules:
            lines.append(f"**** Highest-probability {target_class} rules")
            for i, rule in enumerate(top_rules, 1):
                prob = rule.get("prob_target_class", 0)
                n = rule.get("n_samples", 0)
                conditions = " AND ".join(rule.get("conditions", []))
                lines.append(
                    f"***** Rule {i} (P({target_class}) = {prob:.2f}, n = {n})"
                )
                lines.append("#+begin_example")
                lines.append(conditions)
                lines.append("#+end_example")
                lines.append("")

        # Full tree rules
        rules_path = output_dir / f"error_tree_{target_class}_rules.txt"
        if rules_path.exists():
            lines.append(f"**** Full tree (see {rules_path.name})")
            lines.append(f'#+include: "{rules_path}" example')
            lines.append("")

    return "\n".join(lines)


def _section_near_miss(near_miss_data: list[dict] | None) -> str:
    lines = ["** Near-Miss Analysis", ""]
    if not near_miss_data:
        lines.append("/Near-miss data not available./")
        return "\n".join(lines)

    lines.extend(
        _org_table_attrs(
            align="L{0.20\\textwidth}|R{0.15\\textwidth}|R{0.15\\textwidth}|R{0.10\\textwidth}",
            caption="Near-miss zone statistics",
            name="near-miss",
        )
    )
    lines.append("")

    headers = ["Zone", "Base Rate", "Mean Score", "N"]
    rows = [
        [r["zone"], f"{r['base_rate']:.4f}", f"{r['mean_score']:.4f}", str(r["n"])]
        for r in near_miss_data
    ]
    lines.append(_org_table(headers, rows))
    lines.append("")
    lines.append("*** Interpretation")
    lines.append("- If near_miss base rate ≈ prioritized → threshold is fragile")
    lines.append("- If near_miss base rate ≈ population → threshold is robust")
    return "\n".join(lines)


def _section_temporal(plots: dict[str, Path | None]) -> str:
    lines = ["** Temporal Stability", ""]
    path = plots.get("temporal")
    if path and path.exists():
        lines.extend(
            _org_image_attrs(
                caption="Precision and recall stability across temporal splits",
                name="temporal-stability",
            )
        )
        lines.append(f"[[file:{path}]]")
    else:
        lines.append(
            "/Only one as_of_date available — temporal analysis not applicable./"
        )
    return "\n".join(lines)


def _section_actions() -> str:
    """Pre-populated action items template."""
    return """** Action Items

*** Data product changes
- [ ] Feature engineering:
- [ ] Label refinement:
- [ ] Cohort changes:

*** Model changes
- [ ] Algorithm/hyperparameter:
- [ ] Interaction features:
- [ ] Subpopulation models:

*** Operational decisions
- [ ] Threshold recommendation:
- [ ] Program dimensioning:
- [ ] Communication to decision-maker:

*** Follow-up investigations
- [ ] Suspicious cross-tab ratios:
- [ ] Error tree subgroups:
- [ ] Temporal concerns:
"""


def generate_report(
    model_id: int,
    as_of_date: str,
    threshold_k: float,
    output_dir: Path,
    project_name: str = "Post-Model Diagnostics",
    crosstab_results: list[dict] | None = None,
    near_miss_data: list[dict] | None = None,
    plots: dict[str, Path | None] | None = None,
) -> Path:
    """Assemble the full org-mode diagnostic report."""
    plots = plots or {}
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    sections = [
        f"#+TITLE: {project_name} — Post-Model Diagnostic Report",
        "#+AUTHOR: Adolfo De Unánue",
        f"#+DATE: {now}",
        "#+KEYWORDS: post-modeling, diagnostics, error-tree, calibration, Triage",
        "#+LANGUAGE: en",
        "#+THEME: navy-gold",
        "#+OPTIONS: toc:1 tags:nil ^:nil ':t H:4 prop:nil todo:nil email:t num:3",
        "#+OPTIONS: eval:never-export",
        "#+PROPERTY: header-args :eval never-export :exports results",
        "",
        "* Parameters",
        f"- Model ID: {model_id}",
        f"- as_of_date: {as_of_date}",
        f"- Threshold k: {threshold_k:.0%}",
        f"- Generated: {now}",
        "",
        "* Diagnostic Results",
        "",
        _section_crosstabs(crosstab_results or [], threshold_k),
        "",
        _section_prk(plots, threshold_k),
        "",
        _section_score_dist(plots),
        "",
        _section_calibration(plots),
        "",
        _section_error_tree(output_dir),
        "",
        _section_near_miss(near_miss_data),
        "",
        _section_temporal(plots),
        "",
        "* Recommendations",
        "",
        _section_actions(),
    ]

    report_path = output_dir / f"post_model_report_{model_id}_{as_of_date}.org"
    report_path.write_text("\n".join(sections))
    logger.info("Report written to %s", report_path)
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate org-mode post-model report")
    parser.add_argument("--model-id", type=int, required=True)
    parser.add_argument("--as-of-date", required=True)
    parser.add_argument("--threshold-k", type=float, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--project-name", default="Post-Model Diagnostics")
    args = parser.parse_args()

    # When run standalone, generates report skeleton without data
    # (useful for template inspection)
    generate_report(
        model_id=args.model_id,
        as_of_date=args.as_of_date,
        threshold_k=args.threshold_k,
        output_dir=args.output_dir,
        project_name=args.project_name,
    )


if __name__ == "__main__":
    main()
