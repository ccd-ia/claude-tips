---
name: tdd
description: >
  Test-driven development with red-green-refactor loop. Use when user wants
  to build features or fix bugs using TDD, mentions "red-green-refactor",
  wants integration tests, test-first development, or "write tests first".
  Do NOT use for writing tests after implementation (just write tests
  normally), for load/performance testing, or for visual QA (use
  ui-review/pdf-review).
effort: medium
---

# Test-Driven Development

## Philosophy

**Core principle**: Tests should verify behavior through public interfaces, not implementation details. Code can change entirely; tests shouldn't.

**Good tests** are integration-style: they exercise real code paths through public APIs. They describe _what_ the system does, not _how_ it does it. A good test reads like a specification - "user can checkout with valid cart" tells you exactly what capability exists. These tests survive refactors because they don't care about internal structure.

**Bad tests** are coupled to implementation. They mock internal collaborators, test private methods, or verify through external means (like querying a database directly instead of using the interface). The warning sign: your test breaks when you refactor, but behavior hasn't changed. If you rename an internal function and tests fail, those tests were testing implementation, not behavior.

See [tests.md](tests.md) for examples and [mocking.md](mocking.md) for mocking guidelines.

## The Iron Law

No production code without a failing test that demands it. Write the test,
watch it fail _for the right reason_, then write the minimum code to make it
pass. This isn't ceremony: the failure you observe is the proof that the test
can actually detect the absence of the behavior. A test you never saw fail
might be asserting nothing — it could pass against an empty implementation and
you'd never know.

The corollary is uncomfortable but freeing: **code written ahead of a failing
test is code written against imagined requirements.** If you've already written
some, the cleanest move is usually to delete it and let a test pull it back in,
line by line. You lose nothing real — if the code was right, a test re-creates
it in minutes; if it was wrong, you just found out cheaply.

## File Reference

| File | Purpose | When to Read |
|---|---|---|
| `tests.md` | Good vs bad test examples | Always — sets the standard |
| `mocking.md` | When and how to mock | When tests need external dependencies |
| `deep-modules.md` | Deep module design patterns | Step 1 (Planning) — interface design |
| `interface-design.md` | Designing for testability | Step 1 (Planning) — API surface decisions |
| `refactoring.md` | Refactoring candidates and patterns | Step 4 (Refactor phase) |

## Anti-Pattern: Horizontal Slices

**DO NOT write all tests first, then all implementation.** This is "horizontal slicing" - treating RED as "write all tests" and GREEN as "write all code."

This produces **crap tests**:

- Tests written in bulk test _imagined_ behavior, not _actual_ behavior
- You end up testing the _shape_ of things (data structures, function signatures) rather than user-facing behavior
- Tests become insensitive to real changes - they pass when behavior breaks, fail when behavior is fine
- You outrun your headlights, committing to test structure before understanding the implementation

**Correct approach**: Vertical slices via tracer bullets. One test → one implementation → repeat. Each test responds to what you learned from the previous cycle. Because you just wrote the code, you know exactly what behavior matters and how to verify it.

```
WRONG (horizontal):
  RED:   test1, test2, test3, test4, test5
  GREEN: impl1, impl2, impl3, impl4, impl5

RIGHT (vertical):
  RED→GREEN: test1→impl1
  RED→GREEN: test2→impl2
  RED→GREEN: test3→impl3
  ...
```

## Workflow

### 0. Framework Detection

Before starting TDD, detect the project's test infrastructure:

- [ ] Check for test runner config: `jest.config.*`, `vitest.config.*`, `pytest.ini`, `pyproject.toml`, `Cargo.toml`, `go.mod`
- [ ] Find existing tests: `*_test.*`, `*.test.*`, `test_*.*`, `*_spec.*` files
- [ ] Identify assertion style from existing tests
- [ ] Check for test utilities: factories, fixtures, helpers
- [ ] Match discovered conventions for all new tests

If no test infrastructure exists, ask the user which framework to set up.

### 1. Planning

Before writing any code:

- [ ] Confirm with user what interface changes are needed
- [ ] Confirm with user which behaviors to test (prioritize)
- [ ] Identify opportunities for [deep modules](deep-modules.md) (small interface, deep implementation)
- [ ] Design interfaces for [testability](interface-design.md)
- [ ] List the behaviors to test (not implementation steps)
- [ ] Get user approval on the plan

