# Heuristic and Metaheuristic Patterns

## When to Use Heuristics

- Problem is NP-hard and instances are large
- Exact solver exceeds time/memory limits
- Good solution fast is better than optimal solution slow
- Problem has complex constraints hard to linearize

## Genetic Algorithm (GA)

### Template

```python
import random
from dataclasses import dataclass
from typing import Callable

@dataclass
class Individual:
    genes: list
    fitness: float = float('inf')

def genetic_algorithm(
    population_size: int,
    gene_length: int,
    fitness_fn: Callable,
    crossover_fn: Callable,
    mutate_fn: Callable,
    generations: int = 500,
    elite_ratio: float = 0.1,
    mutation_rate: float = 0.1,
) -> Individual:
    # Initialize
    pop = [Individual(genes=random_genes(gene_length)) for _ in range(population_size)]
    for ind in pop:
        ind.fitness = fitness_fn(ind.genes)

    for gen in range(generations):
        # Selection (tournament)
        parents = tournament_select(pop, k=2)

        # Crossover
        offspring = []
        for i in range(0, len(parents), 2):
            c1, c2 = crossover_fn(parents[i], parents[i+1])
            offspring.extend([c1, c2])

        # Mutation
        for ind in offspring:
            if random.random() < mutation_rate:
                mutate_fn(ind)
            ind.fitness = fitness_fn(ind.genes)

        # Elitism + replacement
        elite_n = int(population_size * elite_ratio)
        pop = sorted(pop, key=lambda x: x.fitness)[:elite_n] + offspring
        pop = sorted(pop, key=lambda x: x.fitness)[:population_size]

    return pop[0]
```

### Encoding Strategies
- Binary: knapsack, set cover
- Permutation: TSP, scheduling
- Integer: assignment, facility location
- Real-valued: continuous optimization

## Simulated Annealing (SA)

### Template

```python
import math
import random

def simulated_annealing(
    initial: Solution,
    neighbor_fn: Callable,
    cost_fn: Callable,
    T0: float = 1000.0,
    T_min: float = 1e-3,
    alpha: float = 0.995,
    max_iter: int = 50000,
) -> Solution:
    current = initial
    best = initial
    T = T0

    for i in range(max_iter):
        if T < T_min:
            break
        candidate = neighbor_fn(current)
        delta = cost_fn(candidate) - cost_fn(current)

        if delta < 0 or random.random() < math.exp(-delta / T):
            current = candidate
        if cost_fn(current) < cost_fn(best):
            best = current

        T *= alpha

    return best
```

### Cooling Schedules
- Geometric: `T *= alpha` (most common, alpha ~ 0.99-0.999)
- Linear: `T -= delta`
- Logarithmic: `T = T0 / log(1 + k)`
- Adaptive: adjust alpha based on acceptance rate

## Tabu Search

### Template

```python
from collections import deque

def tabu_search(
    initial: Solution,
    neighbor_fn: Callable,
    cost_fn: Callable,
    tabu_tenure: int = 10,
    max_iter: int = 1000,
    aspiration: bool = True,
) -> Solution:
    current = initial
    best = initial
    tabu_list = deque(maxlen=tabu_tenure)

    for i in range(max_iter):
        neighbors = neighbor_fn(current)
        # Filter tabu moves (unless aspiration)
        candidates = [
            n for n in neighbors
            if n.move not in tabu_list
            or (aspiration and cost_fn(n) < cost_fn(best))
        ]
        if not candidates:
            continue

        current = min(candidates, key=cost_fn)
        tabu_list.append(current.move)

        if cost_fn(current) < cost_fn(best):
            best = current

    return best
```

### Memory Structures
- Short-term: recent moves forbidden (tabu list)
- Long-term: frequency-based diversification
- Aspiration: override tabu if improving best known

## Variable Neighborhood Search (VNS)

### Template

```python
def vns(
    initial: Solution,
    neighborhoods: list[Callable],  # ordered by size
    local_search: Callable,
    cost_fn: Callable,
    max_iter: int = 100,
) -> Solution:
    best = initial

    for i in range(max_iter):
        k = 0
        while k < len(neighborhoods):
            # Shaking: random neighbor in k-th neighborhood
            candidate = neighborhoods[k](best)
            # Local search
            improved = local_search(candidate)

            if cost_fn(improved) < cost_fn(best):
                best = improved
                k = 0  # restart from smallest neighborhood
            else:
                k += 1  # try larger neighborhood

    return best
```

## GRASP

### Template

```python
def grasp(
    cost_fn: Callable,
    greedy_randomized_construction: Callable,
    local_search: Callable,
    max_iter: int = 100,
    alpha: float = 0.3,  # RCL parameter
) -> Solution:
    best = None

    for i in range(max_iter):
        # Construction phase
        solution = greedy_randomized_construction(alpha)
        # Improvement phase
        solution = local_search(solution)

        if best is None or cost_fn(solution) < cost_fn(best):
            best = solution

    return best
```

### RCL (Restricted Candidate List)
- Alpha = 0: pure greedy
- Alpha = 1: pure random
- Adaptive alpha: learn best value during search

## Design Patterns

### Solution Representation
Choose representation that makes neighborhoods natural:
- Permutation -> swap, insert, 2-opt
- Binary vector -> flip, swap
- Integer vector -> increment/decrement, swap
- Partition -> move element, swap elements

### Neighborhood Operators
| Operator | Representation | Description |
|----------|---------------|-------------|
| Swap | Permutation | Exchange two positions |
| Insert | Permutation | Remove and reinsert |
| 2-opt | TSP/routing | Reverse a segment |
| Or-opt | Routing | Move segment of 1-3 elements |
| Flip | Binary | Toggle one bit |
| K-exchange | Set partition | Move k elements between sets |

### Hybrid Approaches
- Matheuristic: heuristic + exact solver (e.g., fix-and-optimize)
- Memetic: GA + local search
- Large neighborhood search (LNS): destroy + repair with solver
