# html-report — modes

Each mode is a recommended structure for `<main>`, built from
`components.md` on top of `base-template.html`. Pick the one matching the
consumer; mix components freely. Filename: `cc_report_<mode>_<desc>_<ts>.html`.

---

## `review` — findings / annotated review

**Consumers:** ui-review, pdf-review, paper-review, code-review.

Structure:
1. TL;DR / summary counts ("3 high, 5 medium, 2 info") as callouts or a small
   bar chart.
2. Jump-link nav by category or severity.
3. One `.finding` per issue: severity `tag`, `where` (file:line / page / story),
   description, and a `copy-code` block or before/after `compare` when relevant.
4. Group by file/section (file-by-file tour) OR by severity — whichever the
   consumer's findings naturally key on.
5. Exports: `markdown` = checklist of findings; `prompt` = "Fix these confirmed
   findings: …" so the report drives the fix loop; `json` = structured findings.

Keep the verdict honest: if something failed, show it with evidence (the
screenshot, the log line, the diff) — don't soften it.

---

## `dashboard` — status at a glance

**Consumers:** pipeline-check (and any "project health" view).

Structure:
1. Header line with overall state (e.g. "Track C: ML — 4/5 stages done").
2. `.cards` grid: one card per stage/check, class `done|partial|missing|na`,
   with a one-line detail. This is the centerpiece — glanceable.
3. Optional small bar chart of completion by track.
4. A **next-steps table**: what to run next, why, and the command.
5. Exports: `markdown` = the status table; `prompt` = "Run the next steps: …";
   `json` = `{stage: status}` map.

Color carries meaning — green done, orange partial, red missing, gray n/a.
Never report a stage as done without the artifact that proves it.

---

## `analysis` — data / ML report with plots

**Consumers:** eda, ml-evaluate, pg-post-model. **Augments org→PDF — never replaces it.**

Structure:
1. TL;DR box: the headline finding (base rate, best model, key diagnostic).
2. Sections mirroring the org report (entity/event/outcome/label/base-rate for
   eda; cohort/metrics/audition/bias for ml-evaluate; etc.).
3. **Plots inlined as base64** (or inline SVG) so the file is self-contained —
   this is the whole point vs. the org+separate-PNG view.
4. `tabs` for alternative cuts (e.g. by-cohort vs by-time); `details` for long
   tables; comparison tables for model selection.
5. Exports: `markdown` = the summary tables; `json` = the metrics; `prompt` =
   "Given these results, …".

This is a *shareable twin* of the org document, not a substitute. The org file
and its org→PDF export must still be produced exactly as before.

---

## `research` / `comparison` — synthesis & options

**Consumers:** deep-research (research), write-a-prd / planner (comparison).

`research` structure:
1. TL;DR box up front.
2. Collapsible `details` per investigation step / source cluster.
3. Inline SVG diagrams for relationships/flows (the agent's "pen").
4. A citations section (linked sources) in the footer.

`comparison` structure (specs / plans):
1. The problem + decision being made.
2. `.compare` grid: 2–4 approaches side by side, each with a trade-off line.
3. For plans: a milestone timeline (table), a data-flow inline SVG, and a risk
   table.
4. Exports: `prompt` = "Proceed with approach B because …" so the chosen option
   feeds straight back into execution.

Side-by-side is the value here — parallel options the reader compares at a
glance, not a linear wall of prose.
