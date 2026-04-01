#!/usr/bin/env python3
"""
Statistical sampling engine for quick synthetic data generation.

Faster than DES but less structurally coherent. Generates entities and
events by sampling directly from distributions defined in the domain
model. Correlations are imposed statistically rather than emerging
from simulation.

Usage:
    from sampling_engine import SamplingEngine

    engine = SamplingEngine(config)
    events = engine.run(n_entities=50000)
"""

import json
import math
import random
from datetime import datetime, timedelta
from dataclasses import dataclass, field

from id_generators import SyntheticIDFactory


class SamplingEngine:
    """
    Fast synthetic data generator using direct distribution sampling.
    """

    def __init__(self, config: dict, seed: int = 42):
        self.config = config
        self.seed = seed
        self.rng = random.Random(seed)
        self.id_factory = SyntheticIDFactory(seed=seed)

    def _sample_distribution(self, dist: str, params: dict) -> float:
        """Sample a single value from a distribution."""
        if dist == 'lognormal':
            return self.rng.lognormvariate(
                math.log(params.get('mu', 1.0)),
                params.get('sigma', 0.5)
            )
        elif dist == 'exponential':
            return self.rng.expovariate(params.get('rate', 1.0))
        elif dist == 'normal':
            return max(0, self.rng.gauss(
                params.get('mu', 0), params.get('sigma', 1)))
        elif dist == 'poisson':
            # Approximate with normal for large lambda
            lam = params.get('lambda', 1.0)
            if lam > 20:
                return max(0, round(self.rng.gauss(lam, math.sqrt(lam))))
            # Direct method for small lambda
            L = math.exp(-lam)
            k, p = 0, 1.0
            while p > L:
                k += 1
                p *= self.rng.random()
            return k - 1
        elif dist == 'uniform':
            return self.rng.uniform(
                params.get('low', 0), params.get('high', 1))
        elif dist == 'beta':
            return self.rng.betavariate(
                params.get('alpha', 2), params.get('beta', 5))
        elif dist == 'constant':
            return params.get('value', 1.0)
        else:
            return self.rng.lognormvariate(0, 0.5)

    def _generate_entity(self, entity_type: str, entity_cfg: dict) -> dict:
        """Generate a single entity with attributes."""
        # Generate ID
        gen_type = entity_cfg.get('id_generator', 'generic')
        if gen_type == 'container':
            entity_id = self.id_factory.containers(1)[0]
        elif gen_type == 'curp':
            entity_id = self.id_factory.curps(1)[0]
        elif gen_type == 'vessel':
            entity_id = self.id_factory.vessels(1)[0]['imo_number']
        elif gen_type == 'electoral_section':
            entity_id = self.id_factory.electoral_sections(1)[0]
        else:
            entity_id = f"{entity_type.upper()}-{self.rng.randint(100000, 999999)}"

        # Generate attributes
        attrs = {}
        for attr_name, attr_cfg in entity_cfg.get('attributes', {}).items():
            if isinstance(attr_cfg, list):
                attrs[attr_name] = self.rng.choice(attr_cfg)
            elif isinstance(attr_cfg, dict):
                if 'choices' in attr_cfg:
                    weights = attr_cfg.get('weights')
                    attrs[attr_name] = self.rng.choices(
                        attr_cfg['choices'], weights=weights, k=1)[0]
                elif 'distribution' in attr_cfg:
                    attrs[attr_name] = round(self._sample_distribution(
                        attr_cfg['distribution'], attr_cfg.get('params', {})), 2)
                elif 'min' in attr_cfg and 'max' in attr_cfg:
                    attrs[attr_name] = round(self.rng.uniform(
                        attr_cfg['min'], attr_cfg['max']), 2)
            else:
                attrs[attr_name] = attr_cfg

        return {'entity_id': entity_id, 'entity_type': entity_type,
                'attributes': attrs}

    def _generate_event_sequence(self, entity: dict,
                                  start_date: datetime) -> list[dict]:
        """Generate a sequence of events for an entity by sampling."""
        events = []
        transitions = self.config.get('transitions', [])
        entity_type = entity['entity_type']

        # Arrival time: uniform over the horizon with temporal modulation
        horizon_days = self.config.get('horizon_days', 730)
        arrival_day = self.rng.uniform(0, horizon_days)

        # Apply weekly pattern to arrival probability (rejection sampling)
        weekly = {}
        for p in self.config.get('temporal_patterns', []):
            if p.get('period') == 'weekly':
                weekly = p.get('modulation', {})
                break

        if weekly:
            for _ in range(100):  # max rejection attempts
                test_date = start_date + timedelta(days=arrival_day)
                day_name = test_date.strftime('%A').lower()
                prob = weekly.get(day_name, 1.0) / max(weekly.values() or [1.0])
                if self.rng.random() < prob:
                    break
                arrival_day = self.rng.uniform(0, horizon_days)

        current_time = arrival_day
        current_state = 'initial'

        # Build transition lookup
        trans_by_state = {}
        for t in transitions:
            trans_by_state.setdefault(t['from'], []).append(t)

        # Walk through states
        max_steps = 50
        for _ in range(max_steps):
            candidates = trans_by_state.get(current_state, [])
            if not candidates:
                break

            # Choose transition
            total_prob = sum(t.get('probability', 1.0) for t in candidates)
            r = self.rng.random() * total_prob
            cumulative = 0
            chosen = candidates[-1]
            for t in candidates:
                cumulative += t.get('probability', 1.0)
                if r <= cumulative:
                    chosen = t
                    break

            # Sample duration
            duration = self._sample_distribution(
                chosen.get('duration_distribution', 'lognormal'),
                chosen.get('duration_params', {'mu': 1.0, 'sigma': 0.5})
            )
            current_time += duration

            # Reporting delay
            delay_hours = chosen.get('reporting_delay_hours', 0)
            if delay_hours > 0:
                delay_hours *= self.rng.uniform(0.5, 1.5)

            occurred = start_date + timedelta(days=current_time)
            knowledge = occurred + timedelta(hours=delay_hours)

            events.append({
                'entity_id': entity['entity_id'],
                'entity_type': entity['entity_type'],
                'event_type': chosen['event_type'],
                'occurred_at': occurred.isoformat(),
                'knowledge_date': knowledge.isoformat(),
                'state_from': current_state,
                'state_to': chosen['to'],
                'attributes': json.dumps(entity['attributes']),
                '_is_synthetic': 'true',
                '_generated_at': datetime.now().isoformat(),
            })

            current_state = chosen['to']

        return events

    def run(self, n_entities: int = 50000,
            start_date: datetime = None) -> list[dict]:
        """Generate synthetic data for n entities."""
        if start_date is None:
            start_date = datetime(2022, 1, 1)

        all_events = []

        for entity_cfg in self.config.get('entities', []):
            entity_type = entity_cfg['type']
            # Split n_entities proportionally if multiple types
            n_this_type = n_entities  # simplification; could weight by config

            print(f"  Generating {n_this_type} {entity_type} entities...")
            for i in range(n_this_type):
                entity = self._generate_entity(entity_type, entity_cfg)
                events = self._generate_event_sequence(entity, start_date)
                all_events.extend(events)

                if (i + 1) % 10000 == 0:
                    print(f"    {i + 1}/{n_this_type} entities, "
                          f"{len(all_events)} events so far")

        # Sort by occurred_at
        all_events.sort(key=lambda e: e['occurred_at'])

        print(f"  Total: {len(all_events)} events for "
              f"{n_entities} entities")
        return all_events
