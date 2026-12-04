#!/usr/bin/env bash
# Spelling checker for the `ortografia` pass of the `spanish` skill — aspell
# wrapper for Spanish prose documents.
#
# Strips markup (org src blocks, markdown fences, latex, links, keyword lines)
# and pipes the remaining prose through aspell with the es_MX dictionary.
# Unknown words are reported as JSON findings, one per line, with line numbers
# derived by re-scanning the original file.
#
# Scope — prose documents only: .org, .md, .markdown, .tex and .txt. Code,
# data and configuration are refused even when they contain Spanish; .html goes
# through the typography pass instead, since this stripper does not handle
# tags. See ../references/precedencia.md §3.
#
# Usage:
#     check-spelling.sh [--lang es] FILE
#     check-spelling.sh --notes DECK.org     # only #+begin_notes blocks
#     pbpaste | check-spelling.sh -          # a pasted paragraph
#
# Text on stdin, and the notes selected by --notes, are taken as Spanish:
# passing them is the declaration, whatever the surrounding document says.
#
# Output: JSON to stdout.
#     {"file": "...", "unknown": [{"line": 42, "word": "..."}]}
#
# Exit codes:
#     0  success (zero or more findings)
#     1  aspell missing — user should install `aspell` + `aspell-es`
#     2  file not found, not readable, out of scope, or --notes off .org / on stdin
#     3  in scope but nothing was checked: not declared Spanish, or no notes

set -euo pipefail

FILE=""
ASSUME_SPANISH=0
NOTES_ONLY=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --notes)
            NOTES_ONLY=1
            shift
            ;;
        --lang)
            if [[ "${2:-}" != "es" ]]; then
                echo '{"error": "usage: --lang es"}' >&2
                exit 2
            fi
            ASSUME_SPANISH=1
            shift 2
            ;;
        *)
            FILE="$1"
            shift
            ;;
    esac
done

if [[ -z "$FILE" ]]; then
    echo '{"error": "usage: check-spelling.sh [--lang es] [--notes] FILE|-"}' >&2
    exit 2
fi

# stdin: copy to a temp file so the rest of the script reads one path. The
# label in the JSON stays "<stdin>".
LABEL="$FILE"
STDIN_COPY=""
if [[ "$FILE" == "-" ]]; then
    if [[ "$NOTES_ONLY" -eq 1 ]]; then
        echo "check-spelling.sh: --notes needs an .org file, not stdin" >&2
        exit 2
    fi
    STDIN_COPY="$(mktemp)"
    trap 'rm -f "$STDIN_COPY"' EXIT
    cat > "$STDIN_COPY"
    FILE="$STDIN_COPY"
    LABEL="<stdin>"
    ASSUME_SPANISH=1
fi

if [[ ! -r "$FILE" ]]; then
    echo "{\"error\": \"file not readable: $FILE\"}" >&2
    exit 2
fi

# Scope gate. Prose documents only — code, data and configuration stay out
# even when they contain Spanish: aspell would flag every identifier, and the
# findings would drown the real ones.
FILE_LOWER="$(printf '%s' "$FILE" | tr '[:upper:]' '[:lower:]')"
[[ -n "$STDIN_COPY" ]] && FILE_LOWER="stdin.txt"
case "$FILE_LOWER" in
    *.org) FMT=org ;;
    *.md|*.markdown) FMT=md ;;
    *.tex) FMT=tex ;;
    *.txt) FMT=txt ;;
    *.html|*.htm)
        echo "check-spelling.sh: the spelling pass does not strip HTML tags, so" \
             "every attribute and class name would be reported as a misspelling." \
             "Spell-check the source document (.org / .md) instead; the" \
             "typography pass does cover .html." >&2
        exit 2
        ;;
    *)
        echo "check-spelling.sh: out of scope: $FILE." \
             "Only prose documents are spell-checked: .org .md .markdown .tex .txt." \
             "Code, data and configuration stay out even when they contain" \
             "Spanish. Paste a snippet into the conversation instead." >&2
        exit 2
        ;;
esac

if [[ "$NOTES_ONLY" -eq 1 ]]; then
    if [[ "$FMT" != org ]]; then
        echo "check-spelling.sh: --notes only applies to .org: $FILE" >&2
        exit 2
    fi
    if ! grep -iqE '^[[:space:]]*#\+begin_notes' "$FILE"; then
        printf '{"file": "%s", "skipped": "no #+begin_notes blocks", "unknown": []}\n' "$LABEL"
        echo "check-spelling.sh: $FILE has no #+begin_notes blocks — nothing was checked." >&2
        exit 3
    fi
    ASSUME_SPANISH=1
