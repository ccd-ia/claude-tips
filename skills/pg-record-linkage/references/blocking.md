# Blocking — candidate generation

Blocking exists because the comparison space is quadratic and unaffordable, and
you re-run it every time you touch the scorer.

> **Blocking is a recall device — it proposes, scoring disposes.**

That sentence settles most design arguments here. A key that occasionally
proposes nonsense costs one cheap score computation; a missing key costs a
merge you will never see, because a pair that never enters the candidate set
produces no low score to investigate — just silence. So debug in this order:
*is the pair in the candidate set at all?* before *why is its score low?*

## Multi-pass disjunctive blocking

One key family cannot cover the ways a name varies. Emit several, from
independent passes, and take the **union**: a pair blocks if it shares ≥1 key in
*any* pass.

| Pass | Key | Covers |
|---|---|---|
| A | `MPH:<metaphone(first alphabetized token)>` | word-order swaps and phonetic variants ("Garcia" ~ "Garcria") |
| B | `TOK:<token>` for every token len ≥3 minus stopwords | missing given/middle names — "Adolfo" ↔ "Adolfo Javier" |
| C | `F3:<first3(tok₁)>_<first3(tokₙ)>` | typo fallback |
| D | `PHR:<contiguous phrase, 2..6 tokens>` | **things only** — names whose identity is a phrase |

Pass B is the workhorse. Indexing *every* token rather than a positional one
(the last token, "the surname") is what recovers the variable-surname-count
problem: "María Murra" and "María Murra Lascurain" share `TOK:murra` and become
candidates. A scheme keyed on the last token puts them in different blocks and
they never meet.

Pass A alphabetizes tokens before encoding, which is what makes it
order-insensitive — deliberately, because at *blocking* time you want the
surname-order swap proposed so the scorer's gate can rule on it. (The gate
forbids auto-merging it; see `scoring-and-gates.md`. Proposing it and refusing
it is the correct division of labour.)

Pass D is for names of *things* (initiatives, funds, programs), where identity
lives in a phrase, not a word. "Líderes del Mañana" and "BECA
COLEGIATURA_LÍDERES DEL MAÑANA_PERPETUA" share no distinctive token — "becas",
"carrera", "perpetua" are vocabulary — but they share the phrase that *is* the
initiative. Cap phrase length (6 tokens is enough for a real name; beyond that
only exact duplicates share one and key count grows quadratically), and drop
phrases made only of stopwords ("de la", "y el").

Do **not** enable pass D for people: pass B already recovers the missing-name
case, and on 88,720 person records phrases emit millions of keys for no benefit.

Spanish stopwords for these passes: `de, del, la, las, los, el, y, e, san`.

## Every pass reads denoised tokens — from one denylist

Linguistic stopwords are not the whole problem. Source systems stamp their own
vocabulary into the name field — account-type markers, record-class labels,
export artifacts: `cta`, `cuenta`, `adm`, `administrativa`, `person`. These
tokens are long enough to survive a `len ≥3` filter and distinctive enough to
look informative, so pass B happily opens a block on `TOK:administrativa` and
every administrative record in the corpus lands in one candidate set.

Two rules, and the second matters as much as the first:

1. **All four passes read post-denylist tokens.** A denylist applied at scoring
   time but not at blocking time still lets the noise token generate the pair;
   you have only moved the cost, and a noise-formed block that survives the
   `MAX_BLOCK` cap silently drops real candidates when it is subdivided.
2. **The denylist is imported from one module, never re-declared.** In the
   incident this reference is drawn from, blocking carried its own copy that had
   drifted from the normalizer's. Two lists that are supposed to be one list
   will diverge, and the divergence surfaces as neither an error nor a test
   failure — just a slow return of the blobs you already fixed once. Import
   `TOKEN_DENYLIST` from the normalization module and let the import be the
   guarantee.

Build the denylist from the corpus, not from intuition: rank tokens by document
frequency, read the top few hundred, and keep the ones that name a *record
class* rather than an *entity*. Then verify the same list is what the scorer's
`denoised_equal` uses (`scoring-and-gates.md`).

## Split on the source system's separators

CRM values are often structured codes, not names:

```
BECA COLEGIATURA_LÍDERES DEL MAÑANA_PERPETUA     →  <concept>_<initiative>_<modality>
```

A plain `.split()` leaves `colegiatura_lideres` as one token, and every key
derived from it is a key no other spelling can share. Measured consequence: the
five highest-volume spellings of one initiative — **345,755 gifts** — were never
proposed as candidates for the bare name at all.

Treat `_` (and whatever else the source uses) as the separator it is, before
keying. This generalizes: **whatever the source system concatenates or prepends
carries no identity and must be decomposed or stripped before keying** — legal
suffixes on orgs, "Fondo de"/"Programa de" on funds, category prefixes on tags,
institutional boilerplate on government entities.

## Oversized blocks: subdivide, then cap loudly

Common surnames produce enormous blocks and the pair count is quadratic in block
size. The working policy:

```python
MAX_BLOCK = 400
# block <= MAX_BLOCK          → emit all pairs
# block >  MAX_BLOCK          → subdivide by a secondary key (metaphone of the
#                               first token), then emit per sub-block
# sub-block > MAX_BLOCK       → cap, and log the number dropped
```

The cap is the last resort and it is **never silent**: `log.warning("blocking
capped %d records across oversized sub-blocks", dropped)`, plus `oversized_blocks`
and `capped_records` in the stage's stats. A stage that bounds its own output
without saying so reads downstream exactly like "there was nothing there" — a
`--max 1000` on a review band once dropped a family of five siblings scoring
~0.94 and nothing errored anywhere.

## Canonical pair ordering

Emit pairs lex-ordered, `(a, b)` with `a < b`, and only within the same entity
type. Without the ordering the same pair appears as `(A,B)` in one run and
`(B,A)` in the next, doubling work and making counts incomparable. Cross-type
pairs are almost always a bug in the caller.

## Alias fan-out: score all name pairs, keep the max

When one entity carries several name variants (a dozen rows for one id is normal
in CRM data), deduping candidates by `(source_id, target_id)` keeps whichever
name was enumerated first:

```
stored:   'Bárbara Garza Lagüera Gonda' ↔ 'Eva María Garza Lagüera Gonda' = 0.834
truth:    'Eva María Garza Lagüera Gonda' ↔ 'Eva María Garza Lagüera Gonda' = 1.000
```

A pair that should have been a hard auto-merge sat at 0.834 and was rejected.
Enumerate the cross product of variants, score all of them, keep the maximum,
and carry which variant pair produced it as evidence.

## Emit the keys as data

Write `(record_id, pass_name, block_key)` to a table. It costs little and it is
what lets you answer "why was this pair never proposed?" — the only diagnosis
that matters when a merge is missing. Track alongside it:

- **pair reduction ratio** — candidate pairs ÷ full cross product
- **pair completeness (recall)** — of known-true pairs (golden set, decision
  journal), what fraction share ≥1 key? This caps your achievable recall no
  matter how good the scorer is
- **block size distribution** — max, p99, count above `MAX_BLOCK`
- **capped records** — from the cap above; should normally be 0

Blocking quality degrades silently as a corpus grows, so these belong in the
pipeline's stats output, not in a notebook.
