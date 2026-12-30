---
name: pdf-review
description: >
  Visual QA review of PDF documents — renders pages, fans out parallel
  pdf-qa-agents, aggregates pass/fail results per page. Use after exporting
  a PDF of 3+ pages (org-export, report-export) to check layout before it
  goes out, or on "check the PDF", "visual QA", "review the rendered
  slides". Do NOT use for
  PDFs under 3 pages (just read them directly with the Read tool). Do NOT
  use for content review or proofreading (use paper-review for academic
  content, or critique for general documents). This is specifically for
  VISUAL and LAYOUT quality assurance.
argument-hint: <pdf-path> [context] [pages]
effort: medium
---

# Purpose

Render a PDF to page images, fan out parallel `pdf-qa-agent` instances to visually review each page for layout, typography, and formatting errors, then aggregate and report results.

## Variables

- **PDF_PATH**: $0 (required — path to the PDF file to review)
- **CONTEXT**: $1 (optional — document type hint: "beamer", "paper", "report", "handout", "slides". Helps agents calibrate expectations. Default: auto-detect from content)
- **PAGE_RANGE**: $2 (optional — e.g., "1-5" or "3,7,12" to review specific pages. Default: all pages)
- **BATCH_SIZE**: 5 — number of pages per agent batch (balance: enough context per agent, enough parallelism)
- **RENDER_DPI**: 200 — resolution for page rendering (200 DPI gives good quality without huge files)
- **RENDER_DIR**: `.cache/pdf-review/{pdf-stem}_{short-uuid}/` — temporary directory for rendered page images (inside project so subagents can read)

## Workflow

### Phase 1: Setup and Render

1. **Validate** the PDF path exists and is readable
2. **Count pages** using `pdftoppm` or `pdfinfo`:
   ```bash
   pdfinfo "$PDF_PATH" | grep "^Pages:" | awk '{print \$2}'
   ```
3. **Generate RENDER_DIR** (inside project directory so subagents can read the files):
   ```bash
   STEM=$(basename "$PDF_PATH" .pdf)
   UUID=$(uuidgen | tr '[:upper:]' '[:lower:]' | head -c 6)
   RENDER_DIR=".cache/pdf-review/${STEM}_${UUID}"
   mkdir -p "$RENDER_DIR"
   ```
4. **Render pages to PNG** using pdftoppm:
   ```bash
   pdftoppm -png -r 200 "$PDF_PATH" "$RENDER_DIR/page"
   ```
   This produces files like `page-01.png`, `page-02.png`, etc.

   If PAGE_RANGE is specified, use `-f` and `-l` flags:
   ```bash
   pdftoppm -png -r 200 -f $FIRST -l $LAST "$PDF_PATH" "$RENDER_DIR/page"
   ```
5. **List rendered files** and verify count matches expected pages

### Phase 2: Batch and Spawn

6. **Split pages into batches** of BATCH_SIZE pages each
   - Example: 23 pages → batches of [1-5], [6-10], [11-15], [16-20], [21-23]
7. **Spawn one `pdf-qa-agent` per batch** using the Agent tool
   - Set `subagent_type: "pdf-qa-agent"`
   - Do NOT pass `name`. With agent teams enabled, a named Agent call launches a teammate — one Claude Code instance per batch, interactive sessions only, and far more tokens than a page-QA pass needs. Unnamed, each batch's report returns as its call's result
   - Launch ALL agents in a single message for maximum parallelism
   - For each agent, use this prompt:

```
Review these PDF pages for visual and formatting errors:

**PDF:** {PDF_PATH}
**Context:** {CONTEXT or "auto-detect from content"}
**Pages:** {batch page numbers, e.g., "6-10"}

Page image files to review (read each with the Read tool):
{list of absolute paths to PNG files for this batch}

Apply the standard checklist from your agent definition. Pay special attention to:
- Text overflow or clipping
- Missing glyphs or font substitution
- Table formatting issues
- Figure/image rendering problems
- Orphans and widows
- Consistent headers/footers/page numbers

Report using your standard report format.
```

### Phase 3: Collect and Aggregate

