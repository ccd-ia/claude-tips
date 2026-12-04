---
name: pg-domain-model
description: >
  Model a problem domain BEFORE partner data arrives, when the problem type is
  known (container terminal optimization, electoral anomaly detection, case
  prioritization, supply chain, corridor logistics): define entities, events,
  states, dynamics, decisions, objectives and constraints, so the later work
  is ETL design and parameter fitting. Triggers on "model this domain",
  "define the ontology for this problem", "we know the problem type, set up
  the conceptual model", "what entities and events do we need for container
  terminal / electoral / case prioritization", "prepare the domain model
  before data arrives", "design the observation model", "what would we need to
  model X", "let's think through the structure of this problem", or a new
  client with a familiar problem and no data yet. Data already in hand:
  pg-data-discovery. Data in PostgreSQL and the user wants ML: pg-ml-pipeline.
effort: high
---

# Domain Modeling: From Problem Knowledge to Formal Ontology

This skill captures the abstract process of modeling a problem domain —
defining what exists, what happens, how things evolve, what can be controlled,
and what we're trying to achieve. The output is both a human-readable domain
specification and machine-ready artifacts (schemas, experiment configs,
dashboard scaffolds) that the downstream skills consume.

## Pipeline Orchestration (downstream constraint)

This skill produces a design artifact (a domain model), not pipeline code — but the downstream skills that consume the model (`pg-data-discovery`, `pg-data-stabilize`, `pg-ml-pipeline`, `ml-implement`, `or-implement`) will wrap the implementation in **Dagster** (default) or **Snakemake** with **dbt** as the SQL transformation layer. Model the domain with that in mind: entity tables become dbt sources, state transitions become staging models, and aggregated views become marts — this keeps the eventual translation to dbt models straightforward. See `pipeline-check/references/orchestration-standard.md`.

## Philosophy

The problem structure exists before the data. A container terminal has
containers, vessels, and yard blocks regardless of what CSV format the
partner uses. Electoral monitoring involves sections, voters, and
irregularity events regardless of how INE structures its databases.

By modeling the domain first, we separate two concerns that are usually
entangled: *understanding the problem* (domain modeling) and *processing
the partner's data* (ETL). When these are separate, the ETL becomes a
mapping exercise ("their column X maps to our entity attribute Y") rather
than a design exercise.

This also means the presentation layer — dashboards, slides, notebooks —
can be scaffolded before data arrives, because the KPIs, visualizations,
and narrative structure come from the domain model, not from the data.

## The Abstract Process

Every domain modeling session follows the same ten-step process. The steps
build on each other — each one uses the outputs of the previous ones.

Read `references/domain_modeling_process.md` for the detailed methodology
with examples and prompting guidance for each step.

### Step 1: System Boundary

Define what's inside the model and what's outside. This is the most
important and most neglected step.

- What system are we modeling?
- Where does it start and end? (physical, temporal, organizational)
- What do we treat as exogenous (given from outside)?
- What do we treat as endogenous (produced by the system)?

Output: a boundary diagram (text or mermaid) and a prose description.

### Step 2: Entities

Identify the things that persist across time. Each entity must have a
stable identifier and a lifecycle within the system boundary.

- What are the primary entities? (the things we decide about)
- What are the secondary entities? (things that interact with primary entities)
- What are the reference entities? (infrastructure, geography, catalogs)
- What identifies each entity uniquely?

Output: entity catalog with types, identifiers, and relationships.

### Step 3: Events

Identify what happens to entities. Events are the atomic observations
of the system — time-stamped, attributable to an entity.

- What are the domain events? (things that happen in the real world)
- What are the observation events? (when we learn about domain events)
- What is the expected reporting delay per event type?
- What attributes does each event carry?

Output: event catalog with types, expected attributes, and reporting delays.
This directly maps to `ontology.events` with `occurred_at` and `knowledge_date`.

### Step 4: State Variables

Identify what characterizes an entity at a point in time.

