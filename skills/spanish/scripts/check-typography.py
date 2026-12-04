#!/usr/bin/env python3
"""
Typography checker for the `ortografia` pass of the `spanish` skill.

Reads a Spanish prose document, applies regex rules for accent/typography
errors, emits JSON findings. Skips code blocks, LaTeX blocks, links, and
subtrees tagged :noexport:.

Scope — prose in documents only. `.org` and `.md` are checked and fixed;
`.html` is check-only (a line-level regex cannot tell an attribute value or a
URL from a text node); `.docx`/`.pptx` are binary and go through the model on
extracted text. Everything else — code, data, configuration — is refused with
exit code 2 even when it contains Spanish. See ../references/precedencia.md §3.

Usage:
    python3 check-typography.py FILE
    python3 check-typography.py --fix FILE     # write corrections in place (makes .bak)
    python3 check-typography.py --lang es FILE # assert Spanish when the file declares none
    python3 check-typography.py --notes DECK.org        # only #+begin_notes blocks
    python3 check-typography.py --notes --fix DECK.org  # fix only inside the notes
    pbpaste | python3 check-typography.py -             # a pasted paragraph
    pbpaste | python3 check-typography.py --fix -       # corrected text in "text"

Text on stdin is plain text and is taken as Spanish: passing it is the
declaration. So are the notes selected by --notes, whatever the deck declares.

Output: JSON to stdout. One top-level object with `file` and `findings` keys
(`applied`, plus `text` for stdin, under --fix).

Exit codes:
    0  checked (findings may be present)
    1  file not found
    2  out of scope: refused extension, --fix on .html/.tex, --notes off .org or on stdin
    3  in scope but nothing was checked: not declared Spanish, or --notes found no notes
"""

from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from notas import mascara_notas, solo_notas  # noqa: E402  # pyright: ignore[reportImplicitRelativeImport]


@dataclass
class Finding:
    severity: str
    line: int
    rule: str
    original: str
    suggested: str | None
    auto_fix: bool


# ---------------------------------------------------------------------------
# Rule tables (mirror references/ortografia/accents.md and typography.md)
# ---------------------------------------------------------------------------

# (pattern, replacement, rule_name, severity, auto_fix)
ACCENT_RULES_AUTOFIX: list[tuple[str, str, str, str, bool]] = [
    (r"\btambien\b", "también", "missing-accent-tambien", "WARN", True),
    (r"\bdespues\b", "después", "missing-accent-despues", "WARN", True),
    (r"\basi\b", "así", "missing-accent-asi", "WARN", True),
    (r"\bdia\b", "día", "missing-accent-dia", "WARN", True),
    (r"\bdias\b", "días", "missing-accent-dias", "WARN", True),
    (r"\binformacion\b", "información", "missing-accent-informacion", "WARN", True),
    (r"\bsegun\b", "según", "missing-accent-segun", "WARN", True),
    (r"\btraves\b", "través", "missing-accent-traves", "WARN", True),
    (r"\bultimo\b", "último", "missing-accent-ultimo", "WARN", True),
    (r"\bultima\b", "última", "missing-accent-ultima", "WARN", True),
    (r"\brapido\b", "rápido", "missing-accent-rapido", "WARN", True),
    (r"\bfacil\b", "fácil", "missing-accent-facil", "WARN", True),
    (r"\bdificil\b", "difícil", "missing-accent-dificil", "WARN", True),
    (r"\bmetodo\b", "método", "missing-accent-metodo", "WARN", True),
    (r"\bteoria\b", "teoría", "missing-accent-teoria", "WARN", True),
    (r"\banalisis\b", "análisis", "missing-accent-analisis", "WARN", True),
    (r"\bmatematica\b", "matemática", "missing-accent-matematica", "WARN", True),
    (r"\bmatematicas\b", "matemáticas", "missing-accent-matematicas", "WARN", True),
    # Ñ corrections — unambiguous auto-fix
    (r"\bano\b", "año", "missing-n-ano", "WARN", True),
    (r"\banos\b", "años", "missing-n-anos", "WARN", True),
    (r"\bdiseno\b", "diseño", "missing-n-diseno", "WARN", True),
    (r"\bdisenos\b", "diseños", "missing-n-disenos", "WARN", True),
    (r"\bensenanza\b", "enseñanza", "missing-n-ensenanza", "WARN", True),
    (r"\bespanol\b", "español", "missing-n-espanol", "WARN", True),
    (r"\bespanola\b", "española", "missing-n-espanola", "WARN", True),
    (r"\bsenal\b", "señal", "missing-n-senal", "WARN", True),
    (r"\bsenales\b", "señales", "missing-n-senales", "WARN", True),
    (r"\bcompania\b", "compañía", "missing-n-compania", "WARN", True),
    (r"\bmanana\b", "mañana", "missing-n-manana", "WARN", True),
    (r"\bpequeno\b", "pequeño", "missing-n-pequeno", "WARN", True),
    (r"\bpequena\b", "pequeña", "missing-n-pequena", "WARN", True),
    (r"\bnino\b", "niño", "missing-n-nino", "WARN", True),
    (r"\bnina\b", "niña", "missing-n-nina", "WARN", True),
    (r"\bmontana\b", "montaña", "missing-n-montana", "WARN", True),
    (r"\bsueno\b", "sueño", "missing-n-sueno", "WARN", True),
]

