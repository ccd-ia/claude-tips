---
name: review
description: OR-focused code review for Python and org-mode. Use when reviewing OR model implementations, solver code, or org-mode computational notebooks. Triggers on "review this model", "check my formulation", "review OR code".
effort: medium
---

# Code Review

Operations Research focused code review for Python and org-mode implementations.

## Review Checklist

### Python Code Quality
- [ ] Type hints present and correct
- [ ] Docstrings follow Google style
- [ ] No bare `except` clauses
- [ ] F-strings preferred over `.format()`
- [ ] Dataclasses/Pydantic for structured data
- [ ] Meaningful variable names

### OR Implementation
- [ ] Model matches mathematical formulation
- [ ] Constraints correctly implemented
- [ ] Objective function matches specification
- [ ] Index sets properly defined
- [ ] Parameters have correct units
- [ ] Edge cases handled (empty sets, zero values)

### Org-mode Documents
- [ ] Source blocks have `:session` for continuity
- [ ] Named blocks for noweb references
- [ ] Tangle paths correctly specified
- [ ] Export settings appropriate for target
- [ ] Math notation consistent with conventions

### Tests
- [ ] Edge cases covered
- [ ] Constraint violations tested
- [ ] Feasibility/infeasibility handled
- [ ] Performance benchmarks if relevant

## Output Format

```
## Code Review: [File/Component]

### Summary
[Pass/Fail with key issues]

### Issues Found

#### Critical
- [Issue]: [Location] - [Why it matters]

#### Major
- ...

#### Minor
- ...

### Style Notes
- [Non-blocking suggestions]

### Verification
- Mathematical formulation alignment: [Yes/No + notes]
- Test coverage: [Assessment]
- Documentation: [Assessment]

### Recommendation
[Approve / Request changes / Needs discussion]
```

## Principles

1. **Fresh eyes**: Review without implementation context bias
2. **Mathematical rigor**: Verify model matches spec exactly
3. **Constructive**: Explain why issues matter, suggest fixes
4. **Prioritize**: Distinguish critical from stylistic issues