- What attributes define an entity's current state?
- Which attributes change over time? (→ state_change events)
- Which are truly static? (→ entity attributes)
- What state transitions are possible? (→ state transition diagram)

Output: state variable catalog and state transition diagrams.
This maps to `ontology.entity_attribute_history`.

### Step 5: Dynamics

Model how the system evolves. All five layers are equally important:

**5a. State transitions**: the qualitative flow of entities through states.
DAGs or state machines showing allowed transitions and conditions.

**5b. Expected distributions**: the statistical structure of key quantities.
What distributions do we expect? (lognormal dwell times, Poisson arrivals,
etc.) These become validation checks when data arrives.

**5c. Temporal patterns**: rhythms and cycles in the system.
Weekday/weekend effects, seasonal patterns, institutional calendars
(election cycles, fiscal years, holiday periods).

**5d. Mathematical formulation**: the OR/optimization structure.
Objective functions, decision variables, constraints. This is where the
political content becomes explicit — different stakeholders produce
different objective functions.

**5e. Causal mechanisms**: how things cause other things.
Causal loop diagrams or DAGs showing the generative structure of the
system. Congestion → longer dwell → more reshuffles → higher cost.
These are hypotheses to be tested when data arrives.

Read `references/dynamics_layers.md` for detailed guidance on each layer.

Output: dynamics specification with all five layers documented.

### Step 6: Decisions

Identify what can be controlled and by whom.

- What are the decision variables? (things someone can change)
- Who makes each decision? (operator, manager, regulator, algorithm)
- When must each decision be made? (→ defines as-of dates)
- What information is available at decision time? (→ constrains features)
- What is the capacity constraint? (→ determines evaluation metrics)

Output: decision catalog mapping to as-of dates and capacity constraints.

### Step 7: Objectives

Define what we're trying to achieve. This is inherently political.

- What does each stakeholder want to optimize?
- Where do objectives conflict?
- What is the operational objective? (the one the model will optimize)
- What are the fairness constraints? (equity across subgroups)
- How does the chosen objective encode a political choice?

Output: objective specification with stakeholder mapping.
This maps to `ml.label_definitions` and evaluation metrics.

### Step 8: Constraints

Identify the boundaries on what's possible.

- Physical constraints (yard capacity, berth length, processing time)
- Institutional constraints (regulations, working hours, legal requirements)
- Political constraints (budget visibility, stakeholder sensitivities)
- Data constraints (what can we realistically observe?)

Output: constraint catalog classified by type.

### Step 9: Observation Model

Define what data we expect to see — this bridges the domain model to
the data pipeline.

- For each entity: what data sources would contain it?
- For each event: what records would generate it?
- What is the expected data granularity? (row per container? per movement?)
- What are the expected data quality issues?
- What is the expected reporting delay per event type?
- What columns would we need from the partner?

Output: observation model specification. This becomes the ETL design
brief when partner data arrives — a mapping from expected data structure
to the ontology.

### Step 10: Presentation Layer

Scaffold the deliverables for different audiences.

- Executive audience: which KPIs, what narrative arc, what decision support?
- Technical audience: which analyses, what reproducibility artifacts?
- Operational audience: which dashboards, what alert thresholds?

Read `references/presentation_patterns.md` for audience-specific patterns.

Output: presentation scaffolds (org-mode for reports/slides, dashboard
specifications, notebook outlines).

## Outputs

The skill produces two categories of artifacts:

### Human artifacts (domain specification document)

An org-mode file (`domain_model.org`) that documents all ten steps.
This is the primary output — a versioned, editable domain specification
that serves as:
- Communication tool with the partner ("here's how we understand your system")
- Design brief for the data team ("here's what we need from the data")
- Reference for the ML pipeline ("here's the problem structure")
- Reusable asset for similar future projects

### Pipeline artifacts (schemas and configs)

Generated from the domain specification:
- `ontology_scaffold.sql` — CREATE TABLE statements for entities, events,
  and state_change event templates
