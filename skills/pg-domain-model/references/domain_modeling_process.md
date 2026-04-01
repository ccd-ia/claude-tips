# Domain Modeling Process: Detailed Methodology

This document expands each step of the abstract process with guidance
on how to think, what to ask, and what patterns to look for.

## Step 1: System Boundary

The boundary is the most important decision because it determines what
you model and what you ignore. Getting it wrong means either modeling
too much (expensive, slow, overfit) or too little (missing key dynamics).

### How to think about it

Draw a box. Everything inside the box is endogenous — your model explains
it. Everything outside is exogenous — your model takes it as given.

Typical boundary decisions:

| Inside (endogenous) | Outside (exogenous) |
|---|---|
| Container movements in the yard | Global shipping demand |
| Inspection outcomes | Government inspection policy |
| Yard congestion levels | Vessel arrival schedule (partially) |
| Worker allocation decisions | Labor regulations |

### Questions to ask

- "If I were standing inside this system, what would I see happening?"
- "What enters the system from outside?" (inputs, arrivals, external events)
- "What leaves the system?" (outputs, departures, completed cases)
- "What can I control from inside?" (decisions)
- "What is given to me from outside?" (parameters, policies, demand)

### Output format

```org
** System Boundary

*** Description
The system models [brief description of the system].

*** Inside the boundary (endogenous)
- [list of things the model explains]

*** Outside the boundary (exogenous)
- [list of things taken as given]

*** Entry points
- [how things enter the system: vessel arrival, case filing, voter registration]

*** Exit points
- [how things leave: container departure, case resolution, election completion]

*** Boundary diagram
#+begin_src mermaid
graph LR
    External1[Vessel Schedule] -->|arrival| System[Container Terminal]
    External2[Customs Policy] -->|regulations| System
    System -->|departure| External3[Inland Transport]
    System -->|reports| External4[Port Authority]
#+end_src
```

## Step 2: Entities

### How to think about it

