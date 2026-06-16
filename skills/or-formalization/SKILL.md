---
name: or-formalization
description: Convert problem descriptions into rigorous mathematical formulations. Use when (1) translating prose problem statements to optimization models, (2) formalizing objective functions and constraints, (3) creating MILP/LP/NLP specifications, (4) documenting mathematical models for OR courses or research. Triggers on phrases like "formalize", "model this", "write the optimization", "define the objective".
effort: high
---

# OR Formalization Workflow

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
