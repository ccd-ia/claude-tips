---
name: org-fix
description: >
  Validate and auto-repair org-mode files against the project's org
  conventions (required headers, image/table/babel block attributes).
  Use whenever authoring or editing a .org file, and before exporting one.
  Triggers on "fix org", "validate org", "check org conventions",
  "org lint". Do NOT use for exporting org to PDF (use org-export), for
  reviewing academic paper content (use paper-review), or for fixing
  user story org files (use ui-stories-fix).
argument-hint: <file-or-glob> [dry-run]
effort: medium
---

# Purpose

Validate org-mode files against the mandatory house conventions and
auto-repair violations. This is the org-mode equivalent of a linter +
auto-formatter.

This skill is the canonical statement of those conventions. The global
CLAUDE.md carries only a pointer here, so a rule change lands in this file
and nowhere else.

## Checker

`scripts/check-org.py` implements every check below (Sections 1–9) and reports
them with the severities of this file. It does not repair: the skill applies the
fixes, then runs the checker again. Change a rule here and in the script
together, and add a case to `tests/test_check_org.py`.

```bash
python3 ~/.claude/skills/org-fix/scripts/check-org.py FILE_OR_DIR [...]
python3 ~/.claude/skills/org-fix/scripts/check-org.py --strict lectures/   # exit 1 on WARN too
python3 ~/.claude/skills/org-fix/scripts/check-org.py --json FILE
python3 ~/.claude/skills/org-fix/tests/test_check_org.py                   # regression suite
```

Exit codes: `0` checked (findings may be present), `1` at least one ERROR (with
`--strict`, ERROR or WARN), `2` out of scope (not a `.org` file). Same shape and
codes as `check-natural.py` and `check-english.py`.

Where this file's prose leaves a choice open, the script makes it explicit:

- **Effective options.** A required `#+OPTIONS:` key that the SETUPFILE already
  sets to the required value counts as present, because Section 8 strips it from
  the file. Only a key the *file* sets to another value is an override (INFO).
- **Reports** (`#+LATEX_CLASS: corporate-report`) need neither `#+THEME:` nor the
  teaching SETUPFILE, and carrying the latter is an ERROR.
- **Section 6** skips `:noexport:` and `COMMENT` headings.
- **Long lines** (Section 5) are one INFO per file with the count, not one per
  line.

## Variables

- **TARGET**: $1 (required — file path or glob pattern, e.g., `lectures/*.org` or `lecture-01.org`)
- **DRY_RUN**: if "dry-run" appears anywhere in $ARGUMENTS, report issues without fixing. Default: false.

## Convention Checks

### Severity Levels

| Severity | Meaning | Auto-Fix |
|---|---|---|
| ERROR | Missing required element — document will not export correctly | Yes |
| WARN | Missing recommended element — document exports but suboptimally | Yes |
| INFO | Style suggestion — not auto-fixed | No (report only) |

### 1. Required Document Headers (ERROR)

Every org file must have ALL of these headers. Check near the top of the file (first 20 lines). The `#+SETUPFILE:` row is **conditional** — it applies only to teaching documents (see the gating note after the table); every other row is unconditional.

| Header | Required Value | Auto-Fix |
|---|---|---|
| `#+TITLE:` | Any non-empty value | Add `#+TITLE:` derived from filename |
| `#+AUTHOR:` | `Adolfo De Unánue` | Add `#+AUTHOR: Adolfo De Unánue` |
| `#+DATE:` | Any value | Add `#+DATE:` with today's date |
| `#+KEYWORDS:` | Any value | Add `#+KEYWORDS:` with empty placeholder — flag for user |
| `#+LANGUAGE:` | `es` or `en` | Add `#+LANGUAGE: es` (default) — flag for user to verify |
| `#+THEME:` | Teaching family: navy-gold, burgundy-blush, indigo-yellow, forest-mint, space-life. Minimal family (research/consulting): minimal-navy, minimal-burgundy, minimal-forest, minimal-indigo | Add `#+THEME: navy-gold` (default). **Never rewrite an existing `#+THEME:`** — a value outside this list is far more likely to be a theme added since this table was written than a typo, and silently resetting it to navy-gold discards a deliberate choice. Flag as INFO instead. |
| `#+SETUPFILE:` | `~/.config/org/export.setup` — teaching docs only (gated on `#+THEME:`; see note below) | Add `#+SETUPFILE: ~/.config/org/export.setup` if absent and no other SETUPFILE present |
| `#+OPTIONS:` (line 1) | `toc:1 tags:nil ^:nil ':t H:4 prop:nil todo:nil email:t num:3` | Add or merge missing options |
| `#+OPTIONS:` (line 2) | `eval:never-export` | Add if missing |
| `#+PROPERTY:` | `header-args :eval never-export :exports results` | Add if missing |

