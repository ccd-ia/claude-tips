# ML Pipeline Reference (pointer)

Read this when the project involves machine learning, predictive models, or the
user mentions Triage, DSSG, temporal cross-validation, or feature synthesis.

> **This is a pointer, not a methodology.** The ML methodology used to live here
> (features matviews → sklearn `model.fit()` → a local `results.*` schema). That
> architecture is retired. The operational substrate is now **triage-pg**
> (`~/projects/triage`), and the methodology lives in the dedicated `ml-*`
> skills. See ADR `docs/adr/0001-triage-pg-as-ml-substrate.md`.

## Where discovery ends and ML begins (the seam)

The discovery skill's job ends at **clean/ontology tables**:

```
raw.*  →  clean.*  →  ontology.entities + ontology.events
```

Those tables are exactly what a triage-pg **greenfield-format config** declares
in its `sources:` block. That is the entire handoff: discovery produces the
tables; the ML track's config points its `sources:` at them. Nothing in this
skill trains, scores, or governs a model.

## The ML track (who owns what)

| Skill | Owns |
|-------|------|
| `ml-formalization` | Formalize the problem (cohort, label, outcome, temporal validity) and **operationalize** it into a greenfield-format config. |
| `pg-ml-pipeline`   | Author the config's `cohort_config` / `label_config` / feature blocks against the `clean.*`/`ontology.*` tables. |
| `featurizer-dfs`   | Automated-breadth feature synthesis (Deep Feature Synthesis) from the entity graph. |
| `ml-implement`     | Run it on triage-pg: `triage run <config>`. This provisions the per-project `triage.*` governance schema (models, predictions, evaluations) — you do **not** create it by hand. |
| `ml-evaluate`      | `triage audition`, model selection, temporal performance, bias/fairness audit (read from the in-PG `triage.*` metrics). |
| `pg-post-model`    | Deep single-model diagnostics after selection (error trees, near-miss, calibration, crosstabs). |
| `eda`              | Entity / event / outcome / label / base-rate temporal profile, before modeling. |

## Config format, not filename

`triage run` takes a **positional config path** — any path (`cli.py`). A project
may carry several greenfield-format configs (the upstream `example/chicago311/`
ships two). Always say "greenfield-format config" and treat the filename as a
free argument — never bake in a single hardcoded config filename.

## Temporal cross-validation (still the cardinal rule)

Never use random train/test splits on temporal data — it is the single most
common source of label leakage. triage-pg's temporal config expresses splits
that simulate deployment (train on the past, predict the future, respect the
label horizon). The mechanics now live in `pg-ml-pipeline` and `ml-formalization`;
this skill only guarantees the `clean.*` tables carry the timestamps those
splits need.
