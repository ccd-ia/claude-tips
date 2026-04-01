# Agent-Based Modeling Patterns

## When ABM Is the Right Engine

ABM adds value over DES when the interesting dynamics come from
**autonomous agents making independent decisions that interact**.

| Signal | DES | ABM |
|---|---|---|
| Entities flow passively through a process | ✓ | ✗ |
| Multiple decision-makers with conflicting objectives | ✗ | ✓ |
| Agents adapt their behavior based on other agents | ✗ | ✓ |
| Spatial interaction matters (proximity, clustering) | ~ | ✓ |
| Network effects (behavior depends on neighbors) | ✗ | ✓ |
| Game-theoretic dynamics (competition, cooperation) | ✗ | ✓ |
| Emergent macro-patterns from micro-rules | ~ | ✓ |

## Domain-Specific ABM Patterns

### CIIT Corridor: Port Competition and Route Choice

Multiple ports compete for shippers. Shippers choose routes based on
cost, time, congestion, and reliability. Ports invest in capacity
based on demand. Railroads allocate capacity across routes.

```yaml
# ABM config for CIIT corridor
agents:
  - type: shipper
    n_agents: 2000
    id_generator: booking
    strategy: route_choice           # evaluates ports, chooses best
    attributes:
      origin:
        choices: [CNSHA, CNNGB, KRPUS, JPYOK]
        weights: [35, 25, 20, 20]
      cargo_type:
        choices: [electronics, textiles, machinery, bulk]
      time_sensitivity: {min: 0.1, max: 1.0}    # how much they value speed
      cost_sensitivity: {min: 0.1, max: 1.0}     # how much they value cost

  - type: port
    n_agents: 4
    id_generator: generic            # MXMAN, MXZLO, MXSCX, MXCOA
    strategy: default
    spatial: true
    attributes:
      capacity: [5000, 3000, 2000, 1500]
      base_cost: [100, 90, 80, 85]
      distance_to_center: [500, 600, 300, 400]    # km to Mexico City

  - type: railroad
    n_agents: 2
    strategy: capacity_allocation
    attributes:
      capacity: [1000, 800]          # daily TEU capacity
      routes: [["MXMAN", "GDL", "CDMX"], ["MXZLO", "CDMX"]]

interactions:
  - name: route_selection
    agent_types: [shipper, port]
    trigger: market
    event_type: route_chosen
    probability: 1.0
    reporting_delay_hours: 0

  - name: congestion_feedback
    agent_types: [port, port]
    trigger: schedule
    event_type: congestion_update
    probability: 1.0
```

### MEIO / Supply Chain: Multi-Echelon Inventory

Firms at different supply chain tiers make independent inventory
decisions. Demand propagates upstream with bullwhip amplification.
Stockouts at one tier affect availability at the next.

```yaml
agents:
  - type: retailer
    n_agents: 50
    strategy: reorder_point          # (s, S) inventory policy
    attributes:
      reorder_point: {min: 10, max: 50}
      order_up_to: {min: 50, max: 200}
      demand_rate: {mean: 5, std: 2}      # daily demand
      lead_time_days: {min: 2, max: 7}

  - type: distributor
    n_agents: 10
    strategy: reorder_point
    attributes:
      reorder_point: {min: 50, max: 200}
      order_up_to: {min: 200, max: 1000}
      lead_time_days: {min: 5, max: 14}

  - type: manufacturer
    n_agents: 3
    strategy: production_planning
    attributes:
      production_capacity: [500, 300, 200]
      lead_time_days: [14, 21, 28]

interactions:
  - name: order_placement
    agent_types: [retailer, distributor]
    trigger: resource
    event_type: order_placed
    probability: 1.0

  - name: fulfillment
    agent_types: [distributor, retailer]
    trigger: resource
    event_type: order_fulfilled
    probability: 0.95                # 5% stockout rate

  - name: wholesale_order
    agent_types: [distributor, manufacturer]
    trigger: resource
    event_type: wholesale_order
    probability: 1.0
```

### Electoral Monitoring: Voters, Parties, and Observers

Voters have preferences influenced by neighbors (social network effects).
Parties deploy resources strategically. Observers monitor for
irregularities. Spatial clustering produces realistic geographic patterns.

```yaml
agents:
  - type: voter
    n_agents: 10000
    id_generator: electoral_section
    strategy: default                # step updates preferences via social influence
    spatial: true
    initial_position: clustered      # voters cluster geographically
    attributes:
      preference: {min: 0.0, max: 1.0}
      participation_rate: {mean: 0.62, std: 0.15}
      section:
        choices: ["0101", "0102", "0103", "0201", "0202"]
      education_level:
        choices: [basic, media, superior]
        weights: [40, 35, 25]

  - type: observer
    n_agents: 100
    spatial: true
    strategy: random_move            # observers patrol
    movement_rule: random_walk
    attributes:
      organization:
        choices: [INE, party_A, party_B, civil_society]

interactions:
  - name: observation
    agent_types: [observer, voter]
    trigger: proximity
    event_type: observation_report
    spatial_radius: 3
    probability: 0.1
    reporting_delay_hours: 2

election_dates:
  - "2024-06-02"
  - "2024-09-01"

grid_width: 100
grid_height: 100
step_duration_days: 1
```

## Agent Strategies

The `strategy` field in agent config determines behavior:

| Strategy | Behavior | Use For |
|---|---|---|
| `default` | No autonomous action, only reacts | Passive entities |
| `random_move` | Random walk on grid | Spatial exploration |
| `route_choice` | Evaluate destinations, choose best utility | Shippers, travelers |
| `utility_maximize` | Maximize utility function over neighbors | Economic agents |
| `threshold` | Binary decision when metric exceeds threshold | Alert systems |
| `reorder_point` | (s, S) inventory replenishment | Supply chain tiers |
| `production_planning` | Produce based on orders and capacity | Manufacturers |
| `capacity_allocation` | Allocate capacity across demands | Infrastructure |

Custom strategies: subclass `DomainAgent` and override `step()`.

## ABM Output → Ontology

ABM events map directly to the ontology schema:

| ABM Concept | Ontology Mapping |
|---|---|
| Agent | `ontology.entities` (entity_type = agent_type) |
| Agent step action | `ontology.events` (event_type = action name) |
| Agent interaction | `ontology.events` with `other_entity_id` in attributes |
| Agent attribute change | `ontology.events` with event_type = `state_change` |
| Agent position | `ontology.events` with location geometry |
| Resource state | `ontology.events` with event_type = `resource_state` |

This means the downstream pipeline (pg-data-discovery → pg-ml-pipeline)
works identically regardless of whether data came from DES, sampling, or ABM.

## Validation

ABM-generated data should be validated for:

1. **Emergent patterns**: does the macro behavior look realistic?
   (e.g., bullwhip effect in supply chain, geographic clustering in elections)
2. **Agent rationality**: are agents making reasonable decisions?
   (check utility values, route choices, order quantities)
3. **Interaction frequency**: do agents interact at realistic rates?
4. **Spatial patterns**: if spatial, do clusters form where expected?
5. **Sensitivity**: how much do results change with different seeds?
   (ABM is inherently stochastic — run multiple replications)
