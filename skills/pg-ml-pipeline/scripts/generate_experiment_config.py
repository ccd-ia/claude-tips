#!/usr/bin/env python3
"""
Generate an experiment_config.yaml from problem definition answers.

Usage:
    python3 generate_experiment_config.py \
        --entity "container" \
        --event "extended_inspection" \
        --decision-point "arrival" \
        --action "prioritize for immediate inspection" \
        --horizon "7 days" \
        --output experiment_config.yaml

    # Interactive mode:
    python3 generate_experiment_config.py --interactive --output experiment_config.yaml
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import yaml


def interactive_problem_definition() -> dict:
    """Walk the user through the five problem definition questions."""
    print("=" * 60)
    print("ML PROBLEM DEFINITION")
    print("=" * 60)
    print()

    print("1. ENTITY: What are we predicting about?")
    print("   (e.g., container, person, legal_case, electoral_section)")
    entity = input("   > ").strip()
    print()

    print("2. OUTCOME EVENT: What happens that we want to predict?")
    print("   (e.g., extended_inspection, adverse_outcome, fraud)")
    event = input("   > ").strip()
    print()

    print("3. DECISION POINT: When do we need the prediction?")
    print("   (e.g., arrival, filing, registration — an event type)")
    decision = input("   > ").strip()
    print()

    print("4. ACTION: What will someone do differently?")
    print("   (e.g., prioritize for inspection, escalate case, allocate resources)")
    action = input("   > ").strip()
    print()

    print("5. LABEL TIMESPAN: How far into the future are we predicting?")
    print("   (e.g., 7 days, 30 days, 3 months, 1 year)")
    horizon = input("   > ").strip()
    print()

    print("-" * 60)
    print("TEMPORAL CONFIGURATION")
    print("-" * 60)
    print()

    print("First as-of date (YYYY-MM-DD):")
    first = input("   > ").strip()
    print()

    print("Last as-of date (YYYY-MM-DD):")
    last = input("   > ").strip()
    print()

    print("Model update frequency (e.g., 1 month, 3 months, 6 months):")
    freq = input("   > ").strip() or "3 months"
    print()

    print("Training histories (comma-separated, e.g., '2 years, 5 years, all'):")
    histories = [h.strip() for h in input("   > ").split(",")]
    if not histories or histories == ['']:
        histories = ["2 years", "all"]
    print()

    print("Test duration (how long each test split covers, e.g., 3 months):")
    test_dur = input("   > ").strip() or "3 months"
    print()

    print("-" * 60)
    print("BIAS AUDIT")
    print("-" * 60)
    print()

    print("Subgroup columns for bias audit (comma-separated, e.g., 'origin_port, commodity_code'):")
    subgroups = [s.strip() for s in input("   > ").split(",")]
    if not subgroups or subgroups == ['']:
        subgroups = []
    print()

    return {
        'entity': entity,
        'event': event,
        'decision': decision,
        'action': action,
        'horizon': horizon,
        'first_as_of': first,
        'last_as_of': last,
        'frequency': freq,
        'histories': histories,
        'test_duration': test_dur,
        'subgroups': subgroups,
    }


def generate_config(entity: str, event: str, decision: str,
                    action: str, horizon: str,
                    first_as_of: str = "2020-01-01",
                    last_as_of: str = "2024-06-01",
                    frequency: str = "3 months",
                    histories: list = None,
                    test_duration: str = "3 months",
                    subgroups: list = None) -> dict:
    """Generate experiment config dictionary."""
    if histories is None:
        histories = ["2 years", "5 years", "all"]
    if subgroups is None:
        subgroups = []

    config = {
        'problem_definition': {
            'entity_type': entity,
            'outcome_event': event,
            'decision_point': decision,
            'action': action,
            'label_timespan': horizon,
            'description': (
                f"Predict whether a {entity} will experience {event} "
                f"within {horizon} of {decision}, to {action}."
            ),
        },
        'temporal_config': {
            'first_as_of_date': first_as_of,
            'last_as_of_date': last_as_of,
            'model_update_frequency': frequency,
            'training_histories': histories,
            'label_timespan': horizon,
            'test_duration': test_duration,
        },
        'cohort': {
            'description': (
                f"All {entity} entities that have had a {decision} event "
                f"at or before the as-of date"
            ),
            'query': (
                f"select e.entity_id, '{{as_of_date}}'::timestamptz as as_of_date\n"
                f"from ontology.entities e\n"
                f"where e.entity_type = '{entity}'\n"
                f"  and exists (\n"
                f"    select 1 from ontology.events ev\n"
                f"    where ev.entity_id = e.entity_id\n"
                f"      and ev.event_type = '{decision}'\n"
                f"      and ev.occurred_at <= '{{as_of_date}}'\n"
                f"  )"
            ),
        },
        'label': {
            'description': (
                f"Binary: 1 if {entity} has {event} within {horizon} "
                f"after as-of date, 0 otherwise"
            ),
            'query': (
                f"select c.entity_id, c.as_of_date,\n"
                f"  case when exists (\n"
                f"    select 1 from ontology.events ev\n"
                f"    where ev.entity_id = c.entity_id\n"
                f"      and ev.event_type = '{event}'\n"
                f"      and ev.occurred_at > c.as_of_date\n"
                f"      and ev.occurred_at <= c.as_of_date + interval '{horizon}'\n"
                f"  ) then 1 else 0 end as label\n"
                f"from ({{cohort_query}}) c"
            ),
        },
        'feature_groups': [
            {
                'prefix': 'event_counts',
                'description': 'Count of each event type in time windows',
                'from_events': 'all',
                'aggregations': ['count'],
                'intervals': ['30d', '90d', '180d', '1y', 'all'],
                'imputation': 'zero_noflag',
            },
            {
                'prefix': 'event_rates',
                'description': 'Proportion of specific event types',
                'from_events': 'all',
                'aggregations': ['rate'],
                'intervals': ['90d', '1y'],
                'imputation': 'zero_noflag',
            },
            {
                'prefix': 'recency',
                'description': 'Days since last event of each type',
                'from_events': 'all',
                'aggregations': ['days_since'],
                'intervals': ['n/a'],
                'imputation': 'mean',
            },
            {
                'prefix': 'trends',
                'description': 'Ratio of recent to historical event counts',
                'from_events': 'all',
                'aggregations': ['trend_ratio'],
                'intervals': ['30d_vs_180d', '90d_vs_1y'],
                'imputation': 'one',
            },
            {
                'prefix': 'entity_attrs',
                'description': 'Static attributes from entity table',
                'from_entity_attributes': 'all',
                'encoding': 'categorical',
            },
        ],
        'model_grid': {
            'sklearn.ensemble.RandomForestClassifier': {
                'n_estimators': [100, 500, 1000],
                'max_depth': [5, 10, 20, None],
                'min_samples_split': [10, 50],
            },
            'sklearn.ensemble.GradientBoostingClassifier': {
                'n_estimators': [100, 500],
                'max_depth': [3, 5, 10],
                'learning_rate': [0.01, 0.1],
            },
        },
        'evaluation': {
            'metrics': [
                {'precision_at_pct': [1, 5, 10, 25]},
                {'recall_at_pct': [1, 5, 10, 25]},
                'auc_roc',
                'average_precision',
            ],
            'bias_audit': {
                'subgroup_columns': subgroups,
                'metrics': ['precision_at_10_pct', 'recall_at_10_pct', 'fpr_at_10_pct'],
            },
        },
        'metadata': {
            'generated_at': datetime.now().isoformat(),
            'generated_by': 'pg-ml-pipeline/generate_experiment_config.py',
        },
    }

    return config


def main():
    parser = argparse.ArgumentParser(description='Generate ML experiment config')
    parser.add_argument('--interactive', action='store_true',
                        help='Interactive mode: guided questions')
    parser.add_argument('--entity', help='Entity type')
    parser.add_argument('--event', help='Outcome event type')
    parser.add_argument('--decision-point', help='Decision point event')
    parser.add_argument('--action', help='Action taken with prediction')
    parser.add_argument('--horizon', help='Label timespan')
    parser.add_argument('--first-as-of', default='2020-01-01')
    parser.add_argument('--last-as-of', default='2024-06-01')
    parser.add_argument('--frequency', default='3 months')
    parser.add_argument('--histories', nargs='+', default=['2 years', '5 years', 'all'])
    parser.add_argument('--test-duration', default='3 months')
    parser.add_argument('--subgroups', nargs='*', default=[])
    parser.add_argument('--output', required=True, help='Output YAML path')

    args = parser.parse_args()

    if args.interactive:
        params = interactive_problem_definition()
        config = generate_config(**params)
    else:
        if not all([args.entity, args.event, args.decision_point, args.action, args.horizon]):
            print("ERROR: --entity, --event, --decision-point, --action, --horizon required")
            print("       Or use --interactive for guided mode")
            sys.exit(1)

        config = generate_config(
            entity=args.entity,
            event=args.event,
            decision=args.decision_point,
            action=args.action,
            horizon=args.horizon,
            first_as_of=args.first_as_of,
            last_as_of=args.last_as_of,
            frequency=args.frequency,
            histories=args.histories,
            test_duration=args.test_duration,
            subgroups=args.subgroups,
        )

    with open(args.output, 'w') as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False,
                  allow_unicode=True, width=100)

    print(f"Experiment config written to {args.output}")
    print(f"\nProblem: {config['problem_definition']['description']}")


if __name__ == '__main__':
    main()
