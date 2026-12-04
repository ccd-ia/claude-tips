---
name: or-implement
description: Implement a mathematical formulation in Python with HiGHS or Pyomo. Use when (1) translating a math model into solver code, (2) choosing between exact and heuristic methods, (3) building OR solution pipelines with data loading, solving, and analysis. Triggers on "implement", "code this model", "solve with Python", "HiGHS", "Pyomo", "heuristic".
effort: high
---

# OR Implementation

Take a mathematical formulation and implement it as a working Python solver pipeline.

## Pipeline Orchestration (hard requirement)

The solver pipeline — data load from PostgreSQL, instance construction, solve, sensitivity analysis, result persistence, dashboard feed — must run inside **Dagster** (default, asset-based) or **Snakemake** (rule-based). Each step is an asset / rule: `instance_data` (pulls from dbt marts), `model_build`, `solve` (HiGHS or Pyomo), `solution_analyze`, `scenarios` (parametrized re-solves). Manual `python solve.py` as the user-facing entrypoint is forbidden. **dbt** handles any SQL data prep for the instance (filtering the active network, aggregating demand, building the distance matrix as a materialized view, etc.). Scenario sweeps run as Dagster partitions or Snakemake wildcard expansions. See `pipeline-check/references/orchestration-standard.md` for the full contract, the audit checklist, and the Dagster-vs-Snakemake decision guide.

## Workflow

1. **Read the formulation** — from `/or-formalization` output, a LaTeX spec, or user-provided math
2. **Ask: exact or heuristic?**
   - Exact (LP/MIP/QP): solver-based, guaranteed optimal for tractable sizes
   - Heuristic/metaheuristic: for large-scale or NP-hard problems where exact is too slow
3. **If exact, ask solver preference:**
   - HiGHS (default) — open-source, fast LP/MIP
   - Gurobi — commercial, best large MIP (requires license)
   - Pyomo — algebraic modeling, solver-agnostic, best for complex formulations
   - OR-Tools — Google's suite, best for CP and routing
   - PuLP — simple LP/MIP interface
4. **Scaffold project** using `uv init` with OR dependencies (see `scripts/pyproject-template.toml`)
5. **Implement the model:**
   - Exact: sets, parameters, variables, objective, constraints
   - Heuristic: solution representation, neighborhood operators, search strategy
6. **Generate data loader** — from PostgreSQL (via psycopg/sqlalchemy) or CSV (via pandas)
7. **Add solution extraction and reporting** — objective value, variable values, solve stats — **and log the run to `results.or_runs`** (see Solve governance)
8. **Add post-optimality analysis** (if requested) — sensitivity, shadow prices, Pareto frontier
9. **Run and validate** against known bounds or test instances

## Project Structure

```
project/
├── pyproject.toml          # uv project with OR deps
├── src/
│   ├── __init__.py
│   ├── model.py            # Mathematical model implementation
│   ├── data.py             # Data loading and parameter construction
│   ├── solve.py            # Solver interface and execution
│   └── analysis.py         # Solution analysis and reporting
├── data/
│   └── instance.csv        # Test instance(s)
└── tests/
    └── test_model.py       # Feasibility and correctness tests
```

## Implementation Patterns

### Exact Method (HiGHS example)

```python
import highspy
import numpy as np

def build_model(data: dict) -> highspy.Highs:
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)

    # Variables
    x = h.addVariables(n, lb=0, ub=np.inf)  # continuous
    y = h.addVariables(m, type=highspy.kBinary)  # binary

    # Objective
    h.minimize(sum(c[i] * x[i] for i in range(n)))

    # Constraints
    for j in range(m):
        h.addConstr(sum(a[j][i] * x[i] for i in range(n)) <= b[j])

    return h

def solve(h: highspy.Highs) -> dict:
    h.solve()
    status = h.getInfoValue("primal_solution_status")
    obj = h.getInfoValue("objective_function_value")
    return {"status": status, "objective": obj, "solution": h.val(x)}
```

### Heuristic (Simulated Annealing example)

```python
import random
import math

def simulated_annealing(
    initial: Solution,
    neighbor: Callable,
    objective: Callable,
    T0: float = 1000,
    alpha: float = 0.995,
    max_iter: int = 10000,
) -> Solution:
    current = initial
    best = initial
    T = T0
    for i in range(max_iter):
        candidate = neighbor(current)
        delta = objective(candidate) - objective(current)
        if delta < 0 or random.random() < math.exp(-delta / T):
            current = candidate
            if objective(current) < objective(best):
                best = current
        T *= alpha
    return best
```

