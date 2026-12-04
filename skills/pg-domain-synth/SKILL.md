---
name: pg-domain-synth
description: >
  Generate realistic synthetic data from the domain_model.org that
  pg-domain-model produces, for partner demos, pipeline validation, proposal
  support or what-if analysis before real data arrives. Uses all five dynamics
  layers (state transitions, distributions, temporal patterns, mathematical
  formulation, causal mechanisms) in two modes: discrete-event simulation
  (faithful, for demos) or statistical sampling (fast, for pipeline tests).
  Triggers on "generate synthetic data", "create a demo", "simulate this
  domain", "show the partner what it would look like", "build a prototype with
  fake data", "test the pipeline with synthetic data", "run a what-if
  scenario", "populate the dashboard for the presentation", "create demo data
  for the proposal", "generate test data", "agent-based simulation", "simulate
  agents", "multi-agent". No domain model yet: run pg-domain-model first.
effort: high
---

# Synthetic Data Generation from Domain Models

This skill generates realistic synthetic data that looks, feels, and
behaves like the real data we expect from partners — before that data
arrives. The synthetic data is structurally faithful to the domain model:
entities follow the right lifecycles, events obey the right distributions,
temporal patterns modulate activity, and causal mechanisms produce the
right correlations.

## Pipeline Orchestration (hard requirement)

Synthetic data generation counts as pipeline code. The generator must run inside **Dagster** (default) or **Snakemake**, not as a hand-run `python generate_synthetic.py`. The synthetic dataset, validation checks, and load into the demo database are all Dagster assets / Snakemake rules — this keeps the "partner demo" reproducible and lets the team regenerate with a single command when the domain model evolves. dbt handles any SQL-side transformations on the synthetic data. See `pipeline-check/references/orchestration-standard.md` for the full contract.

## Use Cases

1. **Partner demo**: walk into the meeting with a working dashboard
   populated with data that matches their domain. The conversation shifts
   from "here's what we could do" to "here's what we will do."

2. **Pipeline validation**: run the entire pg-data-discovery → pg-ml-pipeline
   flow on synthetic data. If the pipeline breaks on synthetic data, it will
   break on real data.

3. **Proposal support**: include screenshots of populated dashboards and
   model outputs in proposals. Show capability, not just promises.

4. **What-if analysis**: explore scenarios by modifying generation parameters.
   "What happens if vessel arrivals increase 30%?" Generate the scenario,
   run it through the pipeline, observe the KPIs.

## Three Generation Modes

### Mode 1: Discrete-Event Simulation (DES)

Faithful simulation using SimPy. Entities are created, move through state
transitions, trigger events with realistic timing, and interact through
shared resources (berths, inspectors, yard space). Causal mechanisms produce
emergent correlations (congestion → longer dwell times) rather than
sampling them independently.

**When to use**: partner demos, what-if analysis for *process-oriented*
systems where entities flow passively through defined states (container
terminals, case processing pipelines, single-facility logistics).

**Speed**: slower (minutes to hours depending on simulation horizon and
entity count), but the data is structurally coherent.

### Mode 2: Statistical Sampling

Direct sampling from the distributions defined in the domain model.
Entities are created, events are assigned by sampling from marginal and
conditional distributions, temporal patterns applied as modulation.
Faster but less structurally coherent — correlations are imposed
statistically rather than emerging from mechanisms.

**When to use**: pipeline testing, quick prototyping, generating large
volumes for performance testing.

**Speed**: fast (seconds to minutes for millions of rows).

### Mode 3: Agent-Based Modeling (ABM)

Autonomous agents with strategies, interactions, and spatial behavior
using Mesa. Agents make independent decisions that interact — the macro
dynamics *emerge* from micro-level rules rather than being predefined.

**When to use**: systems where interesting dynamics come from multiple
autonomous decision-makers with conflicting objectives:
- Multi-port corridor optimization (CIIT) — shippers choose ports, ports
  compete, railroads allocate capacity
- Multi-echelon inventory (MEIO) — firms at different tiers make
  independent ordering decisions, demand propagates with bullwhip
- Electoral monitoring — voters with preferences influenced by neighbors,
  parties deploying resources, observers patrolling
- Supply chain networks — firms with strategies that interact through
  markets and logistics

**Speed**: moderate (minutes to hours). Slower than sampling, comparable
to DES but produces qualitatively different dynamics.

**Key difference from DES**: in DES, entities are passive (they flow through
a process). In ABM, agents are active (they have strategies and make
decisions). DES produces process correlations (congestion from queuing).
ABM produces strategic correlations (shippers avoiding congested ports).

Read `references/abm_patterns.md` for domain-specific ABM configurations
including CIIT corridor, MEIO supply chain, and electoral monitoring.

### Choosing the Right Mode

| System characteristic | Use |
|---|---|
| Entities flow through defined states | DES |
| Multiple autonomous decision-makers | ABM |
| Just need lots of data fast | Sampling |
| Resource contention drives dynamics | DES |
| Competition / cooperation drives dynamics | ABM |
| Spatial interaction matters | ABM |
| Network effects (neighbor influence) | ABM |
| Need to test pipeline only | Sampling |
| Partner demo (process domain) | DES |
| Partner demo (multi-agent domain) | ABM |
| What-if on process parameters | DES |
| What-if on agent strategies | ABM |

## Workflow

### Step 1: Read the domain model

