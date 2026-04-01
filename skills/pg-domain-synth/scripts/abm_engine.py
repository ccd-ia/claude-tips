#!/usr/bin/env python3
"""
Agent-based modeling engine for synthetic data generation.

Uses Mesa framework to simulate systems where dynamics emerge from
autonomous agents making independent decisions that interact.

The engine maps domain model concepts to ABM concepts:
    entities    → agent types
    events      → agent actions and interactions
    decisions   → agent decision rules (strategies)
    objectives  → agent utility functions
    causal mechanisms → agent interaction rules
    constraints → environment rules and resource limits
    spatial     → Mesa grid or continuous space

Output: events in the ontology format, same as DES and sampling engines.

Usage:
    from abm_engine import ABMEngine

    engine = ABMEngine(config)
    events = engine.run(n_steps=730, n_agents=500)
"""

import json
import math
import random
import string
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from collections import defaultdict

try:
    from mesa import Agent, Model
    from mesa.time import RandomActivation, SimultaneousActivation, StagedActivation
    from mesa.space import MultiGrid, ContinuousSpace
    from mesa.datacollection import DataCollector
    HAS_MESA = True
except ImportError:
    HAS_MESA = False

from id_generators import SyntheticIDFactory


@dataclass
class AgentSpec:
    """Specification for an agent type from the domain model."""
    agent_type: str
    id_generator: str = 'generic'
    n_agents: int = 100
    # Agent behavior
    strategy: str = 'default'           # decision-making strategy
    utility_function: str = None        # what the agent optimizes
    attributes: dict = field(default_factory=dict)
    # Spatial
    spatial: bool = False
    initial_position: str = 'random'    # 'random', 'clustered', 'fixed'
    movement_rule: str = None           # how the agent moves


@dataclass
class InteractionSpec:
    """Specification for an agent interaction rule."""
    name: str
    agent_types: list                    # which agent types interact
    trigger: str                         # 'proximity', 'resource', 'schedule', 'market'
    event_type: str                      # ontology event type produced
    probability: float = 1.0
    spatial_radius: float = None         # for proximity-based interactions
    attributes_generator: str = None
    reporting_delay_hours: float = 0.0


@dataclass
class ResourceSpec:
    """Shared resource in the environment."""
    name: str
    capacity: int
    spatial_position: tuple = None       # (x, y) if spatial
    attributes: dict = field(default_factory=dict)


@dataclass
class GeneratedEvent:
    """A single generated event from ABM."""
    entity_id: str
    entity_type: str
    event_type: str
    occurred_at: datetime
    knowledge_date: datetime
    attributes: dict = field(default_factory=dict)


# ============================================================
# Base Agent Classes
# ============================================================