Ask: "What should the public interface look like? Which behaviors are most important to test?"

**You can't test everything.** Confirm with the user exactly which behaviors matter most. Focus testing effort on critical paths and complex logic, not every possible edge case.

### 2. Tracer Bullet

Write ONE test that confirms ONE thing about the system:

```
RED:   Write test for first behavior → test fails
GREEN: Write minimal code to pass → test passes
```

This is your tracer bullet - proves the path works end-to-end.

### 3. Incremental Loop

For each remaining behavior:

```
RED:   Write next test → fails
GREEN: Minimal code to pass → passes
```

Rules:

- One test at a time
- Only enough code to pass current test
- Don't anticipate future tests
- Keep tests focused on observable behavior

### 4. Refactor

After all tests pass, look for [refactor candidates](refactoring.md):

- [ ] Extract duplication
- [ ] Deepen modules (move complexity behind simple interfaces)
- [ ] Apply SOLID principles where natural
- [ ] Consider what new code reveals about existing code
- [ ] Run tests after each refactor step

**Never refactor while RED.** Get to GREEN first.

## Test Structure & Naming

Within each test, keep the three phases visually separate (**Arrange-Act-Assert**):

```python
def test_<behavior>():
    # Arrange — set up inputs and state
    cart = Cart(items=[item("book", 10)])
    # Act — exercise ONE behavior through the public interface
    total = cart.checkout()
    # Assert — verify the observable outcome
    assert total == 10
```

**Naming convention**: `should_<expected>_when_<condition>` (or the
framework-idiomatic equivalent — `test_<unit>_<expected>_<condition>` for
pytest). The name is a one-line spec: `should_reject_checkout_when_cart_empty`.
A reader should know the behavior without reading the body.

- One logical assertion target per test (multiple `assert`s are fine if they
  describe the *same* outcome).
- No shared mutable state between tests — each test arranges its own world.

## Checklist Per Cycle

```
[ ] Test describes behavior, not implementation
[ ] Test uses public interface only
[ ] Test would survive internal refactor
[ ] Code is minimal for this test
[ ] No speculative features added
```

## Integration with Other Skills

- **With `write-a-prd`/`prd`**: TDD implements the user stories from a PRD. Each user story maps to one or more TDD cycles.
- **With `prd-to-issues`**: Each vertical slice issue maps to a TDD tracer bullet sequence.

## Critical Reminders

1. **One test at a time** — never write multiple failing tests. Vertical slices, not horizontal.
2. **Behavior, not implementation** — if renaming an internal function breaks a test, that test is wrong.
3. **Read companion files** — load `tests.md` and `mocking.md` before writing any test code.
4. **Framework detection first** — always check existing test infrastructure before creating new patterns.
5. **Get user approval on plan** — confirm which behaviors to test before writing any code.

## Common rationalizations

| Excuse | Reality |
|---|---|
| This is too simple to need a test | Simple code still breaks under future edits, and a test for simple code is trivially fast to write. The cost you're avoiding is seconds. |
| I'll add the tests after it works | After-the-fact tests pass by construction — they encode what you built, not what was required, and you never saw them fail, so you don't know they can. |
| I already know the code works | You know it ran once, on your input. The test is what keeps it working across every change anyone makes later. |
| Writing the test first slows me down | Guess-and-check on untested code is slower. The failing test points straight at the next piece of work to do. |
| The interface will change, so a test now is wasted | Behavior-level tests survive interface churn. If a rename breaks your test, the test was at the wrong level — fix its level, don't skip it. |
| I'll write all the tests first, then implement | That's horizontal slicing — bulk tests assert _imagined_ behavior. One test → one implementation, responding to what each cycle teaches you. |

---

The **Iron Law** framing and **Common rationalizations** table above are
adapted from [obra/superpowers](https://github.com/obra/superpowers)
(`skills/test-driven-development/`, MIT © 2025 Jesse Vincent). The rest of
this skill — the vertical-slice / tracer-bullet workflow, deep-module
references, and house test-structure conventions — is original to this
library.