The skill reads `domain_model.org` and extracts:
- Entity types and their attributes
- Event types, attributes, and reporting delays
- State transition diagrams with branching probabilities
- Expected distributions with parameters
- Temporal patterns with periods and effects
- Causal mechanisms as generation rules
- Observation model for output format

### Step 2: Configure generation

Edit or generate `synth_config.yaml`:

```bash
# DES mode (process simulation, for demos)
python3 scripts/generate_synthetic.py \
    --config synth_config.yaml \
    --mode des \
    --horizon "2 years" \
    --n-entities 5000 \
    --output-dir ./synthetic_data/

# Sampling mode (fast, for pipeline testing)
python3 scripts/generate_synthetic.py \
    --config synth_config.yaml \
    --mode sampling \
    --n-entities 50000 \
    --output-dir ./synthetic_data/

# ABM mode (multi-agent dynamics, for corridor/supply chain/electoral)
python3 scripts/generate_synthetic.py \
    --config synth_config_abm.yaml \
    --mode abm \
    --horizon "2 years" \
    --output-dir ./synthetic_data/
```

See `templates/synth_config_template.yaml` for DES/sampling configuration.
See `references/abm_patterns.md` for ABM configuration examples.

### Step 3: Generate synthetic data

The generator produces:
- CSV/JSON files mimicking partner data format (guided by observation model)
- Metadata file marking everything as synthetic
- Generation report with summary statistics

All generated data includes synthetic markers:
- `_is_synthetic = true` column in every file
- `_generation_id` linking to the generation run
- `_generated_at` timestamp
- Realistic but verifiably fake identifiers (see Step 4)

### Step 4: Realistic identifiers

Synthetic entities get realistic-looking identifiers:
- Container numbers: valid ISO 6346 format (e.g., MSCU1234567 with correct check digit)
- Mexican CURPs: structurally valid but for nonexistent people
- Port codes: real UN/LOCODE codes (MXMAN, MXZLO, CNSHA)
- RFC: structurally valid but for nonexistent entities
- Vessel IMO numbers: valid format, non-conflicting with real vessels

The identifiers are realistic enough for demos but are generated from a
reserved prefix range or with deliberate markers that prevent confusion
with real data. Read `references/synthetic_identifiers.md` for the full
approach.

### Step 5: Load into PostgreSQL

Feed the synthetic data through pg-data-discovery as if it were real
partner data:

```bash
python3 pg-data-discovery/scripts/ingest_file.py \
    --directory ./synthetic_data/ \
    --schema raw_synthetic \
    --database-url "$DATABASE_URL"
```

`--schema raw_synthetic` enforces the watermark: synthetic data lands in
`raw_synthetic.*`, never `raw.*` (see *Watermarking* below). The flag defaults
to `raw`, so it must be passed explicitly.

This validates the entire pipeline: raw → clean → ontology → features.

### Step 6: Populate demos

Generate demo artifacts from the loaded synthetic data:

```bash
python3 scripts/populate_demo.py \
    --database-url "$DATABASE_URL" \
    --domain-model domain_model.org \
    --output-dir ./demo/
```

This produces:
- Populated Streamlit dashboard (if dashboard spec exists)
- Populated slides (if presentation spec exists)
- Populated notebooks with exploratory analysis
- Screenshot-ready visualizations for proposals

### Step 7: What-if scenarios (optional)

Modify `synth_config.yaml` parameters and regenerate:

```yaml
# Scenario: 30% increase in vessel arrivals
scenarios:
  baseline:
    arrival_rate_multiplier: 1.0
  high_demand:
    arrival_rate_multiplier: 1.3
  disruption:
    arrival_rate_multiplier: 0.5
    inspection_rate_multiplier: 2.0  # increased security
```

Generate each scenario, load to separate PostgreSQL schemas, compare KPIs.

## Synthetic Data Integrity

### Watermarking

Every piece of synthetic data is clearly marked:

1. **File-level**: every CSV/JSON file has `_is_synthetic` column
2. **Database-level**: synthetic data loaded to `raw_synthetic.*` schema
   (not `raw.*`) unless explicitly overridden
3. **Entity-level**: entity source_id prefixed with generation run ID
4. **Metadata**: `lineage.load_log` records `notes = 'synthetic data'`

### Statistical fidelity

After generation, validate that the synthetic data matches the domain
model's expected distributions:

```bash
python3 scripts/validate_synthetic.py \
    --database-url "$DATABASE_URL" \
    --domain-model domain_model.org
```

This checks:
- Event type frequencies match expected ratios
- Duration distributions match expected families and parameters
- Temporal patterns show expected periodicity
- Causal correlations have expected signs and rough magnitudes

## Connection to other skills

```
pg-domain-model                    ← defines the domain
    │
    │ domain_model.org
    ▼
pg-domain-synth                    ← THIS SKILL: generates synthetic data
    │
    │ synthetic CSV/JSON files
    ▼
pg-data-discovery                  ← loads synthetic data (same pipeline as real)
    │
    ▼
pg-ml-pipeline                     ← builds features/models on synthetic data
    │                                 (validates the ontology the greenfield-format
    │                                  config's sources: block will declare)
    ▼
Partner sees demo                  ← populated dashboards, slides, notebooks
    │
    │ (partner sends real data)
    ▼
pg-data-discovery                  ← real data replaces synthetic
    │                                 (same schemas, same pipeline)
    ▼
Production
```