if HAS_MESA:

    class DomainAgent(Agent):
        """
        Base agent class that maps domain model entities to Mesa agents.

        Subclass this for domain-specific behavior, or use the generic
        version configured by AgentSpec.
        """

        def __init__(self, unique_id, model, agent_spec: AgentSpec,
                     entity_id: str, attributes: dict):
            super().__init__(unique_id, model)
            self.agent_type = agent_spec.agent_type
            self.entity_id = entity_id
            self.strategy = agent_spec.strategy
            self.utility_function = agent_spec.utility_function
            self.attrs = attributes
            self.state = 'active'
            self.events_generated = []

            # Track history for state changes
            self._previous_attrs = dict(attributes)

        def step(self):
            """One simulation step. Override for domain-specific behavior."""
            # Default behavior: check for state changes, execute strategy
            self._check_state_changes()
            self._execute_strategy()
            self._interact_with_neighbors()

        def _check_state_changes(self):
            """Detect attribute changes and record state_change events."""
            for key, value in self.attrs.items():
                if key in self._previous_attrs and self._previous_attrs[key] != value:
                    self._record_event('state_change', {
                        'attribute': key,
                        'old_value': str(self._previous_attrs[key]),
                        'new_value': str(value),
                    })
            self._previous_attrs = dict(self.attrs)

        def _execute_strategy(self):
            """Execute the agent's decision-making strategy."""
            strategy = self.strategy
            if strategy == 'random_move' and hasattr(self.model, 'grid'):
                self._random_move()
            elif strategy == 'utility_maximize':
                self._utility_maximize()
            elif strategy == 'threshold':
                self._threshold_decision()
            # 'default' = no autonomous action

        def _random_move(self):
            """Move to a random neighboring cell."""
            if not hasattr(self.model, 'grid'):
                return
            possible = self.model.grid.get_neighborhood(
                self.pos, moore=True, include_center=False)
            if possible:
                new_pos = self.random.choice(possible)
                self.model.grid.move_agent(self, new_pos)

        def _utility_maximize(self):
            """Make decisions to maximize utility function."""
            # Generic: evaluate neighbors and move toward best utility
            pass

        def _threshold_decision(self):
            """Make a binary decision based on threshold."""
            threshold_attr = self.attrs.get('threshold_attribute', 'risk')
            threshold_val = self.attrs.get('threshold_value', 0.5)
            current_val = self.attrs.get(threshold_attr, 0)
            if current_val > threshold_val:
                self._record_event('threshold_exceeded', {
                    'attribute': threshold_attr,
                    'value': str(current_val),
                    'threshold': str(threshold_val),
                })

        def _interact_with_neighbors(self):
            """Check for interactions with nearby agents."""
            if not hasattr(self.model, 'grid') or not self.pos:
                return

            neighbors = self.model.grid.get_neighbors(
                self.pos, moore=True, radius=2, include_center=False)

            for neighbor in neighbors:
                if not isinstance(neighbor, DomainAgent):
                    continue
                # Check interaction rules
                for interaction in self.model.interaction_specs:
                    if (self.agent_type in interaction.agent_types and
                            neighbor.agent_type in interaction.agent_types and
                            self.agent_type != neighbor.agent_type):
                        if self.random.random() < interaction.probability:
                            self._record_interaction(neighbor, interaction)

        def _record_interaction(self, other: 'DomainAgent',
                                 interaction: InteractionSpec):
            """Record an interaction event between two agents."""
            attrs = {
                'other_entity_id': other.entity_id,
                'other_entity_type': other.agent_type,
                'interaction': interaction.name,
            }
            self._record_event(interaction.event_type, attrs)

        def _record_event(self, event_type: str, attributes: dict):
            """Record an event for this agent."""
            step = self.model.schedule.steps
            occurred = self.model.step_to_datetime(step)
            delay_hours = 0

            # Find reporting delay from interaction specs
            for interaction in self.model.interaction_specs:
                if interaction.event_type == event_type:
                    delay_hours = interaction.reporting_delay_hours
                    break

            if delay_hours > 0:
                delay_hours *= self.random.uniform(0.5, 1.5)

            knowledge = occurred + timedelta(hours=delay_hours)

            event = GeneratedEvent(
                entity_id=self.entity_id,
                entity_type=self.agent_type,
                event_type=event_type,
                occurred_at=occurred,
                knowledge_date=knowledge,
                attributes=attributes,
            )
            self.model.all_events.append(event)


    # ============================================================
    # Specialized Agent Types
    # ============================================================

    class ShipperAgent(DomainAgent):
        """
        Agent that chooses between ports/routes based on cost and time.
        Useful for: CIIT corridor, supply chain, logistics.
        """

        def step(self):
            self._check_state_changes()
            self._choose_route()

        def _choose_route(self):
            """Choose the best route based on current conditions."""
            if self.state != 'active':
                return

            # Find available resource agents (ports, warehouses)
            resources = [a for a in self.model.schedule.agents
                         if isinstance(a, ResourceAgent) and a.state == 'available']

            if not resources:
                return

            # Evaluate each resource by utility
            best = None
            best_utility = float('-inf')
            for resource in resources:
                utility = self._evaluate_resource(resource)
                if utility > best_utility:
                    best_utility = utility
                    best = resource

            if best:
                self._record_event('route_chosen', {
                    'destination': best.entity_id,
                    'utility': str(round(best_utility, 3)),
                })
                self.attrs['current_destination'] = best.entity_id

        def _evaluate_resource(self, resource: 'ResourceAgent') -> float:
            """Evaluate utility of using a resource."""
            # Base utility from cost and capacity
            cost = resource.attrs.get('cost', 1.0)
            congestion = resource.attrs.get('congestion', 0.0)
            distance = resource.attrs.get('distance', 1.0)

            # Utility = -cost - congestion_penalty - distance_penalty
            utility = -(cost + 2.0 * congestion + 0.5 * distance)
            # Add noise for bounded rationality
            utility += self.random.gauss(0, 0.1)
            return utility


    class ResourceAgent(DomainAgent):
        """
        Agent representing a shared resource (port, warehouse, facility).
        Tracks capacity and congestion.
        """

        def __init__(self, *args, capacity: int = 100, **kwargs):
            super().__init__(*args, **kwargs)
            self.capacity = capacity
            self.current_load = 0

        def step(self):
            # Update congestion metric
            self.attrs['congestion'] = self.current_load / max(self.capacity, 1)

            # Record periodic state
            if self.model.schedule.steps % 7 == 0:  # weekly
                self._record_event('resource_state', {
                    'capacity': str(self.capacity),
                    'load': str(self.current_load),
                    'congestion': str(round(self.attrs['congestion'], 3)),
                })

            self._check_state_changes()


    class VoterAgent(DomainAgent):
        """
        Agent for electoral modeling. Has preferences, information,
        and participates in election events.
        """

        def step(self):
            self._check_state_changes()
            self._update_information()
            self._decide_participation()

        def _update_information(self):
            """Update agent's information based on neighbors."""
            if not hasattr(self.model, 'grid') or not self.pos:
                return

            neighbors = self.model.grid.get_neighbors(
                self.pos, moore=True, radius=3)

            # Social influence: move preferences toward neighbors
            neighbor_agents = [n for n in neighbors if isinstance(n, VoterAgent)]
            if neighbor_agents:
                avg_preference = sum(
                    n.attrs.get('preference', 0.5) for n in neighbor_agents
                ) / len(neighbor_agents)
                # Bounded confidence: only influenced if close enough
                own_pref = self.attrs.get('preference', 0.5)
                if abs(avg_preference - own_pref) < 0.3:
                    self.attrs['preference'] = own_pref * 0.9 + avg_preference * 0.1

        def _decide_participation(self):
            """Decide whether to participate in current event."""
            # Only on election steps
            if not self.model.is_election_step():
                return

            participation_prob = self.attrs.get('participation_rate', 0.6)
            # Modify by preference strength (strong preferences → more participation)
            pref = self.attrs.get('preference', 0.5)
            strength = abs(pref - 0.5) * 2  # 0 to 1
            adjusted_prob = participation_prob * (0.7 + 0.6 * strength)

            if self.random.random() < adjusted_prob:
                self._record_event('vote', {
                    'preference': str(round(pref, 3)),
                    'section': str(self.attrs.get('section', '')),
                })


    # ============================================================
    # ABM Model
    # ============================================================

    class DomainModel(Model):
        """
        Mesa model configured from domain model specifications.
        """

        def __init__(self, config: dict, seed: int = 42):
            super().__init__()
            self.config = config
            self.seed = seed
            self.random.seed(seed)
            self.id_factory = SyntheticIDFactory(seed=seed)

            # Parse config
            self.agent_specs = self._parse_agent_specs()
            self.interaction_specs = self._parse_interactions()
            self.resource_specs = self._parse_resources()

            # Time config
            self.start_date = datetime.fromisoformat(
                config.get('start_date', '2022-01-01'))
            self.step_duration_days = config.get('step_duration_days', 1.0)

            # Election calendar (for electoral models)
            self.election_steps = set()
            for ed in config.get('election_dates', []):
                d = datetime.fromisoformat(ed)
                step = int((d - self.start_date).days / self.step_duration_days)
                self.election_steps.add(step)

            # Events storage
            self.all_events: list[GeneratedEvent] = []

            # Create spatial grid if any agents are spatial
            use_spatial = any(s.spatial for s in self.agent_specs.values())
            grid_width = config.get('grid_width', 50)
            grid_height = config.get('grid_height', 50)

            if use_spatial:
                self.grid = MultiGrid(grid_width, grid_height, torus=False)

            # Schedule
            schedule_type = config.get('schedule', 'random')
            if schedule_type == 'simultaneous':
                self.schedule = SimultaneousActivation(self)
            else:
                self.schedule = RandomActivation(self)

            # Create agents
            self._create_agents()

            # Data collector
            self.datacollector = DataCollector(
                model_reporters={
                    'n_events': lambda m: len(m.all_events),
                    'n_agents': lambda m: m.schedule.get_agent_count(),
                },
            )

        def _parse_agent_specs(self) -> dict[str, AgentSpec]:
            specs = {}
            for cfg in self.config.get('agents', []):
                spec = AgentSpec(
                    agent_type=cfg['type'],
                    id_generator=cfg.get('id_generator', 'generic'),
                    n_agents=cfg.get('n_agents', 100),
                    strategy=cfg.get('strategy', 'default'),
                    utility_function=cfg.get('utility_function'),
                    attributes=cfg.get('attributes', {}),
                    spatial=cfg.get('spatial', False),
                    initial_position=cfg.get('initial_position', 'random'),
                    movement_rule=cfg.get('movement_rule'),
                )
                specs[spec.agent_type] = spec
            return specs

        def _parse_interactions(self) -> list[InteractionSpec]:
            interactions = []
            for cfg in self.config.get('interactions', []):
                interactions.append(InteractionSpec(
                    name=cfg['name'],
                    agent_types=cfg['agent_types'],
                    trigger=cfg.get('trigger', 'proximity'),
                    event_type=cfg['event_type'],
                    probability=cfg.get('probability', 1.0),
                    spatial_radius=cfg.get('spatial_radius'),
                    reporting_delay_hours=cfg.get('reporting_delay_hours', 0),
                ))
            return interactions

        def _parse_resources(self) -> list[ResourceSpec]:
            resources = []
            for cfg in self.config.get('resources', []):
                resources.append(ResourceSpec(
                    name=cfg['name'],
                    capacity=cfg.get('capacity', 100),
                    spatial_position=tuple(cfg['position']) if 'position' in cfg else None,
                    attributes=cfg.get('attributes', {}),
                ))
            return resources

        def _generate_ids(self, agent_type: str, n: int) -> list[str]:
            spec = self.agent_specs.get(agent_type)
            gen = spec.id_generator if spec else 'generic'
            if gen == 'container':
                return self.id_factory.containers(n)
            elif gen == 'curp':
                return self.id_factory.curps(n)
            elif gen == 'vessel':
                return [v['imo_number'] for v in self.id_factory.vessels(n)]
            elif gen == 'electoral_section':
                return self.id_factory.electoral_sections(n)
            else:
                return [f"{agent_type.upper()}-{i:06d}" for i in range(n)]

        def _generate_attrs(self, spec: AgentSpec) -> dict:
            attrs = {}
            for name, cfg in spec.attributes.items():
                if isinstance(cfg, list):
                    attrs[name] = self.random.choice(cfg)
                elif isinstance(cfg, dict):
                    if 'choices' in cfg:
                        weights = cfg.get('weights')
                        attrs[name] = self.random.choices(
                            cfg['choices'], weights=weights, k=1)[0]
                    elif 'min' in cfg and 'max' in cfg:
                        attrs[name] = round(
                            self.random.uniform(cfg['min'], cfg['max']), 3)
                    elif 'mean' in cfg:
                        attrs[name] = round(
                            self.random.gauss(cfg['mean'], cfg.get('std', 0.1)), 3)
                else:
                    attrs[name] = cfg
            return attrs

        def _create_agents(self):
            agent_id = 0
            for agent_type, spec in self.agent_specs.items():
                ids = self._generate_ids(agent_type, spec.n_agents)

                # Choose agent class based on strategy or type
                agent_class = DomainAgent
                if spec.strategy in ('route_choice', 'utility_maximize'):
                    agent_class = ShipperAgent
                elif agent_type in ('port', 'warehouse', 'facility'):
                    agent_class = ResourceAgent
                elif agent_type in ('voter', 'citizen'):
                    agent_class = VoterAgent

                for i in range(spec.n_agents):
                    attrs = self._generate_attrs(spec)

                    if agent_class == ResourceAgent:
                        capacity = attrs.pop('capacity', 100)
                        agent = agent_class(
                            agent_id, self, spec, ids[i], attrs,
                            capacity=int(capacity))
                    else:
                        agent = agent_class(agent_id, self, spec, ids[i], attrs)

                    self.schedule.add(agent)

                    # Place on grid if spatial
                    if spec.spatial and hasattr(self, 'grid'):
                        if spec.initial_position == 'random':
                            x = self.random.randrange(self.grid.width)
                            y = self.random.randrange(self.grid.height)
                        elif spec.initial_position == 'clustered':
                            center_x = self.random.randrange(self.grid.width)
                            center_y = self.random.randrange(self.grid.height)
                            x = max(0, min(self.grid.width - 1,
                                           center_x + self.random.randint(-5, 5)))
                            y = max(0, min(self.grid.height - 1,
                                           center_y + self.random.randint(-5, 5)))
                        else:
                            x = self.random.randrange(self.grid.width)
                            y = self.random.randrange(self.grid.height)
                        self.grid.place_agent(agent, (x, y))

                    agent_id += 1

                    # Record initial state event
                    self.all_events.append(GeneratedEvent(
                        entity_id=ids[i],
                        entity_type=agent_type,
                        event_type='state_change',
                        occurred_at=self.start_date,
                        knowledge_date=self.start_date,
                        attributes={'snapshot': attrs, 'reason': 'initial_state'},
                    ))

        def step_to_datetime(self, step: int) -> datetime:
            return self.start_date + timedelta(days=step * self.step_duration_days)

        def is_election_step(self) -> bool:
            return self.schedule.steps in self.election_steps

        def step(self):
            self.datacollector.collect(self)
            self.schedule.step()


