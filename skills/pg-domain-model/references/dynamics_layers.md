# The Five Dynamics Layers

All five layers are equally important and mutually informing. They
represent different views of the same underlying system. The domain
model should document all five — even if some are more developed than
others before data arrives.

## Layer 1: State Transitions

The qualitative flow of entities through states. What transitions are
possible? What triggers each transition? What are the typical and
exceptional paths?

### How to model

State transition diagrams (state machines or Petri nets, depending on
whether concurrency matters). For each transition:

- What event triggers it?
- Are there preconditions? (container must be on_yard before inspection)
- Are there concurrent states? (a container can be in_inspection AND on_yard)
- What is the "happy path" vs. exceptional paths?

### Pre-data value

State transitions become:
- Validation rules (reject impossible transitions in data)
- Feature engineering templates (time in state, transition counts)
- Dashboard structure (flow diagrams, bottleneck identification)
- Anomaly detection baselines (unexpected transitions)

### Example

```
Container lifecycle:
    approaching → at_berth → on_yard → departed           (happy path)
    approaching → at_berth → on_yard → inspection → on_yard → departed  (inspected)
    approaching → at_berth → on_yard → inspection → held → released → departed  (held)
    approaching → redirected                                (exceptional)

Expected path distribution (hypothesis):
    Happy path: ~70%
    Inspected, released quickly: ~20%
    Held: ~8%
    Exceptional: ~2%
```

## Layer 2: Expected Distributions

The statistical structure of key quantities. What distributions do we
expect for durations, counts, rates, and other measurable quantities?

### How to model

For each key quantity, specify:
- Expected distribution family (lognormal, Poisson, exponential, etc.)
- Rationale (why this distribution? from domain knowledge or OR literature)
- Expected parameters (even rough: "mean dwell time is probably 3-5 days")
- Known modifiers (what makes it longer/shorter/higher/lower?)

### Pre-data value

Expected distributions become:
- Sanity checks when data arrives (if dwell times are normally distributed,
  something is wrong — they should be right-skewed)
- Prior distributions for Bayesian models
- Simulation parameters for discrete-event simulation
- Anomaly thresholds (>3σ from expected)

### Example

```
Key quantities and expected distributions:

| Quantity | Expected Distribution | Rationale | Rough Parameters |
|---|---|---|---|
| Container dwell time | Lognormal | Physical process with multiplicative delays | μ=3 days, σ=2 days |
| Inter-arrival time (vessels) | Poisson process | Random arrivals, independent | λ=2 per day |
| Inspection duration | Lognormal | Physical process | μ=4 hours, σ=3 hours |
| Containers per vessel | Discrete, right-skewed | Vessel capacity constraint | mean=500, max=4000 |
| Inspection rate | Beta | Proportion with uncertainty | α=2, β=8 (~20%) |
| Rehandle count | Poisson | Rare events | λ=0.3 per container |
```

## Layer 3: Temporal Patterns

Rhythms and cycles in the system. What periodic patterns do we expect?

### How to model

For each temporal pattern:
- Period (daily, weekly, monthly, seasonal, electoral cycle, fiscal year)
- Expected effect (direction and rough magnitude)
- Mechanism (why does this pattern exist?)
- Implications for modeling (feature engineering, temporal CV alignment)

### Pre-data value

