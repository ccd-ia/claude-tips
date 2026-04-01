#!/usr/bin/env python3
"""
Generate synthetic data from a domain model.

Reads domain_model.org (or synth_config.yaml) and produces synthetic CSV files
that can be fed directly into pg-data-discovery.

Usage:
    # DES mode (faithful simulation, for demos)
    python3 generate_synthetic.py \
        --config synth_config.yaml \
        --mode des \
        --horizon "2 years" \
        --n-entities 5000 \
        --output-dir ./synthetic_data/

    # Sampling mode (fast, for pipeline testing)
    python3 generate_synthetic.py \
        --config synth_config.yaml \
        --mode sampling \
        --n-entities 50000 \
        --output-dir ./synthetic_data/

    # What-if scenarios
    python3 generate_synthetic.py \
        --config synth_config.yaml \
        --mode des \
        --scenario high_demand \
        --output-dir ./synthetic_data/high_demand/
"""

import argparse
import csv
import json
import os
import uuid
from datetime import datetime
from pathlib import Path

import yaml


def load_config(config_path: str) -> dict:
    """Load synth configuration from YAML."""
    with open(config_path) as f:
        return yaml.safe_load(f)


def apply_scenario(config: dict, scenario_name: str) -> dict:
    """Apply a named scenario's overrides to the base config."""
    scenarios = config.get('scenarios', {})
    if scenario_name not in scenarios:
        available = list(scenarios.keys())
        raise ValueError(f"Scenario '{scenario_name}' not found. Available: {available}")

    overrides = scenarios[scenario_name]
    # Apply multipliers
    if 'arrival_rate_multiplier' in overrides:
        mult = overrides['arrival_rate_multiplier']
        if 'arrival_process' in config:
            config['arrival_process']['rate_per_day'] *= mult
    if 'inspection_rate_multiplier' in overrides:
        mult = overrides['inspection_rate_multiplier']
        for t in config.get('transitions', []):
            if 'inspection' in t.get('event_type', ''):
                t['probability'] = min(1.0, t.get('probability', 0.2) * mult)

    # Apply any direct overrides
    for key, value in overrides.items():
        if key.endswith('_multiplier'):
            continue
        if key in config:
            config[key] = value

    return config


def write_events_csv(events: list[dict], output_path: str):
    """Write events to CSV."""
    if not events:
        print("  No events to write")
        return

    # Collect all keys
    all_keys = set()
    for e in events:
        all_keys.update(e.keys())
    all_keys = sorted(all_keys)

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=all_keys, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(events)

    print(f"  Written: {output_path} ({len(events)} rows)")


def write_entities_csv(events: list, output_path: str, is_des: bool = False):
    """Extract unique entities and write to CSV."""
    entities = {}
    for e in events:
        if is_des:
            eid = e.entity_id
            etype = e.entity_type
            attrs = e.attributes if isinstance(e.attributes, dict) else {}
        else:
            eid = e.get('entity_id')
            etype = e.get('entity_type')
            attrs_str = e.get('attributes', '{}')
            try:
                attrs = json.loads(attrs_str) if isinstance(attrs_str, str) else attrs_str
            except (json.JSONDecodeError, TypeError):
                attrs = {}

        if eid and eid not in entities:
            entities[eid] = {
                'entity_id': eid,
                'entity_type': etype,
                '_is_synthetic': 'true',
            }
            for k, v in attrs.items():
                if not isinstance(v, dict):
                    entities[eid][k] = v

    rows = list(entities.values())
    if not rows:
        return

    all_keys = set()
    for r in rows:
        all_keys.update(r.keys())
    all_keys = sorted(all_keys)

    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=all_keys, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)

    print(f"  Written: {output_path} ({len(rows)} entities)")


def write_generation_metadata(output_dir: str, config: dict,
                               mode: str, n_entities: int,
                               n_events: int, scenario: str = None):
    """Write generation metadata file."""
    metadata = {
        'generation_id': str(uuid.uuid4()),
        'generated_at': datetime.now().isoformat(),
        'mode': mode,
        'n_entities': n_entities,
        'n_events': n_events,
        'scenario': scenario or 'baseline',
        'seed': config.get('seed', 42),
        'horizon_days': config.get('horizon_days', 730),
        'is_synthetic': True,
        'warning': 'THIS IS SYNTHETIC DATA. Do not use for operational decisions.',
    }

    path = os.path.join(output_dir, 'generation_metadata.json')
    with open(path, 'w') as f:
        json.dump(metadata, f, indent=2)
    print(f"  Written: {path}")
    return metadata


