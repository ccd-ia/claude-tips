#!/usr/bin/env python3
"""Inline SVG charts for ml-partner-report (stdlib only).

Every function returns one ``<svg>`` string that uses the classes and colours of
``references/template.html`` (``.t`` axis text, ``.v`` value labels).
Paste the string inside a ``<figure>``; nothing is linked, so the report stays
self-contained. Size the viewBox to where the chart sits so its text stays at 11 px: 480 wide
inside a ``.dos`` half, 900 wide for a full-width figure (the defaults of ``lines``,
``label_stack`` and ``rayid``). Hover text comes from SVG ``<title>`` elements, without script.

Library use::

    import sys; sys.path.insert(0, str(Path.home() / ".claude/skills/ml-partner-report/scripts"))
    from svg_charts import bars, hbars, lines, label_stack, rayid, legend, num
    from svg_charts import AZUL, AZUL_CLARO, NARANJA, GRIS

CLI, for the Rayid curve straight from triage-pg::

    triage model curve <model_id> --points 100 --json > curve.json
    python3 svg_charts.py rayid curve.json --cut 0.10 > rayid.svg
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Callable, Sequence
from html import escape
from pathlib import Path
from typing import Any

AZUL = "#2F6FB5"
AZUL_CLARO = "#8FB3DC"
NARANJA = "#C2700A"
GRIS = "#9AA0A6"
REJA = "#E4E7EB"
TINTA = "#1F2933"
VERDE = "#1B9A6C"
MORADO = "#8A5BB8"

Fmt = Callable[[float], str]


def pct(v: float) -> str:
    """Format a 0-1 fraction as a Spanish-style percent: ``0.493`` → ``49 %``."""
    x = v * 100
    return f"{x:.1f} %" if 0 < abs(x) < 10 and round(x, 1) != round(x) else f"{x:.0f} %"


def num(v: float) -> str:
    """Format a count with thousands separators."""
    return f"{v:,.0f}"


def _axis(vmax: float, ymax: float | None = None) -> tuple[float, int]:
    """Axis top and number of grid steps: 4 to 7 even steps of 1, 2, 2.5 or 5 x 10^k."""
    if ymax:
        return ymax, 5
    if vmax <= 0:
        return 1.0, 5
    e = 10 ** math.floor(math.log10(vmax))
    for step in (5 * e, 2.5 * e, 2 * e, e, 0.5 * e, 0.25 * e, 0.2 * e, 0.1 * e):
        n = math.ceil(vmax / step - 1e-9)
        if n >= 4:
            return step * n, n
    return vmax, 5


def _grid(
    x0: float, x1: float, y0: float, y1: float, ymax: float, fmt: Fmt, n: int = 5
) -> str:
    """Horizontal grid lines with y-axis labels, ``y0`` the baseline."""
    out = []
    for i in range(n + 1):
        val = ymax * i / n
        y = y0 - (y0 - y1) * i / n
        out.append(
            f'<line x1="{x0}" x2="{x1}" y1="{y:.1f}" y2="{y:.1f}" stroke="{REJA}" stroke-width="1"/>'
            f'<text x="{x0 - 6}" y="{y + 4:.1f}" text-anchor="end" class="t">{escape(fmt(val))}</text>'
        )
    return "".join(out)


def _svg(width: float, height: float, parts: Sequence[str]) -> str:
    """Wrap chart parts in the ``<svg>`` element every chart returns."""
    return f'<svg viewBox="0 0 {width} {height}" role="img">{"".join(parts)}</svg>'


def _xtitle(xtitle: str, x0: float, x1: float, height: float) -> str:
    """The x-axis title centred under the plot, or nothing when ``xtitle`` is empty."""
    if not xtitle:
        return ""
    return (
        f'<text x="{(x0 + x1) / 2:.0f}" y="{height - 6}" text-anchor="middle" '
        f'class="t">{escape(xtitle)}</text>'
    )


def _bar_path(x: float, w: float, y_top: float, y_base: float, r: float = 4) -> str:
    """A vertical bar with rounded top corners."""
    r = min(r, w / 2, max(y_base - y_top, 0))
    return (
        f"M{x:.1f},{y_base:.1f} V{y_top + r:.1f} Q{x:.1f},{y_top:.1f} {x + r:.1f},{y_top:.1f} "
        f"H{x + w - r:.1f} Q{x + w:.1f},{y_top:.1f} {x + w:.1f},{y_top + r:.1f} V{y_base:.1f} Z"
    )


def bars(
    points: Sequence[tuple[str, float]],
    *,
    fmt: Fmt = pct,
    value_fmt: Fmt | None = None,
    ymax: float | None = None,
    label_every: int = 1,
    colors: Sequence[str] | None = None,
    ref: tuple[str, float] | None = None,
    xtitle: str = "",
    width: int = 480,
    height: int = 230,
) -> str:
    """Vertical bars: volume or base rate by period, or the deciles of a list.

    Args:
        points: ``(label, value)`` pairs, left to right.
        fmt: y-axis label format.
        value_fmt: label printed over each bar (default: ``fmt`` without " %").
        ymax: axis maximum; rounded up from the data when omitted.
        label_every: print every n-th x label (long period series).
        colors: one colour per bar (default: all ``AZUL``).
        ref: ``(text, value)`` dashed reference line, e.g. ``("todos: 32 %", 0.32)``.
        xtitle: x-axis title under the labels.
        width: viewBox width.
        height: viewBox height.
    """
    vf = value_fmt or (lambda v: fmt(v).replace(" %", ""))
    top, steps = _axis(max([v for _, v in points] + ([ref[1]] if ref else [])), ymax)
    x0, x1, y1 = 40, width - 8, 16
    y0 = height - 44 if xtitle else height - 30
    slot = (x1 - x0) / len(points)
    w = min(slot * 0.56, 48)
    out = [_grid(x0, x1, y0, y1, top, fmt, n=steps)]
    for i, (lab, v) in enumerate(points):
        cx = x0 + slot * (i + 0.5)
        yt = y0 - (y0 - y1) * v / top
        col = colors[i] if colors else AZUL
        out.append(
            f'<path d="{_bar_path(cx - w / 2, w, yt, y0)}" fill="{col}">'
            f"<title>{escape(lab)}: {escape(fmt(v))}</title></path>"
            f'<text x="{cx:.1f}" y="{yt - 5:.1f}" text-anchor="middle" class="v">{escape(vf(v))}</text>'
        )
        if i % label_every == 0:
            out.append(
                f'<text x="{cx:.1f}" y="{y0 + 15:.1f}" text-anchor="middle" class="t">{escape(lab)}</text>'
            )
    if ref:
        yr = y0 - (y0 - y1) * ref[1] / top
        out.append(
            f'<line x1="{x0}" x2="{x1}" y1="{yr:.1f}" y2="{yr:.1f}" stroke="{GRIS}" stroke-dasharray="5 4"/>'
            f'<text x="{x1}" y="{yr - 5:.1f}" text-anchor="end" class="t">{escape(ref[0])}</text>'
        )
    out.append(_xtitle(xtitle, x0, x1, height))
    return _svg(width, height, out)


def hbars(
    items: Sequence[tuple[str, float]],
    *,
    fmt: Fmt = pct,
    colors: Sequence[str] | None = None,
    xmax: float | None = None,
    label_width: int = 200,
    width: int = 480,
) -> str:
    """Horizontal bars: algorithms that competed, or the model without each feature group.

    Colour rule from the example: ``AZUL`` the chosen model, ``AZUL_CLARO`` the
    rest, ``GRIS`` the random list, ``NARANJA`` a group whose removal moves the
    metric by 2 points or more.
    """
    top = xmax or max(v for _, v in items) * 1.15
    xs, xe = label_width + 8, width - 60
    out = []
    for i, (lab, v) in enumerate(items):
        y = 14 + 26 * i
        xr = xs + (xe - xs) * v / top
        col = colors[i] if colors else AZUL_CLARO
        out.append(
            f'<text x="{label_width}" y="{y + 11}" text-anchor="end" class="t">{escape(lab)}</text>'
            f'<path d="M{xs},{y} H{xr - 4:.1f} Q{xr:.1f},{y} {xr:.1f},{y + 4} V{y + 10} '
            f'Q{xr:.1f},{y + 14} {xr - 4:.1f},{y + 14} H{xs} Z" fill="{col}">'
            f"<title>{escape(lab)}: {escape(fmt(v))}</title></path>"
            f'<text x="{xr + 6:.1f}" y="{y + 11}" class="v">{escape(fmt(v))}</text>'
        )
    return _svg(width, 26 * len(items) + 12, out)


def lines(
    series: Sequence[dict[str, Any]],
    xlabels: Sequence[str],
    *,
    fmt: Fmt = pct,
    ymax: float | None = None,
    label_every: int = 4,
    xtitle: str = "",
    width: int = 900,
    height: int = 330,
) -> str:
    """One line per algorithm across test periods, with hover points.

    Args:
        series: dicts ``{"name", "values", "color", "width"?, "dash"?}``; ``values``
            align with ``xlabels`` (``None`` for a gap). Give the chosen model
            ``width=3.2`` and the random list ``dash="5 4"`` and ``color=GRIS``.
        xlabels: test-period labels.
        fmt: y-axis and hover format.
        ymax: axis maximum.
        label_every: print every n-th x label.
        xtitle: x-axis title.
        width: viewBox width.
        height: viewBox height.
    """
    vals = [v for s in series for v in s["values"] if v is not None]
    top, steps = _axis(max(vals), ymax)
    x0, x1, y1 = 40, width - 8, 12
    y0 = height - 44
    n = len(xlabels)

    def xy(i: int, v: float) -> tuple[float, float]:
        return x0 + 8 + (x1 - x0 - 12) * i / max(n - 1, 1), y0 - (y0 - y1) * v / top

    out = [_grid(x0, x1, y0, y1, top, fmt, n=steps)]
    for s in series:
        pts = [(i, v) for i, v in enumerate(s["values"]) if v is not None]
        coords = " ".join(f"{xy(i, v)[0]:.1f},{xy(i, v)[1]:.1f}" for i, v in pts)
        dash = f' stroke-dasharray="{s["dash"]}"' if s.get("dash") else ""
        out.append(
            f'<polyline fill="none" stroke="{s["color"]}" stroke-width="{s.get("width", 1.6)}"{dash} '
            f'stroke-linejoin="round" stroke-linecap="round" points="{coords}">'
            f"<title>{escape(s['name'])}</title></polyline>"
        )
        for i, v in pts:
            cx, cy = xy(i, v)
            out.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="transparent">'
                f"<title>{escape(s['name'])} · {escape(xlabels[i])}: {escape(fmt(v))}</title></circle>"
            )
    for i, lab in enumerate(xlabels):
        if i % label_every == 0:
            out.append(
                f'<text x="{xy(i, 0)[0]:.1f}" y="{y0 + 16}" text-anchor="middle" class="t">{escape(lab)}</text>'
            )
    out.append(_xtitle(xtitle, x0, x1, height))
    return _svg(width, height, out)


def label_stack(
    periods: Sequence[dict[str, Any]],
    *,
    names: tuple[str, str, str] = ("sí ocurrió", "no ocurrió", "sin etiqueta"),
    label_every: int = 1,
    xtitle: str = "",
    width: int = 900,
    height: int = 260,
) -> str:
    """Stacked 100 % bars of the label by period: positive, negative, unlabeled.

    The point of the chart is that the base rate and the share without a label
    are read side by side: a base rate computed over labeled rows hides how many
    rows never got one.

    Args:
        periods: dicts ``{"label", "pos", "neg", "sin"}`` with row counts
            (``sin`` = cohort rows with no observed outcome; 0 when none).
        names: legend text of the three parts, in the order pos, neg, sin.
        label_every: print every n-th x label.
        xtitle: x-axis title.
        width: viewBox width.
        height: viewBox height.
    """
    x0, x1, y1 = 40, width - 8, 16
    y0 = height - 44 if xtitle else height - 30
    slot = (x1 - x0) / len(periods)
    w = min(slot * 0.62, 48)
    cols = (AZUL, AZUL_CLARO, "#D5D9DE")
    out = [_grid(x0, x1, y0, y1, 1.0, pct)]
    for i, p in enumerate(periods):
        total = p["pos"] + p["neg"] + p.get("sin", 0)
        if total == 0:
            continue
        cx = x0 + slot * (i + 0.5)
        base = y0
        labeled = p["pos"] + p["neg"]
        for part, col, name in zip(("pos", "neg", "sin"), cols, names, strict=True):
            share = p.get(part, 0) / total
            h = (y0 - y1) * share
            if h <= 0:
                continue
            out.append(
                f'<rect x="{cx - w / 2:.1f}" y="{base - h:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{col}">'
                f"<title>{escape(p['label'])} · {escape(name)}: {num(p.get(part, 0))} "
                f"({escape(pct(share))} de la cohorte)</title></rect>"
            )
            base -= h
        # no labeled rows yet (outcome not known): there is no base rate to print
        if labeled:
            y_pos = y0 - (y0 - y1) * p["pos"] / total
            out.append(
                f'<text x="{cx:.1f}" y="{y_pos - 4:.1f}" text-anchor="middle" class="v">'
                f"{escape(pct(p['pos'] / labeled))}</text>"
            )
        if i % label_every == 0:
            out.append(
                f'<text x="{cx:.1f}" y="{y0 + 15:.1f}" text-anchor="middle" class="t">{escape(p["label"])}</text>'
            )
    out.append(_xtitle(xtitle, x0, x1, height))
    return _svg(width, height, out)


def rayid(
    curve: dict[str, Any],
    *,
    cut: float | None = 0.10,
    width: int = 900,
    height: int = 340,
) -> str:
    """The Rayid curve: precision and recall (cobertura) against the share of the cohort flagged.

    Args:
        curve: the object printed by ``triage model curve <id> --json``:
            ``{"base_rate", "population", "points": [{"pct", "prec", "rec", "k", ...}]}``,
            all rates as 0-1 fractions. Ask for ``--points 100`` for a smooth line.
        cut: share of the cohort marked with a vertical line and its two values
            (the working cut of the report); ``None`` for no marker.
        width: viewBox width.
        height: viewBox height.
    """
    pts = sorted(
        (
            p
            for p in curve["points"]
            if p.get("prec") is not None and p.get("rec") is not None
        ),
        key=lambda p: float(p["pct"]),
    )
    if not pts:
        raise ValueError(
            "rayid(): the curve has no points with precision and recall — check that "
            "`triage model curve` ran on a model with labeled test rows"
        )
    base = float(curve["base_rate"])
    x0, x1, y1 = 44, width - 16, 14
    y0 = height - 44

    def xy(px: float, py: float) -> tuple[float, float]:
        return x0 + (x1 - x0) * px, y0 - (y0 - y1) * py

    out = [_grid(x0, x1, y0, y1, 1.0, pct)]
    for i in range(0, 11, 2):
        x = xy(i / 10, 0)[0]
        out.append(
            f'<text x="{x:.1f}" y="{y0 + 16}" text-anchor="middle" class="t">{i * 10} %</text>'
        )
    yb = xy(0, base)[1]
    out.append(
        f'<line x1="{x0}" x2="{x1}" y1="{yb:.1f}" y2="{yb:.1f}" stroke="{GRIS}" stroke-width="1.4" stroke-dasharray="5 4">'
        f"<title>tasa base: {escape(pct(base))}</title></line>"
        f'<text x="{x1}" y="{yb - 5:.1f}" text-anchor="end" class="t">tasa base {escape(pct(base))}</text>'
    )
    for key, col, name in (("prec", AZUL, "precisión"), ("rec", NARANJA, "cobertura")):
        # recall starts at the origin: an empty list reaches no case
        coords = [xy(0, 0)] if key == "rec" else []
        coords += [xy(float(p["pct"]), float(p[key])) for p in pts]
        out.append(
            f'<polyline fill="none" stroke="{col}" stroke-width="2.4" stroke-linejoin="round" '
            f'points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in coords)}"><title>{name}</title></polyline>'
        )
        for p in pts:
            cx, cy = xy(float(p["pct"]), float(p[key]))
            out.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="transparent"><title>{name} con el '
                f"{escape(pct(float(p['pct'])))} de arriba: {escape(pct(float(p[key])))}</title></circle>"
            )
    if cut is not None:
        near = min(pts, key=lambda p: abs(float(p["pct"]) - cut))
        xc = xy(float(near["pct"]), 0)[0]
        _, yp = xy(0, float(near["prec"]))
        _, yr = xy(0, float(near["rec"]))
        out.append(
            f'<line x1="{xc:.1f}" x2="{xc:.1f}" y1="{y1}" y2="{y0}" stroke="{TINTA}" stroke-width="1" stroke-dasharray="2 3"/>'
            f'<circle cx="{xc:.1f}" cy="{yp:.1f}" r="4" fill="{AZUL}"/>'
            f'<circle cx="{xc:.1f}" cy="{yr:.1f}" r="4" fill="{NARANJA}"/>'
            f'<text x="{xc + 7:.1f}" y="{yp - 6:.1f}" class="v">{escape(pct(float(near["prec"])))}</text>'
            f'<text x="{xc + 7:.1f}" y="{yr + 14:.1f}" class="v">{escape(pct(float(near["rec"])))}</text>'
        )
    out.append(
        f'<text x="{(x0 + x1) / 2:.0f}" y="{height - 8}" text-anchor="middle" class="t">'
        "parte de la cohorte señalada, de arriba hacia abajo de la lista</text>"
    )
    return _svg(width, height, out)


def legend(items: Sequence[tuple[str, str]]) -> str:
    """The ``.ley`` legend row placed above a chart: ``[(color, text), ...]``."""
    spans = "".join(
        f'<span><i style="background:{c}"></i>{escape(t)}</span>' for c, t in items
    )
    return f'<div class="ley">{spans}</div>'


def _main() -> int:
    ap = argparse.ArgumentParser(description="SVG charts for ml-partner-report.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rayid", help="Rayid curve from `triage model curve --json`")
    r.add_argument("curve", help="JSON file, or - for stdin")
    r.add_argument(
        "--cut",
        type=float,
        default=0.10,
        help="marked cut as a 0-1 share (default 0.10)",
    )
    args = ap.parse_args()
    raw = (
        sys.stdin.read()
        if args.curve == "-"
        else Path(args.curve).read_text(encoding="utf-8")
    )
    start = raw.find("{")
    if start < 0:
        print(f"svg_charts: no JSON object in {args.curve}", file=sys.stderr)
        return 2
    sys.stdout.write(rayid(json.loads(raw[start:]), cut=args.cut) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
