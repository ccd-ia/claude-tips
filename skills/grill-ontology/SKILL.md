---
name: grill-ontology
description: >
  Ask-first interview that elicits a domain ontology FROM the user — entities,
  event types, attributes, relationships, states, and (the crux) the bitemporal
  columns occurred_at/event_date vs knowledge_date — one question at a time,
  then hands a structured ontology to pg-domain-model to scaffold. Use when the
  user wants to "model the ontology", "figure out the entities and events",
  "what are the event types", "get the temporal columns right", "define
  knowledge_date vs event date", "interview me about the domain", "point-in-time
  / as-of correctness", "avoid label leakage in the schema", or is about to run
  pg-domain-model but wants the ontology drawn out of their own operational
  knowledge instead of proposed from the agent's priors. Do NOT use for the
  propose-first domain model where the agent drafts and the user refines (that
  is pg-domain-model), for a generic plan/design interview (grill-me), for a
  glossary of terms into CONTEXT.md (grill-with-docs), or for ML problem
  formalization (ml-formalization).
allowed-tools: Read Grep Glob Bash Write Edit
argument-hint: "[domain or problem]"
effort: high
---

# Grill Ontology

An **ask-first** interview that draws the domain ontology out of *your* operational
knowledge — the entities, event types, their attributes and relationships, the
state variables, and above all the **temporal columns** that make features and
labels point-in-time-correct. The confirmed ontology is handed to
`pg-domain-model` for scaffolding (`ontology_scaffold.sql`, `domain_model.org`).

## Prime directive: ASK, do not propose

This skill is the deliberate **inverse** of `pg-domain-model`'s interactive
builder. `pg-domain-model` proposes entities/events from the agent's training
priors and asks you to refine ("the user should never face a blank page"). That
is fast, but it guesses — and guessing is dangerous exactly where domains are
proprietary and where temporal semantics live.

