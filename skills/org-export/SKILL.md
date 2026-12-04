---
name: org-export
user-invocable: true
description: >
  Export org-mode files to PDF via Emacs batch mode (beamer slides, presentation,
  handout, notes, arxiv preprint, or all teaching formats). Use this skill
  whenever the user wants to export an org file to PDF, generate slides, create
  a handout, produce lecture notes, build an arxiv-style preprint, or
  batch-export all org files in a project. Also triggers on "export to beamer",
  "make slides", "compile org to PDF", "org-mode to PDF", "generate handout",
  "export all lectures", "arxiv PDF", "preprint PDF". Auto-injects missing
  SETUPFILE header and generates justfile recipes for future use without Claude
  Code. Do NOT trigger for corporate reports or white papers (use report-export),
  or for pandoc conversions (use dwim-shell-command).
effort: medium
---

# Org Export Skill

Export `.org` files to PDF using the existing `nanounanue/org-export-*` functions in Emacs via `emacs --batch`.

## Available Export Formats

| Format | Function | Output |
|--------|----------|--------|
| slides | `nanounanue/org-export--file-beamer-slides` | Beamer slides only |
| presentation | `nanounanue/org-export--file-beamer-presentation` | Beamer with notes |
| handout | `nanounanue/org-export--file-beamer-handout` | Beamer handout (2-up + lined notes) |
| notes | `nanounanue/org-export--file-pdf-notes` | Article/notes PDF |
| arxiv | `nanounanue/org-export-arxiv` | arXiv-style preprint PDF (pdflatex + natbib) |
| all | `nanounanue/org-export-all-file` | All 4 teaching formats (does not include arxiv) |

## Note channels: `#+begin_notes` vs `#+begin_speaker`

Lectures carry two distinct note blocks, routed per artifact by
`nanounanue/process-NOTES-blocks` (in `nano-teaching.el`) on the
`:latex-class` in the export `info`:

| Block | presentation (you) | slides | handout (student) | notes article (student) |
|-------|--------------------|--------|-------------------|-------------------------|
| `#+begin_notes` (student-facing) | `\note{}` | hidden | **stripped** (slides + blank lines) | rendered (gray box) |
| `#+begin_speaker` (speaker-only) | `\note{}` | hidden | **stripped** | **stripped** |

So: put exam answers, timing cues, stage directions, and anything private
in **`#+begin_speaker`** — it only ever reaches your own presentation's
second screen. Put student-facing prose in `#+begin_notes`. The handout is
always slides + blank note-taking space (both channels stripped). There is
deliberately **no `speaker` LaTeX environment** — a speaker block that ever
escaped the filter would fail the build rather than leak to students.

`:TEACHERSONLY:` / `:LOGBOOK:` drawers (via `#+OPTIONS: d:(not ...)`) and the
`:noexport:` tag remain the *never-anywhere* tier for content you don't even
want in your own exported notes.

## Instructions

### 0. Validate org conventions

Before exporting, validate the org file follows project conventions:

1. **Headers**: Verify `#+KEYWORDS:`, `#+LANGUAGE:`, `#+THEME:`, `#+OPTIONS:` headers are present
2. **Named blocks**: Verify all `#+BEGIN_SRC` blocks have a `#+NAME:` line above them
3. **Image attributes**: Verify all images have `#+attr_latex:`, `#+caption:`, `#+name:` above them
4. **Table attributes**: Verify all tables have `#+attr_latex:`, `#+caption:`, `#+name:` above them. Tables should use `#+latex: \rowcolors[]{1}{}{theme-table-row}` (theme-aware) — flag any legacy `gray!10` for rewrite.
5. **Slide-divider macros**: Flag any `{{{section-slide(...)}}}` or `{{{subsection-slide(...)}}}` invocations — these are obsolete. Section dividers auto-generate from `*` headings via `\AtBeginSection`, and subsection auto-handling isn't enabled at `BEAMER_FRAME_LEVEL: 2`. Delegate the cleanup to `org-fix` (it deletes the lines).
6. **Fix missing items**: Add any missing attributes (ask user for content like captions if needed)
7. **Spanish language check** (when `#+LANGUAGE: es`):
   - Verify `¿...?` and `¡...!` opening marks are present
   - Check common missing accents: más, también, después, está, qué, cómo, cuál, dónde, así, día, información, según, través
   - Check `ñ` usage: año, diseño, enseñanza, español, señal, compañía
   - Flag bare ASCII quotes (`"..."`) — suggest `«...»` or curly quotes
   - Best-effort: fix obvious errors, flag uncertain cases for user review
