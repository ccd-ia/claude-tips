---
name: dialectical-simulation
description: "Agent-based and discrete-event simulation as dialectical laboratory for SoS analysis. Use when the user is building ABM or DES models, designing simulation ontologies, specifying agent behaviors with conflicting objectives, exploring emergent dynamics, or classifying contradictions as structural vs. contingent. Also trigger when the user asks 'what happens when these agents interact?' or 'is this conflict resolvable technically or does it require institutional change?' Covers ontological design for simulations (entities must include social actors, not just infrastructure), agent logic specification with class-based objectives, structural vs. contingent contradiction classification via parameter sensitivity, and scenario analysis as political exploration."
effort: high
---

# Simulation as Dialectical Laboratory

## When This Applies

You need to explore the dynamic consequences of structural features that analytical methods cannot fully capture — heterogeneous agents with conflicting objectives, path dependence, feedback loops of arbitrary complexity, emergent phenomena. The simulation is not a prediction engine but a **laboratory for discovering contradictions** and classifying them as structural or contingent.

## The Dialectical Difference from Standard Simulation

Standard DES/ABM aims to predict system performance or compare design alternatives. Dialectical simulation has a different purpose: **to discover what kinds of conflict, crisis, and coordination emerge from a given configuration of interests, and to determine which conflicts are resolvable technically and which require political transformation.**

The critical methodological differences:

1. **Ontological richness:** Entities include social actors (workers, managers, regulators, communities), not just physical infrastructure (berths, cranes, tracks). Relations include power relations (who gives orders, who monitors compliance), not just physical flows.

2. **Conflicting objectives by design:** Agent objectives are specified to conflict, reflecting class positions. The simulation explores what happens when these conflicts play out dynamically — not to find a "balanced" solution but to map the space of possible dynamics.

3. **Parameter sensitivity as contradiction classification:** If a conflict persists across all parameter settings while structural relations are fixed, it is structural. If it can be resolved by changing parameters, it is contingent. This classification is the primary analytical output.

4. **Scenario analysis as political exploration:** Counterfactual institutional arrangements (public vs. private ownership, centralized vs. distributed control, market vs. administrative allocation) are simulated to show the dynamic consequences of different class configurations.

## The Five-Step Protocol

### Step 1: Ontological Design

The most consequential design choice. Decide what entities the simulation contains and what relations connect them.

**Required entity classes for a dialectical simulation:**

Physical infrastructure:
- Facilities (ports, terminals, yards, PODEBI zones, rail segments, energy nodes)
- Mobile assets (containers, trains, trucks, ships)
- Resources (energy, water, land, capital equipment)

Social actors:
- Port operators (one per port or terminal): maximize throughput, minimize cost
- Rail dispatcher: maximize utilization, manage scheduling
- Customs agents (SAT): maximize inspection coverage, minimize processing time
- Development authority (PODEBI): maximize local employment, attract firms
- Security authority (SEMAR): maximize surveillance coverage, enforce compliance
- Worker agents: seek best available employment, respond to wages and conditions
- Community agents: monitor environmental impact, demand compliance with commitments
- Firm agents (in PODEBI): maximize profit, choose location based on infrastructure quality

Power relations (encoded in agent interaction rules):
- Who can override scheduling decisions?
- Who has escalation authority when conflicts arise?
- Who sets the rules that other agents must follow?
- Who can exit the system (and at what cost)?
- Whose complaints trigger institutional response?

**Critical discipline:** The power relations are not parameters to be tuned — they are structural features that define the institutional arrangement being simulated. A simulation where the port operator can always override the PODEBI development authority's scheduling requests has *built in* a specific power structure. Changing it requires changing the simulation's rules, not its parameters.

### Step 2: Agent Logic Specification

For each agent class, specify:

**Objective function:** What the agent optimizes, reflecting their class position.

```python
class PortOperatorAgent:
    """Maximizes throughput subject to cost constraints."""
    def decide(self, state):
        # Prioritize ship turnaround time
        # Minimize idle berth time
        # Accept PODEBI traffic only when surplus capacity exists
        pass

class PODEBIAgent:
    """Maximizes local employment and firm attraction."""
    def decide(self, state):
        # Request guaranteed rail capacity for raw material delivery
        # Offer incentives to attract firms
        # Escalate when port operator denies capacity requests
        pass

class WorkerAgent:
    """Maximizes wage × employment stability product."""
    def decide(self, state):
        # Compare available jobs across port, rail, PODEBI
        # Migrate toward higher wage-stability combinations
        # Factor in commute distance and working conditions
        pass
```

**Information access:** What each agent can observe. Asymmetric information is a source of structural power — the port operator who can see real-time ship schedules has an information advantage over the PODEBI manager who can only see weekly rail allocations.

**Decision rules:** How the agent translates observations and objectives into actions. Use satisficing (Simon) rather than global optimization — agents in real institutions don't solve optimization problems, they apply heuristics and organizational routines.

**Escalation logic:** What happens when an agent's objectives are frustrated. This is where power relations become dynamic: the port operator escalates to the corridor authority (SEMAR); the PODEBI escalates to the development ministry; the worker escalates to the union. Who gets heard first, and with what response, is a structural feature.

### Step 3: Run and Analyze Dynamics