# Ambiguous — report only, no auto-fix
ACCENT_RULES_REPORT_ONLY: list[tuple[str, str, str, str, bool]] = [
    (r"\besta\b", "está (?)", "ambiguous-esta", "INFO", False),
    (r"\bque\b", "qué (in questions)", "ambiguous-que", "INFO", False),
    (r"\bcomo\b", "cómo (in questions)", "ambiguous-como", "INFO", False),
    (r"\bcual\b", "cuál (in questions)", "ambiguous-cual", "INFO", False),
    (r"\bdonde\b", "dónde (in questions)", "ambiguous-donde", "INFO", False),
    (r"\bcuando\b", "cuándo (in questions)", "ambiguous-cuando", "INFO", False),
    (r"\bporque\b", "por qué / porqué", "ambiguous-porque", "INFO", False),
]

# "mas" → "más", but skip when followed by "que"
MAS_RULE = (r"\bmas\b(?!\s+que)", "más", "missing-accent-mas", "WARN", True)


# ---------------------------------------------------------------------------
# File scope
# ---------------------------------------------------------------------------

EXT_ORG = frozenset({".org"})
EXT_MD = frozenset({".md", ".markdown"})
EXT_HTML = frozenset({".html", ".htm"})
EXT_TEX = frozenset({".tex"})
EXT_TXT = frozenset({".txt"})
EXT_BINARY = frozenset({".docx", ".pptx"})
EXT_TEXT = EXT_ORG | EXT_MD | EXT_HTML | EXT_TEX | EXT_TXT

# Formats where the analysed text is byte-identical to the file, so a fix can
# be written straight back. Elsewhere the checks run over a masked copy — an
# attribute value, a \label key or a math run is blanked out — and writing that
# copy back would destroy the file.
FMT_FIXABLE = frozenset({"org", "md", "txt"})


def formato_de(path: Path) -> str | None:
    """org | md | html | tex | txt for a supported path; None when out of scope."""
    ext = path.suffix.lower()
    if ext in EXT_ORG:
        return "org"
    if ext in EXT_MD:
        return "md"
    if ext in EXT_HTML:
        return "html"
    if ext in EXT_TEX:
        return "tex"
    if ext in EXT_TXT:
        return "txt"
    return None


def rejection_reason(path: Path) -> str | None:
    """Message explaining why this path is out of scope, or None if it is in."""
    if formato_de(path) is not None:
        return None
    ext = path.suffix.lower()
    allowed = " ".join(sorted(EXT_TEXT))
    if ext in EXT_BINARY:
        return (
            f"check-typography.py: {path.name} is binary and this script cannot "
            f"read it.\n"
            f"  The skill still covers .docx/.pptx: extract the text with the "
            f"`docx` / `pptx` skills and review it in the model pass."
        )
    return (
        f"check-typography.py: out of scope: {path.name} "
        f"({ext or 'no extension'}).\n"
        f"  Only prose documents are checked: {allowed} (plus .docx/.pptx via "
        f"extracted text).\n"
        f"  Code, data and configuration stay out even when they contain "
        f"Spanish: turning a straight quote into a guillemet inside a Python "
        f"string or a SQL query changes what the program does, and adding a "
        f"tilde to a JSON key or a column name breaks the schema.\n"
        f"  To review a snippet from such a file, paste it into the "
        f"conversation instead."
    )


