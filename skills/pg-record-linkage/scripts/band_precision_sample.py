#!/usr/bin/env python3
"""Stratified band sampling for record-linkage threshold calibration.

Thresholds are measurements, not preferences. This script implements the two
halves of the measurement:

  draw   — pull a fixed-seed stratified sample of candidate pairs, one stratum
           per score band, and write a labeling sheet (CSV).
  score  — read the labeled sheet back and report precision per band with a
           Wilson confidence interval, so a 100%-on-10-samples band is not
           mistaken for certainty.

Label each row TRUE / FALSE / AMBIG. AMBIG is a real answer and is reported
separately: folding it into either side fabricates precision.

Usage
-----
  uv run python band_precision_sample.py draw \
      --table matching.link_candidates \
      --entity-type person \
      --bands 0.88,0.90,0.92,0.93,0.94,0.95,1.01 \
      --per-band 10 --seed 42 --out sample_person.csv

  # ... label the `label` column by hand ...

  uv run python band_precision_sample.py score --in sample_person.csv

Connection comes from the standard PG* environment variables (or DATABASE_URL)
loaded by direnv. Nothing is hardcoded and there are no convenience defaults —
connecting to the wrong database silently is worse than failing.

The candidate table is expected to expose: a score column, an entity-type
column, and two name columns for display. Override the names with the flags if
your schema differs.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import sys

import psycopg
from psycopg.rows import dict_row

VALID_LABELS = {"TRUE", "FALSE", "AMBIG"}


def connection_string() -> str:
    """Build a connection string from the environment, or fail loudly.

    direnv loads these from the project's .envrc. If they are absent the fix is
    in .envrc — not a fallback to localhost, which would connect to whatever
    database happens to be running and produce plausible wrong numbers.
    """
    if url := os.environ.get("DATABASE_URL"):
        return url
    missing = [v for v in ("PGHOST", "PGDATABASE") if not os.environ.get(v)]
    if missing:
        raise SystemExit(
            f"Missing database configuration: {', '.join(missing)} unset and no "
            "DATABASE_URL. Verify direnv loaded .envrc in this directory "
            "(`direnv allow`), then retry."
        )
    return ""  # libpq reads PG* from the environment itself


def draw(args: argparse.Namespace) -> None:
    edges = [float(x) for x in args.bands.split(",")]
    if len(edges) < 2:
        raise SystemExit("--bands needs at least two edges, e.g. 0.88,0.90,0.95")
    if edges != sorted(edges):
        raise SystemExit(f"--bands must be ascending, got {edges}")

    rows: list[dict[str, object]] = []
    with psycopg.connect(connection_string()) as conn:
        # setseed makes random() reproducible within the session, so the same
        # --seed re-draws the same sample and someone else can check the labels.
        conn.execute("select setseed(%s)", (args.seed / 2**31,))
        for lo, hi in zip(edges, edges[1:]):
            query = f"""
                select %(lo)s::numeric as band_lo,
                       %(hi)s::numeric as band_hi,
                       {args.id_a} as id_a,
                       {args.id_b} as id_b,
                       {args.name_a} as name_a,
                       {args.name_b} as name_b,
                       {args.score} as score
                  from {args.table}
                 where {args.entity_col} = %(etype)s
                   and {args.score} >= %(lo)s
                   and {args.score} <  %(hi)s
                 order by random()
                 limit %(n)s
            """
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    query,
                    {"lo": lo, "hi": hi, "etype": args.entity_type, "n": args.per_band},
                )
                band_rows = cur.fetchall()
            if len(band_rows) < args.per_band:
                print(
                    f"note: band [{lo}, {hi}) yielded {len(band_rows)} pairs, "
                    f"fewer than the requested {args.per_band}",
                    file=sys.stderr,
                )
            rows.extend(band_rows)

    if not rows:
        raise SystemExit(
            f"No candidate pairs found in {args.table} for entity type "
            f"'{args.entity_type}' across bands {args.bands}. Check the entity "
            "type spelling and that the matcher has run."
        )

    fields = [
        "band_lo",
        "band_hi",
        "id_a",
        "id_b",
        "name_a",
        "name_b",
        "score",
        "label",
        "note",
    ]
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "label": "", "note": ""})

    print(
        f"Wrote {len(rows)} pairs to {args.out} (seed={args.seed}). "
        f"Label each row TRUE / FALSE / AMBIG, then run: score --in {args.out}"
    )


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval — honest about small n, unlike the naive interval."""
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    margin = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return (max(0.0, center - margin), min(1.0, center + margin))


def score(args: argparse.Namespace) -> None:
    with open(args.infile, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    unlabeled = [r for r in rows if r["label"].strip().upper() not in VALID_LABELS]
    if unlabeled:
        raise SystemExit(
            f"{len(unlabeled)} of {len(rows)} rows are unlabeled or carry an "
            f"unrecognized label. Valid labels: {', '.join(sorted(VALID_LABELS))}. "
            f"First offender: {unlabeled[0]['name_a']} / {unlabeled[0]['name_b']} "
            f"→ '{unlabeled[0]['label']}'"
        )

    bands: dict[tuple[str, str], dict[str, int]] = {}
    for row in rows:
        key = (row["band_lo"], row["band_hi"])
        counts = bands.setdefault(key, {"TRUE": 0, "FALSE": 0, "AMBIG": 0})
        counts[row["label"].strip().upper()] += 1

    print(
        f"{'band':<16} {'TRUE':>5} {'FALSE':>6} {'AMBIG':>6} {'precision':>10} {'95% CI':>16}"
    )
    print("-" * 64)
    for (lo, hi), c in sorted(bands.items(), key=lambda kv: float(kv[0][0])):
        strict_n = c["TRUE"] + c["FALSE"]
        precision = c["TRUE"] / strict_n if strict_n else float("nan")
        low, high = wilson(c["TRUE"], strict_n)
        band = f"[{float(lo):.2f}, {float(hi):.2f})"
        print(
            f"{band:<16} {c['TRUE']:>5} {c['FALSE']:>6} {c['AMBIG']:>6} "
            f"{precision:>9.0%} {f'[{low:.0%}, {high:.0%}]':>16}"
        )

    print(
        "\nPrecision excludes AMBIG from the denominator. A band with a wide CI "
        "is not calibrated — draw more samples there before moving a threshold "
        "onto its boundary."
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)

    d = sub.add_parser("draw", help="draw a stratified sample for labeling")
    d.add_argument(
        "--table",
        required=True,
        help="candidate pairs table, e.g. matching.link_candidates",
    )
    d.add_argument("--entity-type", required=True)
    d.add_argument(
        "--bands", required=True, help="ascending comma-separated score edges"
    )
    d.add_argument("--per-band", type=int, default=10)
    d.add_argument("--seed", type=int, default=42)
    d.add_argument("--out", required=True)
    d.add_argument("--score", default="score", help="score column name")
    d.add_argument("--entity-col", default="entity_type")
    d.add_argument("--id-a", default="id_a")
    d.add_argument("--id-b", default="id_b")
    d.add_argument("--name-a", default="name_a")
    d.add_argument("--name-b", default="name_b")
    d.set_defaults(func=draw)

    s = sub.add_parser("score", help="report precision per band from a labeled sheet")
    s.add_argument("--in", dest="infile", required=True)
    s.set_defaults(func=score)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
