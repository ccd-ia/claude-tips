#!/usr/bin/env python3
"""Check org files against the house conventions in ../SKILL.md.

Mechanical pass for the `org-fix` skill. It reports; it does not repair. The
skill applies the fixes and runs this again until nothing above INFO is left —
the same audit, rewrite, re-audit loop as the register checkers
(`check-natural.py`, `check-english.py`), with the same report shape and exit
codes.

Sections checked (numbers follow SKILL.md):
    1   required headers           ERROR  (INFO for deliberate overrides)
    2   image attributes           WARN
    3   table attributes           WARN
    4   babel block #+name:        WARN   (INFO: block without a language)
    4b  lowercase keywords         WARN
    5   style                      INFO
    6   content under a * heading  ERROR
    7   macros                     WARN
    8   SETUPFILE redundancy       WARN   (INFO when the setup file is missing)
    9   beamer code frames         WARN

Two readings of SKILL.md that the prose leaves open, made explicit here:
- Section 1 checks the EFFECTIVE options: a required key the SETUPFILE already
  sets to the required value is satisfied, because Section 8 strips it from the
  file. A required key the file sets to another value is an override (INFO).
- Reports (`#+latex_class: corporate-report`) are exempt from #+theme: and the
  teaching SETUPFILE, as the SETUPFILE gating note requires.
- Section 6 skips headings tagged :noexport: and COMMENT headings; nothing under
  them reaches an export.

Scope: .org files only. A directory argument is searched recursively for *.org,
skipping archive/ and ai-docs/ directories, TODO.org, *.org_archive and
*.org.bak. A file named explicitly is always checked.

Usage:
    check-org.py FILE_OR_DIR [...]
    check-org.py --json FILE
    check-org.py --strict docs/          # exit 1 on WARN too
    cat file.org | check-org.py -

Exit codes:
    0  checked (findings may be present)
    1  at least one ERROR (with --strict: at least one ERROR or WARN)
    2  out of scope
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

AUTHOR = "Adolfo De Unánue"
LANGUAGES = {"es", "en"}
THEMES = {
    "navy-gold",
    "burgundy-blush",
    "indigo-yellow",
    "forest-mint",
    "space-life",
    "minimal-navy",
    "minimal-burgundy",
    "minimal-forest",
    "minimal-indigo",
}
TEACHING_SETUP = "~/.config/org/export.setup"
REQUIRED_OPTIONS = {
    "toc": "1",
    "tags": "nil",
    "^": "nil",
    "'": "t",
    "H": "4",
    "prop": "nil",
    "todo": "nil",
    "email": "t",
    "num": "3",
}
REPORT_CLASS = "corporate-report"
VERBATIM = {"src", "example", "export", "comment"}
ROWCOLORS = r"\rowcolors[]{1}{}{theme-table-row}"
LEGACY_ROWCOLORS = r"\rowcolors[]{1}{}{gray!10}"
IMAGE_EXT = ("png", "jpg", "jpeg", "svg", "pdf", "gif", "webp")
LONG_TABLE_ROWS = 25
CODE_MACROS = {"bluecode", "redcode", "greencode", "blackcode"}

KEYWORD_RE = re.compile(r"^\s*#\+([A-Za-z_][\w-]*)(\[[^\]]*\])?:\s?(.*)$")
BLOCK_RE = re.compile(r"^\s*#\+(begin|end)_(\S+)", re.IGNORECASE)
HEADING_RE = re.compile(r"^(\*+)\s+(.*)$")
IMAGE_RE = re.compile(
    r"^\s*\[\[(?:file:)?[^\]\[]+\.(?:" + "|".join(IMAGE_EXT) + r")\]\]\s*$",
    re.IGNORECASE,
)
MACRO_RE = re.compile(r"\{\{\{([\w-]+)(?:\((.*?)\))?\}\}\}")
WIDTH_RE = re.compile(r"\{\s*([\d.]+)\s*\\(?:textwidth|linewidth)\s*\}")
DRAWER_LINE_RE = re.compile(r"^\s*:[\w-]+:")
PLANNING_RE = re.compile(r"^\s*(SCHEDULED|DEADLINE|CLOSED):")


@dataclass
class Finding:
    severity: str
    line: int
    rule: str
    message: str


@dataclass
class Doc:
    path: Path | None
    lines: list[str]
    verbatim: list[bool] = field(default_factory=list)  # body line of a verbatim block
    in_export: list[bool] = field(default_factory=list)  # body line of #+begin_export


# --------------------------------------------------------------------------- parsing


def parse(text: str, path: Path | None) -> Doc:
    doc = Doc(path=path, lines=text.splitlines())
    open_kind: str | None = None
    for line in doc.lines:
        m = BLOCK_RE.match(line)
        if open_kind is None:
            doc.verbatim.append(False)
            doc.in_export.append(False)
            if m and m.group(1).lower() == "begin" and m.group(2).lower() in VERBATIM:
                open_kind = m.group(2).lower()
        else:
            if m and m.group(1).lower() == "end" and m.group(2).lower() == open_kind:
                doc.verbatim.append(False)
                doc.in_export.append(False)
                open_kind = None
            else:
                doc.verbatim.append(True)
                doc.in_export.append(open_kind == "export")
    return doc


def keyword(line: str) -> tuple[str, str] | None:
    m = KEYWORD_RE.match(line)
    return (m.group(1), m.group(3).strip()) if m else None


def first_heading(doc: Doc) -> int:
    for i, line in enumerate(doc.lines):
        if not doc.verbatim[i] and HEADING_RE.match(line):
            return i
    return len(doc.lines)


def header_keywords(doc: Doc) -> list[tuple[int, str, str]]:
    """(index, lowercase name, value) for keyword lines before the first heading."""
    out = []
    for i in range(first_heading(doc)):
        if doc.verbatim[i]:
            continue
        kw = keyword(doc.lines[i])
        if kw and not kw[0].lower().startswith(("begin_", "end_")):
            out.append((i, kw[0].lower(), kw[1]))
    return out


def affiliated_above(doc: Doc, i: int) -> list[tuple[str, str]]:
    """Contiguous #+ keyword lines directly above line i, as (lowercase name, value)."""
    out = []
    j = i - 1
    while j >= 0 and not doc.verbatim[j]:
        kw = keyword(doc.lines[j])
        if not kw:
            break
        out.append((kw[0].lower(), kw[1]))
        j -= 1
    return out