Here, **do not propose the ontology from priors.** Ask the user. Extract their
model. You may *offer neutral options* to sharpen a fuzzy answer ("is the unit a
shipment or a container?"), but you never hand them a pre-built entity list. When
existing code or data can answer a question, verify against it instead of asking
(see *Verify against reality*).

## Why the temporal columns are the point

Every event carries **two** times, and conflating them silently leaks the future:

- **Valid time** — `occurred_at` / `event_date` / `as_of_date`: when the fact
  became true in the modeled world.
- **Transaction (knowledge) time** — `knowledge_date` / `recorded_at`: when the
  fact became known to *your* system.

The **reporting delay** is `knowledge_date − occurred_at` (often > 0; sometimes
large). Point-in-time correctness: a feature or label computed as-of prediction
date `T` may only read rows with **`knowledge_date ≤ T`** — even if their
`occurred_at` was earlier. Gate on `occurred_at` alone and you use facts that had
*happened* but were not yet *known* at `T`: classic label/feature leakage. This
is the backbone of Triage / featurizer as-of joins and of `pg-domain-model`'s
`ontology.events (occurred_at, knowledge_date)`.

## Workflow Phases

Walk these in order. One question at a time; wait for each answer.

### Phase 0: Frame (2–3 questions)

- What decision or prediction is this ontology for? What is the unit of analysis
  (the thing you score / decide about)?
- Is there existing data or code (raw tables, CSVs, a schema, a prior model)? If
  so, note it — you will verify claims against it rather than asking blind.
- What is the time grain (per event? daily snapshot? per as-of date)?

### Phase 1: Entities (one entity at a time)

For each entity the user names, resolve fully before moving on:
- Is it **primary** (decided-about), **secondary** (interacts with primary), or
  **reference** (catalog / geography / infrastructure)?
- What **stable identifier** picks out one instance? Is it a natural key or a
  surrogate? Is it stable over time, or does it get re-issued?
- What is its **lifecycle** within the system boundary (when does an instance
  enter and leave)?

Do not accept "we have customers and orders" and move on — pull the ID and
lifecycle for each.

### Phase 2: Event types (one event type at a time)

For each thing that happens:
- Which **entity** does it attach to? (an event is time-stamped and attributable)
- What **attributes** does the event carry?
- Is it a **domain event** (something happened in the world) or an **observation
  event** (you learned something)? This split foreshadows Phase 3.
- Rough **volume / frequency** (helps sanity-check later feature intervals).

### Phase 3: Temporal columns — the crux (per event type)

This is why the skill exists. For **each** event type, run the bitemporal battery:
- Does the source carry an **occurrence** time (when it happened) AND a
  **recorded/known** time (when it entered your records)? Name both columns.
- If only one exists: which one is it? Can the other be reconstructed (a filing
  date vs an incident date; a load/ETL timestamp; a `created_at`)?
- What is the typical and the **maximum reporting delay** (`knowledge_date −
  occurred_at`)? Is it bounded?
- Are there **corrections / restatements** — a value known at `T1` later revised
  at `T2`? If so, both versions must survive (a new `knowledge_date`, not an
  overwrite).
- **As-of check:** "At scoring date `T`, which columns may a feature read?"
  Confirm the answer is *`knowledge_date ≤ T`*, not `occurred_at ≤ T`.

Worked example (facility inspections):
> entity `facility`; event type `inspection`; `occurred_at = inspection_date`
> (when the inspector visited), `knowledge_date = result_entered_date` (when the
> outcome was keyed in — often days later). Reporting delay ≈ 3–10 days. A result
> can be **overturned on appeal**, so an inspection may have two rows with
> different `knowledge_date`s. A model scoring on `2024-06-01` may only use
> results with `result_entered_date ≤ 2024-06-01`.

### Phase 4: State & attribute history

- Which entity attributes are **static** (→ entity attributes)?
- Which **change over time** (→ `state_change` events with their own
  `occurred_at`/`knowledge_date`)? → `ontology.entity_attribute_history`.
- What state **transitions** are allowed?

### Phase 5: Relationships / edges

- How do entities connect (belongs-to, routes-through, supplies)? These become
  the featurizer entity graph / as-of join paths.
- If the domain is genuinely relationship-heavy (networks, corridors, supply
  chains), flag that Apache **AGE** (Cypher-in-Postgres) may fit — but keep it
  table-first unless explicit edges dominate.

### Phase 6: Identifiers & keys

- Natural key vs `source_id` per entity/event; uniqueness constraints; how
  cross-source IDs reconcile.

### Phase 7: Cohort & label seam (light touch)

Just enough to hand downstream — do **not** formalize the ML problem here:
- Who is in the **cohort** (which entities get scored, as of which dates)?
- What is the **outcome** (realized result of the decision) and the **label**
  (the forward-looking target)? What is the label's **date** and horizon?

Deep formalization is `ml-formalization`'s job; you only capture the seam so the
ontology carries the columns it will need.

### Phase 8: Synthesis

Present the elicited ontology back for confirmation:
- **Entity catalog** — type, identifier, lifecycle.
- **Event-type catalog** — attached entity, attributes, **`occurred_at` column,
  `knowledge_date` column, reporting delay, corrections?**
- **State variables**, **relationships**, **cohort/label seam**.
Ask: "Is there an entity, event type, or a knowledge/occurrence date I did not
ask about?"

## Verify against reality

If Phase 0 surfaced existing data or code, **verify instead of asking** where you
can:
- `Read`/`Grep`/`Glob` a schema, models, or ETL to confirm entity/column names.
- If raw tables exist and `PGDATABASE`+`PGHOST` or `DATABASE_URL` is set, you may
  `psql` to profile candidate date columns (min/max, null rate, `occurred_at` vs
  a load timestamp) — env-first, per the DB rules. If neither is set, ask; do not
  guess a connection.

## Stopping criteria

Complete when ALL hold:
1. Every entity has a type, a stable identifier, and a lifecycle.
2. Every event type has its attached entity, attributes, and **both** temporal
   columns resolved (or an explicit reconstruction plan for a missing one).
3. Reporting delay and correction behavior are known per event type.
4. The user confirmed the Phase 8 synthesis.
5. You could hand `pg-domain-model` a filled entity + event catalog with zero
   temporal ambiguity.

## Output & handoff

Produce a structured ontology summary (the Phase 8 catalogs). Then:
- **Hand off to `pg-domain-model`** — it turns the confirmed catalogs into
  `ontology_scaffold.sql` + `domain_model.org` (its Steps 2–3 onward + the
  greenfield-seed appendix). You supplied the *content*; it does the scaffolding.
- Optionally capture resolved domain terms into `CONTEXT.md` (the
  `grill-with-docs` glossary format) so the vocabulary is durable.

## Integration with Other Skills

| Related Skill | Relationship |
|---|---|
| `pg-domain-model` | **Downstream (primary)** — consumes the confirmed entity/event catalogs and scaffolds them. This skill is its ask-first front end; pg-domain-model is propose-first + scaffolder. |
| `grill-me` | **Sibling** — same one-question-at-a-time discipline, but for a generic plan/design, not a typed ontology. |
| `grill-with-docs` | **Sibling** — interview that captures term *glossaries* into CONTEXT.md. Pair it to persist vocabulary; this skill captures the full typed + temporal ontology. |
| `pg-data-discovery` | **Downstream** — materializes `ontology.entities`/`ontology.events` from real data once the model exists. |
| `ml-formalization` | **Downstream** — formalizes cohort/label/temporal-validity into a greenfield-format config; consumes the cohort/label seam from Phase 7. |
| `featurizer-dfs` | **Downstream** — the Phase 5 relationships become its entity graph for as-of feature synthesis. |

## Critical Reminders

1. **Ask, never propose the ontology** — offer neutral options to sharpen, but the
   entities/events come from the user, not the agent's priors. (This is the whole
   reason the skill exists separately from `pg-domain-model`.)
2. **One question at a time** — never dump a battery. Wait for each answer.
3. **Never let an event type pass with one date** — every event has both an
   occurrence time and a knowledge time; resolve both or record the reconstruction.
4. **Follow up on vagueness** — "we have a date column" is not an answer; is it
   valid time or transaction time?
5. **Verify against data/code** when it exists, rather than asking blind.
6. **Synthesize before stopping** — end with the entity + event-type catalogs and
   the explicit `knowledge_date`/`occurred_at` per event type.