Entities are *nouns* — things that persist across time and have identity.
A container is an entity. A container movement is not (it's an event).

Three tiers:

**Primary entities**: the things we make decisions about or predict over.
These become rows in `ontology.entities`.

**Secondary entities**: things that interact with primary entities but
aren't the focus of prediction. Often become attributes or reference data.

**Reference entities**: infrastructure, geography, catalogs. These define
the space in which primary entities operate. Often become PostGIS layers
or lookup tables.

### Entity identification test

For each candidate entity, ask:
1. Does it persist across time? (if no → probably an event)
2. Can we observe it at multiple time points? (if no → probably an attribute)
3. Does it have a stable identifier? (if no → need to construct one)
4. Do things *happen to it*? (if no → probably a reference/catalog)
5. Do we make decisions about it? (if yes → likely primary)

### Output format

```org
** Entities

*** Primary Entities
| Entity Type | Identifier | Lifecycle | Attributes |
|-------------+------------+-----------+------------|
| container   | booking_id | arrival → departure | origin_port, commodity, weight |
| vessel      | IMO_number | approach → departure | flag, capacity, line |

*** Secondary Entities
| Entity Type | Identifier | Relationship to Primary |
|-------------+------------+------------------------|
| truck       | plate_number | picks up containers |
| customs_officer | badge_id | inspects containers |

*** Reference Entities
| Entity Type | Spatial? | Description |
|-------------+----------+-------------|
| berth       | yes (line) | Where vessels dock |
| yard_block  | yes (polygon) | Where containers are stored |
| gate        | yes (point) | Entry/exit points |
```

## Step 3: Events

### How to think about it

Events are *verbs* — things that happen to entities at specific times.
Every event has: who it happened to (entity), what happened (type),
when it happened (occurred_at), when we learned about it (knowledge_date),
and details (attributes).

The gap between occurred_at and knowledge_date is the **reporting delay**.
This must be estimated per event type because it directly affects what
information is available at prediction time.

### Event identification patterns

| Pattern | Examples |
|---|---|
| State transitions | arrival, departure, inspection_start, inspection_end |
| Measurements | weight_measurement, temperature_reading |
| Decisions | inspection_assigned, priority_changed |
| External triggers | regulation_change, alert_issued |
| Attribute changes | classification_updated, address_changed |

### Output format

```org
** Events

| Event Type | Entity | Attributes | Avg Reporting Delay |
|------------+--------+------------+--------------------|
| arrival | container | berth, ETA, vessel_id | 0-2 hours |
| inspection_start | container | inspector_id, type | 0-4 hours |
| inspection_result | container | result, findings | 1-3 days |
| yard_move | container | from_block, to_block | 0-1 hour |
| gate_out | container | truck_id, destination | 0-30 min |
| state_change | container | attribute, old, new | varies |
```

## Step 4: State Variables

### How to think about it

State variables answer: "if I freeze time, what do I need to know about
this entity to understand its situation?"

Some state variables are *truly static* (a container's physical dimensions).
Some are *slowly changing* (a shipper's risk classification). Some are
*rapidly changing* (a container's location in the yard).

Slowly and rapidly changing variables should be tracked as state_change
events so the entity_attribute_history view provides point-in-time correctness.

### State transition diagrams

For each primary entity, draw the allowed state transitions. These
become validation rules (a container can't go from "departed" to "arriving")
and feature engineering inputs (how long has it been in each state?).

```org
** State Variables

*** Container states
#+begin_src mermaid
stateDiagram-v2
    [*] --> approaching
    approaching --> at_berth: vessel_berths
    at_berth --> on_yard: discharged
    on_yard --> in_inspection: inspection_start
    in_inspection --> on_yard: inspection_complete
    on_yard --> at_gate: gate_out_assigned
    at_gate --> departed: gate_out
    departed --> [*]
#+end_src

*** Static attributes (never change)
- container_type (20ft, 40ft, reefer)
- tare_weight

*** Slowly changing attributes (tracked as state_change events)
- risk_classification (updated based on inspection history)
- shipper_standing (updated by customs)

*** Rapidly changing (tracked as events, not attributes)
- yard_position (tracked by yard_move events)
- inspection_status (tracked by inspection events)
```

## Step 5: Dynamics

See `references/dynamics_layers.md` for the full treatment of all five layers.

## Step 6: Decisions

### How to think about it

Decisions are the *levers* — what can someone (or an algorithm) change?
Each decision has a decision-maker, a timing constraint, an information
set (what's known at decision time), and a capacity constraint.

The timing constraint defines the **as-of date** for ML predictions.
The information set constrains which features are available.
The capacity constraint determines the evaluation metric.

### Output format

```org
** Decisions

| Decision | Who Decides | When | Available Info | Capacity |
|----------+-------------+------+----------------+----------|
| Which containers to inspect | Customs | At arrival | Pre-arrival docs, history | 10% of arrivals |
| Where to stack container | Yard planner | At discharge | Container attrs, yard state | All positions |
| Which berth for vessel | Port authority | 24h before arrival | Vessel schedule, berth status | N berths |
```

## Step 7: Objectives

### How to think about it

Different stakeholders have different objectives. These conflicts are
not bugs — they're the political content of the problem. Making them
explicit is essential for honest modeling.

The operational objective (what the model optimizes) is a *choice*. It
should be documented as a choice, not presented as the natural or obvious
objective.

### Output format

```org
** Objectives

*** Stakeholder objectives
| Stakeholder | Wants to maximize/minimize | Tension with |
|-------------+---------------------------+-------------|
| Port operator | Throughput, revenue | Quality, safety |
| Customs | Interception rate | Processing speed |
| Shipper | Speed, predictability | Cost |
| Regulator | Compliance, fairness | Efficiency |

*** Operational objective (chosen)
Minimize total container dwell time subject to customs inspection requirements.

*** Why this objective (political content)
This objective prioritizes shipper satisfaction and port throughput over
customs interception rate. An alternative formulation that maximizes
interception rate would produce a different model that flags more containers
for inspection, increasing dwell time.

*** Fairness constraints
Model performance must be audited across origin countries to prevent
systematic discrimination.
```

## Step 8: Constraints

Constraints define the boundaries of what's feasible. Four types interact:

- **Physical constraints**: yard capacity, berth count, crane reach, processing
  time. These are hard — the system cannot violate them.
- **Institutional constraints**: inspection rate minimums, working hours, legal
  requirements, trade agreements. Hard but changeable through policy.
- **Political constraints**: budget transparency, stakeholder sensitivities,
  public perception. Soft — violating them has political cost, not physical
  impossibility.
- **Data constraints**: sensor coverage gaps, recording delays, system
  boundaries. These limit what we can observe, not what exists.

Each constraint should be classified as hard or soft, connected to the
mathematical formulation from Step 5d, and linked to whoever enforces it.
Constraints that change over time (e.g., seasonal staffing) need temporal
annotation.

See `references/observation_model.md` for detailed constraint modeling
guidance with examples.

### Output format

```org
** Constraints

| Constraint | Type | Hard/Soft | Expression | Enforced By | Temporal |
|------------+------+-----------+------------+-------------+----------|
| Yard capacity | Physical | Hard | occupancy ≤ 4000 TEU | Physics | Constant |
| Inspection rate | Institutional | Hard | inspected ≥ 20% | Customs | Policy review |
| Budget visibility | Political | Soft | reports must be public | Board | Annual |
| TOS coverage | Data | Hard | only yard moves recorded | System | Until upgrade |
```

## Step 9: Observation Model

The observation model bridges the domain to the data pipeline. For each
entity and event, it specifies: what data source would contain it, what
format, what granularity, what columns, and what quality issues to expect.

The critical distinction is `knowledge_date` (when the system learned about
an event) vs `occurred_at` (when it actually happened). This gap — the
reporting delay — determines what information is available at prediction
time. Features must use `knowledge_date < as_of_date`. Labels use
`occurred_at`.

This step produces the ETL design brief: when partner data arrives, the
ETL becomes a mapping exercise from their columns to your ontology, not a
design exercise from scratch.

See `references/observation_model.md` for the detailed methodology with
examples and data quality patterns.

## Step 10: Presentation Layer

Different audiences need different deliverables from the same domain model.
Executives need KPIs and decision slides. Technical teams need reproducible
notebooks. Operations needs dashboards with alerts. The domain model's
entities, events, and objectives directly determine what each deliverable
contains — the presentation layer can be scaffolded before data arrives.

See `references/presentation_patterns.md` for audience-specific patterns
and templates.

## How the steps connect

The ten steps are not strictly sequential — they inform each other
iteratively:

- **Steps 1-4** (boundary, entities, events, states) define the *ontology*
- **Step 5** (dynamics) defines *how the system behaves*
- **Steps 6-8** (decisions, objectives, constraints) define *the problem*
- **Step 9** (observation model) defines *what data we expect*
- **Step 10** (presentation) defines *what we deliver*

The first pass through all ten steps produces a draft. Subsequent passes
refine: discussing dynamics often reveals missing entities, defining the
observation model often reveals missing events, and specifying objectives
often clarifies the system boundary.
