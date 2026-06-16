---
name: or-implement
description: Implement a mathematical formulation in Python with HiGHS or Pyomo. Use when (1) translating a math model into solver code, (2) choosing between exact and heuristic methods, (3) building OR solution pipelines with data loading, solving, and analysis. Triggers on "implement", "code this model", "solve with Python", "HiGHS", "Pyomo", "heuristic".
effort: high
---

# OR Implementation

Take a mathematical formulation and implement it as a working Python solver pipeline.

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
7. **Add solution extraction and reporting** — objective value, variable values, solve stats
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

## Validation Checklist

- [ ] Model builds without errors
- [ ] Feasible solution found on test instance
- [ ] Objective value matches hand calculation or known bound
- [ ] Constraint violations = 0 (check numerically)
- [ ] Sensitivity analysis confirms expected binding constraints
- [ ] Solution time acceptable for intended use
- [ ] Code has type hints and docstrings
- [ ] Tests cover feasibility, infeasibility, and edge cases
