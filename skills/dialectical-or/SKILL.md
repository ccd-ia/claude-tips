---
name: dialectical-or
description: "Core framework for dialectical operations research — making the political content of technical systems design visible, analyzable, and actionable. Trigger this skill whenever the user works on systems-of-systems design, multi-stakeholder infrastructure, public policy optimization, institutional design for corridors/ports/logistics, or any project where competing objectives reflect structural interests rather than mere preferences. Also trigger when the user mentions objective functions, stakeholder tradeoffs, political choices in modeling, contradictions in system design, or asks about who benefits from a given formulation. This skill provides the philosophical grounding; it references five methodological sub-skills for specific analytical steps."
effort: high
---

# Dialectical Operations Research

## Core Thesis

**Objective functions encode political choices.** Every optimization model, simulation, or decision-support system distributes costs, benefits, control, and information in ways that serve some interests and subordinate others. The practitioner's obligation is to make this encoding transparent.

## The Three Problem Classes

When approaching any project, classify the work into three classes. This classification determines which tools apply and where human judgment is irreplaceable.

### Class 1: Well-Defined Problems
The formulation is stable, the search space is known, data is available. Examples: container yard optimization, dwell time prediction, route scheduling, customs classification. **Software and AI are superior to human judgment here.** Apply standard OR, ML, and agentic coding without reservation. Use PostgreSQL-first data engineering, type-hinted Python, and the full computational toolkit.

### Class 2: Contested-but-Enumerable Problems
The formulation is disputed, but the *space of possible formulations* can be listed. Multiple stakeholders have structurally different objectives that cannot be collapsed into one. Examples: corridor investment allocation (throughput vs. employment vs. sovereignty vs. environment), governance design (centralization vs. autonomy), operational policy (security vs. efficiency). **Compute the solution space under each formulation and present the tradeoffs.** Use multi-objective optimization, Pareto analysis, parametric sensitivity, and scenario simulation. The computation is tractable; the *choice* among solutions is political and must be made by human actors.

### Class 3: Ontologically Open Problems
The *categories themselves* are in question. What counts as "development"? What should be measured? Whose knowledge is legitimate? Examples: defining PODEBI success metrics, determining whether a corridor is a logistics route or a development engine, choosing between market and administrative allocation. **No algorithm can resolve these.** They require theorization, deliberation, and political negotiation. The practitioner's role is to surface the question, not to answer it computationally.

## Structural vs. Contingent Contradictions

When a system exhibits conflict, crisis, or deadlock, classify the contradiction:

- **Contingent contradiction:** Resolvable by changing parameters, improving information, or adding coordination mechanisms *without* changing structural relations between actors. Example: PODEBI competing with each other for firms — fixable by adding a coordination protocol (S2 function).
- **Structural contradiction:** Persists across all parameter settings as long as the institutional arrangements (who controls what, whose objectives dominate) remain fixed. Example: throughput vs. development when the rail dispatcher structurally prioritizes port operators over PODEBI. Resolution requires *political transformation* — changing power relations, institutional structures, or resource distribution.

Always make this classification explicit in deliverables. Contingent contradictions justify technical interventions. Structural contradictions require political action — and presenting them as technical problems is dishonest.

## The Permanent Variety Gap

Beer's First Principle (from Ashby's Law): the variety of a complex environment always exceeds the variety of any model or controller. **The gap between model and reality is structural, not temporary.** No amount of computational sophistication closes it. Design practice must:

1. Treat model incompleteness as a permanent condition, not a bug
2. Build institutions and processes that compensate for what no formalism captures
3. Distribute modeling capacity (variety amplification) rather than concentrating it
4. Preserve operational autonomy at the lowest viable level of recursion
5. Design for adaptation, not optimality — seeds that evolve, not finished artifacts

## The Five Methodological Frameworks

Each addresses different dialectical dimensions. Read the relevant sub-skill when the analytical context demands it:

| Framework | Sub-skill | When to use |
|---|---|---|
| Multi-objective optimization as class analysis | `dialectical-or/pareto-political-mapping/SKILL.md` | Quantifying tradeoffs between competing stakeholder interests |
| Bifurcation analysis as crisis mapping | `dialectical-or/bifurcation-analysis/SKILL.md` | Identifying qualitative transitions, regime boundaries, fragility |
| VSM as institutional design | `dialectical-or/vsm-institutional/SKILL.md` | Diagnosing governance pathologies, designing regulatory architecture |
| Categorical co-design as political composition | `dialectical-or/categorical-codesign/SKILL.md` | Formalizing compositional architecture, interface compatibility |
| Simulation as dialectical laboratory | `dialectical-or/dialectical-simulation/SKILL.md` | Exploring emergent dynamics, classifying contradictions empirically |

The frameworks compose in sequence: categorical co-design provides architecture → VSM provides regulatory structure → multi-objective optimization quantifies tradeoffs → bifurcation analysis identifies regime boundaries → simulation integrates everything dynamically.

## Deliverable Standards

Every deliverable from a dialectical-OR project must include:

1. **Explicit objective function audit:** Whose interests does each objective represent? What was excluded?
2. **Constraint-vs-objective audit:** Which requirements are treated as inviolable constraints? Whose interests do those constraints protect? What changes if you swap constraints and objectives?
3. **Contradiction classification:** Which observed conflicts are structural vs. contingent?
4. **Variety analysis:** Where is information being filtered (attenuated) and whose information gets lost? Where is regulatory capacity being amplified and whose preferences get enacted?
5. **Model incompleteness statement:** What does this model *not* capture, and what institutional mechanisms compensate?

## Background References

The philosophical grounding for this skill is documented in:
- `references/formalization-limits.md` — Why formal systems cannot capture self-transcendence (Gödel, Rosen, Ilyenkov, Luhmann, Spencer-Brown, Maturana/Varela, Barad)
- `references/seven-traditions.md` — Convergence across Marxist dialectics, category theory, autopoiesis, enactivism, second-order cybernetics, computational irreducibility, and agential realism

These are for the practitioner's intellectual context — they do not need to be loaded into agent context during execution.