**Idempotency**: If a header already exists with the correct value, skip it. If it exists with a DIFFERENT value, flag as INFO (do not auto-replace — user may have intentional overrides for H:, num:, toc:, etc.).

**SETUPFILE gating (teaching documents only)**: `~/.config/org/export.setup`
loads the macros (`{{{b}}}`, `{{{mark}}}`, `{{{impact-slide}}}`,
`{{{blackcode}}}`, the `{{{RED}}}`/`{{{BLUE}}}`/… color macros) **and** the
LaTeX preamble pieces (`notes`/`NOTES` environments, `leftcol`/`rightcol`
columns, color + `newverbs` definitions, slide-template paths, beamer
customizations) used by **every** teaching export format — beamer
slides/presentation/handout, the article-class notes, *and* the arxiv
preprint (it is *not* beamer-only). Without it those macros are undefined and
the notes/column environments are missing, so the export breaks. `#+THEME:`
(the theme *selector*) and this SETUPFILE (the macro/preamble *loader*) have
the same scope and the same failure mode — require them together.

- **Trigger**: add `#+SETUPFILE: ~/.config/org/export.setup` only when the file
  is a teaching document, detected by `#+THEME:` being present (or added by
  this same Section-1 pass). This deliberately excludes corporate reports
  (`report-export` — standalone class, no `#+THEME:`, and explicitly must NOT
  carry this SETUPFILE) and org-notebooks (`org-notebook` — which use
  `~/.config/org/babel-defaults.setup`, owned by that skill).
- **A different SETUPFILE already present**: if the file declares some *other*
  `#+SETUPFILE:` (e.g. a project-local setup), flag INFO and do NOT add the
  teaching one — the author chose a different setup.
- **Ordering**: run this insertion **before** Section 8 (SETUPFILE
  Redundancy). Section 8 can only strip keywords that duplicate the SETUPFILE,
  which requires the SETUPFILE to be present first. Until now the only thing
  supplying it was `org-export`'s export-time auto-injection, which left the
  on-disk source non-self-contained and left Section 8 with nothing to diff
  against.
