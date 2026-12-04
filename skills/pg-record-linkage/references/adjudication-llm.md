# Adjudication — machines in the review band

The review band is where the score is genuinely uncertain: too many pairs for a
human, too consequential to auto-merge or discard. Adjudication is how you shrink
it without lying about certainty.

## Three sources, in order of evidential strength

1. **Graph-embedding corroboration.** Evidence independent of the name (shared
   kin, colleagues, employer neighbourhood). Strongest, but low coverage — 422
   pairs on one corpus, and *zero* for entity types with no relationship edges
   (initiatives, boards, tags). Use it as a precision instrument, not the main
   adjudicator.
2. **A cheap LLM**, batched over the band.
3. **Abstention** — leave it for a human.

An adjudicator that never abstains is a guess wearing a confidence score.
Abstention must be a first-class verdict with its own queue, not a fallback that
quietly becomes "reject".

## The hard-won rule: a model may not revoke a deterministic gate

Measured on a PERSON pass of 44,230 pairs: Haiku emitted 21,317 `same` verdicts,
and **20,447 of them (95%) fell below the subset gate** — the model was
systematically reversing the rule that had eliminated blobs. Simulating the
components those links would force: 223 components of ≥10 records, the largest
332 deep hanging off "luis", one of 187 on "jose luis", and a single "miguel
angel" declared identical to 133 distinct people.

> The gate encodes a measurement. The model's opinion doesn't.

So: run every proposed merge back through the *same feature vector the gate reads
at cluster time* (`guard_allows(features)`), and **discard** refuted verdicts
rather than recording them — recording a `same` is applying it one rebuild later
(see `decision-journal.md`).

The conclusion is not "the model is bad". It is that a model's fluent, plausible
judgement about two names cannot outrank a rule derived from measuring what
happens to the graph.

## Expect the value to be in the vetoes

That same pass produced **9,387 `different` verdicts**, and they were pure
profit:

- A veto only separates, so it cannot blob anything — its worst case is a missed
  merge, the cheap error.
- It permanently removes the pair from every future run's review queue.

Budget an LLM pass on the expectation that its *rejections* are the deliverable
and its merges are a proposal subject to the gate.

## Prompt shape follows what the pair *is*

One generic "are these the same?" prompt underperforms because the decisive
evidence differs by entity type:

- **Two people** — surnames must agree in *content and order*; a different
  maternal surname is decisive; a missing one is not. Give the model the
  organizational and kin context, not just the strings.
- **Two organizations** — legal-form suffixes and generic institutional words
  ("Consejo del Campus") are noise; a place name or a distinguishing proper noun
  ("Zacatecas") is the identity. State which is which in the prompt.
- **Two tags/concepts** — near-synonyms are the trap: "becas mujeres" vs "becas
  mujeres STEM" are different programs. Bias toward `different`.

Ask for a verdict *and* the reason, store both. The reason is what a human reads
when auditing, and it is how you notice the model is using the wrong criterion.

## Practical setup

- **Model tier**: a small fast model (Haiku) is right — this is bulk triage of
  pairs a cheap gate already bounded, not deep reasoning. Spending Opus tokens
  per pair buys little when the gate has the final word anyway.
- **Cache by the natural key**, so a rebuild doesn't re-pay for the same question
  — this is another payoff of the name-keyed journal.
- **Batch**, and record model id and prompt version alongside each verdict:
  when the model changes, you need to know which verdicts came from which.
- **Sub-band routing** works: strict prompt in the low band, softer in the high
  band, where sampled precision says the prior differs (e.g. 71% precision in
  [0.90,0.92) vs ~100% in [0.92,0.95)).

## What to measure afterwards

Before trusting any adjudication pass, report:

| Metric | Why |
|---|---|
| verdicts by type (same / different / abstain) | an abstention rate near zero means the model isn't calibrated |
| % of `same` verdicts refuted by the gate | the 95% number above; a high value means the model is fighting the rules |
| largest simulated cluster if all `same` applied | catches blob reconstruction *before* it is applied |
| conserved quantity after application | invariant 1, always |
| sampled precision on ~30 of its verdicts per side | the only direct read on correctness |

That last one deserves honesty in the write-up: on the corpus these numbers come
from, ~30 verdicts per side were manually checked out of 12,095. The gates
measure structural consistency and money conservation — *not* identity. Say so
rather than implying the whole journal is validated.
