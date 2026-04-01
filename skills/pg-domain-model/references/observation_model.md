# Constraints and Observation Model

This document covers Steps 8 and 9 of the domain modeling process:
constraints (what limits the feasible region) and the observation model
(what data we expect to see).

## Step 8: Constraints — Detailed Guidance

### How to model

For each constraint, document five things:

1. **What it limits** — which decision variables or state variables are bounded
2. **Type** — physical, institutional, political, or data
3. **Hard or soft** — can it be violated? At what cost?
4. **Who enforces it** — physics, regulation, management, or system design
5. **Temporal stability** — constant, policy-dependent, seasonal, or evolving

Physical constraints are the most stable and the easiest to validate.
Data constraints are the most commonly forgotten and the most damaging
when missed.

### Constraint interaction patterns

Constraints rarely act in isolation. Common interactions:

| Pattern | Example |
|---|---|
| Bottleneck cascade | Berth limit → vessel queue → yard congestion → dwell time |
| Regulatory floor | Inspection minimum → staffing requirement → budget pressure |
| Competing constraints | Speed vs. thoroughness — faster processing reduces dwell but increases miss rate |
| Seasonal tightening | Holiday staffing + peak season demand → binding capacity |

When modeling, identify which constraints are typically *binding* (at their
limit) vs. *slack* (far from limit). Binding constraints are where the
system's behavior is determined — they're the leverage points for both
optimization and political negotiation.

### Pre-data value

Constraints become:
- **Validation rules** in data: impossible values indicate data errors
  (negative dwell time, occupancy > yard capacity)
- **Bounds in optimization**: the feasible region for OR models
- **Alert thresholds in dashboards**: when approaching a binding constraint
- **Contract definitions** in pg-data-stabilize: what ranges are acceptable
- **Simulation parameters** in pg-domain-synth: resource capacities

### Example

```
Container terminal constraints:

Physical:
  - Yard capacity: ≤ 4,000 TEU (hard, constant)
  - Berth count: 3 berths, max LOA 350m each (hard, constant)
  - Crane rate: ~30 moves/hour per crane (hard, equipment-dependent)
  - Gate throughput: ~60 trucks/hour (hard, infrastructure)

Institutional:
  - Inspection rate: ≥ 20% of imports (hard, customs regulation)
  - Working hours: 06:00-22:00 full ops, 22:00-06:00 reduced (soft, overtime possible)
  - Hazmat segregation: per IMDG code (hard, safety regulation)
  - Documentation: must clear before gate-out (hard, customs)

Political:
  - Budget reporting: quarterly public reports (soft, reputational cost)
  - Community relations: noise complaints limit night operations (soft, negotiable)
  - Equity: inspection rates should not correlate with origin country (soft, auditable)

Data:
  - TOS timestamps: only records yard events, not inspection details (hard until system upgrade)
  - Customs system: batch uploads, 1-3 day lag (hard, system architecture)
  - Vessel schedule: AIS-based, updated every 6 hours (soft, higher frequency available at cost)
  - No historical data before 2019 (hard, system migration)
```

### Output format

```org
** Constraints

*** Physical constraints
| Constraint | Expression | Hard/Soft | Temporal |
|------------+------------+-----------+----------|
| Yard capacity | occupancy ≤ 4000 TEU | Hard | Constant |
| Berth count | concurrent vessels ≤ 3 | Hard | Constant |

*** Institutional constraints
| Constraint | Expression | Hard/Soft | Enforced By |
|------------+------------+-----------+-------------|
| Inspection minimum | inspected / total ≥ 0.20 | Hard | Customs regulation |
| Working hours | full ops 06-22 | Soft | Labor agreement |

*** Political constraints
- Budget transparency: quarterly public reports required
- Equity audit: inspection model must be audited for bias

*** Data constraints
- TOS coverage: yard movements only (no inspection details)
- Historical depth: data available from 2019 onward
- Customs lag: 1-3 day batch uploads
```

## Step 9: Observation Model — Detailed Guidance

### How to model

The observation model answers: "for each thing in my domain model, what
would it look like as data?"

Work through three layers:

**Layer 1: Data sources**
For each entity and event type, identify where data would come from.
Most systems have multiple data sources with partial, overlapping coverage.

| Ontology Element | Likely Source | Format | Owner |
|---|---|---|---|
| Container entity | Terminal Operating System (TOS) | Database/API | Port operator |
| Vessel entity | AIS + port schedule | API + CSV | Maritime authority |
| Arrival event | TOS + vessel schedule | Database | Port operator |
| Inspection event | Customs system | Batch export | Customs authority |

**Layer 2: Granularity and structure**
For each source, define what one row represents and what columns to expect.

Questions to answer:
- Is it one row per entity? Per event? Per time period?
- What is the natural key? (booking_id, container_number, event_id)
- What columns carry temporal information?
- What columns are identifiers vs. measurements vs. categorical?

**Layer 3: Data quality expectations**
For each source, anticipate problems before seeing the data.

### The knowledge_date problem

Most data sources record only one timestamp — either when the event
happened or when it was entered into the system. The domain model needs
both:

- `occurred_at`: when the event happened in the real world
- `knowledge_date`: when the system (and therefore our model) learned about it

If the data source provides only one, document the expected gap:

| Event Type | Timestamp in Data | Represents | Expected Gap |
|---|---|---|---|
| Vessel arrival | TOS timestamp | occurred_at | ~0 (real-time) |
| Inspection result | Customs entry date | knowledge_date | 1-3 days after inspection |
| Gate out | TOS timestamp | occurred_at | ~0 (real-time) |
| Risk reclassification | Effective date field | occurred_at | weeks after decision |

