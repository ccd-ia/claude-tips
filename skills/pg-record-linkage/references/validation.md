# Validation, calibration, and audit

Record linkage has no ground truth at scale — that is the whole problem. So
validation is layered: cheap invariants that run every pass, a differential view
that shows what changed, sampled measurements that set the parameters, and an
audit trail that answers questions after the fact.

## Layer 1 — conservation and floors (every pass)

Assert the client-facing quantity is **identical before and after** the merge
pass. Master counts should move; the conserved mass must not. Template in
`scripts/conservation_check.sql`; wire it as a gate that fails the run.

Pair it with **hard floors** on the row counts that must exist for the result to
be publishable at all:

```yaml
validation_gates:
  merge:  {person_min_rows: 50000, gift_min_rows: 390000, org_min_rows: 8000}
  neo4j:  {person_min: 50000,      gift_min: 390000,      org_min: 8000}
```

The floors catch a different failure than conservation does: conservation catches
mass moving, floors catch a stage that produced almost nothing and reported
success. Check the headline figure **twice** when publishing — equal to the
source of truth, *and* above the floor. That is the number the partner reads
first, and a suite that doesn't check it is checking the wrong things.

## Layer 2 — structural checks (every pass)

| Check | Passing looks like |
|---|---|
| Largest cluster size | stable or shrinking; a jump means a blob is forming |
| Cluster size histogram | no long tail of 50+ member clusters for people |
| Singleton rate | stable; a jump means gates or blocking over-tightened |
| Journal survival | 100% of `same` pairs co-clustered (below) |
| Replay unresolved | 0 after a full rebuild |
| Blocking: capped records | normally 0; any value means recall was bounded |
| Stripper / noise token counts | stable; a change means the upstream export changed |

**Journal survival** is the guard against pairwise merge application — it read
40.7% on a real system for weeks without anything erroring:

```sql
select count(*) filter (where m_a.master_id = m_b.master_id) * 1.0 / count(*)
from matching.decisions d
join lineage.entity_memberships m_a
  on m_a.record_id = (select id from clean.records
                       where entity_type = d.entity_type and clean_name = d.name_a)
 and m_a.valid_to is null
join lineage.entity_memberships m_b
  on m_b.record_id = (select id from clean.records
                       where entity_type = d.entity_type and clean_name = d.name_b)
 and m_b.valid_to is null
where d.verdict = 'same';
```

## Layer 2b — the shape gate (enforced at publish, not merely observed)

The two cluster-size rows above are *observations*. Promote them to a **hard
gate on the publish path**: a candidate store that exceeds a per-type maximum
cluster size, or grows too long a tail, does not get published — the release
fails and the previous store keeps serving.

```yaml
shape_limits:
  PERSON:       {max: 20, tail: {size: 10, count: 50}}   # narrow — see below
  ORGANIZATION: {max: 200, tail: {size: 50, count: 200}} # safety ceiling only
  THING:        {max: 200, tail: {size: 50, count: 200}}
```

Two things this encodes:

- **People are narrow; things are not.** A real person appears in tens of
  records, not hundreds. A fund or program legitimately does. One global limit
  either lets person blobs through or rejects healthy thing clusters, so the
  limit is per entity type. For non-person types the number is a safety ceiling
  you never expect to hit, not a calibrated threshold.
- **A maximum alone is not enough.** A store can pass `max` while quietly
  growing forty clusters of size 19. Gate the tail too: at most *count* clusters
  of size ≥ *size*.

If the check exists in more than one place — a publish validator and a graph
loader, say — **write a test that asserts the two implementations are
identical**. Duplicated validators drift, and the copy that drifts is the one on
the path you forgot to look at.

Pair the gate with a `cluster_shape_report` that prints the same numbers on
demand, and can emit its SQL to run against production directly. Being able to
ask "what shape is prod in right now?" without a deploy is how you learn the
gate was needed in the first place.

## Layer 3 — the shadow diff (before any cutover)

When a new resolution replaces an existing one, the reviewable question is not
"how many masters are there" — it is **how the two systems cluster the same
people differently**.

Naive name-count diffs have no signal: id spaces don't cross-walk, and a fuzzy
deduplicated `clean_name` is nearly unique by construction. The comparable unit
is **cluster-centric**:

> For each multi-record master in the new system, how many *distinct* entities in
> the old one did it pull together? Two or more ⇒ an **over-merge candidate** for
> a human to adjudicate.

It may be a correct dedup of a name variant or a wrong merge — **the harness
surfaces, it does not judge.** Report alongside it the members with no match in
the old system at all: that is new coverage, not a merge disagreement, and
conflating the two makes the diff unreadable.

This is also the instrument to tune against. The TF-IDF `α`, the band edges, and
`subset_min_idf` are all knobs whose effect is only visible as *which pairs
changed sides* — a scalar metric hides it.

## Layer 4 — sampled precision (sets the thresholds)

