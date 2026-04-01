# Mathematical Notation Standards

## Sets (Calligraphic Uppercase)

| Symbol | Meaning | Common Use |
|--------|---------|------------|
| 𝒩 | Nodes | Network vertices, facilities, locations |
| 𝒜 | Arcs | Directed edges, routes, connections |
| ℰ | Edges | Undirected connections |
| 𝒯 | Time periods | Planning horizon discretization |
| 𝒦 | Commodities | Product types, cargo classes |
| 𝒮 | Scenarios | Stochastic programming |
| 𝒱 | Vehicles | Fleet, containers, vessels |

## Index Conventions

- Single index: lowercase letter matching set (n ∈ 𝒩, t ∈ 𝒯)
- Origin-destination: (i,j) or (o,d)
- Time-indexed: subscript t or superscript (t)
- Scenario-indexed: superscript ω or s

## Parameter Naming

### Costs and Prices
- cᵢⱼ : unit cost on arc (i,j)
- fᵢ : fixed cost at node i
- pₖ : price of commodity k
- πᵢ : dual price / shadow price at i

### Capacities and Resources
- Capᵢ : capacity at node i
- Qᵥ : vehicle capacity
- Bₜ : budget in period t
- Rᵢ : resource availability

### Times and Distances
- τᵢⱼ : travel time on arc (i,j)
- dᵢⱼ : distance between i and j
- Δₜ : length of time period t
- Tᵐᵃˣ : maximum allowed time

### Demands and Supplies
- Dᵢₜ : demand at node i in period t
- Sᵢ : supply at node i
- bᵢ : net supply (positive) or demand (negative)

## Decision Variable Naming

### Flow Variables
- xᵢⱼ : continuous flow on arc (i,j)
- fᵢⱼₖ : flow of commodity k on arc (i,j)

### Binary Variables
- yᵢ : facility location (1 if open)
- zᵢⱼ : arc selection (1 if used)
- wᵥᵣ : vehicle-route assignment

### Integer Variables
- nᵥ : number of vehicles of type v
- qᵢₜ : inventory quantity at i in period t

## Constraint Categories

1. **Flow Conservation** (physics)
   - ∑ⱼ xᵢⱼ - ∑ⱼ xⱼᵢ = bᵢ

2. **Capacity** (physics/infrastructure)
   - xᵢⱼ ≤ Capᵢⱼ

3. **Logical/Linking** (model structure)
   - xᵢⱼ ≤ M·zᵢⱼ

4. **Policy** (political choices - flag these)
   - ∑ᵢ∈ℛ yᵢ ≥ 1 (regional equity)
   - xᵢⱼ ≥ αDᵢ (minimum service level)

## LaTeX Shortcuts

```latex
\newcommand{\setN}{\mathcal{N}}
\newcommand{\setA}{\mathcal{A}}
\newcommand{\setT}{\mathcal{T}}
\DeclareMathOperator*{\argmin}{arg\,min}
\DeclareMathOperator*{\argmax}{arg\,max}
```