def _blank(m: re.Match[str]) -> str:
    """Replace a match with spaces, keeping its newlines so line numbers hold."""
    return re.sub(r"[^\n]", " ", m.group(0))


def strip_html(text: str) -> str:
    """Blank out tags, <script>, <style> and comments, preserving line numbers."""
    text = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", _blank, text)
    text = re.sub(r"(?s)<!--.*?-->", _blank, text)
    text = re.sub(r"(?s)<[^>]+>", _blank, text)
    return htmllib.unescape(text)


# LaTeX environments whose body is not prose.
TEX_VERBATIM_ENVS = (
    "verbatim|Verbatim|lstlisting|minted|code|tikzpicture|filecontents"
    "|equation|align|gather|multline|displaymath|eqnarray"
)

# Commands whose braced argument is a key, a path or a literal — never prose.
TEX_OPAQUE_CMDS = (
    "label|ref|eqref|pageref|autoref|cref|Cref|nameref"
    "|cite|citep|citet|citeauthor|citeyear|nocite"
    "|includegraphics|input|include|usepackage|documentclass|RequirePackage"
    "|bibliography|bibliographystyle|addbibresource|printbibliography"
    "|url|href|texttt|verb|lstinline|path"
    "|hspace|vspace|setlength|addtolength|definecolor|color|textcolor"
    "|newcommand|renewcommand|providecommand|DeclareMathOperator"
    "|index|hypersetup|geometry|usetheme|usecolortheme|setbeamertemplate"
    "|graphicspath|bibitem|pagestyle|thispagestyle"
)


def strip_tex(text: str) -> str:
    """Reduce a LaTeX source to its prose, preserving line numbers.

    Section titles, captions and emphasis carry prose, so those commands are
    unwrapped to their argument. Keys, paths and literals are blanked with the
    command. Because the result no longer matches the file byte for byte, this
    format is check-only — see FMT_FIXABLE.
    """
    # Preamble and anything after the document: not prose, except the handful
    # of preamble commands that do carry prose and land on the title page. A
    # fragment with no \begin{document} (an \input-ed chapter) is all body.
    m = re.search(r"\\begin\{document\}", text)
    if m:
        head, body = text[: m.end()], text[m.end() :]
        keep = re.compile(
            r"\\(title|subtitle|author|date|institute|keywords|thanks)\*?\s*"
            r"(?:\[[^\]]*\])?\{([^{}]*)\}"
        )
        masked = []
        for line in head.split("\n"):
            k = keep.search(line)
            masked.append(
                " " * (len(line) - len(k.group(2))) + k.group(2)
                if k
                else " " * len(line)
            )
        text = "\n".join(masked) + body
        text = re.sub(r"(?s)\\end\{document\}.*", _blank, text)

    text = re.sub(
        rf"(?s)\\begin\{{({TEX_VERBATIM_ENVS})\*?\}}.*?\\end\{{\1\*?\}}", _blank, text
    )
    # Comments: % to end of line, but not an escaped \%.
    text = re.sub(r"(?<!\\)%[^\n]*", _blank, text)
    text = re.sub(r"(?s)\$\$.*?\$\$|\$[^$\n]*\$|\\\(.*?\\\)|\\\[.*?\\\]", _blank, text)
    text = re.sub(
        rf"\\({TEX_OPAQUE_CMDS})\*?\s*(\[[^\]]*\])?(\{{[^{{}}]*\}})*", _blank, text
    )
    # Unwrap prose-bearing commands: \section{Título} → the title. Repeat for
    # nesting (\textbf{\emph{x}}); three passes covers what real documents do.
    for _ in range(3):
        text = re.sub(
            r"\\[A-Za-z@]+\*?\s*(?:\[[^\]]*\])?\{([^{}]*)\}",
            lambda m: " " * (len(m.group(0)) - len(m.group(1))) + m.group(1),
            text,
        )
    # \begin{itemize}, \item, \\ and other bare control sequences.
    text = re.sub(r"\\(begin|end)\{[^{}]*\}", _blank, text)
    text = re.sub(r"\\[A-Za-z@]+\*?|\\\\|\\[^A-Za-z\s]", _blank, text)
    return text