When only `knowledge_date` is available, `occurred_at` must be imputed
or estimated. When only `occurred_at` is available, `knowledge_date`
defaults to `occurred_at + reporting_delay`.

This distinction is not academic — it determines whether a feature
computed at prediction time (`as_of_date`) uses information that was
actually available. Getting this wrong is the most common source of
label leakage in temporal prediction problems.

### Pre-data value

The observation model becomes:
- **ETL design brief**: `etl_mapping_template.org` from `domain_to_pipeline.py`
  maps partner columns to ontology elements
- **Data request**: "we need columns X, Y, Z from your TOS export"
- **Schema design**: tells pg-data-discovery what `raw.*` and `clean.*`
  tables to expect
- **Quality checklist**: first things to verify when data arrives
- **Synthetic data spec**: tells pg-domain-synth what realistic data
  looks like

### Expected data quality patterns

Anticipate these before data arrives:

| Pattern | Example | Impact | Mitigation |
|---|---|---|---|
| Missing timestamps | No `knowledge_date` in customs data | Label leakage risk | Estimate from batch upload schedule |
| Identifier inconsistency | Container numbers vary across systems | Entity resolution needed | Define canonical format, build crosswalk |
| Survivorship bias | Only completed containers, not abandoned | Biased model training | Ask partner about incomplete records |
| Delayed recording | Weekend events entered Monday | Artificial Monday spikes | Use occurred_at if available, flag otherwise |
| Duplicate records | System migration created double entries | Inflated counts | Dedup on (entity_id, event_type, occurred_at) |
| Truncated history | Only last N months retained | Cannot build long features | Negotiate historical export before rotation |
| Censored outcomes | Ongoing cases have no resolution yet | Right-censoring in labels | Use as-of date to define observation window |

### Example

```
Container terminal observation model:

Source 1: Terminal Operating System (TOS)
  Format: PostgreSQL database, API access or daily CSV extract
  Granularity: one row per container movement
  Expected columns:
    - container_number (identifier)
    - booking_reference (links to shipping line)
    - movement_type (discharge, yard_move, load, gate_in, gate_out)
    - timestamp (occurred_at — real-time)
    - from_position, to_position (yard coordinates)
    - vessel_visit_id (links to vessel)
  Quality issues:
    - Position codes change when yard is reorganized
    - Some movements recorded manually (higher error rate)
    - No inspection events (those are in customs system)

Source 2: Customs System (SICOMEX or equivalent)
  Format: XML batch export, uploaded daily or every 2-3 days
  Granularity: one row per customs declaration
  Expected columns:
    - declaration_number (identifier)
    - container_reference (links to TOS — may not match exactly)
    - inspection_type (physical, documentary, none)
    - inspection_result (cleared, held, referred)
    - entry_date (knowledge_date — when entered into system)
    - goods_description, HS_code, origin_country
  Quality issues:
    - entry_date is recording time, not inspection time
    - Container reference format may differ from TOS
    - Historical changes to HS codes create classification drift

Source 3: Port Authority / AIS
  Format: API or periodic CSV
  Granularity: one row per vessel visit
  Expected columns:
    - vessel_IMO, vessel_name
    - ETA, ATA, ATD (estimated/actual arrival/departure)
    - berth_assigned
    - container_count (discharge + load)
  Quality issues:
    - ETA updates frequently, only latest stored
    - Some coastal vessels not in AIS
```

### Output format

```org
** Observation Model

*** Expected Data Sources
| Entity/Event | Source | Format | Granularity | Key Column |
|--------------+--------+--------+-------------+------------|
| container | TOS | DB/CSV | per movement | container_number |
| vessel | Port authority | API | per visit | vessel_IMO |
| inspection | Customs | XML batch | per declaration | declaration_number |

*** Timestamp Mapping
| Event Type | Source Timestamp | Represents | Expected Gap |
|------------+-----------------+------------+-------------|
| arrival | TOS.timestamp | occurred_at | ~0 |
| inspection | Customs.entry_date | knowledge_date | 1-3 days |

*** Cross-source Identifiers
| Source A | Source B | Link Column | Known Issues |
|----------+---------+-------------+-------------|
| TOS | Customs | container_number | Format differences |
| TOS | Port auth | vessel_visit_id / IMO | TOS uses internal ID |

*** Expected Data Quality Issues
- [ ] Container number format: TOS uses XXXX-1234567, customs uses XXXX1234567
- [ ] Customs batch delay: 1-3 days, creates knowledge_date gap
- [ ] No historical data before 2019 system migration
- [ ] Weekend events may appear as Monday entries in customs
```

### Connecting to downstream skills

The observation model output feeds directly into:

- **pg-data-discovery**: the expected data sources table tells it what
  `raw.*` tables to create; the quality issues become the first validation
  checks; the cross-source identifiers define entity resolution logic
- **pg-domain-synth**: the granularity and column specifications define
  what realistic synthetic data looks like; the quality patterns can be
  optionally injected to test pipeline robustness
- **pg-data-stabilize**: the expected ranges and patterns become data
  contracts; the timestamp mapping informs delay monitoring; the quality
  issues become regression tests
- **pg-ml-pipeline**: the timestamp mapping (knowledge_date vs occurred_at)
  directly determines feature computation and label leakage prevention
