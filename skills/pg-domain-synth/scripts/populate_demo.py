#!/usr/bin/env python3
"""
Populate demo artifacts from synthetic data loaded in PostgreSQL.

Generates Streamlit dashboards, slide decks, and notebooks populated
with charts and metrics from the synthetic data.

Usage:
    python3 populate_demo.py \
        --database-url "$DATABASE_URL" \
        --domain-model domain_model.org \
        --template streamlit \
        --output demo_dashboard.py

    python3 populate_demo.py \
        --database-url "$DATABASE_URL" \
        --domain-model domain_model.org \
        --template notebook \
        --output demo_analysis.org
"""

import argparse
import os
from datetime import datetime


def generate_streamlit_dashboard(database_url: str, domain_model: str,
                                  output_path: str, schema: str = 'clean'):
    """Generate a Streamlit dashboard populated with synthetic data."""

    dashboard_code = f'''#!/usr/bin/env python3
"""
Demo Dashboard — Generated from domain model
⚠ DEMO — Synthetic Data — Prototype
Generated: {datetime.now().isoformat()}
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from sqlalchemy import create_engine

# ============================================================
# Configuration
# ============================================================

DATABASE_URL = "{database_url}"
SCHEMA = "{schema}"

st.set_page_config(
    page_title="Domain Analytics — DEMO",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Warning banner
st.warning("⚠ **DEMO — Synthetic Data** — This dashboard shows simulated data "
           "generated to match expected domain patterns. With your real data, "
           "this dashboard updates automatically.")

engine = create_engine(DATABASE_URL)

# ============================================================
# Sidebar Filters
# ============================================================

st.sidebar.title("Filters")

# Date range
date_range = st.sidebar.date_input(
    "Date range",
    value=(pd.Timestamp("2022-01-01"), pd.Timestamp("2023-12-31"))
)

# Entity type filter (if multiple)
entity_types = pd.read_sql(
    f"select distinct entity_type from ontology.entities", engine
)['entity_type'].tolist()

selected_types = st.sidebar.multiselect(
    "Entity type", entity_types, default=entity_types
)

# ============================================================
# KPI Cards
# ============================================================

st.title("Operational Overview")

col1, col2, col3, col4 = st.columns(4)

# Total entities
total_entities = pd.read_sql(f"""
    select count(distinct entity_id) as n
    from ontology.entities
    where entity_type = any(%(types)s)
""", engine, params={{"types": selected_types}}).iloc[0]['n']

col1.metric("Total Entities", f"{{total_entities:,}}")

# Total events
total_events = pd.read_sql(f"""
    select count(*) as n
    from ontology.events ev
    join ontology.entities e on ev.entity_id = e.entity_id
    where e.entity_type = any(%(types)s)
      and ev.occurred_at between %(start)s and %(end)s
""", engine, params={{
    "types": selected_types,
    "start": str(date_range[0]),
    "end": str(date_range[1])
}}).iloc[0]['n']

col2.metric("Total Events", f"{{total_events:,}}")

# Events per entity
if total_entities > 0:
    col3.metric("Avg Events/Entity", f"{{total_events / total_entities:.1f}}")

# Event types
n_event_types = pd.read_sql(f"""
    select count(distinct event_type) as n from ontology.events
""", engine).iloc[0]['n']
col4.metric("Event Types", n_event_types)

# ============================================================
# Time Series: Events Over Time
# ============================================================

st.subheader("Event Volume Over Time")

daily_events = pd.read_sql(f"""
    select date_trunc('week', ev.occurred_at)::date as week,
           ev.event_type,
           count(*) as n
    from ontology.events ev
    join ontology.entities e on ev.entity_id = e.entity_id
    where e.entity_type = any(%(types)s)
      and ev.occurred_at between %(start)s and %(end)s
    group by 1, 2
    order by 1
""", engine, params={{
    "types": selected_types,
    "start": str(date_range[0]),
    "end": str(date_range[1])
}})

if not daily_events.empty:
    fig = px.line(daily_events, x='week', y='n', color='event_type',
                  title='Weekly Event Volume by Type')
    st.plotly_chart(fig, use_container_width=True)

# ============================================================
# Distribution: Key Quantity
# ============================================================

st.subheader("Duration Distribution")

durations = pd.read_sql(f"""
    with entity_durations as (
        select
            e.entity_id,
            min(ev.occurred_at) as first_event,
            max(ev.occurred_at) as last_event,
            extract(epoch from max(ev.occurred_at) - min(ev.occurred_at)) / 86400.0 as duration_days
        from ontology.events ev
        join ontology.entities e on ev.entity_id = e.entity_id
        where e.entity_type = any(%(types)s)
          and ev.occurred_at between %(start)s and %(end)s
        group by e.entity_id
        having count(*) > 1
    )
    select duration_days from entity_durations
    where duration_days > 0 and duration_days < 100
""", engine, params={{
    "types": selected_types,
    "start": str(date_range[0]),
    "end": str(date_range[1])
}})

if not durations.empty:
    fig = px.histogram(durations, x='duration_days', nbins=50,
                       title='Entity Lifecycle Duration (days)',
                       labels={{'duration_days': 'Duration (days)'}})
    st.plotly_chart(fig, use_container_width=True)

# ============================================================
# Weekly Pattern Heatmap
# ============================================================

st.subheader("Temporal Patterns")

weekly_pattern = pd.read_sql(f"""
    select
        extract(dow from ev.occurred_at)::int as day_of_week,
        extract(hour from ev.occurred_at)::int as hour,
        count(*) as n
    from ontology.events ev
    join ontology.entities e on ev.entity_id = e.entity_id
    where e.entity_type = any(%(types)s)
      and ev.occurred_at between %(start)s and %(end)s
      and ev.event_type not in ('state_change')
    group by 1, 2
""", engine, params={{
    "types": selected_types,
    "start": str(date_range[0]),
    "end": str(date_range[1])
}})

if not weekly_pattern.empty:
    pivot = weekly_pattern.pivot(index='hour', columns='day_of_week', values='n').fillna(0)
    pivot.columns = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
    fig = px.imshow(pivot, title='Event Density by Day and Hour',
                    labels={{'x': 'Day', 'y': 'Hour', 'color': 'Events'}},
                    color_continuous_scale='Viridis')
    st.plotly_chart(fig, use_container_width=True)

# ============================================================
# Event Type Breakdown
# ============================================================

st.subheader("Event Type Distribution")

event_breakdown = pd.read_sql(f"""
    select ev.event_type, count(*) as n
    from ontology.events ev
    join ontology.entities e on ev.entity_id = e.entity_id
    where e.entity_type = any(%(types)s)
      and ev.occurred_at between %(start)s and %(end)s
      and ev.event_type != 'state_change'
    group by 1
    order by 2 desc
""", engine, params={{
    "types": selected_types,
    "start": str(date_range[0]),
    "end": str(date_range[1])
}})

if not event_breakdown.empty:
    fig = px.bar(event_breakdown, x='event_type', y='n',
                 title='Events by Type')
    st.plotly_chart(fig, use_container_width=True)

# ============================================================
# Footer
# ============================================================

st.markdown("---")
st.caption("⚠ DEMO — Synthetic Data — Generated by pg-domain-synth — "
           f"{{datetime.now().strftime('%Y-%m-%d')}}")
'''

    with open(output_path, 'w') as f:
        f.write(dashboard_code)
    print(f"Generated Streamlit dashboard: {output_path}")
    print(f"  Run with: streamlit run {output_path}")