# ---------------------------------------------------------------------------
# Org-mode text extraction
# ---------------------------------------------------------------------------

CODE_BLOCK_START = re.compile(r"^\s*#\+BEGIN_SRC\b", re.IGNORECASE)
CODE_BLOCK_END = re.compile(r"^\s*#\+END_SRC\b", re.IGNORECASE)
EXAMPLE_BLOCK_START = re.compile(r"^\s*#\+BEGIN_EXAMPLE\b", re.IGNORECASE)
EXAMPLE_BLOCK_END = re.compile(r"^\s*#\+END_EXAMPLE\b", re.IGNORECASE)
EXPORT_BLOCK_START = re.compile(r"^\s*#\+BEGIN_EXPORT\b", re.IGNORECASE)
EXPORT_BLOCK_END = re.compile(r"^\s*#\+END_EXPORT\b", re.IGNORECASE)
HEADING_NOEXPORT = re.compile(r"^\*+\s+.*:noexport:.*$")
HEADING_LINE = re.compile(r"^\*+\s+")
KEYWORD_LINE = re.compile(r"^\s*#\+[A-Za-z_]+:")
COMMENT_LINE = re.compile(r"^\s*#\s")
INLINE_CODE = re.compile(r"(~[^~\n]+~|=[^=\n]+=|`[^`\n]+`)")
INLINE_LATEX = re.compile(r"(\$[^$\n]+\$|\\\([^)]+\\\)|\\\[[^\]]+\\\])")
ORG_LINK = re.compile(r"\[\[[^\]]+\]\](?:\[[^\]]+\])?")


MD_FENCE = re.compile(r"^\s*(```|~~~)")
MD_LIST_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s")


def classify_lines_md(lines: list[str]) -> list[bool]:
    """Prose mask for markdown: skip fences, front matter, and indented code.

    Four spaces of indent is a code block at top level but ordinary
    continuation prose inside a list item, where a code block needs eight. The
    threshold follows that. Where the two remain ambiguous the line is left
    unchecked — a missed tilde is recoverable, a "corrected" code sample is
    not.
    """
    mask = [False] * len(lines)
    in_fence = False
    in_front_matter = False
    in_list = False

    for i, raw in enumerate(lines):
        line = raw.rstrip("\n")
        stripped = line.strip()

        if i == 0 and stripped == "---":
            in_front_matter = True
            continue
        if in_front_matter:
            if stripped in {"---", "..."}:
                in_front_matter = False
            continue

        if MD_FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        if not stripped:
            continue
        if MD_LIST_ITEM.match(line):
            in_list = True
        elif not line[:1].isspace():
            in_list = False
        indent = len(line[: len(line) - len(line.lstrip(" \t"))].expandtabs(4))
        if indent >= (8 if in_list else 4):
            continue
        if stripped.startswith(("<!--", "|", "<")):
            continue

        mask[i] = True

    return mask


def classify_lines(lines: list[str]) -> list[bool]:
    """Return a boolean mask: True if this line is prose we should check."""
    in_src = False
    in_example = False
    in_export = False
    noexport_depth = -1  # -1 means not inside a noexport subtree

    mask = [False] * len(lines)
    for i, raw in enumerate(lines):
        line = raw.rstrip("\n")

        # Track block state
        if in_src:
            if CODE_BLOCK_END.match(line):
                in_src = False
            continue
        if in_example:
            if EXAMPLE_BLOCK_END.match(line):
                in_example = False
            continue
        if in_export:
            if EXPORT_BLOCK_END.match(line):
                in_export = False
            continue

        if CODE_BLOCK_START.match(line):
            in_src = True
            continue
        if EXAMPLE_BLOCK_START.match(line):
            in_example = True
            continue
        if EXPORT_BLOCK_START.match(line):
            in_export = True
            continue

        # Track noexport subtrees
        m = HEADING_LINE.match(line)
        if m:
            depth = len(m.group(0).split()[0])  # number of stars
            if HEADING_NOEXPORT.match(line):
                noexport_depth = depth
            elif noexport_depth != -1 and depth <= noexport_depth:
                # Left the noexport subtree
                noexport_depth = -1
        if noexport_depth != -1:
            continue

        # Skip keyword lines and org comments
        if KEYWORD_LINE.match(line):
            continue
        if COMMENT_LINE.match(line) or line.startswith("# "):
            continue

        mask[i] = True

    return mask


