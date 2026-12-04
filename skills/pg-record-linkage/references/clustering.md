# Clustering — from pairs to entities

Scoring produces edges. Something has to turn edges into groups, and that choice
matters more than most of the scorer.

## Union-find fails on name data

Transitive closure has no notion of *how strongly* two nodes are connected: one
weak edge welds two communities permanently. With Mexican names — where thousands
of people legitimately share "José Luis" or "García" — this produces a **blob**.

Measured: 45% of the corpus (19,660 records) landed in one component headed by
"José Luis".

A blob is not a cosmetic problem. A master entity that fuses hundreds of people
attributes all of their donation history to each of them, and every aggregate
computed downstream is wrong in a way no downstream test will catch.

## Use community detection

Leiden (or Louvain) optimizes modularity and accepts a resolution parameter, so
edge *weight* and community structure decide the boundary rather than mere
connectivity. Substituting it for union-find:

| | Before (union-find) | After (Leiden) |
|---|---|---|
| PERSON | 38,594 components, blob of 19,660 | 1,105 communities, largest 13 |
| ORGANIZATION | 1,352 | 130 |

Practical notes:

- **Weights matter** — feed the similarity score as the edge weight, not a
  binary edge, or you have re-implemented union-find with extra steps.
- **Journal edges enter here.** A human "same" verdict is an edge of maximum
  weight (1.0), so it survives clustering even when the matcher never proposed
  the pair. A "different" verdict is a veto applied before clustering.
- **Determinism** — fix the random seed and record it. A clustering that
  reshuffles between runs makes every diff unreadable and every regression test
  flaky.
- **Cluster per entity type**, never across types. Cross-type edges are almost
  always a bug in candidate generation.

## Diagnosing a bad clustering

Run these every time, as pipeline outputs rather than ad-hoc queries:

1. **Cluster size histogram** and the largest cluster's members. Anyone can read
   a top-10 list of the biggest clusters and spot a blob instantly; no metric
   substitutes for looking at it.
2. **Singleton rate** — a sudden jump means candidate generation or the gate
   over-tightened.
3. **The conserved quantity** (see `validation.md`) before and after.
4. **Journal survival** — the fraction of journal "same" pairs that are actually
   co-clustered. This should be 100%; anything less means positive links aren't
   reaching the clusterer or merges are being applied pairwise.

A cluster whose members share only a common given name and no rare token is the
signature of a missing subset gate — see `scoring-and-gates.md`.

## Resolution sweeps are cheap; run them

Because gates and resolution apply at cluster time, a sweep costs a re-cluster
(~minutes), not a re-score (~hours). Sweep, tabulate largest-cluster size and
master count per setting, and pick from the table. Record the table in the
methodology document — it is the evidence for the parameter, and the next person
to ask "why 7.0?" deserves an answer better than "it worked".

## Stability across rebuilds

Clusters get new surrogate ids on every rebuild. Anything that must survive
(human decisions, external references, published entity ids) has to key on
something stable — a natural key or a content hash — not on the cluster id. See
`decision-journal.md`; this is the same failure in a different costume.