def parse_options(values: list[str]) -> dict[str, str]:
    opts: dict[str, str] = {}
    for value in values:
        for token in value.split():
            if ":" in token:
                key, _, val = token.partition(":")
                opts[key] = val
    return opts


@dataclass
class Setup:
    path: Path
    options: dict[str, str]
    exclude_tags: set[str]
    latex_headers: set[str]
    class_options: str | None
    frame_level: str | None


def load_setup(doc: Doc, value: str) -> Setup | None:
    raw = Path(value).expanduser()
    if not raw.is_absolute():
        base = doc.path.parent if doc.path else Path.cwd()
        raw = base / raw
    if not raw.is_file():
        return None
    options, tags, headers = [], set(), set()
    class_options = frame_level = None
    for line in raw.read_text(encoding="utf-8", errors="replace").splitlines():
        kw = keyword(line)
        if not kw:
            continue
        name, val = kw[0].lower(), kw[1]
        if name == "options":
            options.append(val)
        elif name == "exclude_tags":
            tags.update(val.split())
        elif name == "latex_header":
            headers.add(val)
        elif name == "latex_class_options":
            class_options = val
        elif name == "beamer_frame_level":
            frame_level = val
    return Setup(raw, parse_options(options), tags, headers, class_options, frame_level)


# --------------------------------------------------------------------------- sections


