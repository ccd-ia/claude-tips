---
name: html-report
description: >
  Render a self-contained local HTML *report* file that opens in the browser
  (not a hosted artifact, app, deck or PDF), in four modes: review, dashboard,
  analysis, research/comparison. Triggers on "make an HTML report", "render
  this as HTML", "HTML dashboard", "shareable findings", "HTML status page".
  The rendering layer that ui-review, pdf-review, paper-review,
  pipeline-check, eda, ml-evaluate, pg-post-model, write-a-prd, planner and
  deep-research delegate to. Not for parameter-scrubbing explorers (explorable
  / explorable-genui output-style), production frontends (frontend-design /
  web-artifacts-builder), SVG diagrams (diagram), simulation UIs with a
  backend (direct-manipulation-sim), a partner report of predictive models
  (ml-partner-report), or other durable / partner-facing / teaching / print
  deliverables, which stay org→PDF (org-export / report-export).
user-invocable: true
effort: medium
---

# html-report

Turn a body of findings / status / analysis / research into ONE self-contained
HTML file on disk that opens in the local browser. The thesis (from "The
Unreasonable Effectiveness of HTML"): an HTML document is something people
*read* instead of *skim* — denser and navigable.

"Shareable" here means *the file can be sent to someone* — it is one
self-contained document with no external dependencies. It does **not** mean
published to a URL; see the first hard requirement.

## When this skill runs

1. Directly: the user asks for an HTML report / dashboard / shareable findings.
2. By delegation: a consumer skill (see **Consumers**) decides its output is
   better as a browsable page and calls this skill to render it.

## Workflow

1. **Pick the mode** (see `references/modes.md`): `review`, `dashboard`,
   `analysis`, or `research`/`comparison`. The mode determines structure and
   which components to use.
2. **Start from the shell** in `references/base-template.html` — a complete
   self-contained HTML5 document with the embedded genui palette. Never link
   external CSS/JS/fonts; everything is inline. Images/plots are inlined as
   base64 data URIs.
3. **Compose the body** from `references/components.md` (export buttons,
   severity tags, collapsible sections, tabs, side-by-side grid, inline SVG,
   vanilla charts, timeline, drag-and-drop board). All vanilla JS/CSS/SVG — no
   frameworks, no CDNs.
4. **Always add export buttons** in the footer: *copy-as-markdown*,
   *copy-as-JSON*, and *copy-as-prompt*. This is the load-bearing "export loop"
   — the artifact must be able to feed its content back into the agent.
5. **Resolve the output directory.** Reports belong to the project that
   produced them, so they land in the calling repo — not in `/tmp/`:

   ```bash
   root=$(git rev-parse --show-toplevel 2>/dev/null)
   if [[ -n "$root" ]]; then out="$root/reports"; else out=/tmp; fi
   mkdir -p "$out"
   ```

   - **Inside a git repo** → `<repo-root>/reports/`. Resolved against the
     *repo root*, never the cwd, so a session started in a subdirectory still
     writes to one place. (Same bug class as the `specs/` resolution fixed in
     `a9f5f89`.)
   - **Outside a git repo** → fall back to `/tmp/`.

   **Then guarantee the generated reports are gitignored, before writing.**
   These carry client data, partner names, and database contents *by design*
   (see Hard requirements), so they must never reach a commit.

   Ignore the **filename pattern, never the directory**. `reports/` is an
   occupied namespace: as of 2026-08-27 five repos here (`azucar` with 164
   tracked files, plus `ine-macs`, `meio`, `rgr-abogados`, `uctp`) keep
   curated deliverables in a root `reports/`. A `reports/` ignore line would
   not untrack those, but it would silently swallow any new file the user
   deliberately adds there.

   ```bash
   git check-ignore -q "$out/cc_report_probe.html" \
     || printf 'reports/cc_report_*.html\n' >> "$root/.gitignore"
   ```

   (`git check-ignore` works on paths that do not exist, so this probes the
   rule rather than a file, and is idempotent.)

6. **Write the file** as
   `$out/cc_report_<mode>_<concise-desc>_YYYYMMDD_HHMMSS.html`. The
   `cc_report_` prefix is load-bearing — it is what the ignore rule and the
   auto-open hook both key on, and what separates a generated report from the
   repo's own curated ones.
   Get the timestamp with `date +%Y%m%d_%H%M%S` (do NOT hardcode).
   It auto-opens in the browser via the existing `post-write-html-open.sh`
   PostToolUse hook, which matches both `/tmp/*.html` and
   `*/ai-docs/reports/*.html` — no manual `xdg-open`.
7. **Report back** with one line: what was rendered and the file path.

## Hard requirements

- **Local file only — never a hosted Artifact.** The deliverable is the file on
  disk that opens in the local browser. Do **not** call the `Artifact` tool on
  it, and do not otherwise publish it to claude.ai or any hosting service. This
  holds even though the output looks exactly like something publishable, and
  even though generic guidance says a finished HTML deliverable should be
  published — here it should not, for three reasons: these reports routinely
  contain client data, partner names, database contents and internal findings
  that must not leave the machine; publishing to an external service caches and
  indexes content that deletion does not reliably reclaim; and the reports are
  throwaway by design, so a permanent URL is the wrong artifact shape. If a
  shareable link is genuinely wanted, the user will ask for one explicitly —
  and that is a separate decision about a specific file, not a default.
- **Self-contained**: one file, zero external requests. Verify by reasoning —
  no `<link href=...>`, no `<script src=...>`, no remote `@import`, no web fonts.
- **Untracked, but no longer throwaway**: output lives in
  `<repo-root>/reports/` (or `/tmp/` outside a repo), so a report stays with
  the project that produced it and survives across sessions. It is kept out
  of git by the `reports/cc_report_*.html` rule step 5 enforces before
  writing — the directory itself stays tracked, because repos legitimately
  keep curated reports there. A generated report must never enter git: do not
  `git add -f` one, and do not move it into `docs/`, which is reserved for
  human-authored documentation.
- **Augments, never replaces**: when a consumer already produces an org/PDF
  deliverable, the HTML is an *additional* opt-in output. Never delete or skip
  the org/PDF path.
- **Theme**: reuse the genui palette (defined in the base template) so all
  reports look like one family alongside the `genui` output-style.

## Consumers

| Consumer | Mode | Wiring |
|----------|------|--------|
| `ui-review`, `pdf-review`, `paper-review` | `review` | local SKILL.md delegates |
| `code-review` (built-in/plugin) | `review` | invocation-level: "…then render via html-report" |
| `pipeline-check` | `dashboard` | local SKILL.md, `--html` flag |
| `eda`, `ml-evaluate`, `pg-post-model` | `analysis` | local SKILL.md, `--html` flag (org/PDF stays primary) |
| `write-a-prd` | `comparison` | local SKILL.md, optional |
| `planner` (agent) | `comparison`/`research` | agent note |
| `deep-research` | `research` | invocation-level (no local file) |

## Modes (summary — full detail in `references/modes.md`)

- **review** — severity-tagged findings, margin annotations, jump links,
  before/after diff blocks, file-by-file sections.
- **dashboard** — stage/status cards (color-coded), completion %, small charts,
  a next-steps table. Glanceable.
- **analysis** — data/ML report: base64-inlined plots, collapsible sections,
  tabbed views, comparison tables, metric/base-rate charts.
- **research** / **comparison** — TL;DR box, collapsible steps, inline SVG
  diagrams, citations; side-by-side approach grid for specs/plans.
