# Modo `ortografia` — tipografía y ortografía

Guide for the `ortografia` pass of the `spanish` skill: a linter and
auto-fixer for Spanish orthography and typography. It runs on every Spanish
text, after `natural` or `claro` when either applies. Two passes:

1. **Typography & accents** — pure regex, no external deps
2. **Spelling** — `aspell` with `es_MX` dictionary + project allowlist

The rule tables are the companion files in this directory. The executable
logic lives in `~/.claude/skills/spanish/scripts/`.

Mode choice, file scope in full, and the order relative to `natural` / `claro`
live in `../../SKILL.md` and `../precedencia.md`. This guide covers only the
two checkers.

## Ámbito de archivos

Prose in documents, and nothing else. The scripts enforce this themselves —
they exit `2` on anything outside the list.

| Format | Typography (`check-typography.py`) | Spelling (`check-spelling.sh`) |
|---|---|---|
| `.org` | check + `--fix` | yes |
| `.md`, `.markdown` | check + `--fix` | yes |
| `.txt` | check + `--fix` (needs `--lang es`) | yes (needs `--lang es`) |
| `.tex` | check only — `--fix` refused | yes |
| `.html`, `.htm` | check only — `--fix` refused | no: the stripper does not handle tags |
| text on stdin (`-`) | check + `--fix` (corrected text in `text`); taken as Spanish | yes; taken as Spanish |
| `.org` with `--notes` | only `#+begin_notes` blocks; `--fix` writes only there; taken as Spanish | only the notes; taken as Spanish |
| `.docx`, `.pptx` | model pass on text extracted by the `docx` / `pptx` skills | same |
| everything else | **refused (exit 2)** | **refused (exit 2)** |

`--fix` is refused wherever the analysed text is not byte-identical to the
file. On HTML a line-level regex cannot tell an attribute value or a URL from a
text node, so "fixing" an accent would silently rewrite `href` targets. On
LaTeX the checks run over a copy with the preamble, math runs and `\label` keys
masked out — and a `.tex` is usually generated from an `.org` source, where the
fix belongs, since the next export discards anything written to the `.tex`.

What is read inside a `.tex`: section titles, captions, `\textbf`-style
emphasis, the body, and `\title`/`\author` from the preamble. What is skipped:
the rest of the preamble, comments, math, `verbatim`/`lstlisting`, `\label` and
`\cite` keys, image paths, and anything after `\end{document}`.

`.txt` carries no language declaration anywhere, so it always needs `--lang es`.

Code, data and configuration are refused even when full of Spanish; the
reasons are in `../precedencia.md` §3.

## Variables

- `TARGET`: path or glob with an allowed extension, or text on stdin (required)
- `DRY_RUN`: if the user says "dry-run" or "check only", report without modifying
- `WITH_SPELLING`: default true when `aspell` is installed; skip when absent
- `LANG_ASSERT`: pass `--lang es` when the document carries no language
  declaration; without it the scripts check nothing and exit `3`

## Workflow

### Phase 1 — Discover files

Accept single files, directories, or globs. For each candidate:
- Must carry an allowed extension — `.org`, `.md`, `.markdown`, `.tex`, `.txt`,
  `.html`, `.htm` (see the scope table). Anything else is refused, not silently
  skipped.
- Must declare Spanish: `#+LANGUAGE: es` anywhere in an org file, `lang: es` /
  `language: es` in markdown front matter, `<html lang="es">` in HTML,
  `\usepackage[spanish]{babel}` or `\setmainlanguage{spanish}` in LaTeX. When
  the document declares nothing — always the case for `.txt` — and the user has
  asserted Spanish, add the `--lang es` flag.
- Exclude: `archive/`, `*.bak`, `.org_archive`, any subtree tagged `:noexport:`

### Phase 2 — Typography check

Run `~/.claude/skills/spanish/scripts/check-typography.py <file>` (or `-` for stdin, `--notes` for speaker
notes). Its rule tables mirror `accents.md` and `typography.md`, and it emits
JSON findings. Each finding has:

```json
{"severity": "ERROR|WARN|INFO",
 "line": 42,
 "rule": "missing-opening-mark-question",
 "original": "Donde esta?",
 "suggested": "¿Dónde está?"}
```

Code blocks (`#+BEGIN_SRC`…`#+END_SRC`), LaTeX blocks, URLs, and links are skipped — the script is prose-only.

### Phase 3 — Spelling check (optional)

If `aspell` is available, run `~/.claude/skills/spanish/scripts/check-spelling.sh <file>` (or `-`, or `--notes`):
- Strips markup with an awk pass that preserves line numbers
- Pipes plain text to `aspell list -l es_MX` with `ignore-words.txt` as the personal dictionary
- Returns one unknown word per line with line numbers

### Phase 4 — Report or fix

**Dry-run** (default): print a table matching the `org-fix` command format.

```
# Spanish Validation Report

## lecture-01.org

| Sev   | Line | Rule                          | Issue                             |
|-------|------|-------------------------------|-----------------------------------|
| ERROR | 15   | missing-opening-mark          | "Donde esta?" → "¿Dónde está?"    |
| WARN  | 42   | missing-accent-tambien        | "tambien" → "también"             |
| WARN  | 88   | ascii-quotes                  | '"hola"' → '«hola»'               |
| INFO  | 103  | anglicism-email               | consider "correo" instead         |

Errors: 1 | Warnings: 2 | Info: 1
```

**Fix mode**: create `.bak` before editing, apply ERROR + unambiguous WARN rules in reverse-line order, re-validate, print what changed.

The `applied` list reports only fixes that actually landed. Findings overlap on
a line — an accent fix inside a quoted phrase leaves the `ascii-quotes`
finding's `original` stale, so its replacement matches nothing. Such a finding
is *not* reported as applied; it survives to the next validation pass, which is
why fix mode is documented as "apply, then re-validate". Two passes converge.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | checked (findings may be present) |
| 1 | file not found (`check-typography.py`) / `aspell` missing (`check-spelling.sh`) |
| 2 | out of scope: refused extension, `--fix` on `.html`/`.tex`, or `--notes` off `.org` / on stdin |
| 3 | in scope but **nothing was checked**: no Spanish declared, or `--notes` found no notes |

Code `3` matters: an undeclared file used to return an empty finding list with
exit 0, which reads exactly like a clean document. Never report "orthography
checked" on a `3`.

## Severity model

| Severity | Meaning | Auto-fix |
|---|---|---|
| ERROR | Export will render wrong (missing ¿/¡ mark) | Yes |
| WARN | Probably wrong but context-dependent | Yes only when unambiguous |
| INFO | Style suggestion | No — report only |

## Rule files

- **`accents.md`** — word-boundary regex table for common missing tildes
- **`typography.md`** — ¿/¡ pairs, guillemets, em-dash vs hyphen rules
- **`ignore-words.txt`** — project-specific words aspell should accept (CIIT, Pyomo, HiGHS, dbt, Triage, etc.)

## Examples

**Missing opening mark**
```
- Donde esta el archivo?
+ ¿Dónde está el archivo?
```

**Missing accent (auto-fix)**
```
- La clase tambien cubre optimizacion.
+ La clase también cubre optimización.
```

**Ambiguous `esta` (report only, no auto-fix)**
```
La esta semana esta ocupada.
       ^WARN^ could be "está" (verb) or "esta" (demonstrative) — review manually
```

**ASCII quotes → guillemets**
```
- Llamamos a esto "optimización dialéctica".
+ Llamamos a esto «optimización dialéctica».
```
