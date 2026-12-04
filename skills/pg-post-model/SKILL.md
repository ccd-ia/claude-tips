---
name: pg-post-model
description: >
  Deep diagnostics of one triage-pg model AFTER selection in ml-evaluate,
  run through triage-pg's `triage postmodel` / `triage plot` (>= 1.6.0) and
  written up as an org report: error trees, near-miss, calibration, score
  distributions, list overlap, prototypes, temporal stability; regression
  (gains, residuals, baseline skill, WAPE), survival (KM by risk group,
  Brier(t), survival calibration). Triggers on "error tree", "near-miss
  analysis", "calibration diagram", "score distribution", "Jaccard
  similarity", "prototype entities", "false positive analysis", "diagnose
  this model", "post-modelado profundo", "análisis de error profundo", "why
  does the model fail", "threshold robustness", "survival calibration", "KM
  by risk group", "forecast bias over time", "residual diagnostics", "WAPE
  by segment". Not for model selection, audition, bias audit or Rayid
  curves (ml-evaluate), pipeline building (ml-implement), formalization
  (ml-formalization), or the report that explains the models to a partner
  (ml-partner-report).
user-invocable: true
effort: high
---

# pg-post-model

Deep diagnostics of the model that `ml-evaluate` selected. **triage-pg computes
every diagnostic. This skill computes nothing.** It decides which diagnostics
apply, runs them through the triage-pg CLI, collects the output into an org
report, and writes the recommendations.

Until 2026-11 this skill carried its own SQL templates and Python scripts
(about 3,500 lines), on the belief that triage-pg shipped no postmodeling.
That belief was wrong from triage-pg v1.0 (crosstabs and error trees, ADR-0011),
and v1.6.0 (2026-11-16) covers the rest of the battery for every problem type.
The scripts were deleted. **Do not write diagnostic SQL or Python here.** If a
diagnostic is missing, it belongs in triage-pg as an issue or a PR, not in this
skill.

The authoritative map of diagnostics is triage-pg's `docs/postmodeling.md`.
How to read each one is in the reading guides at
`https://ccd-ia.github.io/triage-pg/guides/`.

## Preconditions

1. `uv run triage --version` prints 1.6.0 or later. With an older version, stop
   and ask the user to upgrade (`uv add triage-pg@latest`). Do not fall back to
   hand-written SQL.
2. Database credentials follow the global rule (`PG*` or `DATABASE_URL`).
   **A `database.yaml` in the working directory outranks the environment.**
   The CLI logs a WARNING when it does this. Pass `--dbfile` or run from a
   directory without a `database.yaml` when the environment holds the right
   database.
3. You have the ids: the selected `model_id`, its `model_group_id`, the
   experiment hash, the operating cut (`-p`, e.g. `10_pct` or `100_abs`), and a
   horizon `H` in the label's duration units for survival.
   `uv run triage model show MODEL --json` gives the problem type and the
   group. `uv run triage models HASH -g GROUP` lists the group's models.

## Step 1: Read the gating table

```bash
uv run triage postmodel kinds --json
```

Every postmodel command, `triage plot` kind and `--kind` of the error tree
declares the problem types it accepts. A refused command exits 2 and names the
command that answers the same question for that type. Use that table to choose
the battery. Do not restate the table in the report.

## Step 2: Run the battery for the problem type

Commands that compute something persist rows to `triage.*`. A second run
replaces those rows in place (upsert, so re-running is safe). Run each
diagnostic on the selected model. Run the group-level commands on its group.
Write every figure as `.png` under `docs/figures/{model_id}/` so the org→PDF
export can include it.

### classification

| # | Question | Compute / print | Figure |
|---|---|---|---|
| 1 | What characterizes the list? | `triage postmodel crosstabs M -p CUT` | `triage plot crosstabs M` |
| 2 | Precision and recall at every cut | `triage model curve M` | `triage plot curve M` |
| 3 | How are the scores spread? | `triage model show M` | `triage plot scores M` |
| 4 | Is the model calibrated? | `triage model show M` (deciles) | `triage plot calibration M` |
| 5 | Do two models flag the same entities? | `triage postmodel compare M M2 -p CUT --sweep ...` | `triage plot overlap G G2 --sweep ...` |
| 6 | Where does it fail? | `triage postmodel error-tree M -p CUT --kind all` | `triage plot error-rules M` |
| 7 | Is any leaf suspiciously right (leakage)? | `triage postmodel error-rules M --suspicious` | `triage plot leaves G` |
| 8 | Who just missed the list? | `triage postmodel near-miss M -p CUT`, then `crosstabs M --against near-miss` | — |
| 9 | Typical TP / FP / FN / TN | `triage postmodel prototypes M -p CUT` | — |
| 10 | Stable over time? | `triage postmodel error-recurrence G` | `triage plot curve-dates G`, `plot recurrence G`, `plot crosstabs-dates G` |
| 11 | What did the model learn? | `triage postmodel structure M`, `importance G` | `triage plot importance G` |

### regression_ranking (allocation under a budget)

All the classification rows apply, with "positive" meaning `outcome > 0`. Add:
`triage plot gains M` (lift@k, captured@k and AUCC are stored metrics),
`triage postmodel residuals M`, `triage postmodel baseline G` and
`triage postmodel error-tree M --kind abs-error`.

### regression (level forecasting)

