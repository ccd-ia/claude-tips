# Scoring and gates

Scoring turns a candidate pair into a number. Gates are deterministic rules that
can *forbid* an auto-merge no matter what that number says. Keep them separate:
**the score is evidence, the gate is policy**, and they fail in different ways.

## The feature vector, per entity shape

People and things need different features, because what predicts identity
differs.

**PERSON** — `S = 0.45·token_set_ratio + 0.35·monge_elkan + 0.20·is_subset`

- `token_set_ratio` — order- and duplication-insensitive overlap.
- `monge_elkan` — token-level Jaro-Winkler; each token of A matched to its best
  partner in B. Handles per-token typos that whole-string metrics smear.
- `is_subset` — containment, as an explicit feature rather than an accident of
  the string metric.

Carried alongside, as gate inputs rather than score terms: whole-string
Jaro-Winkler, `same_set_diff_order`, `min_tokens`, `surname_corroboration`,
`max_shared_surname_idf`, `denoised_equal`. Carry `max_shared_idf` (highest IDF
over *any* shared token) too, but as a **diagnostic only** — never as a gate
input. Why is the subject of the anchor section below, and it is the single
most expensive mistake in this document's history.

**ORGANIZATION / THING** — `S = 0.55·monge_elkan + 0.30·token_sort_ratio + 0.15·exact_token_ratio`

Strip institutional boilerplate *before* computing these. Without it "Gobierno
del Estado de Durango" and "Gobierno del Estado de Sinaloa" look near-identical —
the shared boilerplate is doing the scoring and the one token that carries the
identity is outvoted. Same mechanism as legal-form suffixes on companies.

## Soft TF-IDF as a penalty multiplier

The single most effective anti-blob mechanism after the clusterer:

```
final = base_score × min(1, soft_tfidf + α)          α ≈ 0.20

soft_tfidf(A,B) = Σ_shared idf(t)² / (‖A‖·‖B‖)       with TF = 1
```

The point: **a pair merges only if it shares information, not merely tokens.**
Two names sharing only "josé luis" score near 0 and get crushed; two sharing a
rare surname ("rovelo", "unanue") score near 1 and pass through untouched.

- `α` floors the multiplier so a rare-word typo doesn't zero out a real match.
  It is the tuning knob: higher → blobs persist, lower → legitimate merges break.
  Tune it against a shadow diff (see `validation.md`), not by intuition.
- Out-of-vocabulary tokens get `default_idf = ln N` — the rarest possible value —
  so an unseen token is treated as maximally informative rather than ignored.
- Because accents are already normalized upstream, exact-token matching subsumes
  the typo-forgiveness that Soft-TF-IDF classically uses Jaro-Winkler token
  matching for. Escalate to JW token matching only if a shadow diff shows
  residual character-level misses — it is much more expensive.
- **The multiplier compresses the score distribution**, so any bands calibrated
  before it must be re-derived after it. This is the general rule below.

## The guard: what may auto-merge

The gate reads the same feature vector the score came from, and answers one
question — *may a merge fire for this pair?*

```
same_set_diff_order            → NO      (surname-order collision → review)
not is_subset                  → YES     (unrestricted)
thing type                     → does the longer name name exactly ONE entity?
otherwise (person subset)      → max_shared_surname_idf ≥ subset_min_idf
                                 AND min_tokens ≥ 2
                                 AND surname_corroboration
```

`denoised_equal` short-circuits to YES before any of this: if the two names are
equal *after* the token denylist is applied, they are the same string wearing
different noise, and no gate should be asked about them.

Three things worth understanding rather than copying:

**Surname order is identity.** "Eugenio Sada Garza" and "Eugenio Garza Sada" are
different people; every order-invariant metric scores them 1.0. The gate refuses
the auto-merge and routes to review — not to rejection, since sources do
transpose surnames by error. Only a human or a second identifier settles it.

**A subset needs a distinctive anchor — and the anchor must be a surname.**
"María Garza" ⊂ "María Garza Sada" is *sometimes* the same person. The shared
part must contain something genuinely rare, or a common given name becomes a
**hub** that chains unrelated people together. Real IDF values that set the cut
at 7.0: garcía/martínez/lópez ≈ 4 (excluded), valdés 5.85, sada 6.26, rarer
surnames above (admitted).

Every value in that list is a *surname*, and that is the whole point. The
obvious implementation — `max_shared_idf`, the highest IDF over any shared
token — reads as if it says the same thing and does not. Given names have an
IDF distribution too, and its tail is long: `yesenia` 7.25, `adán` 7.50. Either
one clears a cut of 7.0 **alone**, with no surname agreement whatsoever, and
the gate opens on nothing but an unusual first name. That is a hub of the exact
kind the cut was introduced to prevent, now admitted by the mechanism meant to
prevent it.

This is not hypothetical. It shipped: a PERSON master served in production with
**175 records belonging to dozens of distinct people**, 32 clusters of size ≥20.
Anchoring on `max_shared_surname_idf` instead — the highest IDF among shared
tokens *that are surnames* — took the same corpus to 13 max and zero clusters
≥20. The threshold never moved. `subset_min_idf` stayed at 7.0 the whole time.