def check_headers(doc: Doc) -> tuple[list[Finding], Setup | None, dict[str, str]]:
    f: list[Finding] = []
    kws = header_keywords(doc)

    def values(name: str) -> list[str]:
        return [v for _, n, v in kws if n == name]

    is_report = any(v.split()[:1] == [REPORT_CLASS] for v in values("latex_class"))

    title = values("title")
    if not title:
        f.append(Finding("ERROR", 1, "headers", "missing #+title:"))
    elif not any(title):
        f.append(Finding("ERROR", 1, "headers", "#+title: is empty"))

    author = values("author")
    if not author:
        f.append(Finding("ERROR", 1, "headers", f"missing #+author: {AUTHOR}"))
    elif author[-1] != AUTHOR:
        f.append(
            Finding(
                "INFO",
                1,
                "headers",
                f"#+author: is «{author[-1]}», house value is {AUTHOR}",
            )
        )

    if not values("date"):
        f.append(Finding("ERROR", 1, "headers", "missing #+date:"))

    keywords_ = values("keywords")
    if not keywords_:
        f.append(Finding("ERROR", 1, "headers", "missing #+keywords:"))
    elif not any(keywords_):
        f.append(Finding("INFO", 1, "headers", "#+keywords: is empty — fill it in"))

    language = values("language")
    if not language:
        f.append(Finding("ERROR", 1, "headers", "missing #+language: (es or en)"))
    elif language[-1] not in LANGUAGES:
        f.append(
            Finding(
                "INFO",
                1,
                "headers",
                f"#+language: is «{language[-1]}», expected es or en",
            )
        )

    theme = values("theme")
    if not theme and not is_report:
        f.append(Finding("ERROR", 1, "headers", "missing #+theme:"))
    elif theme and theme[-1] not in THEMES:
        f.append(
            Finding(
                "INFO",
                1,
                "headers",
                f"#+theme: {theme[-1]} is not in SKILL.md's list — new theme or typo; not rewritten",
            )
        )

    setupfiles = values("setupfile")
    setup: Setup | None = None
    if theme and not is_report:
        if not setupfiles:
            f.append(
                Finding(
                    "ERROR",
                    1,
                    "headers",
                    f"missing #+setupfile: {TEACHING_SETUP} (teaching document: #+theme: is present)",
                )
            )
        elif all(s != TEACHING_SETUP for s in setupfiles):
            f.append(
                Finding(
                    "INFO",
                    1,
                    "headers",
                    f"#+setupfile: is {setupfiles[-1]}, not {TEACHING_SETUP} — author's choice, left alone",
                )
            )
    if is_report and TEACHING_SETUP in setupfiles:
        f.append(
            Finding(
                "ERROR",
                1,
                "headers",
                f"corporate report carries #+setupfile: {TEACHING_SETUP}; reports must not",
            )
        )
    for s in setupfiles:
        loaded = load_setup(doc, s)
        if loaded is None:
            f.append(
                Finding(
                    "INFO",
                    1,
                    "setupfile",
                    f"#+setupfile: {s} does not exist; redundancy check skipped",
                )
            )
        else:
            setup = loaded

    file_opts = parse_options(values("options"))
    setup_opts = setup.options if setup else {}
    for key, want in REQUIRED_OPTIONS.items():
        if key in file_opts:
            if file_opts[key] != want:
                f.append(
                    Finding(
                        "INFO",
                        1,
                        "headers",
                        f"#+options: {key}:{file_opts[key]} overrides the house {key}:{want}",
                    )
                )
        elif setup_opts.get(key) != want:
            f.append(Finding("ERROR", 1, "headers", f"#+options: missing {key}:{want}"))
    if file_opts.get("eval") != "never-export":
        f.append(Finding("ERROR", 1, "headers", "missing #+options: eval:never-export"))

    props = [v for v in values("property") if v.split()[:1] == ["header-args"]]
    if not props:
        f.append(
            Finding(
                "ERROR",
                1,
                "headers",
                "missing #+property: header-args :eval never-export :exports results",
            )
        )
    else:
        joined = " ".join(props)
        for need in (":eval never-export", ":exports results"):
            if need not in joined:
                f.append(
                    Finding(
                        "INFO",
                        1,
                        "headers",
                        f"#+property: header-args does not set {need}",
                    )
                )

    return f, setup, {**setup_opts, **file_opts}


def check_images(doc: Doc) -> list[Finding]:
    f: list[Finding] = []
    for i, line in enumerate(doc.lines):
        if doc.verbatim[i] or not IMAGE_RE.match(line):
            continue
        aff = affiliated_above(doc, i)
        latex = " ".join(v for n, v in aff if n == "attr_latex")
        n = i + 1
        missing = []
        if not (
            ":width" in latex and ":placement [H]" in latex and ":float nil" in latex
        ):
            missing.append("#+attr_latex: :width … :placement [H] :float nil")
        if not any(k == "attr_org" and ":width" in v for k, v in aff):
            missing.append("#+attr_org: :width")
        if not any(k == "attr_html" and ":width" in v for k, v in aff):
            missing.append("#+attr_html: :width")
        if not any(k == "caption" for k, _ in aff):
            missing.append("#+caption:")
        names = [v for k, v in aff if k == "name"]
        if not names:
            missing.append("#+name: fig:")
        elif not names[0].startswith("fig:"):
            f.append(
                Finding(
                    "WARN", n, "image", f"#+name: {names[0]} should start with fig:"
                )
            )
        for m in missing:
            f.append(Finding("WARN", n, "image", f"image missing {m}"))
    return f


