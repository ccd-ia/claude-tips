# Spanish and Mexican name data

Most off-the-shelf matching advice assumes an English name model: one given
name, one surname, stable order. Spanish naming breaks all three assumptions, so
defaults are not merely suboptimal — several of them are wrong in ways that
produce confident false merges.

## Surname order *is* identity

A person carries `nombre(s) + apellido paterno + apellido materno`. The two
surnames are not interchangeable:

```
Eugenio Sada Garza   ≠   Eugenio Garza Sada
```

These are different people, frequently in the same family, frequently both
donors. Every order-invariant metric — token sort ratio, token set ratio, bag of
words, sorted-token hashing — scores them 1.0.

**Rule**: detect "same token set, different order" (`same_set_diff_order`) and
make it a gate that forbids auto-merge, routing the pair to human review. Do not
auto-reject either; sources do sometimes transpose surnames by data-entry error.
This is a case where only a human (or a second identifier like RFC or birth
date) can settle it.

## A person appears with a variable number of surnames

The same individual shows up as:

```
María Murra
María Murra Lascurain
María Guadalupe Murra Lascurain
M. Murra L.
```

Consequences to design for:

- Blocking keys must be emitted for *every* non-first token, not the last one
  (see `blocking.md`) — otherwise the first two never become candidates.
- Containment is common and legitimate, which is exactly why the subset gate
  needs a rare-token anchor rather than a blanket allow or deny.
- Length-normalized string metrics penalize these pairs; the partial-ratio
  component exists to compensate.

## Compound given names and particles

- Compound given names are one unit: "José Luis", "María Fernanda", "Juan
  Carlos". Splitting them makes "José Luis Garza" look like it shares a surname
  token "Luis" with unrelated people — and "José Luis" is precisely the name
  that headed a 19,660-record blob.
- Surname particles — `de`, `del`, `de la`, `de los`, `y` — attach to the
  following token: "de la Garza", "del Valle", "García y Robles". Treat the
  particle plus its head as one token, and never let a bare particle become a
  blocking key or carry IDF weight.
- Married-name forms ("María Garza de Sada") add a surname that is not the
  person's own. If the corpus contains them, they need an explicit rule; a
  matcher will otherwise read the husband's surname as evidence of identity.

## Accents, ñ, and case

Normalize aggressively for matching (fold accents, lowercase, collapse
whitespace and punctuation) but **keep the original string for display and
evidence** — a reviewer deciding a pair needs to see what was actually written,
including whether one source has accents at all. Sources that strip accents
entirely ("Jose Maria Lagüera" → "Jose Maria Laguera") are common; this is
noise, not signal.

Watch for double-encoding damage (`MarÃ­a`) surviving into the match layer. It
is a loading bug, and it belongs in the normalization contract's test suite.

## Phonetic encoders: fine for blocking, never for deciding

Soundex, Metaphone and Double Metaphone encode English phonology. Against
Mexican surnames they mis-collide on `rr`, `ñ`, `ll`, and `x` (Xóchitl, México,
Xavier), and they miss variants a Spanish speaker hears as identical.

That makes them wrong as a *decision* mechanism and perfectly fine as a *recall*
one. Metaphone over the first alphabetized token is a useful blocking key —
blocking proposes and scoring disposes, so a spurious phonetic collision costs
one cheap score computation, while a genuine catch ("Garcia" ~ "Garcria") would
otherwise be lost. The same encoder also works well as the secondary key for
subdividing an oversized common-surname block, where you need *some* stable
partition rather than a correct one.

What you must not do is let a phonetic match contribute to the score or satisfy
a gate. Its failure modes on Spanish aren't enumerable, so it cannot carry
evidential weight.

The genuine wins a Spanish-tuned encoder would give — `Xavier`/`Javier`,
`Iñaki`/`Inaki`, `Isabel`/`Ysabel`, `s`/`z`/`c` seseo variants — are real but
narrow. If you need them at scoring time, prefer a small explicit equivalence
table for the handful of known variants over a general phonetic algorithm.

## Organizations: legal-form suffixes

Mexican legal forms — `S.A. de C.V.`, `S. de R.L. de C.V.`, `S.C.`, `A.C.`,
`S.A.P.I. de C.V.`, `I.A.P.` — appear inconsistently and carry no identity.

- Strip them **before** blocking and scoring, matching the **longest pattern
  first** so `S.A. de C.V.` isn't half-consumed by an `S.A.` rule.
- Handle punctuation and spacing variants (`SA de CV`, `S.A de C.V`, `SAdeCV`).
- Their presence *inflates* similarity between unrelated orgs, since two long
  names share a long common tail. That is the reason organization thresholds may
  need to sit higher than person thresholds even though orgs are "more
  standardized" — the suffix mass is doing the scoring.

Also strip generic leading nouns for institutional entities: "Fundación",
"Instituto", "Consejo de Administración de", "Fondo de", "Programa de". Same
principle as the CRM stripper: what the source prepends to everything identifies
nobody.

The sharpest version of this problem is government and campus entities, where
the boilerplate is most of the string:

```
Gobierno del Estado de Durango
Gobierno del Estado de Sinaloa
```

Near-identical to any string metric — the four words that mean nothing outvote
the one word that is the entire identity. Strip institutional boilerplate before
scoring, not just before blocking, or the scorer is measuring the boilerplate.
The same shape appears in "Consejo de/del Campus X" (noise) versus the campus
name (identity).

## Institutional noise tokens

CRM exports insert tokens that look like names but identify no one — measured on
one corpus: 7,216 occurrences of "cuenta administrativa"/"cta adm" and 7,976 of
"person". Build an explicit stripper list, keep it in config where a domain
expert can extend it, and log how many tokens it removed per run — a sudden
change in that count means the upstream export changed.

## Where to record all this

The normalization contract (which tokens are stripped, how particles attach, how
suffixes are removed) is used by blocking, scoring, *and* journal replay. If the
three drift apart, replayed decisions stop rejoining and human judgement silently
disappears. Put it in one module, give it a test suite with the cases above as
fixtures, and note the term definitions in the project's `CONTEXT.md`.
