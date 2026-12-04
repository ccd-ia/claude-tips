---
name: pg-record-linkage
description: >
  Record linkage / entity resolution / deduplication over data in PostgreSQL:
  blocking → scoring → gating → clustering → adjudication → lineage, with the
  invariants learned on big-donors; also review, audit, revert or force a
  merge decision. Strong on Spanish / Mexican names (paternal + maternal
  surnames, "S.A. de C.V."), where English matchers fail quietly. Triggers on
  "these are the same person", "dedupe this table", "we have duplicate
  donors/clients/companies", "match the CRM against the PDFs", "entity
  resolution", "record linkage", "fuzzy match these names", "merge these
  records", "why did it merge X and Y", "the master list has duplicates",
  "link the two sources", "golden record", "canonical entity"; also when a
  cohort or feature table is about to be built on an entity id that was never
  resolved. Not for exact-duplicate rows (plain SQL `distinct`), raw-table
  profiling (pg-data-discovery), pre-data entities (pg-domain-model), or
  cohorts on resolved entities (pg-ml-pipeline).
effort: high
---

# Record linkage

Record linkage answers one question: *which of these rows are the same thing in
the world?* It sits between "the data is loaded" and "we can count anything",
because every aggregate downstream is computed per entity. Get it wrong in one
direction and one person's history is split across five rows; wrong in the other
and five people share one history.

That asymmetry is the whole design. **A wrong merge hands one entity another's
money; a missed merge only leaves work on the table.** Every threshold, gate and
tie-break in this skill leans on that sentence.

## Where this sits

```
pg-data-discovery → pg-data-stabilize → pg-record-linkage → pg-ml-pipeline → …
                                              ↑
                        pg-domain-model defines WHAT an entity is;
                        this skill decides WHICH ROWS ARE ONE.
```

Run it after data is loaded and normalized, and before anything builds a cohort,
a feature, or a label keyed on entity id. Like every pipeline stage in this
workspace it runs inside Dagster or Snakemake with dbt for the SQL layer — see
`pipeline-check/references/orchestration-standard.md`. A `python
scripts/match.py` invoked by hand is not a pipeline.

## Five invariants

These are not style preferences. Each one is here because its absence was
measured on a real system, and the measurement is included so you can weigh it
rather than take it on faith.

### 1. Conservation before counts

Pick the quantity the client actually reads — money raised, case count, tonnes
shipped — and assert it is **identical before and after every merge pass**.
Counts of masters will and should move; the conserved mass must not.

> A resolution that moves money is wrong even when the counts look better.

This is the cheapest true test you have, it runs in seconds, and it catches the
whole class of errors where a merge drops or double-counts an entity's history.
Write it as a pipeline gate, not a notebook check.

### 2. A human decision is an input, not a patch

Store verdicts in a **decision journal keyed by the natural key (usually
normalized name + entity type), with no foreign key to the record table**, and
replay it onto the current build's ids as a pipeline stage that runs *before*
matching.

The trap: a rebuild that does `truncate clean.records cascade` and mints fresh
uuids erases every id-keyed decision. On big-donors, eight reviewer merges were
in exactly that state — applied, and reproducible by nothing. Worse, it was
asymmetric: "keep separate" was written to a table the matcher read, while
"merge" only minted a master that the next truncate deleted, so half of the
human judgement survived and half didn't, silently.

Both verdicts must be inputs: `negative_links` as a veto the matcher reads,
`positive_links` as a max-weight edge the clusterer reads. **A veto beats a
requirement** when a pair carries both, for the asymmetry reason above.

Consequence worth stating out loud to the user: once "same" is a max-weight
edge, *recording a verdict without applying it is not a middle ground* — it is a
merge that lands one rebuild later. A verdict you don't want applied must be
discarded, not stored "as an opinion".

### 3. Merges apply once, with all members

The merge primitive must take *the whole group*, not a pair. Applying a chain
pairwise silently undoes earlier merges: A~B puts both in M1, then B~C moves only
B and leaves A alone. Measured on a PERSON pass: of 21,633 journal "same" pairs,
only 8,815 (40.7%) were still together in the applied state. Nothing failed
loudly, because the journal was always right — what rotted was the applied state,
and it healed on the next full re-cluster, which is exactly why nobody noticed.