def table_columns(row: str) -> int:
    return len(row.strip().strip("|").split("|"))


def check_tables(doc: Doc) -> list[Finding]:
    f: list[Finding] = []
    i = 0
    lines = doc.lines
    while i < len(lines):
        is_row = not doc.verbatim[i] and lines[i].lstrip().startswith("|")
        if not is_row or (
            i > 0 and not doc.verbatim[i - 1] and lines[i - 1].lstrip().startswith("|")
        ):
            i += 1
            continue
        start = i
        rows = []
        while (
            i < len(lines) and not doc.verbatim[i] and lines[i].lstrip().startswith("|")
        ):
            if not lines[i].lstrip().startswith("|-"):
                rows.append(lines[i])
            i += 1
        n = start + 1
        aff = affiliated_above(doc, start)
        latex_lines = [v for k, v in aff if k == "latex"]
        attr = " ".join(v for k, v in aff if k == "attr_latex")

        if LEGACY_ROWCOLORS in latex_lines:
            f.append(
                Finding(
                    "WARN",
                    n,
                    "table",
                    "legacy \\rowcolors{gray!10} — use theme-table-row",
                )
            )
        elif ROWCOLORS not in latex_lines:
            f.append(Finding("WARN", n, "table", f"table missing #+latex: {ROWCOLORS}"))
        if ":placement [H]" not in attr:
            f.append(
                Finding(
                    "WARN", n, "table", "table missing #+attr_latex: :placement [H]"
                )
            )
        env = re.search(r":environment\s+(\S+)", attr)
        missing = [
            k
            for k in (
                ":environment",
                ":font",
                ":center t",
                ":booktabs t",
                ":rmlines t",
                ":align",
            )
            if k not in attr
        ]
        if missing:
            f.append(
                Finding(
                    "WARN", n, "table", f"table #+attr_latex: lacks {' '.join(missing)}"
                )
            )
        align = re.search(r":align\s+(\S+)", attr)
        if align and rows:
            spec = align.group(1)
            ncols = table_columns(rows[0])
            speccols = len(spec.split("|"))
            if speccols != ncols:
                f.append(
                    Finding(
                        "WARN",
                        n,
                        "table",
                        f":align has {speccols} columns, the table has {ncols}",
                    )
                )
            widths = [float(w) for w in WIDTH_RE.findall(spec)]
            if widths and sum(widths) > 1.0 + 1e-9:
                f.append(
                    Finding(
                        "WARN",
                        n,
                        "table",
                        f":align widths sum to {sum(widths):.2f}\\textwidth (over 1.0)",
                    )
                )
        if len(rows) - 1 > LONG_TABLE_ROWS and (not env or env.group(1) != "longtable"):
            f.append(
                Finding(
                    "WARN",
                    n,
                    "table",
                    f"{len(rows) - 1} data rows in a tabular — use :environment longtable, split or summarize",
                )
            )
        if not any(k == "caption" for k, _ in aff):
            f.append(Finding("WARN", n, "table", "table missing #+caption:"))
        names = [v for k, v in aff if k == "name"]
        if not names:
            f.append(Finding("WARN", n, "table", "table missing #+name: tbl:"))
        elif not names[0].startswith("tbl:"):
            f.append(
                Finding(
                    "WARN", n, "table", f"#+name: {names[0]} should start with tbl:"
                )
            )
    return f


def check_babel(doc: Doc) -> list[Finding]:
    f: list[Finding] = []
    for i, line in enumerate(doc.lines):
        if doc.verbatim[i]:
            continue
        m = re.match(r"^\s*#\+begin_src\b(.*)$", line, re.IGNORECASE)
        if not m:
            continue
        if not any(k == "name" for k, _ in affiliated_above(doc, i)):
            f.append(
                Finding("WARN", i + 1, "babel", "src block without #+name: above it")
            )
        rest = m.group(1).strip()
        if not rest or rest.startswith(":"):
            f.append(Finding("INFO", i + 1, "babel", "src block without a language"))
    return f


