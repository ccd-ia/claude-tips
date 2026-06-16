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

## Instructions

### 0. Validate org conventions

Before exporting, validate the org file follows project conventions:

1. **Headers**: Verify `#+KEYWORDS:`, `#+LANGUAGE:`, `#+THEME:`, `#+OPTIONS:` headers are present
2. **Named blocks**: Verify all `#+BEGIN_SRC` blocks have a `#+NAME:` line above them
3. **Image attributes**: Verify all images have `#+attr_latex:`, `#+caption:`, `#+name:` above them
4. **Table attributes**: Verify all tables have `#+attr_latex:`, `#+caption:`, `#+name:` above them
5. **Fix missing items**: Add any missing attributes (ask user for content like captions if needed)
6. **Spanish language check** (when `#+LANGUAGE: es`):
   - Verify `¿...?` and `¡...!` opening marks are present
   - Check common missing accents: más, también, después, está, qué, cómo, cuál, dónde, así, día, información, según, través
   - Check `ñ` usage: año, diseño, enseñanza, español, señal, compañía
   - Flag bare ASCII quotes (`"..."`) — suggest `«...»` or curly quotes
   - Best-effort: fix obvious errors, flag uncertain cases for user review
7. **Section structure check** (beamer exports only — skip for `org-notes` class):
   - With `H:2` (standard): level-1 = section dividers, level-2 = frames, level-3+ = blocks inside frames
   - **Warn** if no level-1 headings exist (missing section dividers)
   - **Warn** if level-3+ headings exist — ask user if they intended blocks-inside-frames or should promote to level-2
   - Do NOT warn for article/notes exports where deeper nesting is natural

This validation is idempotent — skip items that are already correct.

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
- **Format**: Ask user if not obvious from context. Default to `slides` for teaching materials, `notes` for general documents, `all` when user says "export everything"

### 3. Export commands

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

Run the bundled script:

```bash
bash ~/.claude/skills/org-export/scripts/generate-justfile.sh [project-root]
```

This creates or appends recipes for: `export-slides`, `export-presentation`,
`export-handout`, `export-notes`, `export-all`. Idempotent — skips recipes
that already exist in the justfile.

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