- **greenfield-seed appendix** — appended to `domain_model.org` itself:
  commented candidate `problem_type` / `cohort_config` / `label_config` /
  feature sketches derived from the domain's entities, events, and decisions.
  This is **raw material for `ml-formalization`**, not a runnable config —
  `ml-formalization` owns operationalizing it into a greenfield-format config
  (see ADR `docs/adr/0001-triage-pg-as-ml-substrate.md`).
- `etl_mapping_template.org` — a blank mapping template ready to fill in
  when partner data arrives
- `dashboard_spec.yaml` — KPI definitions, chart types, and data requirements
- `presentation_outline.org` — slide deck and report structure

Run the generator:

```bash
python3 scripts/domain_to_pipeline.py \
    --domain-model domain_model.org \
    --output-dir ./pipeline_artifacts/
```

## Saving and versioning domain models

Completed domain models are saved in the `domains/` directory of this skill
(or in a project-specific location). Each domain model is a directory:

```
domains/
├── container_terminal/
│   ├── domain_model.org          ← the full spec (+ greenfield-seed appendix)
│   ├── ontology_scaffold.sql     ← generated schemas
│   ├── CHANGELOG.md              ← version history
│   └── instantiations/
│       ├── ssamm_manzanillo.org  ← client-specific adaptation
│       └── ciit_salina_cruz.org  ← another client
├── electoral_monitoring/
│   ├── domain_model.org
│   └── instantiations/
│       └── derfe_2024.org
└── case_prioritization/
    ├── domain_model.org
    └── instantiations/
        └── fiscalia_cdmx.org
```

When starting a new project in a known domain, copy and adapt the domain
model rather than starting from scratch. The `instantiations/` directory
captures client-specific deviations from the base model.

When starting a project in a NEW domain, the interactive builder walks
through the ten steps and produces a new domain model from scratch.

## Interactive builder

This builder is **propose-first**: Claude drafts structures from domain priors and
the user refines. When you'd rather draw the ontology *out of the user* — ask-first,
one question at a time, with the bitemporal `occurred_at`/`knowledge_date` columns
drilled per event type — run the **`grill-ontology`** skill first; it interviews and
hands back confirmed entity/event catalogs that this skill then scaffolds.

For new domains, the skill walks through each step interactively:

1. Ask the user to describe the system in 2-3 sentences
2. Propose entities based on general knowledge of the domain
3. Propose events and their expected attributes
4. Propose state variables and transitions
5. Discuss each dynamics layer, proposing structures and asking for refinement
6. Identify decisions, objectives, and constraints through dialogue
7. Propose the observation model (what data we'd expect)
8. Scaffold the presentation layer based on identified audiences
9. Generate the domain_model.org and pipeline artifacts
10. Save to the domains/ directory

At each step, Claude uses general knowledge about the domain (from training
data, OR literature, systems theory) to propose structures, and the user
refines. The user should never face a blank page.

## Connecting to downstream skills

```
pg-domain-model
    │
    │  Output: domain_model.org (+ greenfield-seed appendix) + ontology_scaffold.sql
    │
    │  (partner data arrives)
    ▼
pg-data-discovery
    │  Input: ontology_scaffold.sql tells it what schemas to create
    │  Input: etl_mapping_template.org guides the raw → clean transformation
    │  The ETL is now a MAPPING exercise, not a design exercise
    ▼
ml-formalization
    │  Input: the greenfield-seed appendix (candidate cohort/label/features)
    │  Formalizes the problem and operationalizes it into a
    │  greenfield-format config (any path; `triage run` takes it as an argument)
    ▼
pg-ml-pipeline
    │  Authors the config's cohort_config / label_config / feature blocks
    │  against the clean.*/ontology.* tables → runs on triage-pg (triage.*)
    ▼
pg-data-stabilize
    │  Input: observation model tells it what contracts to define
    │  Input: expected distributions become validation checks
    ▼
Production
```