def check_case(doc: Doc) -> list[Finding]:
    f: list[Finding] = []
    for i, line in enumerate(doc.lines):
        if doc.verbatim[i]:
            continue
        b = BLOCK_RE.match(line)
        if b:
            word, kind = b.group(1), b.group(2)
            if word != word.lower() or (kind.isupper() and kind != kind.lower()):
                f.append(
                    Finding(
                        "WARN",
                        i + 1,
                        "case",
                        f"#+{word}_{kind} → #+{word.lower()}_{kind.lower() if kind.isupper() else kind}",
                    )
                )
            continue
        kw = keyword(line)
        if kw and kw[0] != kw[0].lower():
            f.append(Finding("WARN", i + 1, "case", f"#+{kw[0]}: → #+{kw[0].lower()}:"))
    return f


def check_style(doc: Doc, effective: dict[str, str]) -> list[Finding]:
    f: list[Finding] = []
    try:
        depth = int(effective.get("H", "4"))
    except ValueError:
        depth = 4
    blanks = 0
    # Org prose here is usually one paragraph per line, so a finding per long
    # line buried every other finding (1,141 of them across 80 real files).
    # One summary finding per file keeps the information.
    long_lines: list[int] = []
    for i, line in enumerate(doc.lines):
        n = i + 1
        if doc.verbatim[i]:
            blanks = 0
            continue
        blanks = blanks + 1 if not line.strip() else 0
        if blanks == 3:
            f.append(
                Finding("INFO", n, "style", "more than two consecutive blank lines")
            )
        h = HEADING_RE.match(line)
        if h and len(h.group(1)) > depth:
            f.append(
                Finding(
                    "INFO",
                    n,
                    "style",
                    f"heading level {len(h.group(1))} is deeper than H:{depth}",
                )
            )
        stripped = line.lstrip()
        prose = stripped and not stripped.startswith(("#", "|", ":")) and not h
        if prose and len(line) > 120:
            long_lines.append(n)
        body = h.group(2) if h else line
        if h:
            body = re.sub(r"^(TODO|NEXT|DONE|WAITING|DEFERRED|CANCELLED)\s+", "", body)
        if not stripped.lower().startswith(
            ("#+todo:", "#+options:", "#+seq_todo:", "#+typ_todo:")
        ) and re.search(r"\b(TODO|FIXME)\b", body):
            f.append(
                Finding("INFO", n, "style", "TODO/FIXME marker in exported content")
            )
    if long_lines:
        f.append(
            Finding(
                "INFO",
                long_lines[0],
                "style",
                f"{len(long_lines)} prose line(s) over 120 characters, first at line {long_lines[0]}",
            )
        )
    return f


def heading_tags(title: str) -> set[str]:
    m = re.search(r"\s+(:[\w@#%:]+:)\s*$", title)
    return set(m.group(1).strip(":").split(":")) if m else set()


def check_sections(doc: Doc) -> list[Finding]:
    f: list[Finding] = []
    lines = doc.lines
    for i, line in enumerate(lines):
        if doc.verbatim[i]:
            continue
        h = HEADING_RE.match(line)
        if not h or len(h.group(1)) != 1:
            continue
        title = h.group(2)
        if "noexport" in heading_tags(title) or title.startswith("COMMENT"):
            continue
        j = i + 1
        while j < len(lines):
            cur = lines[j]
            hj = HEADING_RE.match(cur) if not doc.verbatim[j] else None
            if hj and len(hj.group(1)) <= 2:
                break
            s = cur.strip()
            allowed = (
                not s
                or doc.in_export[j]
                or DRAWER_LINE_RE.match(cur)
                or PLANNING_RE.match(cur)
                or s.startswith("{{{")
                or (s.startswith("#") and not s.startswith("#+"))
                or (
                    s.lower().startswith("#+")
                    and not re.match(r"#\+begin_(?!export)", s, re.IGNORECASE)
                    and not doc.verbatim[j]
                )
            )
            if not allowed:
                f.append(
                    Finding(
                        "ERROR",
                        j + 1,
                        "section",
                        f"content directly under «* {title.strip()}» — wrap it in a ** heading",
                    )
                )
                break
            j += 1
    return f


def enclosing_heading_drawer(doc: Doc, i: int) -> tuple[int | None, str]:
    """Index of the nearest heading above line i and its :BEAMER_OPT: value."""
    for j in range(i, -1, -1):
        if not doc.verbatim[j] and HEADING_RE.match(doc.lines[j]):
            return j, beamer_opt(doc, j)
    return None, ""


