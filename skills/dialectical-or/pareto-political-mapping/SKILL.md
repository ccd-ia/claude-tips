---
name: pareto-political-mapping
description: "Multi-objective optimization as explicit class analysis. Use when the user is doing multi-objective optimization, stakeholder tradeoff analysis, Pareto frontier computation, shadow price interpretation, or any task where competing objectives reflect different stakeholder classes. Also trigger when the user asks about tradeoffs between throughput and employment, efficiency and equity, security and speed, or any other pair of objectives that represent structurally different interests. Covers pymoo workflows, epsilon-constraint methods, constraint-vs-objective auditing, and political mapping of Pareto frontiers."
effort: high
---

# Multi-Objective Optimization as Political Mapping

## When This Applies

You are building an optimization model where multiple stakeholders have structurally different interests that cannot legitimately be collapsed into a single objective function. The goal is not to find "the" optimum but to map the space of politically possible configurations and make the tradeoffs visible.

## The Four-Step Protocol

### Step 1: Stakeholder Objective Identification

For each stakeholder class in the system, define a scalar objective function representing their material interest.

**Critical discipline:** Do not aggregate prematurely. The temptation to create a "social welfare function" (weighted sum of individual objectives) is itself a political act — it declares a weighting scheme that favors some interests over others. Keep objectives separate until the Pareto analysis forces the tradeoffs into the open.

**Guiding questions for each stakeholder:**
- What do they materially gain from the system? (Revenue, employment, control, safety, environmental quality)
- What variables enter their objective and in what functional form?
- What information do they have access to? (Asymmetric information is a source of structural power)
- What is their fallback position if they exit the system? (BATNA determines negotiating leverage)

**Common objective archetypes for infrastructure SoS:**
- Capital: maximize throughput, minimize unit cost, maximize return on investment
- Labor: maximize employment × wage product, minimize injury/incident rate, maximize schedule predictability
- Community: maximize local value capture (% of revenue retained locally), minimize environmental externalities
- State/military: maximize strategic control coverage, minimize dependency on external actors
- Regulatory: maximize compliance coverage subject to processing speed constraints

### Step 2: Pareto Frontier Computation

**Tooling (Python, PostgreSQL-first):**

```python
# pymoo for multi-objective evolutionary algorithms
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.core.problem import Problem
from pymoo.optimize import minimize

# For 2-3 objectives: NSGA-II is standard
# For 4+ objectives: use NSGA-III or MOEA/D
# For expensive evaluations (simulation-coupled): use surrogate-assisted methods
```

**Epsilon-constraint method** (preferred when objectives are well-understood and the feasible space is convex or nearly so):
1. Select one objective as primary
2. Constrain all others to parametric bounds: f_i(x) ≤ ε_i
3. Solve the single-objective problem for each ε vector
4. The set of solutions traces the Pareto frontier

**Weighted-sum parametric sweep** (fast but misses non-convex regions):
1. Define weights w_i ≥ 0, Σw_i = 1
2. Solve: maximize Σ w_i f_i(x) for a grid of weight vectors
3. Each solution is Pareto-optimal (if the frontier is convex)
4. **Document that the weights are political parameters, not technical ones**

**Visualization for high-dimensional frontiers:**
- 2 objectives: standard Pareto curve
- 3 objectives: 3D surface or parallel coordinate plot
- 4+ objectives: parallel coordinate plots, pairwise tradeoff slices, radar charts
- Always label axes with stakeholder names, not just variable names

### Step 3: Constraint Sensitivity Analysis

For every constraint in the formulation, compute and interpret the shadow price (dual variable).

**The political interpretation of shadow prices:**
- Shadow price of a minimum-throughput constraint = how much employment you sacrifice per additional TEU
- Shadow price of a safety constraint = how much throughput you sacrifice per unit of safety improvement
- Shadow price of a budget constraint = how much additional objective value one more dollar of investment buys

**The constraint-vs-objective audit:**

This is the most politically consequential step. For each requirement in the model:

| Requirement | Currently encoded as | Alternative encoding | Who benefits from current encoding? |
|---|---|---|---|
| Minimum throughput | Hard constraint | Objective to maximize | Port operator (their floor is guaranteed) |
| PODEBI employment | Soft objective | Hard constraint with minimum | Communities (their floor would be guaranteed) |
| Security coverage | Hard constraint | Objective with diminishing returns | SEMAR (their requirement is non-negotiable) |
| Environmental limits | Soft constraint (penalty) | Hard constraint (absolute limit) | Communities gain if hardened; capital gains if softened |

**Systematically vary which requirements are constraints vs. objectives** and show how the Pareto frontier reshapes. This reveals the hidden political choices in the standard formulation.

### Step 4: Political Mapping

Overlay the Pareto frontier with institutional information:

1. **Status quo mapping:** Where does the current system operate relative to the frontier? If it's Pareto-dominated (interior point), there exist improvements that benefit everyone. If it's on the frontier, any improvement for one stakeholder necessarily costs another.

2. **Transfer analysis:** For points on the frontier that improve aggregate welfare but harm specific stakeholders, identify what compensating transfers (subsidies, guarantees, employment programs) would be needed to make the move politically feasible.

3. **Governance requirements:** For each region of the frontier, identify what institutional arrangements are needed to sustain that operating point. A high-throughput/low-employment point requires different governance than a balanced point.

4. **Coalition mapping:** Which points are supportable by which coalitions of stakeholders? Where do natural alliances form (e.g., SEMAR + communities against pure throughput maximization)?

## Output Format

Every Pareto analysis deliverable includes:

1. Table of stakeholder objectives with functional forms
2. Pareto frontier visualization (appropriate to dimensionality)
3. Shadow price table with political interpretations
4. Constraint-vs-objective audit table
5. At least one alternative formulation showing how the frontier changes when constraint/objective assignments are swapped
6. Model incompleteness statement: what interests, externalities, or dynamics are NOT captured

## Common Pitfalls

- **Premature aggregation:** Collapsing objectives into a weighted sum before stakeholders see the tradeoffs. The weights *are* the political decision — presenting a pre-weighted result conceals it.
- **Naturalizing constraints:** Treating some stakeholder requirements as "obviously" constraints rather than recognizing the political choice involved.
- **Ignoring absent stakeholders:** The environment, future generations, and unorganized communities don't have a seat at the table but have legitimate interests. Name them explicitly as absent objectives.
- **Confusing Pareto optimality with justice:** A Pareto-optimal point where capital captures 99% of the value and labor gets 1% is still Pareto-optimal. Optimality is a technical property, not a moral one.