def main():
    parser = argparse.ArgumentParser(
        description='Generate synthetic data from domain model')
    parser.add_argument('--config', required=True,
                        help='Path to synth_config.yaml')
    parser.add_argument('--mode', choices=['des', 'sampling', 'abm'], default='des',
                        help='Generation mode: des (simulation), sampling (fast), or abm (agent-based)')
    parser.add_argument('--horizon', default=None,
                        help='Simulation horizon (e.g., "2 years", "180 days")')
    parser.add_argument('--n-entities', type=int, default=5000,
                        help='Number of entities to generate')
    parser.add_argument('--scenario', default=None,
                        help='Named scenario from config to apply')
    parser.add_argument('--seed', type=int, default=42,
                        help='Random seed for reproducibility')
    parser.add_argument('--output-dir', default='./synthetic_data/',
                        help='Output directory for generated files')

    args = parser.parse_args()

    # Load config
    config = load_config(args.config)
    config['seed'] = args.seed

    # Parse horizon
    if args.horizon:
        parts = args.horizon.lower().split()
        n = int(parts[0])
        unit = parts[1].rstrip('s')
        if unit == 'year':
            config['horizon_days'] = n * 365
        elif unit == 'month':
            config['horizon_days'] = n * 30
        elif unit == 'day':
            config['horizon_days'] = n

    # Apply scenario
    if args.scenario:
        config = apply_scenario(config, args.scenario)
        print(f"Applied scenario: {args.scenario}")

    # Create output directory
    output_dir = args.output_dir
    os.makedirs(output_dir, exist_ok=True)

    print(f"Generating synthetic data:")
    print(f"  Mode: {args.mode}")
    print(f"  Entities: {args.n_entities}")
    print(f"  Horizon: {config.get('horizon_days', 730)} days")
    print(f"  Seed: {args.seed}")
    print()

    if args.mode == 'des':
        from des_engine import DESEngine

        engine = DESEngine(config, seed=args.seed)
        events = engine.run(
            horizon_days=config.get('horizon_days', 730),
            n_entities=args.n_entities,
        )

        # Write events CSV
        event_rows = engine.to_csv_rows()
        write_events_csv(event_rows,
                         os.path.join(output_dir, 'synthetic_events.csv'))

        # Write entities CSV
        write_entities_csv(events, os.path.join(output_dir, 'synthetic_entities.csv'),
                           is_des=True)

        # Print summary
        summary = engine.summary()
        print(f"\n  Summary: {summary['total_events']} events, "
              f"{summary['unique_entities']} entities")
        print(f"  Event types: {summary['event_type_counts']}")
        n_events = summary['total_events']

    elif args.mode == 'sampling':
        from sampling_engine import SamplingEngine

        engine = SamplingEngine(config, seed=args.seed)
        event_rows = engine.run(n_entities=args.n_entities)

        # Write events CSV
        write_events_csv(event_rows,
                         os.path.join(output_dir, 'synthetic_events.csv'))

        # Write entities CSV
        write_entities_csv(event_rows,
                           os.path.join(output_dir, 'synthetic_entities.csv'))

        n_events = len(event_rows)

    elif args.mode == 'abm':
        from abm_engine import ABMEngine

        engine = ABMEngine(config, seed=args.seed)
        events = engine.run(
            n_steps=config.get('horizon_days', 730),
        )

        # Write events CSV
        event_rows = engine.to_csv_rows(events)
        write_events_csv(event_rows,
                         os.path.join(output_dir, 'synthetic_events.csv'))

        # Write entities CSV
        write_entities_csv(events, os.path.join(output_dir, 'synthetic_entities.csv'),
                           is_des=True)

        # Print summary
        summary = engine.summary(events)
        print(f"\n  Summary: {summary['total_events']} events, "
              f"{summary['unique_entities']} entities")
        print(f"  Event types: {summary['event_type_counts']}")
        n_events = summary['total_events']

    # Write metadata
    write_generation_metadata(
        output_dir, config, args.mode, args.n_entities, n_events, args.scenario)

    print(f"\nDone. Files in {output_dir}/")
    print(f"Load with: python3 pg-data-discovery/scripts/ingest_file.py "
          f"--directory {output_dir} --database-url $DATABASE_URL")


if __name__ == '__main__':
    main()