fi

# Require a Spanish file. Scan the whole file — org preambles often sit
# well past line 30 (e.g. #+LANGUAGE: es at line 113 in teaching configs),
# and files are small enough that grepping fully is cheap. Markdown declares
# the language in YAML front matter, LaTeX through babel or polyglossia, and
# a .txt cannot declare it at all — there, --lang es is the only way in.
if [[ "$ASSUME_SPANISH" -eq 0 ]] \
    && ! grep -iE '^\s*#\+LANGUAGE:\s*es\b' "$FILE" >/dev/null \
    && ! grep -iE '^\s*(lang|language):\s*["'"'"']?es\b' "$FILE" >/dev/null \
    && ! grep -iE '\\(usepackage\[[^]]*spanish[^]]*\]\{babel\}|setmainlanguage(\[[^]]*\])?\{spanish\}|selectlanguage\{spanish\})' "$FILE" >/dev/null; then
    printf '{"file": "%s", "skipped": "not a Spanish file", "unknown": []}\n' "$FILE"
    echo "check-spelling.sh: $FILE declares no Spanish (#+LANGUAGE: es," \
         "lang: es, or spanish babel) — nothing was checked. Assert it with" \
         "the --lang es flag." >&2
    exit 3
fi

# Locate the project ignore-words file (sibling of this script)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IGNORE_FILE="$SCRIPT_DIR/../references/ortografia/ignore-words.txt"

# Build an aspell personal dictionary file (aspell format: header + words).
# aspell rejects the whole dict if any entry contains non-word characters
# (hyphens, dots, colons, etc.), so filter them out defensively and emit a
# warning to stderr so a malformed entry doesn't silently disable the check.
PERSONAL_DICT="$(mktemp)"
trap 'rm -f "$PERSONAL_DICT" "$STDIN_COPY"' EXIT
{
    # Fourth field sets the dict's encoding; required so aspell interprets
    # multi-byte UTF-8 entries (Unánue, año, etc.) correctly instead of
    # reading them as Latin-1 and flagging mid-word high bytes.
    echo "personal_ws-1.1 es 0 utf-8"
    if [[ -r "$IGNORE_FILE" ]]; then
        # Strip blank lines, comments, and entries containing characters
        # aspell rejects in personal dicts. Letters (ASCII + common Spanish
        # diacritics) and digits only.
        while IFS= read -r raw; do
            # Skip blank / comment lines
            [[ -z "${raw// /}" || "${raw#\#}" != "$raw" ]] && continue
            # aspell forbids digits mid-word too ("E2B", "3D"), so allow
            # only letters. Tokens like "E2B" in document text aren't
            # flagged by aspell anyway (it skips mixed alnum tokens).
            if [[ "$raw" =~ ^[A-Za-záéíóúñÁÉÍÓÚÑüÜ]+$ ]]; then
                printf '%s\n' "$raw"
            else
                printf 'warning: skipping ignore-words entry "%s" (invalid chars for aspell personal dict)\n' "$raw" >&2
            fi
        done < "$IGNORE_FILE"
    fi
} > "$PERSONAL_DICT"

# Strip org markup: remove src blocks, example blocks, export blocks,
# keyword lines, comment lines, inline code, inline latex, and org links.
# Use awk to preserve line numbers (replace stripped content with blank lines
# so the line numbering survives).
STRIPPED="$(mktemp)"
trap 'rm -f "$PERSONAL_DICT" "$STDIN_COPY" "$STRIPPED"' EXIT

