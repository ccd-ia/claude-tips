---
name: or-formalization
description: Convert problem descriptions into rigorous mathematical formulations. Use when (1) translating prose problem statements to optimization models, (2) formalizing objective functions and constraints, (3) creating MILP/LP/NLP specifications, (4) documenting mathematical models for OR courses or research. Triggers on phrases like "formalize", "model this", "write the optimization", "define the objective".
effort: high
---

# OR Formalization Workflow

## Pipeline Orchestration (downstream constraint)

This skill produces a mathematical formulation (not code). The downstream implementation skill (`or-implement`) will wrap the solver run, data preparation, and analysis inside **Dagster** (default) or **Snakemake**, with **dbt** handling any SQL data prep. Write the formulation with the pipeline in mind: parameter sources should map cleanly to dbt sources / marts, decision variables should map to typed output tables, and scenario variants should be parametrized so the same Dagster asset can run them all. Each named scenario and its tunable parameters become the `scenario` + `solver_params` captured at solve time in `results.or_runs` (see `or-implement` → Solve governance) — name your scenarios explicitly so the run log is legible. See `pipeline-check/references/orchestration-standard.md`.

## Output Structure

Produce formulations in this order:

1. **Problem Statement** - One paragraph, plain language
2. **Sets and Indices** - Define all sets with cardinality hints
3. **Parameters** - Include units, source, whether estimated/known
4. **Decision Variables** - Domain (binary, continuous, integer), bounds
5. **Objective Function** - State maximize/minimize, note political choice embedded
6. **Constraints** - Categorize: capacity, flow conservation, logical, policy
7. **Model Class** - LP/MILP/QP/NLP, expected complexity

## Notation Convention

```
Sets:        𝒩, 𝒜, 𝒯 (calligraphic uppercase)
Indices:     i ∈ 𝒩, (i,j) ∈ 𝒜, t ∈ 𝒯
Parameters:  cᵢⱼ (cost), τᵢⱼ (time), Capᵢ (capacity)
Variables:   xᵢⱼ (flow), yᵢ (binary location), zᵢⱼₜ (indexed)
```

## Org-mode Output Format

Output as org-mode with LaTeX blocks:

```org
* Problem: [Name]
** Sets and Indices
\begin{align*}
\mathcal{N} &= \text{set of nodes} \\
\mathcal{A} &= \text{set of arcs}
\end{align*}

** Decision Variables
#+NAME: variables
| Variable | Domain | Description |
|----------+--------+-------------|
| $x_{ij}$ | ℝ⁺ | flow on arc (i,j) |

** Objective
\begin{equation}
\min \sum_{(i,j) \in \mathcal{A}} c_{ij} x_{ij}
\end{equation}

*Political note*: This objective prioritizes cost minimization over [alternative].
```

## Critical Reminders

- Every objective function encodes a political choice—make it explicit
- Distinguish hard constraints (physics) from soft constraints (policy)
- Note when constraints reflect Western OR assumptions vs alternatives
- Reference `references/notation.md` for project-specific notation
- For network problems, see `references/network-patterns.md`