8. **Section structure check** (beamer exports only — skip for `org-notes` class):
   - With `H:2` (standard): level-1 = section dividers, level-2 = frames, level-3+ = blocks inside frames
   - **Warn** if no level-1 headings exist (missing section dividers)
   - **Warn** if level-3+ headings exist — ask user if they intended blocks-inside-frames or should promote to level-2
   - Do NOT warn for article/notes exports where deeper nesting is natural

This validation is idempotent — skip items that are already correct.

### 0.5. SVG → PDF rasterization (automatic, handled by Emacs)

LaTeX (`xelatex`/`pdflatex`) cannot include `.svg` files in `\includegraphics` without `\usepackage{svg}` + `--shell-escape` + inkscape, which is both a security surface and operationally flaky. Instead, the export pipeline rewrites SVG references to PDF at export time, via an Emacs hook defined in `nano-teaching.el`:

- `nanounanue/org-export-rewrite-svg-links` runs from `org-export-before-processing-functions` on LaTeX-derived backends (latex, beamer, pdf).
- It operates on the **temporary export buffer copy**, not the source `.org` file — so inline SVG display in the editor keeps working exactly as before.
- For every `[[file:foo.svg]]` link, it rasterizes `foo.svg` → `foo.pdf` next to the source (via `rsvg-convert` by default, falling back to `inkscape` if rsvg fails), then rewrites the link in the temp buffer only.
- Mtime-cached: if `foo.pdf` is newer than `foo.svg`, the conversion is skipped. First export of a lecture with many SVGs takes ~50–100ms per diagram; subsequent exports are instant.
- Text in the SVG stays as selectable/searchable text in the PDF (not rasterized).

**Dependency**: this requires `rsvg-convert`, provided by `librsvg2-bin` on Pop!_OS / Ubuntu. Install with:

```bash
sudo apt install librsvg2-bin
```

If `rsvg-convert` is missing, the hook falls back to `inkscape --export-type=pdf`. If neither is available, the hook emits a warning and the export proceeds with unresolved `.svg` links (which xelatex will error on).

**User control**: to force inkscape instead of rsvg for a specific project, set:

```elisp
(setq nanounanue/org-export-svg-converter 'inkscape)
```

Only do this if a specific SVG produces wrong output via rsvg — the default is `'rsvg` because it's faster and more reliable.

**Cache invalidation**: to force a re-render of a single SVG, touch it (`touch foo.svg`) or delete the cached PDF (`rm foo.pdf`). The next export will regenerate.

### 1. Auto-inject SETUPFILE header

Before exporting, ensure `#+SETUPFILE:` is present. This is the ONLY header to auto-inject:

```bash
FILE="path/to/file.org"

# Inject #+SETUPFILE: if absent
grep -q '#+SETUPFILE:' "$FILE" || sed -i '1i#+SETUPFILE: ~/.config/org/export.setup' "$FILE"
```

Use absolute path `~/.config/org/export.setup` so it works from any project directory.

> **Do NOT inject `#+LATEX_CLASS:`, `#+LATEX_COMPILER:`, `#+BEAMER_THEME:`, or `#+BEAMER_COLOR_THEME:`.**
> The export functions (`nanounanue/org-export--file-beamer-*`) set the correct LaTeX class, compiler,
> and theme internally via `ext-plist`. Adding these headers in the org file can conflict with or
> override the function's settings (e.g., `#+BEAMER_COLOR_THEME: default` resets custom theme colors
> to white-on-white).

### 2. Determine scope and format

- **Single file**: User specifies a `.org` file path
- **Project-wide**: Export all `.org` files in current directory (excluding `archive/` subdirectories)
- **Format**: Ask user if not obvious from context. Default to `slides` for teaching materials, `notes` for general documents, `arxiv` for academic manuscripts / preprints, `all` when user says "export everything"

### 3. Export commands

