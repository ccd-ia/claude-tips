# The decision journal and bitemporal membership

Human judgement is the most expensive input in the whole pipeline and the
easiest to lose. This is the machinery that keeps it.

## Key the journal by the natural key, not the record id

```sql
create table matching.decisions (
  entity_type  text not null,
  name_a       text not null,          -- normalized
  name_b       text not null,          -- normalized, name_a < name_b
  verdict      text not null check (verdict in ('same','different')),
  source       text not null,          -- 'reviewer:ana' | 'llm:claude-haiku-4-5' | 'embedding'
  confidence   numeric,
  evidence     jsonb,
  decided_at   timestamptz not null default now(),
  primary key (entity_type, name_a, name_b)
);
-- deliberately NO foreign key to clean.records
```

The missing foreign key is the design, not an oversight. A rebuild that runs
`truncate clean.records cascade` and mints fresh uuids would otherwise erase
every decision through the cascade — and even a restored row would name records
that no longer exist.

Two properties make the natural key work:

- `(entity_type, normalized_name)` is what `build_clean` deduplicates on, so it
  is unique by construction (verified: unique across all 107,696 rows). Replay is
  then an **exact join**, not a second fuzzy match.
- Enforce `name_a < name_b` so a pair has one row, not two.

## Both verdicts are inputs

| Verdict | Projected as | Read by |
|---|---|---|
| `different` | `matching.negative_links` | the matcher, as a veto |
| `same` | `matching.positive_links` | the clusterer, as a max-weight edge |

Having only the negative half is the failure that motivated all of this: "keep
separate" survived rebuilds because the matcher read it, while "merge" only
minted a master that the next `truncate lineage.master_entities` deleted. Eight
reviewer merges were applied and reproducible by nothing — and nothing in the
system said so.

**A veto beats a requirement** when a pair somehow carries both, because a wrong
merge hands one entity another's money while a missed merge only leaves work
undone.

## Replay runs before matching

```
clean → replay_decisions → build_idf → match → cluster
```

The order is the point: replayed decisions *condition* the clustering instead of
patching it afterwards. Report `unresolved` (journal rows whose names no longer
exist in this build) as a pipeline output — on a full rebuild it should be 0, and
a non-zero value means the normalization contract drifted between the writer and
the replayer.

Both surfaces — the reviewer's click and the machine adjudicator — write the
journal **first**, then apply. If the process dies between the two, a re-run
converges; in the other order, the decision is lost.

## Kinship is a hard constraint, and it runs last

Family members are the adversarial case for person linkage: a father and son
share a full surname pair, often a given name, and every string metric you own
scores them as one person. No threshold separates them, because on the evidence
a name comparison sees, they *are* identical. The signal that separates them is
not in the name at all — it is the relationship, extracted from profile
documents: `child`, `sibling`, `parent`, `spouse`.

Model each extracted relationship as a **veto** — a hard negative constraint, not
a score penalty. A penalty that competes with a 0.98 name similarity loses; the
whole point is that the name evidence is strong and wrong.

Two ordering rules make this safe:

```
clean → replay_decisions → kin_vetoes → build_idf → match → cluster
```

1. **Vetoes run after replay, never before.** Both write to the same negative
   table, and a veto stage that runs first is a stage the journal can silently
   overwrite. Have the stage *assert* its own position at run time rather than
   documenting the order and hoping — an ordering constraint that is only
   documented is one refactor away from being false.
2. **A human `positive_link` outranks an extracted veto.** The vetoes come from
   an LLM reading documents, and it will occasionally mislabel a colleague as a
   sibling. A reviewer who has explicitly asserted `same` has looked at evidence
   the extractor never saw. Encode the precedence — human assertion > extracted
   veto > score — as code, and record which authority decided each pair so the
   audit answers *why* rather than just *what*.

The same shape applies to any hard external constraint (distinct tax ids,
mutually exclusive roles): express it as a veto, apply it after the journal, and
let a human override it.

## Recording without applying is not a middle ground

Once `same` is a max-weight edge, storing a verdict you don't intend to apply
means it applies itself on the next rebuild. There is no "keep it as an opinion"
state. A verdict you don't want must be **discarded**. Say this out loud to
anyone building a review UI — "save without applying" is an obvious-looking
button that quietly schedules a merge.

## Bitemporal membership

Membership is a period, not a pointer:

```sql
create table lineage.entity_memberships (
  record_id   uuid not null,
  master_id   uuid not null,
  valid_from  timestamptz not null,
  valid_to    timestamptz,
  reason      text,          -- 'merge' | 'split' | 'rebuild'
  decided_by  text
);
create unique index one_open_membership
  on lineage.entity_memberships (record_id) where valid_to is null;
```

`close_and_open` closes the current row (`valid_to = t`) and opens the new one
(`valid_from = t`) **in that order**, so the partial unique index is never
violated mid-operation. The index is what makes "one open membership per record"
an enforced invariant rather than a comment.

This buys `resolve_as_of(record_id, t)` — *which entity did this row belong to on
3 March?* — and the answer stays correct after a human edits the graph, which is
what makes historical reporting defensible.

## Call the merge primitive once, with every member

The docstring said it: *MERGE (many masters → one, **call once with all
records**)*. Two call sites passed only the pair — the adjudicator and the
reviewer's click handler. With chained merges that **undoes** earlier work: A~B
puts both under M1; then B~C moves only B, leaving A alone under M1.

Measured on one PERSON pass: of 21,633 journal `same` pairs, only 8,815 (40.7%)
were still co-clustered in the applied state. Nothing failed loudly — the journal
was always correct, only the *applied* state rotted, and a full re-cluster healed
it, which is exactly why it went unnoticed for weeks.

Guard it with the journal-survival check in `validation.md`, and make the
primitive's signature take a collection so the pairwise call is not expressible.

## Reversal, never deletion

Reversal sets `reverted_at` / `reverted_by` and leaves the original row as
forensic evidence. Every applied link carries `method`
(`auto_threshold` / `llm:<model>` / `reviewer:<user>`), `confidence`, and the
evidence that justified it — the context values used, the variant pair that
scored, the model's text.

The test of this layer is a question from someone who wasn't there: *why does the
system believe A and B are the same person?* If answering requires re-running the
pipeline or reading the code, the lineage is incomplete.

## Derived stores lag — make the lag visible

If the numbers are served from a derived store (graph, warehouse, dashboard
cache) while decisions land in PostgreSQL, then a decision is instantly visible
on the review screen and invisible everywhere else until the derived stages run.
That is the correct architecture — one source of truth, derived views — but it is
*silent*, and a reviewer who sees no change clicks merge again.

Surface a drift counter (`n` decisions since last publish), show it on the screens
where decisions are made, and give them an explicit "publish" action plus an
optional scheduled rebuild that no-ops when nothing is pending.