def strip_inline_noise(text: str) -> str:
    """Remove inline code, math, and org links so regex doesn't match inside them."""
    text = ORG_LINK.sub(" ", text)
    text = INLINE_CODE.sub(" ", text)
    text = INLINE_LATEX.sub(" ", text)
    return text


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

QUESTION_END = re.compile(r"[?¿]")
EXCLAMATION_END = re.compile(r"[!¡]")


def check_opening_marks(lines: list[str], mask: list[bool]) -> list[Finding]:
    """Flag sentences ending in ? or ! that don't start with ¿ or ¡."""
    findings: list[Finding] = []
    for i, raw in enumerate(lines):
        if not mask[i]:
            continue
        line = strip_inline_noise(raw)
        # Find sentences ending with ? or !
        # A "sentence" for this check: text up to `?`/`!` from the previous
        # `.`, `?`, `!`, `;`, `:` or line start.
        for match in re.finditer(r"([^.?!;:\n]+[?!])", line):
            sentence = match.group(1).strip()
            # Capitalisation is left exactly as written. A question that opens
            # a sentence keeps its capital in Spanish ("¿Dónde está…"), and
            # lowercasing blindly wrecks proper nouns and acronyms — it turned
            # "CIIT publicará…?" into "¿cIIT publicará…?". Deciding whether a
            # given question is embedded ("Dime, ¿dónde está?") needs the
            # sentence before it, which this line-level pass does not have.
            if sentence.endswith("?") and "¿" not in sentence:
                findings.append(
                    Finding(
                        severity="ERROR",
                        line=i + 1,
                        rule="missing-opening-question-mark",
                        original=sentence,
                        suggested=f"¿{sentence}",
                        auto_fix=True,
                    )
                )
            if sentence.endswith("!") and "¡" not in sentence:
                findings.append(
                    Finding(
                        severity="ERROR",
                        line=i + 1,
                        rule="missing-opening-exclamation-mark",
                        original=sentence,
                        suggested=f"¡{sentence}",
                        auto_fix=True,
                    )
                )
    return findings


def check_accents(lines: list[str], mask: list[bool]) -> list[Finding]:
    """Apply the accent/ñ rule tables."""
    findings: list[Finding] = []
    all_rules = ACCENT_RULES_AUTOFIX + [MAS_RULE] + ACCENT_RULES_REPORT_ONLY
    for i, raw in enumerate(lines):
        if not mask[i]:
            continue
        line = strip_inline_noise(raw)
        for pattern, replacement, rule, severity, auto_fix in all_rules:
            for match in re.finditer(pattern, line, flags=re.IGNORECASE):
                word = match.group(0)
                # Don't warn if the word already has the accent (regex matches
                # ASCII variant); double-check by comparing
                if word.lower() == replacement.split()[0].lower():
                    continue
                findings.append(
                    Finding(
                        severity=severity,
                        line=i + 1,
                        rule=rule,
                        original=word,
                        suggested=replacement if auto_fix else None,
                        auto_fix=auto_fix,
                    )
                )
    return findings


def check_quotes(lines: list[str], mask: list[bool]) -> list[Finding]:
    """Flag paired ASCII double quotes as WARN (suggest guillemets)."""
    findings: list[Finding] = []
    # Paired: "word ... word"  (simple heuristic: even number of " on a line)
    pair_re = re.compile(r'"([^"\n]+)"')
    for i, raw in enumerate(lines):
        if not mask[i]:
            continue
        line = strip_inline_noise(raw)
        for match in pair_re.finditer(line):
            content = match.group(1)
            findings.append(
                Finding(
                    severity="WARN",
                    line=i + 1,
                    rule="ascii-quotes",
                    original=f'"{content}"',
                    suggested=f"«{content}»",
                    auto_fix=True,
                )
            )
    return findings


# ---------------------------------------------------------------------------
# Fix mode
# ---------------------------------------------------------------------------