**Preferred path — `just`:** if a `justfile` exists at the project root with the matching recipe, use it. The recipe wraps the same `emacs --batch` invocation but lets the user re-run the export later without Claude Code:

```bash
just export-slides path/to/file.org
just export-presentation path/to/file.org
just export-handout path/to/file.org
just export-notes path/to/file.org
just export-all path/to/file.org      # 4 teaching formats
just export-arxiv path/to/file.org    # arXiv preprint
```

Check first: `just --list 2>/dev/null | grep -E '^\s+export-'`. If the recipe is present, prefer it over the direct `emacs --batch` invocation. If absent, run Step 5 first to generate the justfile, then use `just`. This matches the global tooling rule: "prefer `just <recipe>` over raw commands whenever a recipe exists."

**Fallback — direct `emacs --batch`** (when no justfile yet, or when the recipe call fails):

**Single file, single format** (e.g., slides):

```bash
emacs --batch \
  -l ~/.config/emacs/early-init.el \
  -l ~/.config/emacs/init.el \
  --eval "(progn
    (find-file \"$(realpath "$FILE")\")
    (nanounanue/org-export--file-beamer-slides))" 2>&1
```

**Single file, all formats**:

```bash
emacs --batch \
  -l ~/.config/emacs/early-init.el \
  -l ~/.config/emacs/init.el \
  --eval "(progn
    (find-file \"$(realpath "$FILE")\")
    (nanounanue/org-export-all-file))" 2>&1
```

**Project-wide export** (loop over all `.org` files):

```bash
for f in $(find . -name "*.org" -not -path "*/archive/*" -not -name ".*"); do
  echo "Exporting: $f"
  emacs --batch \
    -l ~/.config/emacs/early-init.el \
    -l ~/.config/emacs/init.el \
    --eval "(progn
      (find-file \"$(realpath "$f")\")
      (nanounanue/org-export--file-beamer-slides))" 2>&1
done
```

> **Note**: Batch mode does NOT auto-load `early-init.el`, so it must be loaded explicitly before `init.el` (it defines `nanounanue-load-user-init` and other core variables). Unlike `emacsclient --eval`, this does NOT block the Emacs daemon.
>
> **Fallback**: For quick single exports when the daemon is running, `emacsclient --eval` still works but will block the daemon until export finishes.

### 4. Report results

After export:
- List the generated PDF files (check for `.pdf` files with recent timestamps near the source `.org` files)
- Report any errors from the `emacs --batch` output
- If a file fails, continue with the remaining files and summarize failures at the end

### 5. Generate justfile recipes

After a successful export, generate/append export recipes in the user's project
so they can run `just export-slides lecture-01.org` without Claude Code.

Run the bundled script (defaults to the `org` profile):

```bash
bash ~/.claude/skills/org-export/scripts/generate-justfile.sh [project-root] [profile]
```

`profile` is one of:
- `org` (default) — 10 recipes total: `export-slides`, `export-presentation`, `export-handout`, `export-notes`, `export-all`, `export-arxiv`, `org-fix`, `pdf-review`, `paper-review`, `clean`
- `report` — used by the `report-export` skill: `export-report`, `clean`

The first recipe emitted is always `default` (runs `just --list`). The `clean` recipe shells out to Emacs and calls `nanounanue/cleanup-pdf-notes` to delete LaTeX auxiliary files (`.aux`, `.log`, `.fls`, `.toc`, `.nav`, `.out`, `.fdb_latexmk`, etc. — never `.tex` or `.pdf`, and never under `.git`, `output/`, venvs).

Idempotent — skips recipes that already exist in the justfile, prepends `default` if missing.

### 6. Visual QA (optional)

After successful export, run visual QA on the generated PDF:

```
/pdf-review <exported-pdf-path> beamer
```

Report any visual issues found. Skip this step if the user explicitly
requests "export only" or "no review".

### 7. Function reference

All functions are defined in `~/.config/emacs/modules/nano-teaching.el` (lines 238-376). They:
- Use `org-export-headline-levels 2` for beamer exports
- Auto-rename output PDFs based on `#+TITLE:`
- Set LaTeX class, compiler, and beamer theme internally — do NOT override with in-buffer headers

The 4 DWIM dired wrappers in `nano-dired.el` provide the same functionality from dired. This skill provides the **same capability from Claude Code's terminal**.
