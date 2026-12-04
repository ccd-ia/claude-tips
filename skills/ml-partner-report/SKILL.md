---
name: ml-partner-report
description: >
  Write the report that explains a set of predictive models to a partner: one
  self-contained HTML page, one section per question (La pregunta, La cohorte,
  La etiqueta, Resultado with the curva de Rayid, Qué información usa y dónde se
  equivoca), after shared sections on how to read the report, how the work was
  done, how the model is chosen and how to read feature information. Built from
  triage-pg results, in Spanish, with inline SVG charts. Triggers on "informe de
  modelos para el socio", "explain the models to the partner", "partner model
  report", "qué hicimos y qué encontramos",
  "write up the predictive models for <partner>". Not for the team's own
  evaluation (ml-evaluate), deep diagnostics of one model (pg-post-model),
  internal throwaway HTML reports (html-report), an org→PDF client
  deliverable (report-export / org-export), or slide decks.
user-invocable: true
effort: high
---

# ml-partner-report

The partner reads this page to decide whether to use each model and how. Every
number in it must be traceable to a triage-pg query, and every term must be
defined before it is used.

Every question carries **La etiqueta** and the **curva de Rayid**; neither is
optional.

## When to use it

- Ranking or classification models (triage-pg `classification` or
  `regression_ranking`) whose output is a list someone acts on under a budget.
- The reader is the partner, not the modelling team: no metric without a
  definition, no feature weights.

For pure **regression** (levels, e.g. demand forecasts) keep the structure but
replace the Rayid curve with the cumulative gains curve
(`triage plot gains <model_id>`), and «precisión en el corte» with the error
metric the decision needs. Say in the report which one was used and why.

For **survival** models keep the structure but replace the Rayid curve with
Kaplan–Meier curves by risk group (`triage plot km <model_id>`): the partner
sees how fast the event arrives in the highest-risk group compared with the
rest.

`triage model curve` refuses regression and survival models, which is
correct; its error names the command to use instead (`triage plot gains`,
`triage plot km`).

## Files

| file | what |
|---|---|
| `references/sections.md` | page order and what goes in every section, with the fixed texts |
| `references/template.html` | the skeleton: stylesheet, nav, shared sections, one question section |
| `scripts/svg_charts.py` | `bars`, `hbars`, `lines`, `label_stack`, `rayid`, `legend` → inline SVG |

## Workflow

1. **List the questions.** One triage-pg Experiment per question. For each,
   write down the chosen model, its finalists and the working cut (10 % unless
   the partner set another).
2. **Gather the numbers** with the queries and CLI calls of `ml-evaluate` and
   `pg-post-model`: cohort volume and base rate per test date, the label status
   per test date (positive, negative, unlabeled), deciles, precision at the cut
   for every model group and test date, the four selection rules, the finalist
   checks, the ablation Runs, flagged-vs-rest profiles, equity by group. Save
   each query next to the report, so every figure has a source.
3. **The Rayid curve** of the chosen model, latest test date:

   ```bash
   triage model curve <model_id> --points 100 --json > curve.json
   python3 ~/.claude/skills/ml-partner-report/scripts/svg_charts.py rayid curve.json --cut 0.10 > rayid.svg
   ```

   `triage model curve ... --subset NAME` ranks inside a subset, for *dónde se
   equivoca*.
4. **Copy `references/template.html`** and fill it section by section following
   `references/sections.md`. Draw every chart with `svg_charts.py`: 480-wide
   viewBox inside a `.dos` half, 900-wide for a full-width figure. Only `rayid`
   has a CLI; the other charts are Python functions, imported as the module
   docstring shows.
5. **Write the prose with the `spanish` skill**, mode `natural`, then
   `ortografia`. Every number carries its denominator.
6. **Check before handing it over:**
   - No row-level data and no identifiers: aggregates only.
   - No external request: no `<link href>`, `<script src>` or remote `@import`.
   - Open it in the browser (or a headless screenshot) and look at every chart:
     chart text should render at the same size as the example's 11 px.
   - Spot-check three numbers against their saved queries.

## Output

`<repo-root>/reports/<descripcion>_YYYYMMDD.html` (date from `date +%Y%m%d`).
No `cc_report_` prefix: this is a deliverable of record, tracked with the
repo's other curated reports, not a throwaway `html-report` file.

Do not publish it with the `Artifact` tool or any hosting service unless the
user asks for that specific file: it carries partner data.

**Deviation from org→PDF, stated on purpose.** Partner deliverables in this
workspace default to org→PDF. This one is HTML because hover values on the
charts and the per-question navigation are part of how the partner reads it. The template's `@media print`
rules keep it printable.