awk -v fmt="$FMT" -v notes_only="$NOTES_ONLY" '
    # Unwrap \name{content} to its content, for LaTeX commands that carry
    # prose (\section, \caption, \textbf). Each turn of the loop drops one
    # command name, so the string shrinks and the loop terminates.
    function unwrap(s,   piece, brace, content) {
        while (match(s, /\\[A-Za-z@]+\*?(\[[^]]*\])?\{[^{}]*\}/)) {
            piece = substr(s, RSTART, RLENGTH)
            brace = index(piece, "{")
            content = substr(piece, brace + 1, length(piece) - brace - 1)
            s = substr(s, 1, RSTART - 1) " " content " " substr(s, RSTART + RLENGTH)
        }
        return s
    }

    BEGIN {
        in_block=0; in_drawer=0; in_fence=0; in_front=0
        in_preamble=(fmt == "tex"); in_verb=0
        # LaTeX commands whose argument is a key, a path or a literal.
        opaque = "label|ref|eqref|pageref|autoref|cref|Cref|nameref" \
                 "|cite|citep|citet|citeauthor|citeyear|nocite" \
                 "|includegraphics|input|include|usepackage|documentclass" \
                 "|bibliography|bibliographystyle|addbibresource|url|href" \
                 "|texttt|verb|lstinline|path|hspace|vspace|setlength" \
                 "|definecolor|textcolor|newcommand|renewcommand|index" \
                 "|hypersetup|geometry|usetheme|usecolortheme|graphicspath"
        verb_envs = "verbatim|Verbatim|lstlisting|minted|code|tikzpicture" \
                    "|equation|align|gather|multline|displaymath|eqnarray"
    }

    # Plain text has no markup to strip: every line goes through as written.
    fmt == "txt" { print; next }

    # --notes: everything outside #+begin_notes is blanked, delimiters too.
    # Lines inside fall through to the org rules below, so a src block nested
    # in the notes is still skipped. Must run before the generic block rule,
    # which would otherwise blank the notes themselves.
    notes_only && tolower($0) ~ /^[[:space:]]*#\+begin_notes/ { in_notes=1; print ""; next }
    notes_only && tolower($0) ~ /^[[:space:]]*#\+end_notes/   { in_notes=0; print ""; next }
    notes_only && !in_notes { print ""; next }

    # LaTeX: the preamble is machinery, except the few commands that print.
    fmt == "tex" && /\\begin\{document\}/ { in_preamble=0; print ""; next }
    fmt == "tex" && /\\end\{document\}/   { after_doc=1; print ""; next }
    fmt == "tex" && after_doc { print ""; next }
    fmt == "tex" && in_preamble {
        if ($0 ~ /\\(title|subtitle|author|date|institute|thanks)\*?[[:space:]]*(\[[^]]*\])?\{/)
            print unwrap($0)
        else
            print ""
        next
    }
    fmt == "tex" && $0 ~ "\\\\begin\\{(" verb_envs ")\\*?\\}" { in_verb=1; print ""; next }
    fmt == "tex" && $0 ~ "\\\\end\\{(" verb_envs ")\\*?\\}"   { in_verb=0; print ""; next }
    fmt == "tex" && in_verb { print ""; next }
    fmt == "tex" {
        line = $0
        # LaTeX comments: % to end of line, unless escaped as \%
        p = index(line, "%")
        while (p > 0) {
            if (p == 1 || substr(line, p - 1, 1) != "\\") {
                line = substr(line, 1, p - 1)
                break
            }
            q = index(substr(line, p + 1), "%")
            if (q == 0) break
            p = p + q
        }
        gsub(/\$[^$]*\$/, " ", line)
        gsub(/\\\([^)]*\\\)/, " ", line)
        gsub(/\\\[[^]]*\\\]/, " ", line)
        while (match(line, "\\\\(" opaque ")\\*?[[:space:]]*(\\[[^]]*\\])?(\\{[^{}]*\\})*")) {
            line = substr(line, 1, RSTART - 1) " " substr(line, RSTART + RLENGTH)
        }
        # Environment delimiters go before unwrap(), which would otherwise
        # hand back "document" as if it were prose.
        gsub(/\\begin\{[^{}]*\}|\\end\{[^{}]*\}/, " ", line)
        line = unwrap(line)
        gsub(/\\[A-Za-z@]+\*?|\\\\/, " ", line)
        print line
        next
    }

    # Markdown YAML front matter: the keys are not prose.
    fmt == "md" && NR == 1 && $0 == "---" { in_front=1; print ""; next }
    in_front { if ($0 == "---" || $0 == "...") in_front=0; print ""; next }

    # Markdown fenced code blocks (``` or ~~~). Checked first: a fence can
    # wrap anything, including lines that look like org keywords.
    /^[[:space:]]*(```|~~~)/ { in_fence = 1 - in_fence; print ""; next }
    in_fence { print ""; next }

    # Generic block handling: any #+begin_FOO ... #+end_FOO (case-insensitive).
    # Covers src, example, export, quote, verse, comment, center, ascii, etc.
    tolower($0) ~ /^[[:space:]]*#\+begin_/ { in_block=1; print ""; next }
    tolower($0) ~ /^[[:space:]]*#\+end_/   { in_block=0; print ""; next }
    in_block { print ""; next }

    # Property drawers (:PROPERTIES: ... :END:) and any :NAME: drawer.
    # Org-mode drawer names are uppercase letters / digits / underscore.
    /^[[:space:]]*:[A-Z][A-Z0-9_]*:[[:space:]]*$/ { in_drawer=1; print ""; next }
    /^[[:space:]]*:END:[[:space:]]*$/             { in_drawer=0; print ""; next }
    in_drawer { print ""; next }

    # Keyword lines: #+TITLE:, #+attr_latex:, #+attr_html:, #+name:,
    # #+exclude-tags:, etc. Org accepts mixed case and hyphens.
    tolower($0) ~ /^[[:space:]]*#\+[a-z0-9_-]+:/ { print ""; next }

    # Property lines inside a subtree (e.g. :CUSTOM_ID: value). Matches a
    # leading :NAME: followed by arbitrary content on the same line.
    /^[[:space:]]*:[A-Z][A-Z0-9_]*:[[:space:]]/ { print ""; next }

    # Org line comments. In markdown the same shape is an ATX heading, which
    # is prose and gets spell-checked.
    fmt != "md" && /^[[:space:]]*#[[:space:]]/ { print ""; next }

    {
        line = $0
        # Strip inline code / verbatim / math / LaTeX commands / links.
        gsub(/~[^~]+~/, " ", line)
        gsub(/=[^=]+=/, " ", line)
        gsub(/`[^`]+`/, " ", line)
        gsub(/\$[^$]+\$/, " ", line)
        gsub(/\\\([^)]+\\\)/, " ", line)
        gsub(/\\\[[^]]+\\\]/, " ", line)
        # LaTeX commands with up to three arg groups:
        #   \name{a}   \name[opt]{a}   \name{a}{b}   \name{a}{b}{c}
        # Run three passes so chained {...}{...}{...} is consumed fully.
        for (i = 0; i < 3; i++) {
            gsub(/\\[A-Za-z]+\*?(\[[^]]*\])?\{[^{}]*\}/, " ", line)
        }
        # Any remaining bare LaTeX commands:  \name
        gsub(/\\[A-Za-z]+\*?/, " ", line)
        # Org inline macro invocations: {{{name}}} or {{{name(args)}}}
        gsub(/\{\{\{[^}]+\}\}\}/, " ", line)
        # Org links [[url][desc]] → keep desc only (desc is prose)
        gsub(/\[\[[^]]+\]\[([^]]+)\]\]/, " \\1 ", line)
        gsub(/\[\[[^]]+\]\]/, " ", line)
        print line
    }
