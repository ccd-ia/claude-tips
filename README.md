# Claude Code skills and agents — CCD-IA

Claude Code skills, agents, hooks and a statusline for our PostgreSQL-first data pipelines, ML and OR methodology, and document workflows. Adolfo copies them from a set maintained in a personal dotfiles repository and re-syncs them as that set changes, so a skill here describes the current toolchain (triage-pg, Featurizer, Dagster/Snakemake + dbt).

## Installation

`install.sh` installs into `~/.claude`, so everything is available in every project. Name a bundle, single skills or agents, `hooks`, or `all`:

```bash
./install.sh all
```

```bash
./install.sh pipeline docs writing
```

```bash
./install.sh pg-post-model
```

`./install.sh --list` prints the bundles, skills and agents. The bundles are `pipeline`, `or`, `docs`, `writing`, `research`, `dev` and `browser`, defined in `manifest.txt`.

Dependencies come along. Skills hand work to each other: 12 of the 14 pg-, ml- and or- skills read a file inside `pipeline-check`, and `pg-post-model` renders through `html-report` and checks org files with `org-fix`. So `./install.sh pg-post-model` installs those three skills as well. `manifest.txt` lists each of these hand-offs.

By default the script symlinks into this checkout, so a `git pull` here updates every install. Run it again after a pull that adds skills. Options:

| Option | Effect |
|--------|--------|
| `--project DIR` | Install skills and agents into `DIR/.claude` instead of `~/.claude` |
| `--copy` | Copy instead of symlinking; the install no longer follows this checkout |
| `--force` | Replace a skill or agent of the same name that is not a link to this checkout (the old one goes to a `.backup-*` folder), and replace an existing `statusLine` |
| `--dry-run` | Print what would change, including the `settings.json` diff, and change nothing |

An existing skill or agent with the same name is left alone unless you pass `--force`, so the script never overwrites your own work.

## Pipeline skills

The pipeline has four tracks; `pipeline-check` audits which stages a project has completed. Not every project uses every track.

| Track | Order |
|-------|-------|
| A. Domain modeling (before data arrives) | `pg-domain-model` → `pg-domain-synth` |
| B. Data pipeline | `pg-data-discovery` → `pg-data-stabilize`, with `pg-record-linkage` when entities need resolving |
| C. ML pipeline | `ml-formalization` → `pg-ml-pipeline` (+ `featurizer-dfs`) → `eda` → `ml-implement` → `ml-evaluate` → `pg-post-model` → `ml-partner-report` |
| D. Optimization | `or-formalization` → `or-implement` → `or-review` |

| Skill | Purpose |
|-------|---------|
| `pg-domain-model` | Model the problem domain (entities, events, states) before data arrives |
| `grill-ontology` | Interview to elicit the domain ontology and its bitemporal columns |
| `pg-domain-synth` | Generate synthetic data from the domain model |
| `pg-data-discovery` | Ingest partner data into PostgreSQL and explore it |
| `pg-data-stabilize` | Harden an ingestion pipeline for production |
| `pg-record-linkage` | Entity resolution and deduplication in PostgreSQL, tuned for Spanish / Mexican names |
| `ml-formalization` | Define the ML problem: what is predicted, for whom, and when |
| `pg-ml-pipeline` | Cohorts, labels and temporal cross-validation for triage-pg's `experiment.yaml` |
| `featurizer-dfs` | Point-in-time feature synthesis with Featurizer; composes with `pg-ml-pipeline` |
| `eda` | Profile entities, events, outcomes, labels and base rates over time before modeling |
| `ml-implement` | Run the experiment with triage-pg inside Dagster; sklearn only for what triage-pg cannot express |
| `ml-evaluate` | Audition, model selection, bias audit and interpretability from the `triage.*` schema |
| `pg-post-model` | Deep diagnostics of one selected model via `triage postmodel` |
| `ml-partner-report` | Report that explains the models to a partner |
| `pipeline-check` | Audit which pipeline stages a project has completed |

## OR skills

| Skill | Purpose |
|-------|---------|
| `or-formalization` | Convert problem descriptions into mathematical formulations |
| `or-implement` | Implement formulations with HiGHS or Pyomo |
| `or-review` | Review an OR implementation against its formalization |
| `review` | Earlier version of `or-review`, kept for projects that still call it |
| `dialectical-or` | Make the political content of systems design visible (five sub-skills) |

## Method and writing register

| Skill | Purpose |
|-------|---------|
| `metodologia` | Methodology documents: how an approach works and why |
| `tdd` | Test-driven development, red-green-refactor |
| `spanish` | Spanish register and orthography: `claro` for text the reader executes, `natural` for text the reader evaluates |
| `plain-english` | English register: removes deck phrasing, checks claims against evidence |

## Document workflows

| Skill | Purpose |
|-------|---------|
| `org-notebook` | Org-mode literate programming notebooks |
| `org-fix` | Validate and repair org files against the house conventions before export |
| `org-export` | Export org to PDF (beamer, handout, notes, preprint) |
| `report-export` | Export to corporate white papers |
| `pdf-review` | Visual QA of a rendered PDF; drives the `pdf-qa-agent` agent |
| `html-report` | Self-contained HTML reports; several pipeline skills render through it |
| `diagram` | SVG diagrams |