Membership is bitemporal: `close_and_open` closes the current membership
(`valid_to = t`) and opens the new one (`valid_from = t`), in that order, so a
partial unique index — *one open membership per record* — is never violated
mid-operation. That index is what makes the invariant enforceable instead of
aspirational, and it buys you `resolve_as_of(record, t)`: which entity did this
row belong to on March 3? Details in `references/decision-journal.md`.

### 4. A model may not revoke a deterministic gate

LLM adjudication of the review band is genuinely useful, but only *inside* the
gates. A measured PERSON pass: Haiku emitted 21,317 "same" verdicts, and 20,447
of them (95%) fell below the deterministic subset gate — the model was
systematically reversing the rule that had eliminated name blobs. Simulating
those links produced 223 components of ≥10 records, the largest 332 records deep
hanging off "luis"; one "miguel angel" was declared identical to 133 distinct
people.

> The gate encodes a measurement. The model's opinion doesn't.

So run the model's proposed merges back through the same feature vector the gate
reads, and **discard** refuted verdicts rather than recording them (see invariant
2 — a recorded "same" is a merge). The same pass produced 9,387 vetoes, which
were pure profit: a veto only separates, so it can't blob anything, and it stops
the pair being re-proposed forever. Expect the value of an LLM pass to live in
what it *rejects*.

### 5. Nothing is deleted; everything is reversible and attributable

Every applied link carries method (`auto_threshold` / `llm:<model>` /
`reviewer:<user>`), confidence, and the evidence that justified it. Reversal sets
`reverted_at` / `reverted_by` and leaves the original row as forensic evidence.
The question "why does the system think A and B are the same person?" must be
answerable from stored data by someone who wasn't there.

## The pipeline

Fifteen small stages beat one big script — each is separately re-runnable, and
tuning costs a re-run of one stage instead of everything.

```
raw → clean → replay_decisions → build_idf → block → score → cluster
    → lineage → adjudicate → apply → validate → publish
```

**0. Normalize** (`references/spanish-names.md`) — case, accents, punctuation,
legal-form suffixes, and a *stripper* for tokens the source system adds that
identify nobody. Measured: 7,216 "cuenta/cta adm" and 7,976 "person" tokens were
making unrelated people look similar. Normalization is a contract: the same
function must be used by blocking, scoring, and journal replay, or the journal
won't rejoin.

**1. Replay decisions** — project the journal onto this build's ids. It runs
*before* matching so decisions condition the clustering rather than correcting
it afterwards. If the natural key is genuinely unique this is an exact join, not
a fuzzy re-match; verify and report `unresolved = 0`.

**2. Build IDF** — token → weight, per entity type. "García" appears thousands of
times, "Lagüera" almost never; sharing the second is evidence, sharing the first
is not. Everything downstream that says "they share a token" must mean "they
share a *rare* token".

**3. Block** (`references/blocking.md`) — never compare all pairs. Run several
independent key passes and take the union: metaphone of the first alphabetized
token, every token ≥3 chars, a first3_last3 typo key, and — for names of things —
contiguous phrases. Blocking is a **recall** device: it proposes, scoring
disposes, so a loose key is cheap and a missing key is invisible. Subdivide
oversized blocks by a secondary key and cap only with the drop logged.

**4. Score** (`references/scoring-and-gates.md`) — a per-shape feature vector
(people and things need different features), multiplied by a **soft-TF-IDF
penalty**: `final = base × min(1, soft_tfidf + α)`. A pair merges only if it
shares *information*, not just tokens — two names sharing only "josé luis" get
crushed toward zero, two sharing "unanue" pass untouched. Add evidence
uncorrelated with spelling where it exists (employer, kin, address, tax id).