' "$FILE" > "$STRIPPED"

# Run aspell on each line, collecting unknowns with line numbers
FINDINGS_JSON="$(mktemp)"
trap 'rm -f "$PERSONAL_DICT" "$STDIN_COPY" "$STRIPPED" "$FINDINGS_JSON"' EXIT
echo "[" > "$FINDINGS_JSON"

FIRST=1
line_no=0
while IFS= read -r line; do
    line_no=$((line_no + 1))
    [[ -z "$line" ]] && continue
    # aspell list emits one unknown word per line
    while IFS= read -r word; do
        [[ -z "$word" ]] && continue
        if [[ $FIRST -eq 1 ]]; then
            FIRST=0
        else
            echo "," >> "$FINDINGS_JSON"
        fi
        # Escape double quotes and backslashes in the word for JSON
        esc="$(printf '%s' "$word" | sed 's/\\/\\\\/g; s/"/\\"/g')"
        printf '  {"line": %d, "word": "%s"}' "$line_no" "$esc" >> "$FINDINGS_JSON"
    done < <(printf '%s\n' "$line" | aspell list -l es_MX --personal="$PERSONAL_DICT" || true)
done < "$STRIPPED"

echo "" >> "$FINDINGS_JSON"
echo "]" >> "$FINDINGS_JSON"

# Emit final JSON
printf '{"file": "%s", "unknown": ' "$LABEL"
cat "$FINDINGS_JSON"
printf '}\n'