| Question | Command |
|---|---|
| Where are the errors: by date, history band, Syntetos–Boylan class, cold start? | `triage postmodel residuals M` (add `--quantiles` for a quantile model) |
| Systematic over or under forecast? | `triage plot bias M --by date` (also `band`, `sbc`, `cold-start`) |
| Forecast against outcome | `triage plot forecast-actual M`, `plot forecast-time M`, `plot residuals M` |
| Does it beat its baseline, and where? | `triage postmodel baseline G` · `plot segments G` · `plot win-consistency G` |
| Which rows carry the largest errors? | `triage postmodel error-tree M --kind abs-error` (and `beats-baseline`) · `crosstabs M --by abs-error` |
| Do groups compare on the same rows? | `triage postmodel compare-rows HASH` |
| Forecast shape and model structure | `triage postmodel structure M` |

The baseline is the experiment's baseline group (SeasonalNaive and the other
time-series floors). If the grid has no baseline group, say so in the report as
a gap. Do not compute a seasonal-naive forecast by hand.

### survival

```bash
uv run triage postmodel survival M --horizon H     # risk deciles with KM at H, log-rank, Uno's C, AUC(t), Brier(t), ICI/E50
uv run triage plot km M -o docs/figures/M/km.png
uv run triage plot brier M -o docs/figures/M/brier.png
uv run triage plot survival-calibration M -o docs/figures/M/survival-calibration.png
uv run triage postmodel error-tree M --kind all --horizon H   # binary at H; rows censored before H dropped
```

Brier(t) and calibration need an estimator with `predict_survival_function`.
Without one, the command reports them as unavailable. Say so in the report and
do not compute them some other way.

## Step 3: Assemble the report

Write `docs/{model_id}-post-model-diagnostic.org`. `pipeline-check` detects
this name, so keep it. Follow the house org conventions (`org-fix`). Sections:

1. Model identity: group, model type, hyperparameters, train end, problem type, cut, horizon.
2. One section per diagnostic that was run. Each holds the command that
   produced it (a named `#+begin_src bash` block), the table from its `--json`
   output where the command has one, and its figure.
3. Diagnostics not run, each with the reason: refused for this problem type,
   no baseline group, no `predict_survival_function`, and so on.
4. Recommendations in three groups:
   - **Data product**: features, label definition, cohort. A recurring error
     rule is a missing feature. A suspicious leaf is a leakage lead. Confirm a
     leak with `triage check leakage` before you call it one.
   - **Model**: algorithm, hyperparameters (`triage postmodel sensitivity HASH --param P`), interactions.
   - **Operations**: the cut (near-miss), capacity, subpopulations that need
     separate treatment (subsets).

Interpret each diagnostic from the matching triage-pg reading guide. Do not
work out the reading from first principles.

## Matching the metric to the decision

ml-evaluate refers to this section.

- **Allocation under a fixed budget** (inspection slots, intervention places):
  rank-aware metrics are primary (precision@k, lift@k, captured@k, ndcg@k,
  AUCC, Spearman). RMSE and MAE are sanity checks. A model with good RMSE and a flat
  gains curve is useless for triage.
- **Level forecasting** (demand, stock, capacity): error size and bias are
  primary (MAE, RMSE, WAPE, bias), checked against the baseline group. A
  persistent bias sign compounds every cycle.
- **Time to event with censoring**: C-index (Uno's C when censoring is heavy),
  AUC(t) at the intervention horizon, and calibration at the horizon when a
  probability feeds a decision.

For a non-technical audience, the decile line carries the message: "the top
10% the model picks have an average outcome 4.2 times the population mean".
`triage model show` prints it for regression_ranking. `triage postmodel
survival` prints the KM version.

**Censoring.** A row with `event_observed = false` means no event has been
observed yet, not that the event will not happen. triage-pg's survival
diagnostics handle censoring. Never report a raw event fraction at a horizon.

## Not covered by triage-pg

- **Significance tests on crosstabs**: none, by design. The crosstabs describe
  the list, they do not test hypotheses.
- **Path B residue** (multi-class, RL or deep-learning models that
  `ml-implement` built outside triage-pg, logged to `results.*`): the triage-pg
  commands cannot read them. Report which diagnostics were not possible. Do not
  rebuild the old battery. Tracked in ccd-ia/triage-pg#84, which also reports
  that a multi-class estimator in the grid is scored silently as one class.

## Orchestration

For a pg-\*/ml-\* project, the battery runs as a Dagster asset (or a Snakemake
rule) that calls the CLI commands above and depends on the run that trained
the model. Each diagnostic is then reproducible. The results already live in
`triage.*` tables, so the asset only needs to run the commands and write the
report. See `pipeline-check/references/orchestration-standard.md`. For a
one-off investigation the commands can run directly. Record them in the
report's source blocks.

## HTML twin (`--html`, optional)

The org report is the deliverable. On `--html`, also render an `analysis`-mode
report via `html-report`: one tab per diagnostic group, figures inlined,
recommendations as the export `prompt`. Write it to
`/tmp/cc_report_analysis_postmodel-<model>_<ts>.html`. The `triage serve`
dashboard's model card shows the same panels interactively.

## Completion checklist

- [ ] `triage --version` is 1.6.0 or later, and the database in use is the intended one (no unexpected `database.yaml` WARNING).
- [ ] Every diagnostic the gating table accepts for this problem type either ran or is listed under "not run" with its reason.
- [ ] Each section holds its command, its table and its figure (PNG under `docs/figures/{model_id}/`).
- [ ] Any suspicious leaf has been cross-checked with `triage check leakage`.
- [ ] Recommendations are filled in for data product, model and operations.
- [ ] Report saved as `docs/{model_id}-post-model-diagnostic.org`.
