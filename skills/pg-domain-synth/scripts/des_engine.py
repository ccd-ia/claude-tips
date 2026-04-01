#!/usr/bin/env python3
"""
Discrete-event simulation engine for synthetic data generation.

Reads a domain model's dynamics (state transitions, distributions, temporal
patterns, causal mechanisms) and simulates entity lifecycles using SimPy.

The engine produces events in the ontology format:
    (entity_id, event_type, occurred_at, knowledge_date, attributes)

Usage:
    from des_engine import DESEngine

    engine = DESEngine(config)
    events = engine.run(horizon_days=730, n_entities=5000)
"""

import json
import math
import random
from datetime import datetime, timedelta
from dataclasses import dataclass, field

try:
    import simpy
    HAS_SIMPY = True
except ImportError:
    HAS_SIMPY = False

from id_generators import SyntheticIDFactory


@dataclass
class EntitySpec:
    """Specification for an entity type from the domain model."""
    entity_type: str
    id_generator: str = 'generic'       # 'container', 'curp', 'vessel', etc.
    arrival_event: str = 'arrival'
    departure_event: str = 'departure'
    attributes: dict = field(default_factory=dict)


@dataclass
class TransitionSpec:
    """Specification for a state transition."""
    from_state: str
    to_state: str
    event_type: str
    duration_distribution: str = 'lognormal'
    duration_params: dict = field(default_factory=lambda: {'mu': 1.0, 'sigma': 0.5})
    probability: float = 1.0  # for branching
    reporting_delay_hours: float = 0.0
    attributes_generator: str = None


@dataclass
class TemporalPattern:
    """Specification for a temporal modulation pattern."""
    name: str
    period: str                          # 'daily', 'weekly', 'monthly', 'yearly'
    modulation: dict = field(default_factory=dict)
    # e.g., {'monday': 1.0, 'tuesday': 1.1, ..., 'sunday': 0.4}
    # or {'jan': 0.8, 'feb': 1.2, ...}


@dataclass
class CausalRule:
    """Specification for a causal mechanism."""
    cause_metric: str                    # e.g., 'yard_occupancy'
    effect_parameter: str                # e.g., 'dwell_duration_mu'
    relationship: str = 'linear'         # 'linear', 'threshold', 'exponential'
    coefficient: float = 1.0
    threshold: float = None


@dataclass
class GeneratedEvent:
    """A single generated event."""
    entity_id: str
    entity_type: str
    event_type: str
    occurred_at: datetime
    knowledge_date: datetime
    state_from: str = None
    state_to: str = None
    attributes: dict = field(default_factory=dict)