def beamer_opt(doc: Doc, heading: int) -> str:
    k = heading + 1
    if k < len(doc.lines) and PLANNING_RE.match(doc.lines[k]):
        k += 1
    if k < len(doc.lines) and doc.lines[k].strip().upper() == ":PROPERTIES:":
        k += 1
        while k < len(doc.lines) and doc.lines[k].strip().upper() != ":END:":
            m = re.match(r"^\s*:BEAMER_OPT:\s*(.*)$", doc.lines[k], re.IGNORECASE)
            if m:
                return m.group(1).strip()
            k += 1
    return ""


def check_macros(doc: Doc) -> list[Finding]:
    f: list[Finding] = []
    for i, line in enumerate(doc.lines):
        if doc.verbatim[i]:
            continue
        for m in MACRO_RE.finditer(line):
            name, args = m.group(1), m.group(2)
            n = i + 1
            if name in ("section-slide", "subsection-slide"):
                f.append(
                    Finding(
                        "WARN",
                        n,
                        "macro",
                        f"{{{{{{{name}(...)}}}}}} is obsolete — delete it (\\AtBeginSection makes the divider)",
                    )
                )
            elif name in ("impact-slide", "b", "mark") and (
                args is None or not args.strip()
            ):
                f.append(
                    Finding(
                        "WARN", n, "macro", f"{{{{{{{name}}}}}}} called without text"
                    )
                )
            elif name in CODE_MACROS:
                heading, opt = enclosing_heading_drawer(doc, i)
                if heading is not None and "fragile" not in {
                    t.strip() for t in opt.split(",")
                }:
                    f.append(
                        Finding(
                            "WARN",
                            n,
                            "macro",
                            f"{name} inside «{doc.lines[heading].strip()[:50]}» — heading lacks :BEAMER_OPT: fragile",
                        )
                    )
    return f


def check_setup_redundancy(doc: Doc, setup: Setup | None) -> list[Finding]:
    if setup is None:
        return []
    f: list[Finding] = []
    for i, name, value in header_keywords(doc):
        n = i + 1
        if name == "options":
            for token in value.split():
                key, _, val = token.partition(":")
                if key == "eval" and val == "never-export":
                    continue
                if val and setup.options.get(key) == val:
                    f.append(
                        Finding(
                            "WARN",
                            n,
                            "setupfile",
                            f"#+options: {token} — already set by {setup.path.name}",
                        )
                    )
        elif name == "exclude_tags":
            covered = [t for t in value.split() if t in setup.exclude_tags]
            if covered:
                f.append(
                    Finding(
                        "WARN",
                        n,
                        "setupfile",
                        f"#+exclude_tags: {' '.join(covered)} — already set by {setup.path.name}",
                    )
                )
        elif name == "latex_header":
            if (
                value in setup.latex_headers
                and "\\renewcommand{\\orgteach" not in value
            ):
                f.append(
                    Finding(
                        "WARN",
                        n,
                        "setupfile",
                        f"#+latex_header: duplicates {setup.path.name}",
                    )
                )
        elif name == "latex_class_options":
            if setup.class_options is not None and value == setup.class_options:
                f.append(
                    Finding(
                        "WARN",
                        n,
                        "setupfile",
                        f"#+latex_class_options: {value} — already set by {setup.path.name}",
                    )
                )
        elif name == "beamer_frame_level":
            if setup.frame_level is not None and value == setup.frame_level:
                f.append(
                    Finding(
                        "WARN",
                        n,
                        "setupfile",
                        f"#+beamer_frame_level: {value} — already set by {setup.path.name}",
                    )
                )
    return f


def beamer_bound(doc: Doc) -> bool:
    kws = header_keywords(doc)
    if any(n == "latex_class" and v.split()[:1] == ["beamer"] for _, n, v in kws):
        return True
    uses_teaching = any(n == "setupfile" and v == TEACHING_SETUP for _, n, v in kws)
    if not uses_teaching:
        return False
    if any(n in ("beamer_theme", "beamer_frame_level") for _, n, _v in kws):
        return True
    return any(re.match(r"^\s*:BEAMER_OPT:", line, re.IGNORECASE) for line in doc.lines)


