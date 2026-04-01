# Analysis Patterns for OR Solutions

## Sensitivity Analysis

### Shadow Prices (Dual Values)
Marginal value of relaxing a constraint by one unit.

```python
# HiGHS
h.solve()
duals = h.getDualValues()  # for constraints
reduced = h.getReducedCosts()  # for variables

# Pyomo
from pyomo.environ import value, Suffix
model.dual = Suffix(direction=Suffix.IMPORT)
solver.solve(model)
for c in model.constraints:
    print(f"{c}: {model.dual[c]}")
```

### Ranging
How much can objective coefficients or RHS values change before basis changes?

```python
# HiGHS
ranging = h.getRanging()
# Returns: cost_up, cost_dn, bound_up, bound_dn, value_up, value_dn
```

### Parametric Analysis
Solve for a range of parameter values to understand tradeoffs.

```python
results = []
for rhs_val in np.linspace(100, 1000, 20):
    h.changeRowBounds(constraint_idx, -np.inf, rhs_val)
    h.solve()
    results.append({"rhs": rhs_val, "obj": h.getObjectiveValue()})
```

## Duality

### Weak Duality
Primal feasible objective >= Dual feasible objective (for minimization).
Gap indicates solution quality for heuristics.

### Strong Duality
At optimality, primal = dual objective. Use to verify solver output.

### Economic Interpretation
- Dual variable = marginal cost of constraint
- Reduced cost = penalty for forcing non-basic variable into basis
- Complementary slackness: binding constraint <-> nonzero dual

## Multi-Objective Optimization

### Epsilon-Constraint Method
Optimize one objective, constrain others.

```python
def epsilon_constraint(model, f1, f2, eps_values):
    pareto = []
    for eps in eps_values:
        model.eps_constraint = Constraint(expr=f2 <= eps)
        model.obj = Objective(expr=f1, sense=minimize)
        solver.solve(model)
        pareto.append((value(f1), value(f2)))
        model.del_component(model.eps_constraint)
    return pareto
```

### Weighted Sum
Combine objectives with weights. Simple but misses non-convex Pareto points.

```python
model.obj = Objective(expr=w1*f1 + w2*f2, sense=minimize)
```

## Decomposition Methods

### Benders Decomposition
For problems with complicating variables. Split into master (integer) + subproblems (continuous).

### Lagrangian Relaxation
Relax complicating constraints into objective with multipliers. Provides bounds.

### Column Generation
For problems with exponentially many variables. Generate columns on demand.

## Computational Experiments

### Benchmarking Protocol
1. Define instance set (small, medium, large)
2. Set time limits per instance
3. Report: objective, gap, time, nodes explored
4. Use geometric mean for aggregate comparison
5. Performance profiles for solver comparison

### Reporting Metrics
| Metric | Definition |
|--------|-----------|
| Objective value | Best solution found |
| Optimality gap | (UB - LB) / UB |
| Solve time | Wall clock seconds |
| Nodes explored | B&B tree size |
| Root relaxation | LP bound at root |