## Research skills

Domain skills and slash commands for academic research in economics, political science and public policy, under `skills/research/`. `./install.sh research` installs each one as its own skill (`check-bib`, `lit-search`, …), since Claude Code does not load skills from a nested folder.

| Skill | Purpose |
|-------|---------|
| `research/academic-writing` | Manuscript prose conventions (introductions, empirical strategy, results) |
| `research/causal-inference` | DiD, RDD, IV and synthetic control implementations |
| `research/data-management` | Data cleaning, merges, panel data, reproducibility |
| `research/replication-package` | AEA-aligned replication package standards |

| Skill | Invocation | Purpose |
|-------|-----------|---------|
| `research/check-bib` | `/check-bib [path]` | Audit BibTeX files for errors and inconsistencies |
| `research/draft-abstract` | `/draft-abstract [path]` | Draft three abstract variants from a paper or notes |
| `research/lit-search` | `/lit-search [topic]` | Search academic literature (journals, working papers) |
| `research/make-table` | `/make-table [path]` | Publication-ready LaTeX regression tables |
| `research/project-status` | `/project-status` | Status overview of a research project directory |
| `research/respond-referees` | `/respond-referees [path]` | Structured responses to referee reports |
| `research/review-pipeline` | `/review-pipeline [path]` | Audit a data/analysis pipeline for reproducibility |
| `research/robustness-plan` | `/robustness-plan [path]` | Prioritized robustness checks for a paper |

## Reference

| Skill | Purpose |
|-------|---------|
| `supabase-postgres-best-practices` | Postgres performance rules, from Supabase |

## Agents

| Agent | Purpose |
|-------|---------|
| `reviewer` | OR model review, independent of the main context |
| `researcher` | Parallel literature and technical research |
| `builder` | Executes one engineering task at a time |
| `pdf-qa-agent` | Per-page visual QA of a rendered PDF |
| `bowser-qa-agent` | Runs user stories against a web app, with screenshots |
| `claude-bowser-agent` | Browser automation through Chrome |
| `playwright-bowser-agent` | Headless browser automation with Playwright |
| `work-completion-summary` | Summary and desktop notification when work finishes |

## Hooks and statusline

`./install.sh hooks` (also part of `all`) links the hooks into `~/.claude/hooks` and the statusline into `~/.claude`, even with `--project`. It then merges the wiring from `settings.example.json` into `~/.claude/settings.json`:

- it saves a dated backup of `settings.json` first;
- hooks already wired with the same command are not added twice;
- your other settings and your own hooks stay as they are;
- an existing `statusLine` is kept unless you pass `--force`.

They need `jq` and `uv`. `end-of-turn.sh` also uses `ruff` and `basedpyright` (or `ty`) when they are installed. Logs go to `~/.local/state/claude-hooks/`, never into the project.

| Hook | Event | What it does |
|------|-------|--------------|
| `pre-tool-use.sh` | PreToolUse | Blocks reads of credential paths (`~/.ssh`, `~/.aws`, `.env`, `*.pem`, …), destructive SQL (`DROP TABLE`, `TRUNCATE`, `DELETE` without `WHERE`), cloud deletions, history-rewriting git, `pass` calls, edits to lock files, and Docker bind mounts without `--user` |
| `session-start.sh` | SessionStart | Marks the session start for `end-of-turn.sh`; prints branch, last commit, uncommitted count, open issues |
| `end-of-turn.sh` | Stop | Runs ruff and the type checker on the Python files this session changed; reports errors back to Claude once per turn |
| `claim-check.sh` | Stop | When Claude says tests pass or a bug is fixed after editing code, checks that a test or lint command actually ran; if not, sends Claude back to run it |
| `user-prompt-submit.sh` | UserPromptSubmit | Blocks a prompt that contains an API key, token, private key or JWT; adds the local time; runs `context-budget.py` |
| `context-budget.py` | (called by the above) | Warns when the session passes 200k, 350k or 500k tokens, or when the prompt cache has expired |
| `permission-request.sh` | PermissionRequest | Auto-allows read-only tools and a list of known commands (git read-only, test runners, linters, `just`, `uv run`); a command with `;`, `&`, `|`, redirects or `$(…)` always asks |
| `notification.sh` | Notification | Desktop alert when Claude needs you (macOS and Linux); `CLAUDE_NOTIFY=0` turns it off |

`statusline.py` shows the model, context left before auto-compact, tokens used, project and branch, lines added and removed, session time, cost, effort level and the prompt-cache countdown.

`hooks/tests/test-secrets-guard.py` checks that `pre-tool-use.sh` still blocks what it should; run it after changing the guard:

```bash
python3 hooks/tests/test-secrets-guard.py
```

To bypass the Docker `--user` rule for one command where root-owned output is intended, prefix it with `CLAUDE_ALLOW_ROOT_WRITES=1`.

## Further reading

- `docs/pipeline-manual.org` — how the pipeline skills fit together.
- `assets/skill-pipeline.svg`, `assets/skill-pipeline-dfd.svg` — the pipeline as a diagram.