**5. Gate** — deterministic rules that *forbid* auto-merge regardless of score.
The two that earn their keep on Spanish data: surname-order swaps ("Eugenio Sada
Garza" vs "Eugenio Garza Sada" are different people) and name containment without
a distinctive anchor. Both route to review rather than rejecting outright.

**6. Cluster** (`references/clustering.md`) — use community detection (Leiden),
not union-find. Transitive closure has no notion of *how* connected two nodes
are, so one weak edge fuses two communities: 45% of that corpus landed in a
single 19,660-record component headed by "José Luis". Substituting Leiden took
PERSON from 38,594 components-with-a-blob to 1,105 communities, largest cluster
13.

**7. Adjudicate** (`references/adjudication-llm.md`) — three sources in order of
evidential strength: graph-embedding corroboration (independent of the name),
then a cheap LLM on the review band, then **abstention**. An adjudicator that
never abstains is a guess with a confidence score attached.

**8. Apply, validate, publish** — invariant 3 for application, invariant 1 for
validation, and if a derived store (graph, dashboard, warehouse) serves the
numbers, make the lag between "decided" and "visible" *visible*: a drift counter
and a publish button, because otherwise a reviewer clicks merge, sees no change,
and clicks again.

## Calibrate thresholds; don't pick them

Thresholds are measurements, not taste. The procedure, automated by
`scripts/band_precision_sample.py`:

1. Slice the score range into narrow bands.
2. Sample ~10 pairs per band with a **fixed seed** so the sample is re-derivable.
3. Label each TRUE / FALSE / AMBIGUOUS by hand. Ambiguous is a real answer and
   must be recorded separately — folding it into either side fakes the precision.
4. Read the precision per band and set the cuts where it falls off. The script
   prints Wilson intervals, because "100% precision on n=10" has a 95% CI
   reaching down to ~70% and should not be treated as a firm boundary.

Three things that follow:

- **Per entity type, not global.** Different error costs deserve different cuts.
  Counterintuitively, *things* sit higher than people: their generic vocabulary
  (legal forms, "becas", "campus", "consejo") inflates similarity, and merging
  two initiatives that fund different things hands one of them the other's total.
- **Band edges belong to a score scale.** Change the scorer — new weights, a new
  base metric, the TF-IDF multiplier that compresses the distribution — and every
  old number is meaningless on the new scale. Re-derive; never carry them across.
  If both generations' numbers must coexist in one config, label each block with
  the scale it was measured on and which one the code actually reads.
- **Apply gates at cluster time, not score time.** Then a threshold sweep costs a
  two-minute re-cluster instead of a full re-score, and you will actually run the
  sweep.

## Failure modes worth checking for by name

| Symptom | Cause | Check |
|---|---|---|
| One giant cluster of common first names | union-find transitivity; subset merges without a rare-token anchor | cluster size histogram; largest component |
| Blobs persist though the IDF cut looks high enough | the anchor ranges over *any* shared token, so a rare **given** name clears it alone (`yesenia` 7.25, `adán` 7.50 vs a cut of 7.0) | anchor on `max_shared_surname_idf`, not `max_shared_idf` — measured 175 → 13 max cluster with the cut unmoved |
| A threshold sweep looks smooth but every row still blobs | the defect is *what the signal measures*, not where the cut sits — a sweep cannot see it | inspect which tokens cleared the gate on a sampled blob, not the sweep table |
| Fixed blobs slowly return over releases | the noise denylist re-declared per module and drifted from the normalizer's | one `TOKEN_DENYLIST`, imported; assert blocking and scoring read the same list |
| Gate is correct but the graph is still over-merged | a second consumer runs the guard with a default threshold of `0.0`, i.e. off, and re-admits the excluded edges | assert the effective threshold at every consumer's startup; never default to `0.0` |
| Identical names refuse to merge | a noise token survived into the compared string (`'… garcia person'` scored 0.98 and was rejected) | `denoised_equal` short-circuit before the gate |
| Father and son collapse into one person | no name signal separates kin; a score penalty loses to 0.98 similarity | kinship as a **hard veto** applied after replay; human `positive_link` outranks it |
| Anti-blob fix ships and real merges quietly break | golden set contains only pairs that must *separate* | freeze both directions in one fixture (e.g. 13 must-separate + 5 must-merge) |
| Full suite green, store corrupt afterwards | tests assert their own behaviour, not the shared store's condition | snapshot the store before/after the suite and diff (measured: 1,218 passed / 0 failed, store corrupt) |
| A pair that obviously matches was never scored | positional blocking key (last token = "the surname"); a structured code left untokenized (`A_B_C`); or a silent cap on block size or review band | is the pair in the candidate set at all? read its blocking keys per pass |
| Thresholds stop behaving after a scoring change | band edges carried across a scale change | re-derive from sampled precision; label each config block with its scale |
| Score much lower than the names deserve | entity has several name variants; pair deduped by `(id_a, id_b)` keeping whichever name was enumerated first | score *all* name pairs, keep the max — measured: 0.834 vs the true 1.000 on identical names |
| Same pair appears twice with different stats | pair stored as both (A,B) and (B,A) | canonical ordering `(min(id), max(id))` at enumeration |
| Human merges vanish after a rebuild | decisions keyed by record id, which the rebuild recycles | journal keyed by natural key; `unresolved` count after replay |
| Merges decay over weeks with no error | chained merges applied pairwise | invariant 3; % of journal "same" pairs still co-clustered |
| Model proposes thousands of merges, quality drops | LLM verdicts bypassing the deterministic gate | re-check its verdicts against the gate's feature vector |
| Threshold that admits nothing for one entity type | absolute IDF cut above that corpus's IDF ceiling `ln(N)` | scale the cut by `ln(N)/ln(N_ref)` — see `references/scoring-and-gates.md` |

## References

Read the one you need; they're independent.

| File | Read it when |
|---|---|
| `references/blocking.md` | designing or debugging candidate generation, block sizing |
| `references/scoring-and-gates.md` | choosing signals, TF-IDF weighting, the subset gate, IDF ceiling scaling |
| `references/spanish-names.md` | any Spanish/Mexican name or org data — surname order, particles, legal suffixes, why phonetic encoders misfire |
| `references/clustering.md` | Leiden vs union-find, resolution sweeps, diagnosing blobs |
| `references/decision-journal.md` | journal schema, replay stage, bitemporal membership, `resolve_as_of` |
| `references/adjudication-llm.md` | review band workflow, prompt shape per entity type, gate supremacy, abstention |
| `references/validation.md` | conservation gate and floors, shadow diff, band sampling, golden sets, audit answers |

Scripts: `scripts/band_precision_sample.py` (stratified labeling sample),
`scripts/conservation_check.sql` (the invariant-1 gate as a query template).

## Deliverables

Alongside the code, this stage produces durable artifacts, per the workspace
conventions:

- `docs/metodologia/metodologia_record_linkage.org` — the pedagogical *why*, in
  the house org format (`#+THEME:`, named babel blocks, theme-aware tables). Use
  the `metodologia` skill. Include the measured numbers; a methodology document
  without measurements is an opinion.
- `docs/adr/` — one ADR per hard-to-reverse choice that a future reader would
  question: what the decision journal is keyed by, which store owns lineage,
  whether production is allowed to re-resolve entities. Only when the decision is
  hard to reverse, surprising without context, *and* a real trade-off.
- `CONTEXT.md` — the glossary terms this stage introduces (blocking, review band,
  master/canonical entity, journal, gate) with the project's own definitions, so
  "merge" means one thing across the team.

## Common rationalizations

| "…" | Why it doesn't hold |
|---|---|
| "The counts look much better after the merge pass" | Counts moving is expected; only the conserved quantity proves nothing was lost or duplicated. Run invariant 1. |
| "I'll record the reviewer's verdict now and apply it later" | Under invariant 2 a recorded "same" is a max-weight edge — it applies itself on the next build. Discard or apply. |
| "The model is smart and it says these are the same" | Measured: 95% of its merge verdicts fell below the gate, and simulating them rebuilt the blobs. Gates encode measurements; opinions don't override measurements. |
| "Fuzzy matching is one library call" | The library gives you a string metric. Blocking, gates, clustering, the journal and the conservation check are the parts that decide whether the answer is right. |
| "We can dedupe later, after the model is trained" | Labels and features are computed per entity. An unresolved id doesn't add noise, it changes what each row *means*. |
| "Just lower the threshold, we're missing matches" | Missing matches and false merges have different costs; move the cut only where sampled precision says it's safe, per band. |
