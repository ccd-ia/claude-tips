# Network Optimization Patterns

## Minimum Cost Flow

**Structure**: Given network 𝒢 = (𝒩, 𝒜), find minimum cost flow satisfying supplies/demands.

```
min  ∑_{(i,j)∈𝒜} cᵢⱼ xᵢⱼ
s.t. ∑_j xᵢⱼ - ∑_j xⱼᵢ = bᵢ  ∀i∈𝒩  (flow conservation)
     0 ≤ xᵢⱼ ≤ uᵢⱼ           ∀(i,j)∈𝒜  (capacity)
```

**Class**: LP, polynomial time (network simplex)

## Shortest Path

**Structure**: Special case of MCF with single source s, single sink t.

```
min  ∑_{(i,j)∈𝒜} cᵢⱼ xᵢⱼ
s.t. ∑_j xₛⱼ = 1                    (source)
     ∑_j xⱼₜ = 1                    (sink)
     ∑_j xᵢⱼ - ∑_j xⱼᵢ = 0  ∀i≠s,t  (intermediate)
     xᵢⱼ ∈ {0,1}
```

**Class**: LP relaxation is integral (totally unimodular)

## Facility Location (Uncapacitated)

**Structure**: Select facility locations to minimize fixed + transportation costs.

```
min  ∑_{i∈ℱ} fᵢ yᵢ + ∑_{i∈ℱ}∑_{j∈𝒞} cᵢⱼ xᵢⱼ
s.t. ∑_i xᵢⱼ = 1           ∀j∈𝒞  (demand satisfaction)
     xᵢⱼ ≤ yᵢ              ∀i,j   (linking)
     yᵢ ∈ {0,1}, xᵢⱼ ≥ 0
```

**Class**: MILP, NP-hard but tractable with modern solvers

**Political note**: Facility location often has equity variants—add constraints like:
- `∑_{i∈ℛ} yᵢ ≥ 1` (at least one facility per region)
- `max_j min_i {dᵢⱼ : yᵢ=1}` (minimax for worst-case access)

## Vehicle Routing (Capacitated)

**Structure**: Design routes from depot to serve customers within vehicle capacity.

```
min  ∑_{(i,j)∈𝒜} cᵢⱼ xᵢⱼ
s.t. ∑_j xᵢⱼ = 1           ∀i∈𝒞  (visit each customer)
     ∑_j xⱼᵢ = 1           ∀i∈𝒞  (leave each customer)
     ∑_i qᵢ ∑_j xᵢⱼᵏ ≤ Q   ∀k∈𝒱  (capacity per vehicle)
     uᵢ - uⱼ + n·xᵢⱼ ≤ n-1       (subtour elimination, MTZ)
```

**Class**: MILP, NP-hard, use branch-and-cut or heuristics for large instances

## Multi-Commodity Flow

**Structure**: Route multiple commodities through shared network.

```
min  ∑_k ∑_{(i,j)} cᵢⱼᵏ xᵢⱼᵏ
s.t. ∑_j xᵢⱼᵏ - ∑_j xⱼᵢᵏ = bᵢᵏ  ∀i,k  (conservation per commodity)
     ∑_k xᵢⱼᵏ ≤ uᵢⱼ              ∀(i,j)  (shared capacity)
     xᵢⱼᵏ ≥ 0
```

**Class**: LP, but path-based formulations often better for large instances

## Port/Terminal Operations (CIIT Context)

**Structure**: Berth allocation + yard assignment + drayage scheduling.

```
Sets:
  𝒱 = vessels, 𝔹 = berths, 𝒴 = yard blocks, 𝒯 = time slots

Berth allocation:
  min  ∑_v ∑_b ∑_t (wᵥ·tᵥᵇᵗ + cᵥᵇ·yᵥᵇᵗ)
  s.t. ∑_b ∑_t yᵥᵇᵗ = 1              ∀v  (each vessel assigned once)
       ∑_v yᵥᵇᵗ ≤ 1                  ∀b,t  (berth capacity)
       [time window constraints]
       [draft/length compatibility]

Yard block assignment:
  min  ∑_c ∑_y dcy·zcy + penalty·(late_pickup)
  s.t. ∑_y zcy = 1                   ∀c  (each container assigned)
       ∑_c zcy ≤ Capy                ∀y  (yard capacity)
```

**Political note**: Dwell time objectives often conflict with throughput maximization.
Customs prediction models embed assumptions about inspection priorities.

## Network Design

**Structure**: Select arcs to build, then route flows.

```
min  ∑_{(i,j)} fᵢⱼ zᵢⱼ + ∑_{(i,j)} cᵢⱼ xᵢⱼ
s.t. [flow conservation]
     xᵢⱼ ≤ uᵢⱼ·zᵢⱼ                  ∀(i,j)  (linking)
     zᵢⱼ ∈ {0,1}
```

**Political note**: Infrastructure investment decisions (which arcs to build) 
often most contested. Consider multi-objective with regional development metrics.
