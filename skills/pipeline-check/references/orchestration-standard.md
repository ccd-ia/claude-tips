# Pipeline Orchestration Standard

**Scope:** this document defines the pipeline orchestration contract for all `pg-*`, `ml-*`, and `or-*` projects built with this skill catalog. It is the single source of truth for the rule; each of those skills contains a short callout that points here.

**Status:** hard requirement. Applies to production pipelines and to any workflow that will be re-run more than twice. Exploratory notebooks and strict one-off analyses are exempt.

## The Rule in One Sentence

All loading, transformation, and computation code runs inside **Dagster** *or* **Snakemake** (one per project, never both), with **dbt** as the layer for SQL transformations. Manual `python script.py` / `psql -f file.sql` / shell loops are forbidden as user-facing pipeline entrypoints.

## The Seven Points

### 1. Orchestrator: pick one per project, never mix

- **Dagster** — asset-based, Python-native, ships with a UI that shows asset lineage, partition status, run history, and failure context. Best for ML/OR work where assets are heterogeneous (SQL models, Python transforms, trained model artifacts, forecasts, dashboards) and the DAG evolves frequently. Supports dbt natively via `dagster-dbt` so a dbt model is just another Dagster asset.
- **Snakemake** — rule-based, Make-like, file-centric, supports conda environments per rule, strong reproducibility story. Best for bioinformatics-style pipelines, large research workflows with heavy file I/O, and projects where the pipeline is mostly "do X to file, produce file Y" with occasional SQL in the middle.

Pick one at project start based on which model fits the work. **Do not mix Dagster and Snakemake in the same project** — the cognitive overhead of two DAG engines wrecks the reproducibility story.

### 2. SQL transformations: dbt, always

Every SQL transformation beyond a trivial one-off query lives as a dbt model with:

- a `sources.yml` declaring the upstream tables (even if the "upstream" is a raw ingestion table in the same database);
- schema tests (`not_null`, `unique`, `accepted_values`, `relationships`, plus custom tests where needed);
- docs strings on every model and every non-obvious column;
- a deliberate materialization choice (`view` for cheap transforms, `table` for expensive-to-compute or frequently-queried output, `incremental` for append-only tables, `ephemeral` for CTEs reused across models).

**Embedded SQL strings in Python are forbidden** for anything that's part of the pipeline. dbt is the source of truth for anything the database computes. This includes:

- feature engineering for ML (write it as dbt models, not as `pd.read_sql("SELECT ...")` inside a training script);
- aggregations for dashboards (dbt models, not ad-hoc SQL in a viz notebook);
- validation views for data contracts (dbt models with tests, not one-off `create view` DDL buried in a migration).

The Python code calls dbt (`dbt run --select ...` or via `dagster-dbt`) — Python doesn't write SQL.

### 3. `pg_cron` is for in-database housekeeping only

`pg_cron` remains the right tool for tiny tasks that never leave the database:

- `VACUUM` / `ANALYZE` on specific tables;
- refreshing a single materialized view that the database owns;
- purging old rows from an audit table;
- `REINDEX` on a hot table.

It is **not** the pipeline orchestrator. Anything that:

- calls an external service,
- runs Python processing,
- depends on another step,
- needs structured logging or observability,
- needs retries with backoff,
- needs to alert on failure,

belongs in Dagster or Snakemake, not in `pg_cron`. The orchestrator owns the DAG *and* the schedule.

### 4. Loading: orchestrator ops/rules, not hand-run scripts

Raw data arrives via Dagster assets (or Snakemake rules) that:

1. fetch / receive the partner file,
2. stage it in a raw schema / raw directory,
3. run dbt to validate and promote to clean,
4. notify downstream assets.

There is no manual step anywhere in this chain. A new team member runs one command (`dagster asset materialize --select '*'` or `snakemake --use-conda --cores all`) and the pipeline runs end-to-end.

### 5. Observability: use the orchestrator's UI

Every run emits structured logs and metrics to the orchestrator's UI. Specifically:

- **Dagster**: use the built-in Dagster UI; asset materializations, run status, logs, and asset lineage are all free. Custom metadata goes on the asset via `MetadataValue`.
- **Snakemake**: use `snakemake --stats` to produce a JSON report per run; wire that into whatever monitoring dashboard the team already has. Use `--report report.html` for the HTML run report.

**Hand-rolled logging (`print(...)` or `logging.info(...)` into a file nobody reads) is forbidden.** If the orchestrator doesn't see it, it didn't happen.

### 6. Failure handling: let the orchestrator own it