def check_beamer_codeflow(doc: Doc) -> list[Finding]:
    if not beamer_bound(doc):
        return []
    f: list[Finding] = []
    lines = doc.lines
    for i, line in enumerate(lines):
        if doc.verbatim[i]:
            continue
        h = HEADING_RE.match(line)
        if not h or len(h.group(1)) != 2:
            continue
        j = i + 1
        has_src = False
        while j < len(lines):
            hj = HEADING_RE.match(lines[j]) if not doc.verbatim[j] else None
            if hj and len(hj.group(1)) <= 2:
                break
            if not doc.verbatim[j] and re.match(
                r"^\s*#\+begin_src\b", lines[j], re.IGNORECASE
            ):
                has_src = True
                break
            j += 1
        if not has_src:
            continue
        tokens = {t.strip() for t in beamer_opt(doc, i).split(",") if t.strip()}
        title = h.group(2).strip()
        if "allowframebreaks" in tokens:
            f.append(
                Finding(
                    "WARN",
                    i + 1,
                    "beamer-codeflow",
                    f"«{title}»: replace :BEAMER_OPT: allowframebreaks with shrink",
                )
            )
        elif "shrink" not in tokens:
            f.append(
                Finding(
                    "WARN",
                    i + 1,
                    "beamer-codeflow",
                    f"«{title}» contains a src block but :BEAMER_OPT: lacks shrink — frame may clip",
                )
            )
    return f


# --------------------------------------------------------------------------- driver


def review(text: str, path: Path | None = None) -> list[Finding]:
    doc = parse(text, path)
    header_findings, setup, effective = check_headers(doc)
    findings = (
        header_findings
        + check_images(doc)
        + check_tables(doc)
        + check_babel(doc)
        + check_case(doc)
        + check_style(doc, effective)
        + check_sections(doc)
        + check_macros(doc)
        + check_setup_redundancy(doc, setup)
        + check_beamer_codeflow(doc)
    )
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    findings.sort(key=lambda x: (x.line, order[x.severity], x.rule))
    return findings


def expand(arg: str) -> list[Path] | str:
    """Files to check for one argument, or an out-of-scope message."""
    path = Path(arg)
    if not path.exists():
        raise SystemExit(f"check-org.py: no such file or directory: {path}")
    if path.is_dir():
        # ai-docs/ and TODO.org are agent artifacts, not documents (global
        # CLAUDE.md); name one explicitly to check it anyway.
        return sorted(
            p
            for p in path.rglob("*.org")
            if not {"archive", "ai-docs"} & set(p.relative_to(path).parts[:-1])
            and p.name != "TODO.org"
        )
    if path.suffix != ".org":
        return (
            f"check-org.py: out of scope: {path.name} — org-fix checks .org files only "
            f"(not {path.suffix or 'files without an extension'})."
        )
    return [path]


def report(label: str, findings: list[Finding]) -> None:
    print(f"\n## {label}\n")
    if not findings:
        print("All conventions satisfied.")
        return
    print("| Sev   | Line  | Check           | Issue |")
    print("|-------|-------|-----------------|-------|")
    for x in findings:
        print(f"| {x.severity:<5} | {x.line:<5} | {x.rule:<15} | {x.message} |")
    counts = {
        s: sum(1 for x in findings if x.severity == s)
        for s in ("ERROR", "WARN", "INFO")
    }
    print(
        f"\nErrors: {counts['ERROR']} | Warnings: {counts['WARN']} | Info: {counts['INFO']}"
    )


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "paths", nargs="+", help=".org files or directories, or - for stdin"
    )
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument(
        "--strict", action="store_true", help="exit 1 on WARN as well as ERROR"
    )
    args = ap.parse_args()

    results: dict[str, list[Finding]] = {}
    for arg in args.paths:
        if arg == "-":
            results["<stdin>"] = review(sys.stdin.read())
            continue
        files = expand(arg)
        if isinstance(files, str):
            print(files, file=sys.stderr)
            return 2
        for p in files:
            results[str(p)] = review(p.read_text(encoding="utf-8"), p)

    if args.json:
        print(
            json.dumps(
                {k: [asdict(x) for x in v] for k, v in results.items()},
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("# Org conventions report")
        for label, findings in results.items():
            report(label, findings)
        dirty = sum(1 for v in results.values() if any(x.severity != "INFO" for x in v))
        print(
            f"\n---\nSummary: {len(results)} files checked | {dirty} with errors or warnings "
            f"| {len(results) - dirty} clean"
        )

    failing = {"ERROR", "WARN"} if args.strict else {"ERROR"}
    return 1 if any(x.severity in failing for v in results.values() for x in v) else 0


if __name__ == "__main__":
    sys.exit(main())