def apply_fixes(
    lines: list[str], findings: list[Finding]
) -> tuple[list[str], list[Finding]]:
    """Apply auto-fixable findings to the lines. Returns new lines + applied list."""
    applied: list[Finding] = []
    # Group by line, apply in reverse order within each line
    by_line: dict[int, list[Finding]] = {}
    for f in findings:
        if f.auto_fix and f.suggested:
            by_line.setdefault(f.line, []).append(f)

    new_lines = lines.copy()
    for line_no, fs in by_line.items():
        idx = line_no - 1
        line = new_lines[idx]
        for f in fs:
            before = line
            # Use regex replacement to handle case
            # For word-level rules, the original is the exact word
            if f.rule.startswith("missing-accent-") or f.rule.startswith("missing-n-"):
                # Replace only the exact matched word (preserve case)
                line = re.sub(
                    r"\b" + re.escape(f.original) + r"\b",
                    f.suggested,
                    line,
                    count=1,
                )
            elif f.rule == "ascii-quotes":
                line = line.replace(f.original, f.suggested, 1)
            elif f.rule in (
                "missing-opening-question-mark",
                "missing-opening-exclamation-mark",
            ):
                # Replace the whole sentence
                line = line.replace(f.original, f.suggested, 1)
            # Only claim a fix that actually landed. Findings on the same line
            # overlap — an accent fix inside a quoted phrase leaves the
            # ascii-quotes finding's `original` stale, and its replace() then
            # matches nothing. Reporting it as applied would be a lie; leaving
            # it out keeps it visible on the next validation pass.
            if line != before:
                applied.append(f)
        new_lines[idx] = line
    return new_lines, applied


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------


def is_spanish_file(text: str, fmt: str) -> bool:
    """Does the document declare Spanish?

    Org preambles often sit well past line 30 (a teaching config puts
    `#+LANGUAGE: es` at line 113), and files are small enough that scanning
    fully is cheap.
    """
    low = text.lower()
    if re.search(r"^\s*#\+language:\s*es\b", low, flags=re.MULTILINE):
        return True
    if fmt == "md":
        head = "\n".join(text.splitlines()[:40]).lower()
        return bool(
            re.search(r"^\s*(lang|language):\s*[\"']?es\b", head, flags=re.MULTILINE)
        )
    if fmt == "html":
        return bool(
            re.search(r"<html[^>]*\blang\s*=\s*[\"']es\b", low)
            or re.search(r"content-language[^>]*content\s*=\s*[\"']es\b", low)
        )
    if fmt == "tex":
        return bool(
            re.search(
                r"\\usepackage(\[[^\]]*\b(spanish|es-mx|mexico)\b[^\]]*\])?\{babel\}",
                low,
            )
            or re.search(r"\\setmainlanguage(\[[^\]]*\])?\{spanish\}", low)
            or re.search(r"\\selectlanguage\{spanish\}", low)
        )
    # .txt carries no declaration anywhere: --lang es is the only way in.
    return False


def strip_for(text: str, fmt: str) -> str:
    """Mask whatever is not prose in this format, preserving line numbers."""
    if fmt == "html":
        return strip_html(text)
    if fmt == "tex":
        return strip_tex(text)
    return text


def prose_mask(lines: list[str], fmt: str) -> list[bool]:
    """Which lines are prose. html/tex were masked when the text was stripped,
    and txt is prose throughout, so for those every line is already fair game."""
    if fmt == "md":
        return classify_lines_md(lines)
    if fmt in {"html", "tex", "txt"}:
        return [True] * len(lines)
    return classify_lines(lines)


def analyze(
    text: str, fmt: str, label: str, assume_spanish: bool = False, notes: bool = False
) -> dict:
    if notes:
        text, blocks = solo_notas(text)
        if blocks == 0:
            return {"file": label, "skipped": "no #+begin_notes blocks", "findings": []}
    elif not (assume_spanish or is_spanish_file(text, fmt)):
        return {"file": label, "skipped": "not a Spanish file", "findings": []}
    text = strip_for(text, fmt)
    lines = text.splitlines(keepends=False)
    mask = prose_mask(lines, fmt)

    findings: list[Finding] = []
    findings.extend(check_opening_marks(lines, mask))
    findings.extend(check_accents(lines, mask))
    findings.extend(check_quotes(lines, mask))

    # Sort by (line, severity)
    severity_order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    findings.sort(key=lambda f: (f.line, severity_order.get(f.severity, 9)))

    return {
        "file": label,
        "findings": [asdict(f) for f in findings],
    }