**Simulation parameters:**
- Time horizon: long enough to observe structural dynamics (typically 10–20 years for infrastructure)
- Demand trajectories: multiple scenarios (baseline growth, accelerated growth, demand shock, stagnation)
- Policy scenarios: current arrangements, proposed reforms, counterfactual arrangements
- Replications: enough to distinguish signal from noise (30+ replications per scenario)

**What to look for:**

Emergent coordination:
- Do agents develop stable interaction patterns despite conflicting objectives?
- Do informal norms emerge that are not specified in the rules?

Oscillatory dynamics:
- Does the system exhibit cyclical behavior (congestion-decongestion, boom-bust, seasonal patterns)?
- Are oscillations damped (converging to steady state) or sustained/amplified?

Deadlocks and crises:
- Do agents reach states where no agent can improve its position without making another worse off (Nash equilibrium)?
- Are these deadlocks welfare-improving or welfare-destroying?
- Do crises occur, and if so, are they triggered by external shocks or internal accumulation?

Path dependence:
- Do different initial conditions or early random events produce qualitatively different long-run outcomes?
- Are there "lock-in" effects where early choices foreclose later possibilities?

### Step 4: Structural vs. Contingent Contradiction Classification

**This is the primary analytical output.** For each observed conflict, crisis, or pathology:

**Test for contingency:** Can the conflict be resolved by changing agent parameters (information, thresholds, decision rules) while keeping structural relations (who controls what, who reports to whom, whose objectives dominate) fixed?

```python
# Contingency test: sweep parameters while holding structure fixed
for coordination_protocol in [None, 'shared_scheduling', 'priority_queue', 'auction']:
    for info_sharing in [False, True]:
        for threshold in np.linspace(0, 1, 20):
            result = run_simulation(
                structure='baseline',  # Fixed
                coordination=coordination_protocol,  # Varied
                info_sharing=info_sharing,  # Varied
                threshold=threshold,  # Varied
            )
            record_conflict_metrics(result)

# If conflict disappears for some parameter combination → contingent
# If conflict persists across ALL parameter combinations → structural
```

**Test for structural character:** Does the conflict persist when you vary all parameters but keep the institutional structure unchanged?

**Classification table (deliverable format):**

| Conflict | Parameter-dependent? | Structural cause | Resolution type |
|---|---|---|---|
| PODEBI underservice | No — persists across all scheduling parameters | Port operator has structural priority in escalation | Political: change escalation authority or guarantee PODEBI capacity |
| Inter-PODEBI competition | Yes — resolved by shared planning protocol | Absence of coordination mechanism | Technical: add S2 coordination function |
| Security delays | No — persists across all inspection parameter settings | Dual identity of corridor (commercial + strategic) | Political: separate security infrastructure or accept permanent tradeoff |
| Seasonal congestion | Yes — resolved by dynamic pricing or capacity reservation | Demand variability without flexible response | Technical: implement demand management |

### Step 5: Scenario Analysis as Political Exploration

Run the simulation under counterfactual institutional arrangements:

**Ownership scenarios:** What if the port is publicly owned? Worker-managed? Community-owned?
**Governance scenarios:** What if PODEBI has veto power over throughput decisions? What if workers participate in scheduling?
**Market vs. administrative scenarios:** What if port capacity for PODEBI is allocated by auction? By administrative fiat? By negotiation?
**Autonomy scenarios:** What if each S1 unit has full operational autonomy? What if S3 has directive authority?

For each scenario, report:
1. System-level performance metrics (throughput, employment, environmental quality)
2. Distribution of benefits across agent classes
3. Stability properties (oscillation, crisis frequency, deadlock incidence)
4. Structural contradictions (which conflicts remain structural under this arrangement?)
5. Governance requirements (what institutional capacity is needed to sustain this arrangement?)

## SimPy / Mesa Integration Notes

**DES (SimPy) for physical flows:**
```python
import simpy

class PortTerminal:
    def __init__(self, env, berths, cranes):
        self.env = env
        self.berths = simpy.Resource(env, capacity=berths)
        self.cranes = simpy.Resource(env, capacity=cranes)

    def process_ship(self, ship):
        with self.berths.request() as req:
            yield req
            # ... processing logic with agent decisions
```

**ABM (Mesa or custom) for social dynamics:**
```python
from mesa import Agent, Model

class PortOperatorAgent(Agent):
    def __init__(self, model, objective_weights):
        super().__init__(model)
        self.objective_weights = objective_weights

    def step(self):
        # Observe state, make decisions, interact with other agents
        pass
```

**Hybrid approach (recommended):** Use SimPy for physical process simulation (container flows, rail scheduling, energy delivery) with Mesa-style agents making decisions at each step. Store results in PostgreSQL (TimescaleDB for time-series, PostGIS for spatial) for analysis.

## Common Pitfalls

- **Insufficient ontological depth:** Simulating only physical flows without social actors produces technically interesting but politically empty results. If there are no workers in the model, the model cannot discover labor conflicts.
- **Confusing agent rationality with real behavior:** Real agents satisfice, use heuristics, and follow organizational routines. Giving simulation agents perfect optimization capability obscures the coordination failures that produce real crises.
- **Single-scenario analysis:** Running one scenario and reporting results as "the" prediction. The dialectical value of simulation comes from *comparing* scenarios — different institutional arrangements producing different dynamics.
- **Ignoring the model's own politics:** The simulation's ontology (what entities exist, what relations connect them) encodes political assumptions. Always include a section analyzing what the model *excludes* and what that exclusion implies.
