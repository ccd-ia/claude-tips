# Discrete-Event Simulation Patterns

## When to Use DES vs. Sampling

| Criterion | DES | Sampling |
|---|---|---|
| Resource contention matters | ✓ | ✗ |
| Causal correlations should emerge | ✓ | ✗ (imposed) |
| Need >50K entities quickly | ✗ | ✓ |
| Demo fidelity required | ✓ | ✗ |
| Pipeline smoke test | ✗ | ✓ |
| What-if scenarios | ✓ (mechanisms adapt) | ~ (multipliers only) |

## Core SimPy Patterns

### Entity lifecycle as a process

```python
def entity_lifecycle(env, entity_id, resources):
    """Each entity is a SimPy process that moves through states."""
    # Arrive
    yield env.timeout(inter_arrival_time())

    # Request a shared resource (e.g., berth)
    with resources['berth'].request() as req:
        yield req  # wait if berth is busy
        yield env.timeout(service_time())  # berth processing

    # Move to next stage
    yield env.timeout(transit_time())
```

### Shared resources for contention

```python
env = simpy.Environment()
resources = {
    'berths': simpy.Resource(env, capacity=4),      # 4 berths
    'inspectors': simpy.Resource(env, capacity=10),  # 10 inspectors
    'gates': simpy.Resource(env, capacity=6),        # 6 gate lanes
}
```

When resources are full, entities queue — producing realistic congestion
effects without explicitly programming them.

### Conditional branching

```python
# 20% of containers get inspected
if rng.random() < 0.20:
    with resources['inspectors'].request() as req:
        yield req
        yield env.timeout(inspection_time())
```

### Monitoring system state for causal effects

```python
# Track yard occupancy
yard_occupancy = simpy.Container(env, capacity=10000, init=0)

# Entity enters yard
yield yard_occupancy.put(1)

# Dwell time depends on occupancy (causal mechanism)
occupancy_ratio = yard_occupancy.level / yard_occupancy.capacity
dwell_modifier = 1.0 + 0.5 * (occupancy_ratio ** 2)  # nonlinear congestion
yield env.timeout(base_dwell * dwell_modifier)

# Entity leaves yard
yield yard_occupancy.get(1)
```

## Domain-Specific Patterns

### Container Terminal

Resources: berths, cranes, yard blocks, inspectors, gates
Key dynamics: vessel arrivals (Poisson) → berth allocation → discharge
→ yard placement → inspection (conditional) → gate out

```python
resources = {
    'berths': simpy.Resource(env, capacity=n_berths),
    'cranes': simpy.Resource(env, capacity=n_cranes),
    'inspectors': simpy.Resource(env, capacity=n_inspectors),
}
```

### Case Prioritization (Fiscalía/TEPJF)

Resources: prosecutors/judges, courtrooms, lab capacity
Key dynamics: case filing (Poisson) → assignment → investigation
→ hearing → ruling, with priority queues

```python
# Priority resource: high-priority cases get served first
resources = {
    'prosecutors': simpy.PriorityResource(env, capacity=n_prosecutors),
}

# Request with priority (lower number = higher priority)
with resources['prosecutors'].request(priority=risk_score) as req:
    yield req
```

### Electoral Monitoring

No resource contention — entities are sections, events are observations.
Focus on temporal patterns (election calendar) and spatial clustering.

```python
# Generate observations clustered around election dates
for election_date in election_calendar:
    pre_election = election_date - timedelta(days=90)
    for section in sections:
        # Increased activity before election
        if env.now >= pre_election and env.now <= election_date:
            activity_rate *= 3.0
```

### Supply Chain / Logistics Corridor

Resources: transport legs, warehouse capacity, customs processing
Key dynamics: multi-echelon flow with inventory accumulation

```python
# Multi-stage: port → rail → warehouse → delivery
stages = ['port', 'rail_terminal', 'warehouse', 'delivery']
for i, stage in enumerate(stages):
    with resources[stage].request() as req:
        yield req
        yield env.timeout(stage_processing_time(stage))
    yield env.timeout(transit_time(stages[i], stages[i+1]))
```

## Validation

After simulation, validate that generated data matches domain model:

1. **Distribution fit**: compare generated durations to expected distributions
   (KS test, Q-Q plots)
2. **Transition frequencies**: compare observed path distributions to expected
3. **Temporal patterns**: verify weekly/seasonal modulation in arrival rates
4. **Causal correlations**: verify that congestion → dwell time correlation
   has expected sign and rough magnitude
5. **Volume**: verify total entity count and event count are plausible

```python
def validate_synthetic(events, config):
    """Quick validation checks."""
    from scipy import stats

    # Check dwell time distribution
    dwell_times = compute_dwell_times(events)
    mu, sigma = config['expected_dwell_mu'], config['expected_dwell_sigma']
    ks_stat, p_value = stats.kstest(
        np.log(dwell_times), 'norm', args=(np.log(mu), sigma))
    print(f"Dwell time KS test: stat={ks_stat:.3f}, p={p_value:.3f}")
    # p > 0.05 means we can't reject that it matches

    # Check weekly pattern
    daily_counts = events.groupby(events['occurred_at'].dt.dayofweek).size()
    weekend_ratio = daily_counts[5:].mean() / daily_counts[:5].mean()
    print(f"Weekend/weekday ratio: {weekend_ratio:.2f} (expected: ~0.4)")
```
