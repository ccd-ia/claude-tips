#!/usr/bin/env python3
"""Lint English prose for deck register and unsupported claims.

Mechanical pass for the `plain-english` skill; twin of `check-natural.py` and
`check-claro.py` in the `spanish` skill. Same report shape,
same scope rules, same exit codes — if you fix a scope rule here, fix it there.

Finds what a regex can see with precision: corrective antithesis, colon
reveals, deck vocabulary, hedge stacking, percentages with no denominator, and
passives that hide their agent; and in titles (headings plus #+title,
#+subtitle or front-matter title), after stripping "2." / "2.1" numbering:
question headings with or without "?" ("How to …" stays), colon reveals, gerund
openings, Title Case and lists of three or more.  Org task headings (TODO,
WORKING…) are checked as prose.

What it does NOT decide, and so does not attempt: whether a fragment earns its
punch, whether a rule of three is padded, whether a section ends on an epigram,
whether a claim's confidence matches its design. That is the reading pass.

The point is not to correct — this skill does not rewrite by script — but to
hand the model the list of instances instead of making it find them. Without
that list a long document takes several passes and still leaks cases.

Scope: prose in documents. See
../../spanish/references/precedencia.md §3.

Usage:
    check-english.py FILE [FILE ...]
    check-english.py --json FILE
    pbpaste | check-english.py -

Exit codes:
    0  checked (findings may be present)
    1  at least one ERROR
    2  out of scope
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

EXT_TEXT = frozenset({".org", ".md", ".markdown", ".html", ".htm", ".tex", ".txt"})
EXT_BINARY = frozenset({".docx", ".pptx"})


@dataclass
class Finding:
    severity: str
    line: int
    rule: str
    message: str
    excerpt: str


# ---------------------------------------------------------------------------
# Scope and format
# ---------------------------------------------------------------------------


def format_of(path: Path) -> str:
    return {
        ".org": "org",
        ".md": "md",
        ".markdown": "md",
        ".html": "html",
        ".htm": "html",
        ".tex": "tex",
        ".txt": "txt",
    }[path.suffix.lower()]


def rejection_reason(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in EXT_TEXT:
        return None
    allowed = " ".join(sorted(EXT_TEXT))
    if ext in EXT_BINARY:
        return (
            f"check-english.py: {path.name} is binary and this script cannot "
            f"read it.\n"
            f"  Extract the text with the `docx` / `pptx` skills and pipe it in."
        )
    return (
        f"check-english.py: out of scope: {path.name} ({ext or 'no extension'}).\n"
        f"  Only prose documents are checked: {allowed}.\n"
        f"  Code, data and configuration stay out: a docstring or an error\n"
        f"  message is written for whoever reads the code, and its register is\n"
        f"  the code's, not a memo's.\n"
        f"  For a loose fragment: pbpaste | check-english.py -"
    )


def _blank(m: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", _blank, text)
    text = re.sub(r"(?s)<!--.*?-->", _blank, text)
    text = re.sub(r"(?s)<h[1-6][^>]*>", "### ", text)
    text = re.sub(r"(?s)<[^>]+>", _blank, text)
    return html.unescape(text)


TEX_VERBATIM = (
    "verbatim|Verbatim|lstlisting|minted|code|tikzpicture"
    "|equation|align|gather|multline|displaymath|eqnarray"
)
TEX_OPAQUE = (
    "label|ref|eqref|pageref|autoref|cref|Cref|cite|citep|citet|nocite"
    "|includegraphics|input|include|usepackage|documentclass|bibliography"
    "|bibliographystyle|addbibresource|url|href|texttt|verb|lstinline|path"
    "|hspace|vspace|setlength|definecolor|textcolor|newcommand|renewcommand"
    "|index|hypersetup|geometry|usetheme|usecolortheme|graphicspath"
)
TEX_SECTION = re.compile(
    r"\\(chapter|section|subsection|subsubsection|paragraph|frametitle"
    r"|title|subtitle|caption)\*?\s*(?:\[[^\]]*\])?\{([^{}]*)\}"
)


def strip_tex(text: str) -> str:
    """Reduce LaTeX to prose. Headings become '### ' so the heading rules see
    them the same way they see markdown."""
    text = re.sub(
        rf"(?s)\\begin\{{({TEX_VERBATIM})\*?\}}.*?\\end\{{\1\*?\}}", _blank, text
    )
    text = re.sub(r"(?<!\\)%[^\n]*", _blank, text)
    text = re.sub(r"(?s)\$\$.*?\$\$|\$[^$\n]*\$|\\\(.*?\\\)|\\\[.*?\\\]", _blank, text)
    text = re.sub(
        rf"\\({TEX_OPAQUE})\*?\s*(\[[^\]]*\])?(\{{[^{{}}]*\}})*", _blank, text
    )
    text = TEX_SECTION.sub(lambda m: "### " + m.group(2), text)
    for _ in range(3):
        text = re.sub(
            r"\\[A-Za-z@]+\*?\s*(?:\[[^\]]*\])?\{([^{}]*)\}",
            lambda m: " " * (len(m.group(0)) - len(m.group(1))) + m.group(1),
            text,
        )
    text = re.sub(r"\\(begin|end)\{[^{}]*\}", _blank, text)
    text = re.sub(r"\\[A-Za-z@]+\*?|\\\\|\\[^A-Za-z\s]", _blank, text)
    return text


WORD_LIST = re.compile(
    r"^\s*[-*+]\s+(?:\*\*|=|~)?[A-Z][^:*=~]{2,40}(?:\*\*|=|~)?:\s*\S"
)


def prose_mask(lines: list[str], fmt: str) -> list[bool]:
    mask = [False] * len(lines)
    in_fence = in_org = in_front = False
    for i, raw in enumerate(lines):
        line = raw.rstrip()
        stripped = line.strip()
        if fmt == "md" and i == 0 and stripped == "---":
            in_front = True
            continue
        if in_front:
            if stripped in {"---", "..."}:
                in_front = False
            elif DOC_TITLE["md"].match(stripped):
                mask[i] = True
            continue
        if re.match(r"^\s*(```|~~~)", line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if re.match(r"^\s*#\+begin_", line, re.IGNORECASE):
            in_org = True
            continue
        if re.match(r"^\s*#\+end_", line, re.IGNORECASE):
            in_org = False
            continue
        if in_org:
            continue
        if not stripped:
            continue
        # The document title is the most-read line: check it even though the
        # other #+ keywords are skipped.
        if fmt == "org" and DOC_TITLE["org"].match(stripped):
            mask[i] = True
            continue
        if re.match(r"^\s*(#\+|<!--|\||:[A-Z_]+:)", line):
            continue
        if fmt == "org" and re.match(r"^\s*#\s", line):
            continue
        if WORD_LIST.match(line) and stripped.count(",") >= 3:
            # A labelled run of comma-separated terms is a glossary entry, not
            # prose — a style guide that *names* the banned vocabulary would
            # otherwise flag every one of its own examples.
            continue
        mask[i] = True
    return mask


HEADING = {
    "org": re.compile(r"^\*+\s+(?P<t>.+?)\s*(?::[\w@:]+:)?$"),
    "md": re.compile(r"^#{1,6}\s+(?P<t>.+?)\s*#*$"),
    "tex": re.compile(r"^###\s+(?P<t>.+?)\s*$"),
    "html": re.compile(r"^###\s+(?P<t>.+?)\s*$"),
    "txt": None,
}

# The document title: #+title/#+subtitle in org, title/subtitle in markdown
# front matter.
DOC_TITLE = {
    "org": re.compile(r"^#\+(?:title|subtitle):\s*(?P<t>.+?)\s*$", re.IGNORECASE),
    "md": re.compile(r"^(?:title|subtitle):\s*(?P<q>[\"']?)(?P<t>.+?)(?P=q)\s*$"),
}

# An org heading with a task keyword is a task, not a title: it is checked as
# prose, not against the heading rules.
ORG_TASK = re.compile(
    r"^(?:TODO|NEXT|DONE|DEFERRED|CANCELLED|CANCELED|WORKING|WAITING|BLOCKED"
    r"|HOLD|STARTED|INPROGRESS|IN-PROGRESS|REVIEW|PROJ)\s+"
)


def heading_of(line: str, fmt: str) -> str | None:
    pat = HEADING.get(fmt)
    if pat is None:
        return None
    stripped = line.strip()
    m = DOC_TITLE.get(fmt, pat).match(stripped) or pat.match(stripped)
    if not m:
        return None
    t = m.group("t").strip()
    if fmt == "org" and ORG_TASK.match(t):
        return None
    t = re.sub(r"^\[#[A-Z]\]\s+", "", t)
    t = re.sub(r"\s*\[\d*(?:/\d*|%)\]$", "", t)
    return t or None


# ---------------------------------------------------------------------------
# Rule tables
# ---------------------------------------------------------------------------

ENABLEMENT = (
    r"leverag(?:e|es|ed|ing)|unlock(?:s|ed|ing)?|empower(?:s|ed|ing)?"
    r"|enabl(?:e|es|ed|ing)|driv(?:e|es|ing)|accelerat(?:e|es|ed|ing)"
    r"|streamlin(?:e|es|ed|ing)|facilitat(?:e|es|ed|ing)"
    r"|harness(?:es|ed|ing)?|catalyz(?:e|es|ed|ing)"
)
# "key" and "critical" carry real technical senses; exclude the common ones so
# the rule stays worth reading.
FILLER_ADJ = (
    r"robust|scalable|seamless|holistic|comprehensive|best-in-class"
    r"|actionable|powerful|cutting-edge|world-class"
    r"|key(?!\s+(?:error|word|value|pair|column|constraint|space))"
    r"|critical(?!\s+(?:path|section|value|point|region|mass))"
)
DECK_NOUN = (
    r"journey|ecosystem|landscape|north star|table stakes|low-hanging fruit"
    r"|learnings|ideation|alignment"
    r"|space(?!\s*(?:\)|,|\.)?\s*(?:complexity|character))"
)
EMPTY_PHRASE = {
    "moves the needle": "say what changed, and by how much",
    "move the needle": "say what changed, and by how much",
    "delivers value": "name the benefit and who receives it",
    "deliver value": "name the benefit and who receives it",
    "at scale": "give the number it scales to",
    "double-click": "just say 'look closer' — or cut",
    "circle back": "say when, and to what",
    "in terms of": "about / for / measured as",
    "when it comes to": "for / in",
    "low-hanging fruit": "name the actual task",
}
INTENSIFIER = (
    r"incredibly|truly|deeply|fundamentally|genuinely|remarkably|uniquely"
    r"|extremely|absolutely|literally"
)
HEDGES = (
    r"may|might|could|potentially|possibly|somewhat|perhaps|relatively"
    r"|generally|arguably|seemingly|apparently|roughly|fairly"
)

# "2.", "2)", "2.1", "IV.", "a)".  A bare number is not numbering: "5 May 2025"
# is a date, and the colon rule exempts it as a label.
NUMBERING = re.compile(r"^(?:\d+(?:\.\d+)+\.?|\d+[.)]|[IVXLCDM]+[.)]|[a-zA-Z][.)])\s+")

# "Why this matters", "What the data shows": a question with the question mark
# dropped.  "How to …" / "When to …" name a procedure and stay.
WH_HEADING = re.compile(
    r"^(?:why|what|how|when|where|who|which)\b(?!-)(?!\s+to\b)", re.IGNORECASE
)

# "A, B and C": three or more coordinated items, no colon or semicolon.
ENUMERATION = re.compile(r"^[^,:;]+(?:,\s*[^,:;]+)+,?\s+(?:and|or)\s+[^,:;]+$")

LABEL_HEADING = re.compile(
    r"^(phase|annex|appendix|chapter|part|section|table|figure|box|note"
    r"|step|stage|module|unit|topic|lesson|day|week|level|version"
    r"|[ivxlcdm]+|\d+[.)]?)\b",
    re.IGNORECASE,
)

LINE_RULES: list[tuple[str, str, str, str]] = [
    (
        "corrective-antithesis",
        r"\b(?:it'?s|its|this is|that'?s|we'?re)\s+not\s+(?:just\s+)?[^,.;]{1,40}[,—-]\s*"
        r"(?:it'?s|its|this is|that'?s|we'?re|but)\b",
        "ERROR",
        "corrective antithesis — state the positive claim; keep the contrast "
        "only if a reader would really have assumed the negative",
    ),
    (
        "corrective-antithesis",
        r"\b\w+\s+(?:isn'?t|aren'?t|wasn'?t)\s+just\s+[^,.;]{1,40},\s*(?:it'?s|they'?re)\b",
        "ERROR",
        "corrective antithesis — state the positive claim directly",
    ),
    (
        "colon-reveal",
        r"\b(?:the|our|one)\s+(?:result|answer|problem|question|takeaway|upshot"
        r"|catch|point|reality|bottom line|kicker)s?:\s+\S",
        "ERROR",
        "colon reveal — write the sentence: «Shrinkage fell 30%.»",
    ),
    (
        "filler-opener",
        r"(?:^|[.;]\s+)(?:Here'?s the thing|The reality is|Let'?s be clear"
        r"|Make no mistake|The truth is|Here'?s why|The bottom line is)\b",
        "ERROR",
        "throat-clearing opener — delete it and start with the claim",
    ),
    (
        "this-means",
        r"(?:^|[.;]\s+)(?:This means|This matters because|What this means is"
        r"|This is why|That means)\b",
        "WARN",
        "«This means…» as connective — subordinate to the previous sentence or cut",
    ),
    (
        "enablement-verb",
        rf"\b(?:{ENABLEMENT})\b",
        "WARN",
        "enablement verb — name the action and its agent instead",
    ),
    (
        "filler-adjective",
        rf"\b(?:{FILLER_ADJ})\b",
        "WARN",
        "filler adjective — if it excludes no alternative, delete it",
    ),
    (
        "deck-noun",
        rf"\b(?:{DECK_NOUN})\b",
        "WARN",
        "deck noun — use the ordinary word for the thing",
    ),
    (
        "intensifier",
        rf"\b(?:{INTENSIFIER})\b",
        "WARN",
        "hollow intensifier — almost always deletable without loss",
    ),
    (
        "nominalization",
        r"\bthe\s+\w+(?:tion|ment|ance|ence)\s+of\s+(?:a|an|the)\s+\w+"
        r"(?:tion|ment|ance|ence)\b",
        "WARN",
        "nominalization chain — prefer the verb: «improving the process»",
    ),
    (
        "bold-sentence",
        r"\*\*[^*]{70,}\*\*",
        "WARN",
        "bold on a whole sentence — bold marks terms, not drama",
    ),
    (
        "certainty",
        r"\b(?:proves|proven|conclusively|clearly (?:shows|demonstrates))\b",
        "INFO",
        "strong certainty — check the design actually supports it",
    ),
    (
        "abstract-subject",
        r"\b(?:the (?:decision|choice|determination) was made"
        r"|(?:the )?(?:data|research|studies|evidence|the model) (?:shows?|suggests?|indicates?))\b",
        "WARN",
        "abstract subject hides the agent — name who decided or measured",
    ),
]


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def check_line(n: int, text: str) -> list[Finding]:
    out: list[Finding] = []
    for rule, pattern, sev, message in LINE_RULES:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            out.append(Finding(sev, n, rule, message, m.group(0).strip()[:60]))
    for phrase, fix in EMPTY_PHRASE.items():
        for m in re.finditer(rf"\b{re.escape(phrase)}\b", text, re.IGNORECASE):
            out.append(
                Finding("WARN", n, "empty-phrase", f"«{phrase}» → {fix}", m.group(0))
            )

    for sentence in sentences(text):
        # Hedge stacking: one hedge states uncertainty, three hide it.
        hedges = re.findall(rf"\b(?:{HEDGES})\b", sentence, re.IGNORECASE)
        if len(hedges) >= 2:
            out.append(
                Finding(
                    "WARN",
                    n,
                    "hedge-stack",
                    f"{len(hedges)} hedges in one sentence ({', '.join(hedges[:3])}) "
                    f"— pick one, or state the uncertainty numerically",
                    sentence.strip()[:60],
                )
            )
        # A percentage with no baseline in the same sentence is decoration.
        if re.search(r"\d\s?%", sentence) and not re.search(
            r"\b(?:of|from|to|vs\.?|versus|compared|baseline|out of|per|"
            r"relative|absolute|points?)\b",
            sentence,
            re.IGNORECASE,
        ):
            out.append(
                Finding(
                    "WARN",
                    n,
                    "no-denominator",
                    "percentage with no baseline — of what, measured how, over "
                    "what period?",
                    sentence.strip()[:60],
                )
            )
        # Agentless passive: "was reduced" with no "by <someone>".
        for m in re.finditer(
            r"\b(?:was|were|is|are|been|being)\s+(\w+ed)\b(?!\s+by\b)",
            sentence,
            re.IGNORECASE,
        ):
            if m.group(1).lower() in {"based", "used", "called", "named", "needed"}:
                continue
            out.append(
                Finding(
                    "WARN",
                    n,
                    "hidden-agent",
                    f"«{m.group(0).strip()}» — passive with no agent; name who did it",
                    m.group(0).strip()[:60],
                )
            )
    return out


def check_heading(n: int, title: str, doc_title: bool = False) -> list[Finding]:
    out: list[Finding] = []
    cut = title[:60]
    # In "2. Building the index" the gerund is the second word, where no rule
    # looks; strip the numbering first.
    title = NUMBERING.sub("", title, count=1) or title

    items = title.rstrip(".").count(",")
    if items >= 1 and len(title.split()) <= 10 and ENUMERATION.match(title.rstrip(".")):
        out.append(
            Finding(
                "WARN",
                n,
                "list-heading",
                f"heading lists {items + 2} items — name what they share; if it "
                "is a padded rule of three, cut or vary it",
                cut,
            )
        )

    if title.rstrip().endswith("?"):
        out.append(
            Finding(
                "ERROR",
                n,
                "question-heading",
                "rhetorical question as heading → noun phrase naming the content",
                cut,
            )
        )
    elif WH_HEADING.match(title):
        out.append(
            Finding(
                "ERROR",
                n,
                "question-heading",
                "question heading without the question mark → noun phrase naming "
                "the content: 'Why this matters' → 'Operational impact'",
                cut,
            )
        )

    if ":" in title:
        left, right = title.split(":", 1)
        # "MEIO Platform — Phase 1: Clean interface": the label follows the dash.
        label = re.split(r"\s[—–-]{1,3}\s", left.strip())[-1].strip()
        if (
            len(left.split()) >= 2
            and right.strip()
            and not LABEL_HEADING.match(left.strip())
            and not LABEL_HEADING.match(label)
        ):
            # On the document title, "Title: subtitle" is a report and paper
            # convention; in a section heading it is headline syntax.
            out.append(
                Finding(
                    "WARN" if doc_title else "ERROR",
                    n,
                    "colon-reveal",
                    "colon in the document title — a 'title: subtitle' may stay; "
                    "if it reveals, write the sentence"
                    if doc_title
                    else "colon reveal in a heading — write the sentence",
                    cut,
                )
            )

    first = title.split()[0] if title.split() else ""
    if re.match(r"^\w+ing$", first, re.IGNORECASE) and len(title.split()) >= 2:
        out.append(
            Finding(
                "WARN",
                n,
                "gerund-heading",
                "gerund heading — a noun phrase names the content more directly",
                cut,
            )
        )

    # English Title Case lowercases function words too, so the Spanish trick
    # does not apply. Capitalised content words are the only signal, and a
    # proper noun looks identical — hence WARN, never ERROR.
    words = title.split()
    capped = [w for w in words[1:] if w[:1].isupper() and not w.isupper()]
    if len(words) >= 3 and len(capped) >= 2:
        out.append(
            Finding(
                "WARN",
                n,
                "title-case",
                "possible Title Case — headings take sentence case; check these "
                "are not proper nouns",
                cut,
            )
        )

    return out


def review(text: str, fmt: str) -> list[Finding]:
    if fmt == "html":
        text = strip_html(text)
        mask_fmt = heading_fmt = "md"
    elif fmt == "tex":
        text = strip_tex(text)
        mask_fmt = heading_fmt = "md"
    else:
        mask_fmt = heading_fmt = fmt

    lines = text.splitlines()
    mask = prose_mask(lines, mask_fmt)

    out: list[Finding] = []
    for i, line in enumerate(lines, start=1):
        if not mask[i - 1]:
            continue
        title = heading_of(line, heading_fmt)
        if title is not None:
            doc_pat = DOC_TITLE.get(heading_fmt)
            out.extend(check_heading(i, title, bool(doc_pat and doc_pat.match(line.strip()))))
            out.extend(check_line(i, title))
        else:
            out.extend(check_line(i, line))

    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    out.sort(key=lambda f: (f.line, order.get(f.severity, 9), f.rule))
    return out


JUDGMENT = (
    "Still unchecked, because no regex decides them: fragments for punch, "
    "padded rules of three,\nepigram endings, one-sentence drumbeat paragraphs, "
    "and whether each claim's confidence\nmatches its evidence. That is the "
    "reading pass — section 4 of the skill."
)


def report(label: str, findings: list[Finding]) -> None:
    print(f"\n## {label}\n")
    if not findings:
        print("No mechanical findings.")
        print(JUDGMENT)
        return
    print("| Sev   | Line  | Rule                  | Finding |")
    print("|-------|-------|-----------------------|---------|")
    for f in findings:
        print(f"| {f.severity:<5} | {f.line:<5} | {f.rule:<21} | {f.message} |")
    errors = sum(1 for f in findings if f.severity == "ERROR")
    warns = sum(1 for f in findings if f.severity == "WARN")
    infos = sum(1 for f in findings if f.severity == "INFO")
    print(f"\nErrors: {errors} | Warnings: {warns} | Info: {infos}")
    print()
    print(JUDGMENT)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("files", nargs="+", help="files to check, or - for stdin")
    ap.add_argument("--json", action="store_true", help="JSON output")
    args = ap.parse_args()

    results: dict[str, list[Finding]] = {}
    for name in args.files:
        if name == "-":
            results["<stdin>"] = review(sys.stdin.read(), "txt")
            continue
        path = Path(name)
        if not path.exists():
            raise SystemExit(f"check-english.py: no such file: {path}")
        reason = rejection_reason(path)
        if reason:
            print(reason, file=sys.stderr)
            return 2
        results[str(path)] = review(path.read_text(encoding="utf-8"), format_of(path))

    if args.json:
        print(
            json.dumps(
                {k: [asdict(f) for f in v] for k, v in results.items()},
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print("# Plain English report")
        for label, findings in results.items():
            report(label, findings)

    return 1 if any(f.severity == "ERROR" for v in results.values() for f in v) else 0


if __name__ == "__main__":
    sys.exit(main())