Thresholds are measurements. The procedure, automated by
`scripts/band_precision_sample.py`:

1. Slice the score range into narrow bands.
2. Sample ~10 pairs per band with a **fixed seed**, so the sample is re-derivable
   and someone else can check your labels.
3. Label each **TRUE / FALSE / AMBIGUOUS** by hand. Ambiguous is a real answer —
   record it separately; folding it into either side fabricates precision.
4. Read precision per band; put the cuts where it falls off.

Two disciplines make the numbers worth anything:

**State the sample size honestly.** n=10 per band is small — the 95% CI on "100%
precision, n=10" reaches down to ~70%. The script prints Wilson intervals for
exactly this reason. Treat a cut sitting on a wide-CI boundary as provisional.

**Re-derive after every scoring change.** Band edges belong to the score scale
they were measured on. New weights, a new base metric, or the TF-IDF multiplier
(which compresses the distribution) invalidate them completely. Carrying old
numbers forward is the most common way a calibrated system silently
decalibrates — see the scale warning in `scoring-and-gates.md`.

## Layer 5 — the golden set

Curator decisions — flags, notes, explicit "this is a duplicate" assertions — are
ground truth. Audit the *resolution* against them rather than assuming a
migration copied them faithfully:

1. Resolve each flagged entity id → canonical name (including legacy ids, with
   the note text as a fallback when an id has drifted out of the graph).
2. Resolve that name → the master(s) it lands in now.
3. Classify: a "duplicate" assertion should land its records in **one** master;
   entities asserted distinct should stay separate; ids that resolve to no name
   are reported **unresolvable — not silently passed**.

That third category is the one that matters. An id that can't be resolved is a
gap in the audit, and counting it as a pass turns the golden set into
decoration. Keep the set version-controlled, record *why* each case was labeled,
and keep the cases the system currently gets wrong — a golden set pruned of its
failures measures nothing.

**Freeze both directions.** A golden set of pairs that must *separate* will score
perfectly on a system that has stopped merging anything at all. Every anti-blob
fix tightens gates, and the failure mode of a tightening is over-separation, which
a separation-only fixture is structurally blind to. Carry both classes in one
frozen file and report them as one line — e.g. *18 pairs: 13 must separate,
5 must merge* — so a fix that buys separation by breaking real merges shows up in
the same number that motivated the fix.

Keep known residual failures **in** the set as named exceptions rather than
deleting them. "12/13 separated, 1 known residual" is a measurement; 12/12 after
quietly dropping the thirteenth is a fiction.

## The suite passing is not the store being correct

Worth stating on its own because it cost a production incident's worth of
confusion: a full suite ran **1,218 passed / 0 failed** and left the decision
store corrupt. Tests that write to a shared store assert their own behaviour, not
the store's condition afterwards, so nothing in a green run is looking at the
damage.

Snapshot the store before and after the suite and diff the two — a `test-safe`
recipe that runs the suite between two snapshots and fails on unexpected drift.
The related bug is worth naming too: a replay step that **truncated** a shared
table it was only one of two writers to. When a table has a second writer, delete
only your own rows (`where reason like 'journal:%'`), never the table.

## Known false-positive patterns worth keeping as fixtures

- **Common-name collapse** — a key or a subset rule generic enough to chain every
  "José Luis" into one component.
- **Directional duplicates** `(A,B)` and `(B,A)` — fixed by canonical ordering.
- **Alias fan-out** — pair deduped on ids, keeping the first name variant; a
  1.000 pair scored 0.834 and was rejected.
- **Structured codes read as names** — `A_B_C` left untokenized; 345,755 gifts'
  worth of spellings never proposed.
- **Boilerplate outvoting identity** — "Gobierno del Estado de {Durango,Sinaloa}".
- **Relationship inflation** — an extraction pass over-producing `KNOWS` edges by
  ~70%, which then leaked into context scoring as fake corroboration.

Each should exist as a test, not just as a memory.

## Answering audit questions

Design the lineage so these are answerable from stored data by someone who wasn't
there:

**"Why does the system say A and B are the same?"** — the pair's score, the
feature vector, method (`auto_threshold` / `llm:<model>` / `reviewer:<user>`), the
variant pair that produced the score, the context used, the model's stated
reason, who approved it.

**"Why was this pair never even proposed?"** — the blocking keys of both records,
by pass. This is why keys are written as data.

**"Revert this merge."** — set `reverted_at` / `reverted_by`, keep the original
row, re-propagate, re-publish derived stores.

**"Force a merge the system missed."** — write to the journal (`same`,
`source = reviewer:<user>`, confidence 1.0), then apply. Journal first; it is what
survives the next rebuild.

**"Audit this week's decisions."** — a report grouped by canonical entity showing
how many sources contributed to each, filterable by date and method. Entities
with many contributing sources are where blobs first appear.

**"Never merge this entity."** — a `do_not_merge` flag consulted before applying
any merge. Cheap, and the first thing a partner asks for after one bad merge.