def fix_text(
    text: str, fmt: str, assume_spanish: bool = False, notes: bool = False
) -> tuple[list[str], list[Finding], str | None]:
    """Fixed lines of TEXT, the findings applied, and why nothing was checked
    (None when it was). Under `notes`, only lines inside #+begin_notes change."""
    lines = text.splitlines(keepends=False)
    mask = prose_mask(lines, fmt)
    if notes:
        inside, blocks = mascara_notas(lines)
        if blocks == 0:
            return lines, [], "no #+begin_notes blocks"
        mask = [prose and note for prose, note in zip(mask, inside)]
    elif not (assume_spanish or is_spanish_file(text, fmt)):
        return lines, [], "not a Spanish file"

    findings: list[Finding] = []
    findings.extend(check_opening_marks(lines, mask))
    findings.extend(check_accents(lines, mask))
    findings.extend(check_quotes(lines, mask))
    new_lines, applied = apply_fixes(lines, findings)
    return new_lines, applied, None


def fix_in_place(
    path: Path, fmt: str, assume_spanish: bool = False, notes: bool = False
) -> dict:
    text = path.read_text(encoding="utf-8")
    new_lines, applied, skipped = fix_text(text, fmt, assume_spanish, notes)
    if skipped:
        return {"file": str(path), "skipped": skipped, "applied": []}
    if applied:
        backup = path.with_suffix(path.suffix + ".bak")
        shutil.copy2(path, backup)
        path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    return {
        "file": str(path),
        "applied": [asdict(f) for f in applied],
        "backup": str(backup) if applied else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", help="Prose document to check, or - for stdin")
    parser.add_argument(
        "--fix", action="store_true", help="Apply auto-fixes in place (creates .bak)"
    )
    parser.add_argument(
        "--lang",
        choices=("es",),
        help="assert the file is Spanish when it declares no language",
    )
    parser.add_argument(
        "--notes",
        action="store_true",
        help="in an .org file, check (or fix) only the #+begin_notes blocks",
    )
    args = parser.parse_args()

    if args.file == "-":
        if args.notes:
            print("check-typography.py: --notes needs an .org file, not stdin", file=sys.stderr)
            return 2
        text = sys.stdin.read()
        if args.fix:
            new_lines, applied, _ = fix_text(text, "txt", assume_spanish=True)
            fixed = "\n".join(new_lines) + ("\n" if text.endswith("\n") else "")
            result = {"file": "<stdin>", "applied": [asdict(f) for f in applied], "text": fixed}
        else:
            result = analyze(text, "txt", "<stdin>", assume_spanish=True)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    path = Path(args.file)
    if not path.exists():
        print(json.dumps({"error": f"file not found: {path}"}), file=sys.stderr)
        return 1

    reason = rejection_reason(path)
    if reason:
        print(reason, file=sys.stderr)
        return 2

    fmt = formato_de(path)
    assert fmt is not None  # rejection_reason() already returned for unsupported
    if args.fix and fmt not in FMT_FIXABLE:
        why = {
            "html": "a line-level regex cannot tell an attribute value or a URL "
            "from a text node, so an accent fix would silently rewrite href "
            "targets",
            "tex": "the checks run over a copy with the preamble, math runs and "
            "\\label keys masked out, and a .tex is usually generated from an "
            ".org source, where the fix belongs — otherwise the next export "
            "discards it",
        }[fmt]
        print(
            f"check-typography.py: --fix is not available for .{fmt}: {why}. "
            f"Run without --fix and apply the findings to the source by hand.",
            file=sys.stderr,
        )
        return 2

    if args.notes and fmt != "org":
        print(f"check-typography.py: --notes only applies to .org: {path.name}", file=sys.stderr)
        return 2

    assume = args.lang == "es"
    result = (
        fix_in_place(path, fmt, assume, args.notes)
        if args.fix
        else analyze(path.read_text(encoding="utf-8"), fmt, str(path), assume, args.notes)
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result.get("skipped") == "no #+begin_notes blocks":
        print(
            f"check-typography.py: {path.name} has no #+begin_notes blocks — nothing was checked.",
            file=sys.stderr,
        )
        return 3
    if result.get("skipped"):
        print(
            f"check-typography.py: {path.name} declares no Spanish "
            f"({'#+LANGUAGE: es' if fmt == 'org' else 'lang: es'}) — nothing was "
            f"checked. Pass --lang es to assert it.",
            file=sys.stderr,
        )
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