def generate_notebook(database_url: str, domain_model: str,
                       output_path: str, schema: str = 'clean'):
    """Generate an org-mode analysis notebook."""

    notebook = f"""#+TITLE: Exploratory Analysis — DEMO (Synthetic Data)
#+DATE: {datetime.now().strftime('%Y-%m-%d')}
#+PROPERTY: header-args:python :session *demo* :results output
#+PROPERTY: header-args:sql :engine postgresql :dbconnection "{database_url}"

⚠ *DEMO — Synthetic Data* — This notebook analyses simulated data
generated to match expected domain patterns.

* Setup

#+begin_src python
import pandas as pd
import plotly.express as px
from sqlalchemy import create_engine

engine = create_engine("{database_url}")
print("Connected")
#+end_src

* Entity Overview

#+begin_src sql
select entity_type, count(*) as n_entities
from ontology.entities
group by entity_type;
#+end_src

* Event Overview

#+begin_src sql
select event_type, count(*) as n_events,
       count(distinct entity_id) as n_entities,
       min(occurred_at)::date as first_event,
       max(occurred_at)::date as last_event,
       round(avg(extract(epoch from knowledge_date - occurred_at) / 3600.0)::numeric, 1)
           as avg_reporting_delay_hours
from ontology.events
where event_type != 'state_change'
group by event_type
order by n_events desc;
#+end_src

* Duration Distribution

#+begin_src python
durations = pd.read_sql(\"\"\"
    with spans as (
        select entity_id,
               extract(epoch from max(occurred_at) - min(occurred_at)) / 86400.0 as days
        from ontology.events
        where event_type != 'state_change'
        group by entity_id
        having count(*) > 1
    )
    select days from spans where days > 0 and days < 100
\"\"\", engine)

fig = px.histogram(durations, x='days', nbins=50,
                   title='Entity Lifecycle Duration (days)')
fig.show()
print(f"Median: {{durations['days'].median():.1f}} days")
print(f"Mean: {{durations['days'].mean():.1f}} days")
print(f"90th percentile: {{durations['days'].quantile(0.9):.1f}} days")
#+end_src

* Weekly Pattern

#+begin_src python
weekly = pd.read_sql(\"\"\"
    select extract(dow from occurred_at)::int as dow, count(*) as n
    from ontology.events
    where event_type != 'state_change'
    group by 1 order by 1
\"\"\", engine)
weekly['day'] = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat']

fig = px.bar(weekly, x='day', y='n', title='Events by Day of Week')
fig.show()
#+end_src

* Path Analysis

#+begin_src sql
-- Most common event sequences (first 3 events per entity)
with numbered as (
    select entity_id, event_type,
           row_number() over (partition by entity_id order by occurred_at) as rn
    from ontology.events
    where event_type != 'state_change'
)
select
    max(case when rn=1 then event_type end) || ' → ' ||
    max(case when rn=2 then event_type end) || ' → ' ||
    max(case when rn=3 then event_type end) as path,
    count(*) as n_entities
from numbered
where rn <= 3
group by entity_id
having count(*) >= 3
order by n_entities desc
limit 10;
#+end_src

* Reporting Delay Analysis

#+begin_src python
delays = pd.read_sql(\"\"\"
    select event_type,
           extract(epoch from knowledge_date - occurred_at) / 3600.0 as delay_hours
    from ontology.events
    where event_type != 'state_change'
      and knowledge_date > occurred_at
\"\"\", engine)

fig = px.box(delays, x='event_type', y='delay_hours',
             title='Reporting Delay by Event Type (hours)')
fig.show()
#+end_src

* Synthetic Data Validation

#+begin_src python
# Verify temporal patterns match config
from scipy import stats
import numpy as np

# Test: is the weekly pattern significantly non-uniform?
weekly_counts = weekly['n'].values
chi2, p = stats.chisquare(weekly_counts)
print(f"Weekly uniformity test: chi2={{chi2:.1f}}, p={{p:.4f}}")
print("  (p < 0.05 means significant weekly pattern — expected)")
#+end_src
"""

    with open(output_path, 'w') as f:
        f.write(notebook)
    print(f"Generated notebook: {output_path}")


def main():
    parser = argparse.ArgumentParser(description='Populate demo artifacts')
    parser.add_argument('--database-url', required=True)
    parser.add_argument('--domain-model', default=None,
                        help='Path to domain_model.org')
    parser.add_argument('--template', choices=['streamlit', 'notebook', 'all'],
                        default='all')
    parser.add_argument('--output', default=None,
                        help='Output file path')
    parser.add_argument('--output-dir', default='./demo/',
                        help='Output directory (for --template all)')
    parser.add_argument('--schema', default='clean',
                        help='PostgreSQL schema to query')

    args = parser.parse_args()

    if args.template == 'streamlit' or args.template == 'all':
        output = args.output or os.path.join(args.output_dir, 'demo_dashboard.py')
        os.makedirs(os.path.dirname(output) or '.', exist_ok=True)
        generate_streamlit_dashboard(
            args.database_url, args.domain_model, output, args.schema)

    if args.template == 'notebook' or args.template == 'all':
        output = args.output or os.path.join(args.output_dir, 'demo_analysis.org')
        os.makedirs(os.path.dirname(output) or '.', exist_ok=True)
        generate_notebook(
            args.database_url, args.domain_model, output, args.schema)


if __name__ == '__main__':
    main()