class ABMEngine:
    """
    Agent-based modeling engine wrapper.

    Reads config, runs Mesa model, returns events in ontology format.
    """

    def __init__(self, config: dict, seed: int = 42):
        if not HAS_MESA:
            raise ImportError(
                "Mesa is required for ABM mode. Install with: "
                "pip install mesa --break-system-packages"
            )
        self.config = config
        self.seed = seed

    def run(self, n_steps: int = 730, **kwargs) -> list[GeneratedEvent]:
        """Run the ABM simulation for n_steps."""
        model = DomainModel(self.config, seed=self.seed)

        print(f"  Running ABM: {n_steps} steps, "
              f"{model.schedule.get_agent_count()} agents")

        for i in range(n_steps):
            model.step()
            if (i + 1) % 100 == 0:
                print(f"    Step {i+1}/{n_steps}: {len(model.all_events)} events")

        # Sort events
        model.all_events.sort(key=lambda e: e.occurred_at)

        print(f"  Complete: {len(model.all_events)} events")
        return model.all_events

    def to_csv_rows(self, events: list[GeneratedEvent]) -> list[dict]:
        """Convert events to CSV-ready dicts."""
        rows = []
        for ev in events:
            row = {
                'entity_id': ev.entity_id,
                'entity_type': ev.entity_type,
                'event_type': ev.event_type,
                'occurred_at': ev.occurred_at.isoformat(),
                'knowledge_date': ev.knowledge_date.isoformat(),
                '_is_synthetic': 'true',
                '_generation_mode': 'abm',
                '_generated_at': datetime.now().isoformat(),
            }
            for k, v in ev.attributes.items():
                if isinstance(v, (dict, list)):
                    row[f'attr_{k}'] = json.dumps(v)
                else:
                    row[f'attr_{k}'] = str(v) if v is not None else ''
            rows.append(row)
        return rows

    def summary(self, events: list[GeneratedEvent]) -> dict:
        """Return summary statistics."""
        from collections import Counter
        event_types = Counter(e.event_type for e in events)
        entity_types = Counter(e.entity_type for e in events)
        return {
            'total_events': len(events),
            'event_type_counts': dict(event_types),
            'entity_type_counts': dict(entity_types),
            'unique_entities': len(set(e.entity_id for e in events)),
            'time_range': {
                'start': min(e.occurred_at for e in events).isoformat() if events else None,
                'end': max(e.occurred_at for e in events).isoformat() if events else None,
            },
        }