- **Retries**: configured on the asset/rule, not as ad-hoc `for attempt in range(3)` loops in user code.
- **Alerting**: configured on the orchestrator (Dagster sensors, Snakemake's `--notify` or an external watcher on the stats file). Not as `try/except` followed by `send_slack_message(...)`.
- **Partial reruns**: the orchestrator knows which assets are stale; rerunning just the affected ones is one command. Don't try to compute this yourself.

### 7. Run/experiment tracking: log every run to a governance store

Orchestrator lineage tells you *that* a run happened and what it depended on;
it does **not** capture the comparable, queryable record of *what each run
produced* that model/scenario selection needs. Persist that record:

- **ML projects** log each model + its hyperparameters, predictions, and
  per-split metrics to triage-pg's per-project `triage.*` schema
  (`triage.experiments` / `runs` / `models` / `predictions` / `evaluations` —
  `triage run` writes these natively, including regression and survival,
  ADR-0010). Only the Path-B residue (multi-class / RL / deep learning built
  outside triage-pg, see `ml-implement`) uses the custom governance schema
  `results.model_registry` / `results.predictions` / `results.evaluations`.
- **OR projects** log each solve — solver, `solver_params`, objective, bound,
  gap, status, runtime, scenario — to `results.or_runs` (see `or-implement` →
  Solve governance).

A pipeline that is orchestrated but untracked is reproducible-to-run yet
not comparable-across-runs: you cannot answer "which scenario won" or "did the
new hyperparameters help" from lineage alone. Tracking is part of the standard,
not an add-on.

## triage-pg (`triage run`): internal orchestrator — wrap it, like dbt

triage-pg runs the whole ML experiment (temporal splits → cohorts → labels →
features → matrices → train → predict → evaluate) from one `experiment.yaml`
via one CLI (`triage run`). That makes it an *internal* orchestrator in the
same sense dbt is: the project's Dagster/Snakemake DAG does not re-model
triage-pg's internal steps as separate assets — it wraps the run as **one
Dagster op / Snakemake rule** and treats the `triage.*` result tables as that
op's output.

- The op is the pipeline entrypoint: `dagster asset materialize --select
  'triage_run'` (or the Snakemake rule). A bare `uv run triage run ...`
  documented in the README as *the* way to run the pipeline is a
  manual-entrypoint violation (Audit Checklist point 4).
- Interactive/one-off invocations (`triage analyze-config`, a debugging
  `triage run` during development) are exempt, same as ad-hoc `psql`.
- Do NOT decompose triage-pg's internals into orchestrator assets — its
  artifact DAG, caching, and lineage live in `triage.artifacts` (ADR-0013/15);
  duplicating them in Dagster creates two disagreeing DAGs.

## Explicit Prohibitions

Each of these is a blocking anti-pattern — reviewing a pull request, I would push back on any of them:

- ❌ `python run_etl.py` as the user-facing entrypoint. Wrap it in a Dagster asset or Snakemake rule, and call that.
- ❌ `psql -f transform.sql` as a pipeline step. Put the SQL in a dbt model.
- ❌ `pg_cron` scheduling any of: cross-database work, external HTTP calls, Python processing, multi-step pipelines with dependencies.
- ❌ README instructions that say "first run A, then run B, then run C". That's a DAG waiting to happen — encode it in the orchestrator.
- ❌ Mixing Dagster and Snakemake in the same project.
- ❌ Embedded SQL strings in Python that do meaningful transformation work. Use dbt.
- ❌ A `Makefile` with a `all:` target that calls Python scripts in sequence. That's Snakemake's job with more features and better reproducibility.
- ❌ A bare `triage run` documented as the pipeline entrypoint. Wrap it as one Dagster op / Snakemake rule (see the triage-pg section above).
- ❌ Hand-rolled retry loops around `requests.get(...)` inside a pipeline step — the orchestrator has this built in.
- ❌ Using `pg_cron` to schedule the *orchestrator* (e.g., `pg_cron` calls a webhook that triggers Dagster). The orchestrator has its own scheduler; use it.

## Exemptions

- **Exploratory notebooks.** If it's an `.ipynb` or an `.org` file with `#+BEGIN_SRC` blocks and the user is iterating to understand the data, it's exempt. Once the analysis is going to be re-run, it moves into the orchestrator.
- **Strict one-off scripts.** A truly one-time migration (e.g., "port data from the old schema to the new schema, this will never run again") is exempt. Write a comment at the top saying so. If you find yourself running it a second time, promote it to an orchestrator asset.
- **Ad-hoc SQL in `psql`.** Interactive debugging, data exploration, and one-off fixes via `psql` are fine. The rule is about code that lives in the repo and runs on a schedule.

## Audit Checklist

The `pipeline-check` skill (and the `ccpipeline` alias) uses this checklist to assess a project:

1. **Orchestrator present?** Look for one of:
   - `dagster_project/` or `*_dagster/` directory, `pyproject.toml` depending on `dagster`, or a `workspace.yaml` / `dagster.yaml` at the repo root.
   - `Snakefile` at the repo root, or a `workflow/Snakefile` (Snakemake's recommended layout).
   If neither, flag: "No orchestrator detected. Pipeline code should live in Dagster or Snakemake."
2. **dbt present?** Look for `dbt_project.yml` at the repo root or under `dbt/`. If not, flag: "No dbt project found. SQL transformations should be dbt models."
3. **Both Dagster and Snakemake present?** Flag: "Both Dagster and Snakemake detected — pick one and remove the other."
4. **Forbidden patterns in README/Makefile/justfile:**
   - "first run ... then run ..." style multi-step instructions;
   - `psql -f` in a recipe/target that isn't labelled one-off;
   - `python run_*.py` / `python etl.py` / similar as the documented entrypoint;
   - a bare `triage run` as the documented pipeline entrypoint (must be wrapped
     in a Dagster op / Snakemake rule — dev/debug invocations are fine);
   - A `Makefile` with a `all:` target chaining Python scripts.
   Flag each occurrence with the file and line number.
5. **Embedded SQL in Python:** grep for `.execute("SELECT` / `.execute("INSERT` / `.read_sql("SELECT` across the `.py` files outside of tests and notebooks. Flag transformation-like strings; allow short utility queries.
6. **`pg_cron` misuse:** if the project has `pg_cron` jobs, check their command strings for external HTTP calls, Python invocations (`plpython3u`), or multi-step pipelines. Flag misuse; allow in-database housekeeping.
7. **Run/experiment tracking present?** For ml-* projects, check for triage-pg's `triage.models` or (Path-B residue) `results.model_registry`/`results.evaluations` (via the SQL probes in the skill). For or-* projects, check for `results.or_runs`. If the project is orchestrated but has no governance store, flag: "Pipeline is orchestrated but runs are not tracked — model/scenario selection can't compare runs."

## Why This Rule Exists

- **Reproducibility.** A new team member must be able to run one command and get the pipeline running end-to-end from scratch. Manual scripts + tribal knowledge do not give you this.
- **DAG correctness.** Dagster and Snakemake know what depends on what. `pg_cron` + shell scripts + README steps do not, and the mistakes are subtle — a missing dependency silently reuses stale data.
- **Observability.** Orchestrator UIs show lineage, run history, partition status, and failure context. Shell logs don't.
- **Partial reruns.** After a data fix, rerunning just the affected assets is one command in either orchestrator. Without one, you either rerun everything or hand-pick the right scripts and pray.
- **Team handoff.** Pipelines that live in Dagster/Snakemake + dbt are legible to anyone who knows the tools. Pipelines that live in shell scripts + cron + README steps are tribal knowledge that evaporates when the author leaves.

## Choosing Between Dagster and Snakemake

| Consideration | Dagster | Snakemake |
|---|---|---|
| Asset model | "Assets are things you have — tables, files, models." Dagster tracks which assets depend on which. | "Rules transform files into other files." Strong file lineage, weaker abstract-asset model. |
| Best fit | ML/OR pipelines, analytics, dashboards, heterogeneous assets (SQL + Python + artifacts) | Bioinformatics-style workflows, research pipelines with lots of intermediate files, reproducibility via conda per rule |
| dbt integration | First-class via `dagster-dbt` — dbt models become Dagster assets automatically | Via shell invocation; workable but less seamless |
| Schedule management | Dagster schedules (Python code) | Cron + `snakemake` invocation; or Snakemake's built-in profiles |
| UI | Rich built-in web UI with lineage, run history, partition views | Static HTML report via `--report`; no live UI |
| Python-centric? | Yes, Python-first | Shell/Make-first with Python wrappers |
| Learning curve | Moderate; more concepts (assets, jobs, sensors, schedules, resources) | Light; closer to Make |
| Production deployment | Dagster Daemon + Dagit; containerizes well | Often deployed as cron + git + conda; simpler ops |

**Default choice for this skill catalog: Dagster.** The asset model matches how pg-*/ml-*/or-* pipelines are built (a table here, a model there, a forecast, a dashboard feed), `dagster-dbt` integrates dbt seamlessly, and the UI is a genuine productivity multiplier for ML work. Switch to Snakemake when the pipeline is file-heavy, reproducibility via conda matters, or the team is already using it for adjacent work.
