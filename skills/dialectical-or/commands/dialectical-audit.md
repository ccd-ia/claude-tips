# Dialectical Audit

Run this at the start of any new project with public policy implications. It produces the dialectical-OR section of the project CLAUDE.md.

## Audit Protocol

Walk through the following questions with the user. For each, document the answer concisely in the output.

### 1. Stakeholder Map

Identify every stakeholder class that has a material interest in the system. For each:
- What is their objective (what do they materially gain)?
- What is their structural position (control over resources, information, decisions)?
- What is their fallback (what happens if they exit the system)?
- Are they present in the project scope or absent? If absent, name them explicitly.

### 2. Problem Classification

For each analytical task in the project, classify it:

**Class 1 (Well-defined):** Formulation stable, search space known, data available. → Apply standard OR/ML. No special dialectical treatment needed.

**Class 2 (Contested-but-enumerable):** Multiple legitimate formulations exist reflecting different stakeholder interests. → Apply multi-objective optimization, Pareto analysis, constraint-vs-objective audit. Compute tradeoffs; do not choose among them computationally.

**Class 3 (Ontologically open):** The categories themselves are in question. → Flag for human deliberation. Do not formalize prematurely. Document what is being assumed and what alternatives exist.

### 3. Contradiction Inventory

List every known or suspected conflict between stakeholder interests. For each:
- Is it likely structural (inherent in the institutional arrangement) or contingent (resolvable by better coordination)?
- What evidence would distinguish these?
- Which frameworks should investigate it? (Pareto mapping for quantification, bifurcation analysis for regime boundaries, VSM for institutional diagnosis, simulation for dynamic exploration)

### 4. Model Incompleteness Statement

Draft a preliminary statement of what the project's models will NOT capture:
- Which stakeholders are absent from the formalization?
- Which dynamics are excluded (long-term ecological, cultural, intergenerational)?
- What institutional mechanisms compensate for these exclusions?
- Who should be consulted to supply what the model cannot?

### 5. Framework Selection

Based on the above, specify which of the five methodological frameworks apply:

- [ ] Pareto political mapping — needed if Class 2 problems are present
- [ ] Bifurcation analysis — needed if threshold effects or regime transitions are expected
- [ ] VSM institutional analysis — needed if governance design or institutional pathology is in scope
- [ ] Categorical co-design — needed if compositional architecture is being designed or evaluated
- [ ] Dialectical simulation — needed if emergent dynamics from conflicting agents must be explored

### Output Format

Generate a `## Dialectical-OR Context` section for the project CLAUDE.md containing:

```markdown
## Dialectical-OR Context

### Stakeholder Classes
[concise table: class | objective | structural position | present/absent]

### Problem Classification
[list of project tasks with Class 1/2/3 designation]

### Known Contradictions
[list with structural/contingent preliminary classification]

### Model Incompleteness
[what's excluded, who compensates]

### Active Frameworks
[which sub-skills apply, with brief rationale]
```

This section ensures the dialectical-OR perspective is active throughout the project without requiring the full skill to be loaded on every interaction.