Temporal patterns become:
- Feature engineering templates (day_of_week, month, is_holiday, etc.)
- Temporal CV alignment (don't split in the middle of a seasonal cycle)
- Dashboard filters (compare same period year-over-year)
- Expected seasonality in forecasting models

### Example

```
Expected temporal patterns:

| Pattern | Period | Expected Effect | Mechanism |
|---|---|---|---|
| Weekday/weekend | 7 days | 40-60% lower weekend volume | Port operating hours |
| Lunar New Year | Annual (Jan-Feb) | 30-50% spike before, lull after | Chinese manufacturing cycle |
| Hurricane season | June-November | Disruptions, vessel delays | Weather |
| Fiscal year end | Quarterly (Mexican fiscal) | Documentation rush | Tax/customs deadlines |
| Election cycle | 3-6 years | Policy changes, staffing shifts | Government transitions |
```

## Layer 4: Mathematical Formulation

The OR/optimization structure. What are we trying to optimize, with
what decision variables, subject to what constraints?

### How to model

Formally:

```
minimize    f(x)           -- objective function
subject to  g_i(x) ≤ 0    -- inequality constraints
            h_j(x) = 0    -- equality constraints
            x ∈ X          -- domain constraints
```

For each component:
- Decision variables: what can we control?
- Objective: what are we minimizing/maximizing?
- Constraints: what limits the feasible region?
- Problem class: LP, IP, MIP, nonlinear, stochastic, multi-objective?

For ML problems (prediction/classification rather than optimization):
- Prediction target: what are we predicting?
- Action: what changes based on the prediction?
- Loss function: what's the cost of being wrong? (asymmetric?)
- Capacity: how many can we act on? (determines precision@k threshold)

### Pre-data value

The mathematical formulation becomes:
- Label definitions in the experiment config
- Evaluation metrics (precision@k where k = capacity constraint)
- Simulation objectives
- The basis for OR models (if the project includes optimization)

### How this encodes political choices

The objective function is not neutral. Different formulations serve
different interests:

```
# Formulation A: Port operator perspective
minimize    total_dwell_time
subject to  inspection_coverage >= 20%    # regulatory minimum

# Formulation B: Customs perspective
maximize    interception_rate
subject to  avg_dwell_time <= 5 days      # shipper tolerance

# Formulation C: Multi-objective (Pareto)
minimize    [total_dwell_time, -interception_rate]
subject to  [both constraint sets]
```

Formulation A produces a model that flags as few containers as possible.
Formulation B produces a model that flags aggressively. Neither is "correct" —
the choice depends on who has power to define the objective.

Document this explicitly. It's not a technical detail — it's the most
important political decision in the project.

## Layer 5: Causal Mechanisms

How things cause other things. The generative structure of the system.

### How to model

Causal loop diagrams (system dynamics) or directed acyclic graphs
(structural causal models). For each causal link:

- Cause → Effect
- Sign (positive: more cause → more effect, negative: more cause → less effect)
- Mechanism (why does this causal link exist?)
- Delay (how long between cause and effect?)
- Testable prediction (what would we expect to see in data if this is true?)

### Pre-data value

Causal mechanisms become:
- Hypotheses to test when data arrives
- Feature engineering guidance (include causes as features)
- Presentation narrative (explain to partner how their system works)
- Intervention design (where are the leverage points?)
- Confounding awareness (what must we control for?)

### Example

```
Causal loop: Container terminal congestion

    vessel_arrivals(+) → yard_occupancy(+) → congestion(+)
                                                    │
                         ┌──────────────────────────┘
                         ▼
    congestion(+) → rehandle_rate(+) → handling_time(+) → dwell_time(+)
                                                               │
                                            ┌──────────────────┘
                                            ▼
                              dwell_time(+) → yard_occupancy(+)   [reinforcing loop]

    congestion(+) → inspection_backlog(+) → inspection_delay(+) → dwell_time(+)

Testable predictions:
- Dwell time should correlate with yard occupancy at time of arrival
- Rehandle rate should increase nonlinearly with occupancy (threshold effect)
- Weekend arrivals should have lower dwell times (less congestion)
```

### Feedback loops

Pay special attention to feedback loops — they're where the system's
behavior becomes nonlinear and counterintuitive.

- **Reinforcing loops** (positive feedback): congestion → longer dwell →
  more congestion. These cause exponential growth until a constraint binds.
- **Balancing loops** (negative feedback): congestion → vessel diversion →
  less congestion. These cause oscillation or equilibrium.

Identifying feedback loops before data arrives tells you what kind of
dynamics to expect: stable, oscillating, or explosive. This informs both
the modeling approach and the presentation narrative.

## Connecting the Five Layers

The layers are not independent — they constrain and inform each other:

```
State transitions ←→ Expected distributions
    (what paths exist)    (how long each takes)

State transitions ←→ Causal mechanisms
    (what sequence)       (why this sequence)

Expected distributions ←→ Temporal patterns
    (base distributions)      (how they modulate)

Mathematical formulation ←→ Causal mechanisms
    (what to optimize)         (what levers exist)

All five ←→ Observation model
    (what we expect to see in data)
```

When documenting, cross-reference between layers. A state transition
should reference the expected duration distribution. A causal mechanism
should reference the temporal pattern that modulates it. The mathematical
formulation should reference the constraints that come from physical
state transitions.