8. **Collect results** from all agents as they complete
9. **Parse each agent's report** to extract:
   - Per-page status (PASS/WARN/FAIL)
   - Issue counts by severity (critical/major/minor)
   - Issue descriptions
10. **Sort results by page number** for sequential presentation

### Phase 4: Report

11. Present the aggregated results:

```
# PDF Review Summary

**File:** {PDF_PATH}
**Context:** {CONTEXT}
**Pages:** {total} total | {passed} ✅ | {warned} ⚠️ | {failed} ❌
**Rendered at:** {RENDER_DPI} DPI
**Status:** ✅ ALL PASS | ⚠️ WARNINGS ONLY | ❌ HAS FAILURES

## Page Results

| Page | Status | Critical | Major | Minor | Key Finding |
| ---- | ------ | -------- | ----- | ----- | ----------- |
| 1    | ✅     | 0        | 0     | 0     | —           |
| 2    | ❌     | 1        | 0     | 0     | Missing glyph in heading |
| ...  | ...    | ...      | ...   | ...   | ...         |

## Issues Detail

(Group by severity, then by page)

### Critical Issues

#### Page {N}: {issue description}
{details and location}

### Major Issues

#### Page {N}: {issue description}
{details and location}

### Minor Issues

#### Page {N}: {issue description}
{details and location}

## Recommendations

(Actionable suggestions to fix the issues found, grouped by root cause)

1. **{Root cause}**: {which pages affected} — {suggested fix}
2. ...

## Rendered Pages

Temporary renders saved to: `{RENDER_DIR}/`
To clean up: `rm -rf {RENDER_DIR}`
```

12. **Determine overall status**:
    - `✅ ALL PASS` — no issues on any page
    - `⚠️ WARNINGS ONLY` — only minor issues found
    - `❌ HAS FAILURES` — at least one critical or major issue

## Error Handling

- If `pdftoppm` is not available, try `convert` (ImageMagick) as fallback:
  ```bash
  convert -density 200 "$PDF_PATH" "$RENDER_DIR/page-%02d.png"
  ```
- If rendering fails entirely, fall back to using the Read tool directly on the PDF (limited to 20 pages per call, lower visual fidelity)
- If an agent times out or crashes, mark its pages as UNKNOWN and include whatever partial output was available
- If the PDF is password-protected, report that and stop

## HTML report output (optional)

When the user asks for an HTML report / shareable findings (or for headless
`ccpdfreview` runs), ALSO render the aggregated page results via the
`html-report` skill in **review mode**:

- One `.finding` per page issue; severity `tag` mapped critical/major/minor →
  `crit`/`high`/`med`; group by severity then page.
- Inline the offending page PNGs as base64 (`<figure class="plot">`) so the
  reviewer sees each defect directly in the report.
- Header summary (pages total / pass / warn / fail) + a small bar chart.
- export `prompt` = "Fix these layout issues: …".
- File: `/tmp/cc_report_review_pdf-<stem>_<ts>.html` (auto-opens via the hook).

This AUGMENTS the inline summary; the `.cache/pdf-review/` renders and the text
report are unchanged.

## Integration with Other Skills

| Related Skill | Relationship |
|---|---|
| `org-export` | **Upstream** — produces the PDF that this command reviews |
| `org-fix` | **Upstream** — fixes source org conventions before export |
| `paper-review` | **Alternative** — for content/academic review; pdf-review is for visual QA only |

## Cleanup

- After review, inform the user about cached renders and their size
- If the project has a `.gitignore`, verify `.cache/` is listed. If not, suggest adding it.
- Before rendering, check for stale directories in `.cache/pdf-review/` older than 7 days and offer to clean them

## Critical Reminders

1. **Not for small PDFs** — if the PDF is 1-3 pages, just use the Read tool to view it directly. The overhead of rendering + spawning agents is not worth it.
2. **Visual QA only** — this reviews layout, typography, and formatting. For content/academic review, use `/paper-review`.
3. **Clean up renders** — always inform the user about `.cache/pdf-review/` and offer cleanup.
4. **Gitignore .cache/** — verify the project ignores `.cache/` to prevent committing rendered PNGs.
5. **Fallback gracefully** — if pdftoppm is unavailable, try ImageMagick, then fall back to Read tool.
