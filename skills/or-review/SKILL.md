---
name: or-review
description: Review an operations-research implementation — Pyomo, HiGHS, OR-Tools, MILP/LP constraint formulations, solver code, and org-mode computational notebooks — by dispatching the `reviewer` agent for an independent pass. Use when the user says "review this model", "check my formulation", "review the OR code", "does this match the formalization", or after `or-implement` produces a model and before it is trusted. For any NON-OR review (Python, SQL, dbt, Dagster/Snakemake, shell, Scheme) use the built-in `code-review` command or the `code-reviewer` agent instead. Do NOT use to review a plan before code exists (that is `review-plan`) or to author the model (that is `or-implement`).
effort: medium
---

# OR model review

This skill is a dispatcher. The review checklist itself lives in
`agents/reviewer.md` and is **not** duplicated here.

## Why a dispatcher and not a checklist

The review criteria used to live in this file *and* in the `reviewer` agent, as
two byte-identical copies. Two copies of one list is one list that will drift,
and the drift shows up as neither an error nor a test failure — just a review
that quietly stops checking something. The agent's copy is the one that is kept
current, so this file points at it rather than restating it.

There is a second, sharper reason. The old checklist closed with *"Fresh eyes:
review without implementation context bias."* A skill loads into the **main
thread** — the same thread that just wrote the model, carrying every assumption
that produced it. It cannot supply fresh eyes by construction. A subagent runs
in its own context and can. Dispatching is not indirection here; it is the only
mechanism that delivers what the review claims to offer.

## How to run it

Dispatch the `reviewer` agent with the concrete target and, when one exists, the
formalization the model is supposed to implement:

```
Agent(subagent_type: "reviewer",
      prompt: "Review <file(s)>. The formalization is <path to
               optimization_model.org / or-formalization output>.
               Verify the implementation matches it: index sets, constraints,
               objective, parameter units, edge cases (empty sets, zero values).
               Report findings by severity with file:line for each.")
```

Give it the formalization path whenever one exists. Without it the agent can
only check that the code is *internally* coherent — it cannot check the thing
that actually matters, which is whether the code implements the model that was
agreed. `or-formalization` writes that document; if the project has none, say so
in the review rather than reviewing as if the code were its own specification.

The agent is read-only (`Bash, Read, Grep`; Write/Edit/NotebookEdit are
disallowed). It reports; it never fixes. Apply the fixes yourself afterwards, or
hand the findings back through `or-implement`.

## Related

| Need | Use |
|---|---|
| OR model review | this skill → `reviewer` agent |
| General code review (Python, SQL, dbt, pipelines, shell) | built-in `code-review`, or the `code-reviewer` agent |
| Review a **plan** before code exists | `review-plan` |
| Review a pull request | `review-pr` |
| Author or repair the model | `or-implement` |
| Write the formalization the review checks against | `or-formalization` |