class DESEngine:
    """
    Discrete-event simulation engine.

    Simulates entity lifecycles through state transitions, generating
    events with realistic timing, distributions, and causal interactions.
    """

    def __init__(self, config: dict, seed: int = 42):
        if not HAS_SIMPY:
            raise ImportError(
                "SimPy is required for DES mode. Install with: "
                "pip install simpy --break-system-packages"
            )

        self.config = config
        self.seed = seed
        self.rng = random.Random(seed)
        self.id_factory = SyntheticIDFactory(seed=seed)

        # Parse config
        self.entity_specs = self._parse_entity_specs()
        self.transitions = self._parse_transitions()
        self.temporal_patterns = self._parse_temporal_patterns()
        self.causal_rules = self._parse_causal_rules()

        # Simulation state
        self.events: list[GeneratedEvent] = []
        self.system_metrics: dict = {}

    def _parse_entity_specs(self) -> dict[str, EntitySpec]:
        """Parse entity specifications from config."""
        specs = {}
        for entity_cfg in self.config.get('entities', []):
            spec = EntitySpec(
                entity_type=entity_cfg['type'],
                id_generator=entity_cfg.get('id_generator', 'generic'),
                arrival_event=entity_cfg.get('arrival_event', 'arrival'),
                departure_event=entity_cfg.get('departure_event', 'departure'),
                attributes=entity_cfg.get('attributes', {}),
            )
            specs[spec.entity_type] = spec
        return specs

    def _parse_transitions(self) -> dict[str, list[TransitionSpec]]:
        """Parse state transitions from config, grouped by from_state."""
        transitions = {}
        for t_cfg in self.config.get('transitions', []):
            spec = TransitionSpec(
                from_state=t_cfg['from'],
                to_state=t_cfg['to'],
                event_type=t_cfg['event_type'],
                duration_distribution=t_cfg.get('duration_distribution', 'lognormal'),
                duration_params=t_cfg.get('duration_params', {'mu': 1.0, 'sigma': 0.5}),
                probability=t_cfg.get('probability', 1.0),
                reporting_delay_hours=t_cfg.get('reporting_delay_hours', 0.0),
                attributes_generator=t_cfg.get('attributes_generator'),
            )
            transitions.setdefault(spec.from_state, []).append(spec)
        return transitions

    def _parse_temporal_patterns(self) -> list[TemporalPattern]:
        """Parse temporal patterns from config."""
        patterns = []
        for p_cfg in self.config.get('temporal_patterns', []):
            patterns.append(TemporalPattern(
                name=p_cfg['name'],
                period=p_cfg['period'],
                modulation=p_cfg.get('modulation', {}),
            ))
        return patterns

    def _parse_causal_rules(self) -> list[CausalRule]:
        """Parse causal rules from config."""
        rules = []
        for c_cfg in self.config.get('causal_rules', []):
            rules.append(CausalRule(
                cause_metric=c_cfg['cause'],
                effect_parameter=c_cfg['effect'],
                relationship=c_cfg.get('relationship', 'linear'),
                coefficient=c_cfg.get('coefficient', 1.0),
                threshold=c_cfg.get('threshold'),
            ))
        return rules

    def _sample_duration(self, dist: str, params: dict,
                         causal_modifier: float = 1.0) -> float:
        """Sample a duration from a distribution, modified by causal effects."""
        if dist == 'lognormal':
            mu = params.get('mu', 1.0) * causal_modifier
            sigma = params.get('sigma', 0.5)
            return self.rng.lognormvariate(math.log(mu), sigma)
        elif dist == 'exponential':
            rate = params.get('rate', 1.0) / causal_modifier
            return self.rng.expovariate(rate)
        elif dist == 'normal':
            mu = params.get('mu', 1.0) * causal_modifier
            sigma = params.get('sigma', 0.1)
            return max(0.01, self.rng.gauss(mu, sigma))
        elif dist == 'uniform':
            lo = params.get('low', 0.5) * causal_modifier
            hi = params.get('high', 2.0) * causal_modifier
            return self.rng.uniform(lo, hi)
        elif dist == 'constant':
            return params.get('value', 1.0) * causal_modifier
        else:
            return self.rng.lognormvariate(0, 0.5) * causal_modifier

    def _temporal_modifier(self, sim_time: float, start_date: datetime) -> float:
        """Compute temporal modulation for current simulation time."""
        current_date = start_date + timedelta(days=sim_time)
        modifier = 1.0

        for pattern in self.temporal_patterns:
            if pattern.period == 'weekly':
                day_name = current_date.strftime('%A').lower()
                modifier *= pattern.modulation.get(day_name, 1.0)
            elif pattern.period == 'monthly':
                month_name = current_date.strftime('%B').lower()[:3]
                modifier *= pattern.modulation.get(month_name, 1.0)
            elif pattern.period == 'daily':
                hour = current_date.hour
                modifier *= pattern.modulation.get(str(hour), 1.0)

        return modifier

    def _causal_modifier(self, parameter_name: str) -> float:
        """Compute causal modification based on current system state."""
        modifier = 1.0
        for rule in self.causal_rules:
            if rule.effect_parameter == parameter_name:
                metric_value = self.system_metrics.get(rule.cause_metric, 0)
                if rule.relationship == 'linear':
                    modifier *= 1.0 + rule.coefficient * metric_value
                elif rule.relationship == 'threshold':
                    if metric_value > (rule.threshold or 0):
                        modifier *= 1.0 + rule.coefficient
                elif rule.relationship == 'exponential':
                    modifier *= math.exp(rule.coefficient * metric_value)
        return max(0.1, modifier)  # floor to avoid zero/negative

    def _choose_transition(self, from_state: str) -> TransitionSpec:
        """Choose next transition based on branching probabilities."""
        candidates = self.transitions.get(from_state, [])
        if not candidates:
            return None

        # Normalize probabilities
        total_prob = sum(t.probability for t in candidates)
        r = self.rng.random() * total_prob
        cumulative = 0
        for t in candidates:
            cumulative += t.probability
            if r <= cumulative:
                return t
        return candidates[-1]

    def _generate_attributes(self, transition: TransitionSpec,
                              entity_attrs: dict) -> dict:
        """Generate event attributes based on transition and entity."""
        attrs = {}
        gen = transition.attributes_generator
        if gen == 'inspection':
            attrs['result'] = self.rng.choice(['clear', 'clear', 'clear', 'finding', 'hold'])
            attrs['inspector_id'] = f"INS-{self.rng.randint(100, 999)}"
            attrs['duration_hours'] = round(self.rng.lognormvariate(1.0, 0.8), 1)
        elif gen == 'yard_move':
            attrs['from_block'] = f"B{self.rng.randint(1, 20):02d}"
            attrs['to_block'] = f"B{self.rng.randint(1, 20):02d}"
        elif gen == 'gate':
            attrs['truck_id'] = f"PL-{self.rng.randint(100, 999)}-{''.join(self.rng.choices(string.ascii_uppercase, k=2))}"
        return attrs

    def _entity_lifecycle(self, env: 'simpy.Environment', entity_id: str,
                           entity_type: str, entity_attrs: dict,
                           start_date: datetime):
        """SimPy process: simulate one entity's lifecycle."""
        current_state = 'initial'

        # Record arrival / initial event
        spec = self.entity_specs.get(entity_type)
        if spec:
            self.events.append(GeneratedEvent(
                entity_id=entity_id,
                entity_type=entity_type,
                event_type=spec.arrival_event,
                occurred_at=start_date + timedelta(days=env.now),
                knowledge_date=start_date + timedelta(
                    days=env.now,
                    hours=self.rng.uniform(0, 2)
                ),
                state_from=None,
                state_to='initial',
                attributes=entity_attrs,
            ))

        # Initial state_change event (record initial attributes)
        self.events.append(GeneratedEvent(
            entity_id=entity_id,
            entity_type=entity_type,
            event_type='state_change',
            occurred_at=start_date + timedelta(days=env.now),
            knowledge_date=start_date + timedelta(days=env.now),
            attributes={'snapshot': entity_attrs, 'reason': 'initial_state'},
        ))

        current_state = 'initial'

        # Walk through transitions until terminal state or no more transitions
        max_steps = 50  # safety limit
        for _ in range(max_steps):
            transition = self._choose_transition(current_state)
            if transition is None:
                break

            # Compute duration with temporal and causal modifiers
            temporal_mod = self._temporal_modifier(env.now, start_date)
            causal_mod = self._causal_modifier(
                f"{transition.event_type}_duration")
            duration_days = self._sample_duration(
                transition.duration_distribution,
                transition.duration_params,
                causal_modifier=temporal_mod * causal_mod,
            )

            # Wait
            yield env.timeout(duration_days)

            # Reporting delay
            delay_hours = transition.reporting_delay_hours
            if delay_hours > 0:
                delay_hours *= self.rng.uniform(0.5, 1.5)

            # Generate event
            event_attrs = self._generate_attributes(transition, entity_attrs)
            self.events.append(GeneratedEvent(
                entity_id=entity_id,
                entity_type=entity_type,
                event_type=transition.event_type,
                occurred_at=start_date + timedelta(days=env.now),
                knowledge_date=start_date + timedelta(
                    days=env.now, hours=delay_hours),
                state_from=current_state,
                state_to=transition.to_state,
                attributes=event_attrs,
            ))

            current_state = transition.to_state

            # Update system metrics (for causal mechanisms)
            active_key = f"active_{entity_type}"
            self.system_metrics[active_key] = \
                self.system_metrics.get(active_key, 0) + 1

        # Record departure if applicable
        if spec and spec.departure_event:
            self.events.append(GeneratedEvent(
                entity_id=entity_id,
                entity_type=entity_type,
                event_type=spec.departure_event,
                occurred_at=start_date + timedelta(days=env.now),
                knowledge_date=start_date + timedelta(
                    days=env.now, hours=self.rng.uniform(0, 1)),
                state_from=current_state,
                state_to='departed',
                attributes={},
            ))

            active_key = f"active_{entity_type}"
            self.system_metrics[active_key] = \
                max(0, self.system_metrics.get(active_key, 0) - 1)

    def _arrival_process(self, env: 'simpy.Environment', entity_type: str,
                          start_date: datetime, n_entities: int,
                          horizon_days: float):
        """SimPy process: generate entity arrivals over the horizon."""
        spec = self.entity_specs[entity_type]

        # Compute inter-arrival rate from config
        arrival_config = self.config.get('arrival_process', {})
        base_rate = arrival_config.get('rate_per_day', n_entities / horizon_days)

        ids = self._generate_ids(entity_type, n_entities)
        entity_idx = 0

        while entity_idx < n_entities and env.now < horizon_days:
            # Temporal modulation of arrival rate
            temporal_mod = self._temporal_modifier(env.now, start_date)
            adjusted_rate = base_rate * temporal_mod

            # Inter-arrival time (Poisson process)
            if adjusted_rate > 0:
                inter_arrival = self.rng.expovariate(adjusted_rate)
            else:
                inter_arrival = 1.0

            yield env.timeout(inter_arrival)

            if entity_idx >= n_entities:
                break

            # Generate entity attributes
            entity_attrs = self._generate_entity_attrs(entity_type)

            # Start entity lifecycle
            env.process(self._entity_lifecycle(
                env, ids[entity_idx], entity_type, entity_attrs, start_date
            ))

            entity_idx += 1

    def _generate_ids(self, entity_type: str, n: int) -> list[str]:
        """Generate realistic IDs for an entity type."""
        spec = self.entity_specs.get(entity_type)
        gen_type = spec.id_generator if spec else 'generic'

        if gen_type == 'container':
            return self.id_factory.containers(n)
        elif gen_type == 'curp':
            return self.id_factory.curps(n)
        elif gen_type == 'vessel':
            return [v['imo_number'] for v in self.id_factory.vessels(n)]
        elif gen_type == 'electoral_section':
            return self.id_factory.electoral_sections(n)
        elif gen_type == 'booking':
            return self.id_factory.bookings(n)
        else:
            return [f"{entity_type.upper()}-{i:06d}" for i in range(n)]

    def _generate_entity_attrs(self, entity_type: str) -> dict:
        """Generate random entity attributes from config."""
        spec = self.entity_specs.get(entity_type)
        if not spec or not spec.attributes:
            return {}

        attrs = {}
        for attr_name, attr_cfg in spec.attributes.items():
            if isinstance(attr_cfg, list):
                attrs[attr_name] = self.rng.choice(attr_cfg)
            elif isinstance(attr_cfg, dict):
                if 'choices' in attr_cfg:
                    weights = attr_cfg.get('weights')
                    attrs[attr_name] = self.rng.choices(
                        attr_cfg['choices'], weights=weights, k=1)[0]
                elif 'min' in attr_cfg and 'max' in attr_cfg:
                    attrs[attr_name] = round(
                        self.rng.uniform(attr_cfg['min'], attr_cfg['max']), 2)
            else:
                attrs[attr_name] = attr_cfg
        return attrs

    def run(self, horizon_days: int = 730, n_entities: int = 5000,
            start_date: datetime = None) -> list[GeneratedEvent]:
        """Run the simulation and return generated events."""
        if start_date is None:
            start_date = datetime(2022, 1, 1)

        self.events = []
        self.system_metrics = {}

        env = simpy.Environment()

        # Start arrival processes for each entity type
        for entity_type, spec in self.entity_specs.items():
            env.process(self._arrival_process(
                env, entity_type, start_date, n_entities, horizon_days
            ))

        # Run simulation
        env.run(until=horizon_days)

        # Sort events by occurred_at
        self.events.sort(key=lambda e: e.occurred_at)

        return self.events

    def to_csv_rows(self) -> list[dict]:
        """Convert events to CSV-ready dicts."""
        rows = []
        for ev in self.events:
            row = {
                'entity_id': ev.entity_id,
                'entity_type': ev.entity_type,
                'event_type': ev.event_type,
                'occurred_at': ev.occurred_at.isoformat(),
                'knowledge_date': ev.knowledge_date.isoformat(),
                'state_from': ev.state_from or '',
                'state_to': ev.state_to or '',
                '_is_synthetic': 'true',
                '_generated_at': datetime.now().isoformat(),
            }
            # Flatten attributes
            for k, v in ev.attributes.items():
                if isinstance(v, dict):
                    row[f'attr_{k}'] = json.dumps(v)
                else:
                    row[f'attr_{k}'] = str(v) if v is not None else ''
            rows.append(row)
        return rows

    def summary(self) -> dict:
        """Return summary statistics of the generated data."""
        from collections import Counter
        event_types = Counter(e.event_type for e in self.events)
        entity_types = Counter(e.entity_type for e in self.events)
        return {
            'total_events': len(self.events),
            'event_type_counts': dict(event_types),
            'entity_type_counts': dict(entity_types),
            'time_range': {
                'start': min(e.occurred_at for e in self.events).isoformat() if self.events else None,
                'end': max(e.occurred_at for e in self.events).isoformat() if self.events else None,
            },
            'unique_entities': len(set(e.entity_id for e in self.events)),
        }


import string  # needed for _generate_attributes