- **Do NOT enforce `~/.config/org/babel-defaults.setup`**: babel blocks are a
  general org feature — any teaching file may carry them — so this is *not* a
  notebook-only concern. The reason org-fix doesn't normalize toward it is
  structural, and different from export.setup: babel-defaults is a *per-project
  base* (its own header says "add project-specific overrides — session, dir, DB
  connection"), so there is no single canonical end-state to inject the way
  there is for export.setup's one fixed path. It configures only *executed*
  `sql`/`sqlite`/`plantuml` blocks, and the correct header-args for those are
  project-specific (DB session, results dir, connection). export.setup is
  invariant across every teaching file; babel header-args are not. Leave them
  to the author / the project's own setup — org-fix neither injects nor strips
  babel-defaults. (A future INFO-level hint *could* point a file that executes
  `sql`/`sqlite`/`plantuml` blocks at babel-defaults, but that is out of scope
  for the required-headers pass.)

### 2. Image Conventions (WARN)

For every image reference in the file (lines containing `[[file:*.png]]`, `[[file:*.jpg]]`, `[[file:*.svg]]`, `[[file:*.pdf]]`, or `#+RESULTS:` blocks that produce images), check that the following lines appear ABOVE the image:

| Required Line | Example | Auto-Fix |
|---|---|---|
| `#+attr_latex:` with `:width`, `:placement [H]`, `:float nil` | `#+attr_latex: :width 0.38\textwidth :placement [H] :float nil` | Add with default width `0.38\textwidth` |
| `#+attr_org:` with `:width` | `#+attr_org: :width 800` | Add with default width 800 |
| `#+attr_html:` with `:width` | `#+attr_html: :width 600px` | Add with default width 600px |
| `#+caption:` | `#+caption: Description` | Add `#+caption: TODO: add caption` — flag for user |
| `#+name: fig:` | `#+name: fig:identifier` | Add `#+name: fig:` with identifier derived from filename |

### 3. Table Conventions (WARN)

For every table in the file (lines starting with `|` that form a table, or `#+RESULTS:` blocks producing tables), check that these lines appear ABOVE:

| Required Line | Example | Auto-Fix |
|---|---|---|
| `#+latex: \rowcolors[]{1}{}{theme-table-row}` | (exact) | Add. If the file uses the legacy `\rowcolors[]{1}{}{gray!10}`, rewrite it to `theme-table-row` (theme-aware tint defined in `teaching-themes.tex`). |
| `#+attr_latex:` with `:placement [H]` | `#+attr_latex: :placement [H]` | Add |
| `#+attr_latex:` with `:environment tabular :font \small :center t :booktabs t :rmlines t :align ...` | See conventions | Add with column count auto-detected from table |
| `#+caption:` | `#+caption: Description` | Add `#+caption: TODO: add caption` |
| `#+name: tbl:` | `#+name: tbl:identifier` | Add `#+name: tbl:` with identifier derived from context |

**Column detection**: Count the number of `|` separators in the first data row minus 1 to determine column count. Generate `:align` with equal-width `L{}` columns summing to approximately `\textwidth`.

**Custom column types** (defined in `notas-setup.tex`, not stock LaTeX):

| Type | Behaviour |
|---|---|
| `L{width}` | Fixed width, ragged right. The default for text columns. |
| `C{width}` | Fixed width, centered. Use for short categorical values. |
| `R{width}` | Fixed width, ragged left. Use for numeric columns so digits align. |

Widths must sum to at most `\textwidth`. A three-column table is typically
`L{0.30\textwidth}|C{0.20\textwidth}|R{0.30\textwidth}` rather than three equal
`L{}` columns — numbers belong in `R{}`.

**Long tables**: a table that runs past one page needs `:environment longtable`
instead of `:environment tabular`. `tabular` does not break across pages, so an
over-long table silently overflows the bottom margin. Flag as WARN when a table
has more than roughly 25 data rows; do not auto-switch, since the right answer
sometimes is to split or summarize the table instead.

### 4. Babel Block Conventions (WARN)

For every `#+begin_src` block, check:

| Check | Auto-Fix |
|---|---|
| `#+name:` line exists above the block | Add `#+name:` with identifier derived from language + sequential number (e.g., `python-1`, `sql-3`) |
| Block has language specifier | Flag as INFO if missing — do not auto-fix |

The global `#+property: header-args :eval never-export :exports results` provides default `:exports results`, so individual blocks do not need it unless overriding.

### 4b. Block Delimiter Case (WARN)

Org is case-insensitive for block delimiters and `#+` keywords, but the house style is lowercase. Normalize toward lowercase.

| Pattern | Auto-Fix |
|---|---|
| `#+BEGIN_<something>` at start-of-line | Rewrite to `#+begin_<something>` (preserve the `<something>` case — e.g. `abstract` stays `abstract`, `SRC` becomes `src`, but a user-chosen mixed-case tag stays) |
| `#+END_<something>` at start-of-line | Rewrite to `#+end_<something>` with the same rule |
| Uppercase `#+` keyword lines: `#+TITLE:`, `#+AUTHOR:`, `#+DATE:`, `#+KEYWORDS:`, `#+LANGUAGE:`, `#+OPTIONS:`, `#+PROPERTY:`, `#+NAME:`, `#+CAPTION:`, `#+RESULTS:`, `#+SETUPFILE:`, `#+LATEX:`, `#+LATEX_HEADER:`, `#+LATEX_CLASS:`, `#+LATEX_CLASS_OPTIONS:`, `#+BEAMER_HEADER:`, `#+BEAMER_FRAME_LEVEL:`, `#+ATTR_LATEX:`, `#+ATTR_HTML:`, `#+ATTR_ORG:`, `#+EXCLUDE_TAGS:`, `#+MACRO:`, `#+PROPERTIES:` (drawer-opening — yes, also lowercase), `#+INCLUDE:`, `#+STARTUP:`, `#+FILETAGS:`, `#+TODO:`, `#+TAGS:` | Lowercase the keyword (the colon-terminator is unchanged) |

**Never touch**:

- `#+LaTeX_CLASS_OPTIONS:` — yes, lowercase it to `#+latex_class_options:` (the CamelCase was never functionally meaningful).
- Values after the colon — leave untouched. `#+TITLE: My TITLE` becomes `#+title: My TITLE`, not `#+title: my title`.
- Inside code blocks, example blocks, `#+begin_export` bodies, or any verbatim content — only touch the delimiter/keyword lines themselves.
- `:PROPERTIES:` / `:END:` drawer markers — these are drawer syntax, NOT `#+` keywords, and org's drawer parser is case-insensitive but idiomatic uppercase. Leave as-is.

**Detection**: match `^#\+[A-Z][A-Z_]*` at start of line. Skip if inside a `#+begin_src` / `#+begin_example` / `#+begin_export` block (check that we're outside any unclosed block).

**Idempotency**: running the fix twice produces no changes.

**Severity**: WARN. Uppercase blocks work identically; this is purely house style.

### 5. Style Checks (INFO — report only, no auto-fix)

- Headings deeper than H:4 (may not render in export)
- Very long lines (>120 characters) in prose
- Consecutive blank lines (>2)
- `#+BEGIN_SRC` without language specifier
- TODO/FIXME markers in exported content

### 6. Section Structure (ERROR)

Beamer export uses the level-1 heading as a section divider (via
`\AtBeginSection` in `beamer-preamble.tex`) and expects level-2
headings (`**`) to be content frames. **Plain content (prose, lists,
tables, code/example blocks, images) directly under a `*` heading is
an authoring bug** — org-beamer wraps it in an implicit frame,
which collides with the `\AtBeginSection` auto-divider and produces
two consecutive title-only → title-plus-content slides with the same
heading. See `test-me.org:81-101` for the canonical correct
structure.

| Pattern | Allowed directly under `*` | Severity |
|---|---|---|
| `**` subheading | Yes | — |
| `{{{impact-slide(...)}}}`, `{{{image-slide(...)}}}`, `{{{blank-page}}}` — the surviving `*-slide` macros | Yes (they expand to full `\begin{frame}[plain]...\end{frame}`) | — |
| Drawer lines (`:PROPERTIES:` … `:END:`) | Yes (metadata) | — |
| `#+` keyword lines (`#+LATEX:`, `#+BEGIN_EXPORT`, `#+NAME:`, etc.) | Yes | — |
| Comment lines (`#` at column 0) | Yes | — |
| Blank lines | Yes | — |
| **Anything else** (prose, lists `-`/`+`/`1.`, tables `|`, `#+begin_src`, image links, etc.) | **No** | **ERROR** |

**Bad** (produces duplicate-title slides):

```org
* Learning Objectives for This Week
By the end of this session, you will be able to:
1. Formulate basic LP problems in standard form
2. Explain the historical origins of LP
```

**Good** (one content slide):

```org
* Learning Objectives for This Week

** Overview
By the end of this session, you will be able to:
1. Formulate basic LP problems in standard form
2. Explain the historical origins of LP
```

**Auto-fix**: wrap the orphan content block — from the first
offending line after `*` up to the next `*` / `**` / EOF — inside a
new `** Overview` subheading. `Overview` is the safe default (never
duplicates the `*` title). User can rename after the autofix.
Idempotent: if `** Overview` (or any `**`) already exists directly
under the `*`, move the orphan content *before* that `**` into it
instead of creating a new one.

Detection pseudocode:

```
for each line L matching ^\* (single-star heading):
    end = next line matching ^\*{1,2}[[:space:]] or EOF
    for each line M in (L, end):
        skip if blank, drawer (^:\w+:), #+ keyword, # comment,
             or macro call (^\{\{\{)
        first non-skipped M that is NOT a `**` header → ERROR
        (record span from M up to next **/*/EOF for the autofix)
```

### 7. Macro Usage (WARN)

For every macro invocation matching `{{{macro-name(...)}}}` patterns:

| Check | Severity | Auto-Fix |
|---|---|---|
| `{{{section-slide(...)}}}` or `{{{subsection-slide(...)}}}` invocation | WARN | Yes — delete the line. Section dividers are now auto-generated by `\AtBeginSection` in `beamer-preamble.tex` from the natural `*` heading; the macros were removed from `export.setup`. With `BEAMER_FRAME_LEVEL: 2`, subsection slides aren't auto-generated either — use `{{{impact-slide(...)}}}` for mid-section visual breaks. |
| `{{{impact-slide(...)}}}` called with 0 arguments | WARN | No (report — user must supply the title text) |
| `{{{b(...)}}}` or `{{{mark(...)}}}` called with 0 arguments | WARN | No (report — user must supply the text) |
| Frame containing `{{{bluecode(...)}}}`, `{{{redcode(...)}}}`, `{{{greencode(...)}}}`, or `{{{blackcode(...)}}}` missing `:BEAMER_OPT: fragile` in enclosing heading | WARN | Yes — add `:BEAMER_OPT: fragile` to the nearest enclosing heading's property drawer |

**Argument counting**: Org macro arguments are comma-separated inside the parentheses. Count commas + 1 to get argument count. `impact-slide`, `b`, and `mark` each require >= 1 argument. `section-slide` / `subsection-slide` are obsolete and should be deleted regardless of arity.

**Fragile frame detection**: Walk upward from the `*code` macro usage to the nearest org heading. Check if that heading's `:PROPERTIES:` drawer contains `:BEAMER_OPT:` with `fragile`. If not, add the property drawer (if none exists) or append `fragile` to the existing `:BEAMER_OPT:` value.

### 8. SETUPFILE Redundancy (WARN)

When a file declares `#+SETUPFILE: <path>`, every keyword the file repeats
with a value that already matches the SETUPFILE's value is dead weight —
it says nothing ox-export doesn't already know. Strip those; keep only
*real overrides* (keys whose value differs from the SETUPFILE) and
keywords the SETUPFILE doesn't set.

Applies to slides/presentation/handout files that use
`~/.config/org/export.setup` and to any other file that pulls a shared
setup. For teaching documents, Section 1's required-header pass now
guarantees `#+SETUPFILE: ~/.config/org/export.setup` is present before this
check runs, so this redundancy pass always has a setup to diff against.

**Parsing**:

1. Read the `#+SETUPFILE:` value from the target file; expand `~`.
2. If the path doesn't exist, emit INFO and skip this check.
3. Parse the SETUPFILE line by line. Extract into a map
   `{keyword → value}`:
   - `#+OPTIONS: k1:v1 k2:v2 ...` → split on whitespace; store each
     `k` → `v` pair. Multiple `#+OPTIONS:` lines accumulate.
   - `#+EXCLUDE_TAGS: tag1 tag2` → store the full token list.
   - `#+LATEX_HEADER: <rhs>` → collect the full RHS into a set.
   - `#+LaTeX_CLASS_OPTIONS: <rhs>` → store.
   - `#+BEAMER_FRAME_LEVEL: N` → store.
4. Do the same pass on the target file.

**Comparison** (per keyword family):

| Keyword / key | Redundant when… | Auto-fix |
|---|---|---|
| `#+EXCLUDE_TAGS: <tokens>` | token set is a subset of the SETUPFILE's | Drop the tokens that are covered; delete the line if empty |
| `#+OPTIONS: k:v` | SETUPFILE has `k:v` with the same value | Strip key from the `#+OPTIONS:` line; delete the line if empty |
| `#+OPTIONS: k:v` where SETUPFILE has `k:v'` (different value) | NOT redundant — this is an override | KEEP (no action) |
| `#+LATEX_HEADER: <rhs>` | literal RHS string appears in SETUPFILE | Delete the line |
| `#+LaTeX_CLASS_OPTIONS: <rhs>` | identical to SETUPFILE | Delete the line |
| `#+BEAMER_FRAME_LEVEL: N` | SETUPFILE sets same N | Delete the line |

**Never strip** (these are explicit guards or deliberately local):

- `#+OPTIONS: eval:never-export` — cheap guard; keep even if redundant.
- `#+TITLE:` / `#+AUTHOR:` / `#+DATE:` / `#+KEYWORDS:` / `#+LANGUAGE:` /
  `#+THEME:` — per-file metadata; never in SETUPFILE regardless.
- `#+PROPERTY: header-args:<lang> ...` — language-specific session
  bindings are per-file by nature.
- `#+LATEX_HEADER: \renewcommand{\orgteach...}` — course metadata
  consumed by `\AtBeginSection` in `beamer-preamble.tex` to fill the
  auto-generated section divider slide; always per-file.
- Any `#+OPTIONS:` key whose value *differs* from SETUPFILE — that's a
  deliberate override (e.g. file says `num:nil` while SETUPFILE says
  `num:2`).

**Line rewriting rule**: when stripping keys from a multi-key
`#+OPTIONS:` line, preserve the order of surviving keys and collapse
extra whitespace. If all keys are stripped, delete the line entirely.

**Idempotency**: running the fix twice produces no changes.

**Severity**: WARN (not ERROR). Redundancy doesn't break export; it
just accrues noise that fights future reading.

Example — a slides file with `#+SETUPFILE: ~/.config/org/export.setup`:

*Before:*

```org
#+TITLE: Linear Programming
#+AUTHOR: Adolfo De Unánue
#+DATE: 2026-04-20
#+LANGUAGE: en
#+THEME: navy-gold
#+OPTIONS: toc:nil num:nil reveal_slide_number:c/t
#+OPTIONS: eval:never-export
#+BEAMER_FRAME_LEVEL: 2
#+EXCLUDE_TAGS: noexport
#+SETUPFILE: ~/.config/org/export.setup
#+LaTeX_CLASS_OPTIONS: [aspectratio=169]
#+LATEX_HEADER: \definecolor{darkred}{rgb}{0.3, 0.0, 0.0}
#+LATEX_HEADER: \renewcommand{\orgteachcoursetitle}{State-Guided Optimization}
```

*After fix* (SETUPFILE sets `toc:nil`, `BEAMER_FRAME_LEVEL: 2`,
`aspectratio=169`, the `darkred` color, and `EXCLUDE_TAGS: noexport`;
`num:nil` overrides SETUPFILE's `num:2` so it stays):

```org
#+TITLE: Linear Programming
#+AUTHOR: Adolfo De Unánue
#+DATE: 2026-04-20
#+LANGUAGE: en
#+THEME: navy-gold
#+OPTIONS: num:nil reveal_slide_number:c/t
#+OPTIONS: eval:never-export
#+SETUPFILE: ~/.config/org/export.setup
#+LATEX_HEADER: \renewcommand{\orgteachcoursetitle}{State-Guided Optimization}
```

### 9. Beamer Code-Flow — `:BEAMER_OPT: shrink` (WARN)

Beamer frames with a `#+begin_src` block taller than the slide's
vertical space silently clip the code. The fix is the frame-level
`shrink` option, which makes beamer auto-scale the frame's content
down just enough to fit on a single slide. This rule mirrors Section
7's `:BEAMER_OPT: fragile` handling — same shape, different token.

**Why `shrink`, not `allowframebreaks`:** `shrink` keeps the whole
code listing on ONE slide at a reduced font size — no mid-code page
break, no `(n/m)` continuation counter, and no re-reading of the frame
body. `allowframebreaks` instead splits the frame across pages, which
(a) breaks a listing mid-flow, (b) stamps a pagination counter in the
corner even on short blocks, and (c) is fragile-hostile: measuring the
break points re-reads the frame body, which collides with the
verbatim/`fragile` content every code frame requires. `shrink` scales
only when the content overflows and is a visual no-op on blocks that
already fit.

**Detection — is the file beamer-bound?**

Apply this rule only when one of these signals is present:

| Signal | Meaning |
|---|---|
| `#+LATEX_CLASS: beamer` | Explicit. Strongest signal. |
| `#+SETUPFILE: ~/.config/org/export.setup` AND any of `#+BEAMER_THEME:` / `#+BEAMER_FRAME_LEVEL:` / a `**` heading already carrying `:BEAMER_OPT:` | Implicit but strong. The shared setup file sets `BEAMER_FRAME_LEVEL: 2`, so a file that includes it and uses beamer keywords is beamer-bound. |

Skip filename-based heuristics (`*slides*.org`, `lectures/*.org`) —
too many false positives.

**Rule**:

For every `**` heading in a beamer-bound file, scan its subtree (down
to the next `**`, `*`, or EOF, skipping content inside nested
`#+begin_*` blocks). If the subtree contains at least one
`#+begin_src ... #+end_src` block:

1. Read the heading's `:PROPERTIES:` drawer (create one if absent).
2. Read the current `:BEAMER_OPT:` value (an empty string if absent).
3. Split on commas, trim whitespace. Ensure `shrink` is in the token
   set. If a legacy `allowframebreaks` token is present — only ever
   added by an earlier run of *this* rule, on a code frame — remove
   it; `shrink` supersedes it. If `shrink` is already present and no
   `allowframebreaks` remains, skip (idempotent).
4. Write back. Stable token order: `fragile` first (if present),
   `shrink` second, everything else after in original order. This
   guarantees the diff stays minimal across multiple runs.

**Scope**: triggers on *any* src block under a `**` heading. No
line-count threshold. `shrink` is adaptive — a block that already
fits renders unchanged (no scaling, no marker), so over-tagging is
harmless.

**Interaction with Section 7's fragile rule**: both mutate the same
`:BEAMER_OPT:` value. They compose by union of tokens. A frame with
a long src block AND a `{{{blackcode(...)}}}` macro ends with:

```org
** Frame title
:PROPERTIES:
:BEAMER_OPT: fragile,shrink
:END:
```

Implementation note: combine the two rules into a single
property-drawer update pass per heading — read, compute the target
token set, write once. Avoids double-edits when both rules fire.

**Idempotency**: re-running produces no changes. The token-set
membership check — plus the one-time `allowframebreaks` → `shrink`
migration — is sufficient.

**Severity**: WARN. The export succeeds either way — clipped content
is a rendering failure, not a parse failure.

**Dry-run report line**:

```
| WARN | <heading-line> | beamer-codeflow | heading "<title>" contains a src block but :BEAMER_OPT: lacks `shrink` — frame may clip |
```

**Fix-report line**:

```
- Added :BEAMER_OPT: shrink to heading "<title>" (line <N>) — frame contains src block
```

If `fragile` is also added by Section 7 in the same pass, report
both in one line:

```
- Added :BEAMER_OPT: fragile,shrink to heading "<title>" (line <N>) — frame contains src block and blackcode macro
```

When migrating a frame the previous rule had tagged, report the swap:

```
- Replaced :BEAMER_OPT: allowframebreaks → shrink on heading "<title>" (line <N>) — code frames now shrink to fit
```

## Workflow

### Phase 1: Discover Files

1. Expand TARGET:
   - If a single file path, validate it exists
   - If a glob pattern, expand with Glob tool
   - If a directory, pass it to the checker, which recurses
2. Exclude non-content files: `archive/`, `ai-docs/`, `TODO.org`, `.org_archive`,
   `*.org.bak` (the checker does this for directories)
3. If no files found, report and stop

### Phase 2: Validate Each File

4. Run `python3 ~/.claude/skills/org-fix/scripts/check-org.py <files or dir>`.
   Its table is the findings list: severity, line, check, issue.
5. Read the file only where a finding needs context to fix (column widths for a
   table, a caption's wording, where to split orphan content).

### Phase 3: Report or Fix

**If DRY_RUN is true:**

7. Print validation report:

```
# Org Conventions Validation Report

## lecture-01.org

| Sev | Line | Check | Issue |
|-----|------|-------|-------|
| ERROR | 1 | headers | Missing #+KEYWORDS: |
| ERROR | 1 | headers | Missing #+SETUPFILE: ~/.config/org/export.setup (teaching doc — #+THEME: present) |
| ERROR | 59 | section | Orphan content under `* Learning Objectives for This Week` — wrap in `** Overview` |
| WARN | 45 | image | fig:network-diagram missing #+attr_html: |
| WARN | 72 | table | Table at line 72 missing #+caption: |
| WARN | 85 | macro | {{{section-slide(...)}}} is obsolete — delete (auto-generated by \AtBeginSection from `* heading`) |
| WARN | 134 | macro | blackcode — enclosing heading missing :BEAMER_OPT: fragile |
| WARN | 8 | setupfile | #+OPTIONS: toc:nil — already set by export.setup |
| WARN | 10 | setupfile | #+BEAMER_FRAME_LEVEL: 2 — already set by export.setup |
| WARN | 13 | setupfile | #+LaTeX_CLASS_OPTIONS: [aspectratio=169] — already set by export.setup |
| INFO | 88 | style | Line exceeds 120 characters |

Errors: 3 | Warnings: 8 | Info: 1

## lecture-02.org
All conventions satisfied.

---
Summary: 2 files checked | 1 with issues | 1 clean
Run without dry-run to auto-repair errors and warnings.
```

**If DRY_RUN is false:**

8. **Backup**: `cp file.org file.org.bak` for each file to be modified
9. **Apply fixes** in reverse line order (bottom-up to preserve line numbers):
   - Add missing headers at top of file (in canonical order)
   - Insert missing image/table attributes above their targets
   - Add missing `#+NAME:` above babel blocks
10. **Re-validate** with `check-org.py --strict`; repeat the fixes until it exits 0
    (INFO findings may remain — report them, they are not auto-fixed)
11. **Print fix report**:

```
# Org Conventions Fix Report

## lecture-01.org — 9 issues fixed
- Added #+KEYWORDS: (placeholder — please fill in)
- Added #+SETUPFILE: ~/.config/org/export.setup (teaching doc — required alongside #+THEME:)
- Added #+attr_html: :width 600px above fig:network-diagram (line 45)
- Added #+caption: and #+name: tbl:results above table (line 72)
- Added #+NAME: python-1 above src block (line 90)
- Added :BEAMER_OPT: fragile to heading "Código inline" (line 126) for blackcode macro at line 134
- Stripped toc:nil from #+OPTIONS: (line 8) — already set by export.setup
- Dropped #+BEAMER_FRAME_LEVEL: 2 (line 10) — already set by export.setup
- Dropped #+LaTeX_CLASS_OPTIONS: [aspectratio=169] (line 13) — already set by export.setup

Backup: lecture-01.org.bak

## lecture-02.org — no changes needed

---
Summary: 2 files | 1 fixed (4 issues) | 1 already clean
All errors and warnings resolved.
INFO items (1) not auto-fixed — review manually.
```

## Integration with Other Skills

| Related Skill | Relationship |
|---|---|
| `org-export` | **Downstream** — run org-fix BEFORE org-export to ensure clean export |
| `paper-review` | **Downstream** — run org-fix before paper-review so Agent 5 focuses on content, not formatting |
| `ui-stories-fix` | **Sibling** — similar pattern but for user story org files, not general org conventions |
| `org-notebook` | **Related** — notebooks should also follow these conventions |

## Critical Reminders

1. **Idempotent** — never add attributes that already exist. Check before adding.
2. **Backup before writing** — always `cp file.org file.org.bak` before modification.
3. **Bottom-up editing** — apply fixes from the end of the file upward to preserve line numbers.
4. **Do NOT change existing values** — if `#+OPTIONS:` exists with different values, flag as INFO, do not overwrite (user may have intentional overrides).
5. **Placeholder flagging** — when adding `#+KEYWORDS:`, `#+caption:`, etc. with placeholder values, always include "TODO" so the user can find and fill them.
6. **Never delete content** — only add missing elements. Never remove or rearrange existing content.
7. **Column detection for tables** — auto-detect column count to generate appropriate `:align` values.
8. **SETUPFILE parsing is value-aware** — only strip keys whose value *matches* the SETUPFILE; real overrides stay. Never strip `eval:never-export`, per-file metadata (`#+TITLE:` etc.), language-scoped `header-args:<lang>` properties, or `\renewcommand{\orgteach...}` lines.