## Solver Selection Guide

See `references/solver-guide.md` for detailed comparison.

Quick decision:
- **LP/MIP, moderate size** → HiGHS
- **Large MIP, need speed** → Gurobi (if licensed)
- **Complex algebraic model** → Pyomo
- **Constraint programming or routing** → OR-Tools
- **Simple LP/MIP, quick prototype** → PuLP
- **NP-hard, large scale** → heuristic/metaheuristic

## Analysis Patterns

See `references/analysis-patterns.md` for sensitivity analysis, duality, multi-objective, and decomposition.

## Heuristic Patterns

See `references/heuristics.md` for GA, SA, tabu search, VNS, and GRASP templates.

## Solve governance (experiment tracking)

Every solve is an experiment — the optimization analogue of a model run.
Capture it so scenario sweeps, solver-parameter changes, and re-solves are
reproducible and comparable, exactly as the ML side logs to
`results.model_registry` (`pg-ml-pipeline`). This is **required**, not
optional: a Pareto sweep or a "we changed the time limit" comparison is
worthless if the runs aren't recorded.

```sql
-- One row per solve. solver_params + scenario make a run reproducible;
-- objective/bound/gap/runtime make runs comparable.
CREATE TABLE results.or_runs (
    run_id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_name      text        NOT NULL,        -- e.g. 'corridor_flow_milp'
    scenario        text        NOT NULL DEFAULT 'base',  -- partition / wildcard value
    solver          text        NOT NULL,        -- highs | gurobi | pyomo:cbc | ...
    solver_params   jsonb       NOT NULL DEFAULT '{}',    -- time_limit, mip_gap, threads, ...
    objective_value double precision,
    best_bound      double precision,
    mip_gap         double precision,            -- |obj - bound| / |obj|
    status          text        NOT NULL,        -- optimal | feasible | infeasible | time_limit | unbounded
    runtime_s       double precision,
    n_vars          integer,
    n_constraints   integer,
    solution_ref    text,                        -- path / table holding the full solution vector
    git_sha         text,                        -- code version
    config_hash     text,                        -- hash of the instance config
    solved_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON results.or_runs (model_name, scenario, solved_at DESC);
```

```python
import json, os
import psycopg

def log_solve(result: dict) -> int:
    """Persist one solve to results.or_runs. result keys mirror the columns.

    Connects via DATABASE_URL / PG* env (loaded by direnv). Fails fast — a
    silent skip would let an untracked sweep masquerade as tracked.
    """
    dsn = os.environ.get("DATABASE_URL")
    if not dsn and not os.environ.get("PGDATABASE"):
        raise RuntimeError(
            "No DATABASE_URL or PGDATABASE in env — cannot log the solve. "
            "Verify direnv loaded .envrc in this directory.")
    with psycopg.connect(dsn or "") as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO results.or_runs
                (model_name, scenario, solver, solver_params, objective_value,
                 best_bound, mip_gap, status, runtime_s, n_vars, n_constraints,
                 solution_ref, git_sha, config_hash)
            VALUES (%(model_name)s, %(scenario)s, %(solver)s, %(solver_params)s,
                    %(objective_value)s, %(best_bound)s, %(mip_gap)s, %(status)s,
                    %(runtime_s)s, %(n_vars)s, %(n_constraints)s,
                    %(solution_ref)s, %(git_sha)s, %(config_hash)s)
            RETURNING run_id
            """,
            {**result, "solver_params": json.dumps(result.get("solver_params", {}))},
        )
        return cur.fetchone()[0]
```

In the orchestrated pipeline, `log_solve` is called at the end of the `solve`
asset / rule; the `scenarios` partition value becomes `scenario`. `pipeline-check`
audits for this table's presence on or-* projects.

## Validation Checklist

- [ ] Every solve logged to `results.or_runs` (solver, params, objective, bound, gap, status, runtime)
- [ ] Model builds without errors
- [ ] Feasible solution found on test instance
- [ ] Objective value matches hand calculation or known bound
- [ ] Constraint violations = 0 (check numerically)
- [ ] Sensitivity analysis confirms expected binding constraints
- [ ] Solution time acceptable for intended use
- [ ] Code has type hints and docstrings
- [ ] Tests cover feasibility, infeasibility, and edge cases
