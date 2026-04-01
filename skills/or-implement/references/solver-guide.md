# Solver Selection Guide

## Solver Comparison

| Solver | License | Best For | Python API | Speed (LP) | Speed (MIP) |
|--------|---------|----------|------------|------------|-------------|
| HiGHS | MIT | General LP/MIP | `highspy` | Fast | Good |
| Gurobi | Commercial | Large MIP | `gurobipy` | Very fast | Best |
| OR-Tools | Apache 2.0 | CP, routing (VRP) | `ortools` | Good | Good |
| Pyomo | BSD | Complex models | `pyomo` | Depends on solver | Depends |
| PuLP | BSD | Quick prototyping | `pulp` | Good (CBC) | OK (CBC) |
| SCIP | Apache 2.0 | Research, MINLP | `pyscipopt` | Good | Good |

## When to Use Each

### HiGHS (Default Choice)
- Open-source, actively maintained
- Fast for LP and competitive for MIP
- Native Python API via `highspy` (no external solver install)
- Good for: supply chain, scheduling, assignment, network flow

### Gurobi
- Commercial (free academic license)
- Best-in-class for large MIP instances
- Excellent presolve, cutting planes, heuristics
- Good for: large-scale production models, time-critical applications

### Pyomo
- Algebraic modeling language (solver-agnostic)
- Write model once, solve with any supported solver
- Best for: complex formulations, research, multi-solver comparison
- Overhead: slower model construction than direct API

### OR-Tools
- Google's operations research suite
- Best for: constraint programming, vehicle routing (VRP), scheduling
- CP-SAT solver excellent for combinatorial problems
- Routing library handles VRP variants out of the box

### PuLP
- Simplest API for LP/MIP
- Uses CBC solver by default (bundled)
- Good for: teaching, prototyping, small models
- Limited: no callback support, slower for large models

## Decision Matrix

| Problem Type | Recommended | Alternative |
|-------------|-------------|-------------|
| LP (any size) | HiGHS | Gurobi |
| MIP (< 10K vars) | HiGHS | PuLP |
| MIP (> 10K vars) | Gurobi | HiGHS |
| MILP with complex logic | Pyomo + HiGHS | Pyomo + Gurobi |
| Vehicle routing | OR-Tools | Custom heuristic |
| Job shop scheduling | OR-Tools CP-SAT | Custom heuristic |
| Constraint satisfaction | OR-Tools CP-SAT | -- |
| Nonlinear (NLP) | Pyomo + Ipopt | SCIP |
| Stochastic programming | Pyomo + PySP | Custom decomposition |
| Very large / NP-hard | Heuristic | Decomposition + solver |
