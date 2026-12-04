# Typography rules

Beyond accents, Spanish has several typographic conventions that differ from English:

## Opening marks (mandatory in Spanish)

Every question must open with `¿` and every exclamation with `¡`. The script detects sentences ending with `?` or `!` and checks whether the matching opener exists.

| Rule | Severity | Auto-fix |
|---|---|---|
| Sentence ends with `?` but has no `¿` | ERROR | Yes — insert `¿` at the start of the sentence |
| Sentence ends with `!` but has no `¡` | ERROR | Yes — insert `¡` |

**Sentence boundary detection**: a "sentence" starts after `.`, `?`, `!`, `:`, newline, or beginning-of-line, and ends at the closing `?` or `!`. Inline questions in the middle of a sentence (e.g., "Dijo, '¿cómo?', y se fue.") are tolerated.

**False positives to avoid**:
- URLs containing `?` (query strings) — skip if the `?` is inside an org `[[link]]`
- Code snippets — skip if inside `#+BEGIN_SRC`…`#+END_SRC` or inline `~...~` / `=...=`
- Ternary-like code in text (rare)

## Quotes

Spanish prefers guillemets (`«...»`) for primary quotes, then curly double quotes (`"..."`), then curly single (`'...'`). ASCII `"..."` is treated as improper.

| Rule | Severity | Auto-fix |
|---|---|---|
| Paired ASCII `"..."` in prose | WARN | Yes — convert to `«...»` |
| Mixed ASCII and curly quotes in same document | WARN | No — manual review |
| Unpaired ASCII `"` | INFO | No — might be measurement (inches), code, etc. |

## Em-dash vs hyphen

| Rule | Severity | Auto-fix |
|---|---|---|
| Parenthetical with ` - text - ` (spaces around hyphen) | WARN | No — suggest em-dash `—` (U+2014) but don't auto-fix (too ambiguous) |
| Double hyphen `--` | INFO | No — could be intentional (CLI flags) |

## Non-breaking space before units (RAE rule)

| Rule | Severity | Auto-fix |
|---|---|---|
| Number directly touching unit: `5kg`, `10m`, `100km` | INFO | No — user should choose format (might already use `\SI{}{}` in LaTeX) |

## Anglicisms (report-only suggestions)

| English word | Spanish equivalent | Notes |
|---|---|---|
| email | correo electrónico, correo | Both accepted, "correo" in running text |
| click | clic | RAE accepts clic |
| backup | copia de seguridad | More formal; "respaldo" also ok |
| software | software (accepted) | No change — just accent variation |
| link | enlace | |
| browser | navegador | |
| default | predeterminado, por defecto | |

These fire as INFO only — the user decides whether to substitute.

## Dates and numbers (INFO)

- Dates: `DD/MM/YYYY` preferred over `MM/DD/YYYY`
- Decimal separator: comma in Spain, point in Mexico — respect project convention via `#+LANGUAGE: es` dialect hints (not yet implemented)
- Thousands separator: non-breaking space (`\,` in LaTeX) or point; avoid comma (collides with decimal)

## Out of scope (will not check)

- Subject-verb agreement
- Dequeísmo / queísmo
- Leísmo / laísmo
- Gender agreement on adjectives
- Subjunctive mood usage

These require a real grammar engine (LanguageTool or similar). Deferred to a future phase.