Read that last sentence before you reach for the threshold. The defect was
**what the signal measured, not where the cut sat**, and a threshold sweep
cannot find a defect of that shape — every value in the sweep is wrong in the
same way, so the table looks smooth and well-behaved while the gate admits hubs
at every row. When a sweep looks clean but the output still blobs, suspect the
signal's *domain*, not its cut.

**Denoising is not just a blocking concern.** The mirror-image failure is a
false *separation*: `'luis alberto garcia person'` vs the same name cleaned
scored 0.98 and was refused, because the noise token survived into the compared
string. Compute `denoised_equal` from the shared token denylist and let it
short-circuit the gate.

**Ask the real question when you can.** For things, the IDF cut and the surname
test are both *proxies* for "is the shared part the identity, or just
vocabulary?" When that question can be answered directly — does the longer name
name exactly one entity? — answer it and skip the proxies. Note the trap this
avoids: `surname_corroboration` is hard-coded false for every non-person type,
so leaving it in the path would reject every thing-subset forever, silently.

The guard runs at **cluster time, not match time**, so tuning `subset_min_idf`
costs a two-minute re-cluster instead of a full re-score. That is the difference
between running a threshold sweep and merely intending to.

**Verify the guard is switched on at every consumer.** A gate defaulting to
`0.0` is a gate that is off, and it will read as configured to anyone skimming
the config. In the incident above the guard was correct in the matcher and
disabled by default in the downstream graph load, which then pulled in exactly
the `SIMILAR_ON` edges the guard had just excluded — and the embedding step
happily encoded the over-merged structure as if it were the truth. Every
consumer that reads the pair table needs its own threshold (per entity type),
and the default should be a value that fails loudly, never `0.0`. Assert the
effective threshold at startup rather than trusting the config to be complete.

Sweep evidence for the shipped value (PERSON):

| `subset_min_idf` | Masters | Largest cluster |
|---|---|---|
| 4.0 | 40,110 | 558 |
| 5.0 | — | 109 |
| 7.0 | 72,006 | 13 |

## Bands

Per entity type, on the current score scale:

```yaml
bands:                 # score >= auto_merge      -> cluster (auto-merge)
  person:              # [llm_gate, auto_merge)   -> review queue, never auto-merged
    auto_merge: 0.90   # < llm_gate               -> reject
    llm_gate:   0.80
    auto_reject: 0.80
  organization: {auto_merge: 0.92, llm_gate: 0.85, auto_reject: 0.85}
  initiative:   {auto_merge: 0.92, llm_gate: 0.85, auto_reject: 0.85}
  board:        {auto_merge: 0.92, llm_gate: 0.85, auto_reject: 0.85}
  tag:          {auto_merge: 0.92, llm_gate: 0.85, auto_reject: 0.85}
```

**Why things sit higher than people.** Their generic vocabulary — legal forms
("SA de CV"), institutional words ("apoyo", "becas", "campus", "consejo") —
inflates similarity the same way, so the mass just below the cut goes to review
rather than to auto-merge. And the error is expensive in a specific way: merging
two initiatives that fund different things hands one of them the other's total.

Deliberately *not* lower for catalogue types, even though "they're just labels" —
that intuition is about the cost of a wrong tag, not about the money that hangs
off an initiative.

## Never carry a threshold across a scoring change

This is the failure mode that outlives every other one here. When the scorer
changes — new feature weights, a TF-IDF multiplier, a different base metric — the
old numbers are on a **different scale** and mean nothing on the new one. A
config that still holds both must label each block with the scale it was derived
on and say which one the code reads:

```yaml
# v1-era, weighted-fuzz scale — NOT comparable to `bands` below. Read by nothing.
thresholds: {person: {auto_merge: 0.95, auto_reject: 0.90}}
```

Reusing a number across a scoring change is silent and destructive: it looks
like a threshold and behaves like a coin flip. Re-derive from sampled precision
after every scoring change (`validation.md`), and re-derive again after adding
the TF-IDF multiplier, which compresses the distribution.

## Scale absolute IDF cuts by corpus size

IDF is bounded by `ln(N)`, so an absolute cut means something different per
entity type and can silently exceed a small corpus's ceiling:

| Type | Max IDF | What 7.0 means |
|---|---|---|
| PERSON | 11.39 | 61% of ceiling |
| ORGANIZATION | 9.31 | 75% |
| BOARD | 8.41 | 83% |
| INITIATIVE | 7.82 | 90% |
| TAG | 6.89 | **above the ceiling** |

For TAG, 7.0 is a gate no pair can pass — "send everything to human review
forever", which reads downstream as "the matcher found nothing". Scale by
`ln(N)/ln(N_reference)` so the same rigour is expressed in each corpus's units.

Check for this class of bug — an absolute constant meeting a quantity whose
range depends on data size — anywhere it can occur.

## Evidence beyond the name

Where available, evidence uncorrelated with spelling outranks more string
processing: shared employer, kin overlap, shared address, tax id, birth date,
graph-neighbourhood embeddings. It is what distinguishes "Juan Pérez at CEMEX"
from "Juan Pérez at BBVA" — without it both score identically against a CRM
"Juan Pérez" and there is no basis to choose. Note the coverage limit before
relying on it: embedding corroboration reached only 422 pairs on one corpus, and
entity types with no relationship edges get zero by construction.
