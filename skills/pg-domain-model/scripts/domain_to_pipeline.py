#!/usr/bin/env python3
"""
Generate pipeline artifacts from a domain model org-mode file.

Reads the structured domain_model.org and produces:
- ontology_scaffold.sql  — CREATE TABLE statements for entities and events
- etl_mapping_template.org — blank ETL mapping ready for partner data
- dashboard_spec.yaml — KPI and chart definitions

and appends a greenfield-seed appendix (candidate cohort/label/feature blocks)
to the domain_model.org itself — raw material for the ml-formalization skill,
NOT a runnable config. See docs/adr/0001-triage-pg-as-ml-substrate.md.

Usage:
    python3 domain_to_pipeline.py \
        --domain-model domain_model.org \
        --output-dir ./pipeline_artifacts/
"""

import argparse
import re
from datetime import datetime
from pathlib import Path

import yaml


def parse_org_table(text: str) -> list[dict]:
    """Parse an org-mode table into a list of dicts."""
    lines = [
        line.strip()
        for line in text.strip().split("\n")
        if line.strip() and not line.strip().startswith("|-")
    ]
    if not lines:
        return []

    # First line is headers
    headers = [h.strip() for h in lines[0].split("|") if h.strip()]
    rows = []
    for line in lines[1:]:
        values = [v.strip() for v in line.split("|") if v.strip()]
        if len(values) == len(headers):
            rows.append(dict(zip(headers, values)))
    return rows


def extract_section(content: str, heading: str) -> str:
    """Extract content under an org-mode heading."""
    pattern = rf"^\*+\s+{re.escape(heading)}\s*$"
    match = re.search(pattern, content, re.MULTILINE)
    if not match:
        return ""

    start = match.end()
    level = match.group().count("*")

    # Find next heading at same or higher level
    next_heading = re.search(rf"^\*{{1,{level}}}\s+", content[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(content)
    return content[start:end].strip()


def extract_tables_from_section(content: str, heading: str) -> list[list[dict]]:
    """Extract all org tables from a section."""
    section = extract_section(content, heading)
    tables = []
    table_pattern = r"(\|.*\|(?:\n\|.*\|)*)"
    for match in re.finditer(table_pattern, section):
        parsed = parse_org_table(match.group())
        if parsed:
            tables.append(parsed)
    return tables


def generate_ontology_sql(content: str) -> str:
    """Generate ontology scaffold SQL from domain model."""
    sql_lines = [
        "-- Ontology scaffold generated from domain model",
        f"-- Generated: {datetime.now().isoformat()}",
        "-- Review and adjust before executing.",
        "",
        "begin;",
        "",
        "create schema if not exists ontology;",
        'create extension if not exists "uuid-ossp";',
        'create extension if not exists "postgis";',
        "",
    ]

    # Extract entity tables
    for heading in ["Primary Entities", "Secondary Entities"]:
        tables = extract_tables_from_section(content, heading)
        for table in tables:
            for row in table:
                entity_type = row.get("Entity Type", "").strip()
                if not entity_type:
                    continue
                sql_lines.append(f"-- Entity type: {entity_type}")
                attrs = row.get("Key Attributes", row.get("Attributes", "")).strip()
                if attrs:
                    sql_lines.append(f"-- Expected attributes: {attrs}")

    sql_lines.extend(
        [
            "",
            "-- Entities table (from pg-ml-pipeline/setup_ml_schemas.sql)",
            "create table if not exists ontology.entities (",
            "    entity_id       uuid primary key default uuid_generate_v4(),",
            "    entity_type     text not null,",
            "    source_id       text not null,",
            "    source_table    text,",
            "    created_at      timestamptz not null default now(),",
            "    attributes      jsonb not null default '{}'::jsonb",
            ");",
            "",
            "create unique index if not exists idx_entities_type_source",
            "    on ontology.entities(entity_type, source_id);",
            "",
        ]
    )

    # Extract event types
    event_tables = extract_tables_from_section(content, "Event Catalog")
    if event_tables:
        sql_lines.append("-- Event types from domain model:")
        for row in event_tables[0]:
            etype = row.get("Event Type", "").strip()
            attrs = row.get("Key Attributes", "").strip()
            delay = row.get("Avg Reporting Delay", "").strip()
            if etype:
                sql_lines.append(f"--   {etype}: attributes=[{attrs}], delay={delay}")

    sql_lines.extend(
        [
            "",
            "-- Events table (from pg-ml-pipeline/setup_ml_schemas.sql)",
            "create table if not exists ontology.events (",
            "    event_id        uuid primary key default uuid_generate_v4(),",
            "    entity_id       uuid not null references ontology.entities(entity_id),",
            "    event_type      text not null,",
            "    occurred_at     timestamptz not null,",
            "    knowledge_date  timestamptz not null default now(),",
            "    location        geometry(Point, 4326),",
            "    attributes      jsonb not null default '{}'::jsonb,",
            "    source_table    text,",
            "    created_at      timestamptz not null default now()",
            ");",
            "",
            "create index if not exists idx_events_entity_type_knowledge",
            "    on ontology.events(entity_id, event_type, knowledge_date);",
            "",
        ]
    )

    # Extract expected event types as a validation check
    if event_tables:
        sql_lines.append("-- Expected event types (for validation)")
        sql_lines.append("create table if not exists ontology.expected_event_types (")
        sql_lines.append("    event_type text primary key,")
        sql_lines.append("    entity_type text not null,")
        sql_lines.append("    expected_attributes text[],")
        sql_lines.append("    avg_reporting_delay interval,")
        sql_lines.append("    description text")
        sql_lines.append(");")
        sql_lines.append("")
        for row in event_tables[0]:
            etype = row.get("Event Type", "").strip()
            entity = row.get("Entity Type", "").strip()
            if etype and entity:
                sql_lines.append(
                    f"insert into ontology.expected_event_types "
                    f"(event_type, entity_type) "
                    f"values ('{etype}', '{entity}') "
                    f"on conflict do nothing;"
                )
        sql_lines.append("")

    sql_lines.append("commit;")
    return "\n".join(sql_lines)


SEED_HEADING = "* Appendix: Greenfield-seed (candidate ML config)"


def generate_greenfield_seed(content: str) -> str:
    """Generate a greenfield-seed org APPENDIX from the domain model.

    This is *raw material* for the ml-formalization skill, NOT a runnable
    config. ml-formalization lifts these candidates into a greenfield-format
    config (any path; `triage run` takes it as a positional argument). Emitting
    a standalone yaml here would re-create the two-owner problem the triage-pg
    retarget removed — the operational layer is owned by ml-formalization +
    triage-pg, never by the domain model. See ADR
    docs/adr/0001-triage-pg-as-ml-substrate.md.

    Returns an org section (string) to be appended to domain_model.org.
    """
    # Derive a problem_type hint from decisions / objective.
    problem_hint = "ranking | binary_classification"
    decision_note = ""
    decision_tables = extract_tables_from_section(content, "Decisions")
    if decision_tables:
        for row in decision_tables[0]:
            decision = row.get("Decision", "").strip()
            capacity = row.get("Capacity", "").strip()
            if decision:
                decision_note = decision
                # A capacity constraint is the classic signal for a ranking /
                # top-k prioritization problem.
                if capacity:
                    problem_hint = (
                        "ranking  # capacity constraint -> top-k prioritization"
                    )
                break
    objective = extract_section(content, "Chosen operational objective")
    objective_note = objective.strip().splitlines()[0] if objective else ""

    # Cohort entity: the first primary entity type.
    entity_type = ""
    entity_tables = extract_tables_from_section(content, "Primary Entities")
    if entity_tables:
        for row in entity_tables[0]:
            etype = row.get("Entity Type", "").strip()
            if etype:
                entity_type = etype
                break

    # Feature candidates: the event types from the Event Catalog.
    event_types: list[str] = []
    event_tables = extract_tables_from_section(content, "Event Catalog")
    if event_tables:
        event_types = [
            r.get("Event Type", "").strip()
            for r in event_tables[0]
            if r.get("Event Type", "").strip()
        ]

    fairness = extract_section(content, "Fairness constraints")

    entity_label = entity_type or "<entity>"
    events_label = ", ".join(event_types) if event_types else "<event types>"
    lines = [
        SEED_HEADING,
        "  :PROPERTIES:",
        "  :SEED: greenfield",
        "  :END:",
        "",
        "  *Raw material for =ml-formalization= — not a runnable config.*",
        "  =ml-formalization= lifts these candidates into a greenfield-format",
        "  config (any path; =triage run= takes it as a positional argument).",
        "  Do NOT point =triage run= at this file, and do NOT treat this block",
        "  as a second source of truth for the operational layer.",
        "",
        "  #+name: greenfield-seed-candidate",
        "  #+begin_src yaml :eval never :exports code",
        "  # Candidate blocks derived from the domain model.",
        "  # Review and fill the TBDs when partner data arrives.",
        f"  problem_type: {problem_hint}",
    ]
    if decision_note:
        lines.append(f"  #   decision:  {decision_note}")
    if objective_note:
        lines.append(f"  #   objective: {objective_note}")
    lines += [
        "  cohort_config:",
        f"    # who is scored, as of each date (entity: {entity_label})",
        "    query: |",
        "      -- TBD when data arrives",
        "  label_config:",
        "    # the forward-looking target (realized outcome of the decision)",
        "    query: |",
        "      -- TBD when data arrives",
        "    include_missing_labels_in_train_as: false",
        "  # feature candidates (from the Event Catalog):",
        f"  #   event_counts over [30d, 90d, 180d, 1y, all] of: {events_label}",
        f"  #   recency (days_since) per event type: {events_label}",
    ]
    if fairness:
        first = fairness.strip().splitlines()[0]
        lines.append(f"  # bias audit / fairness constraint: {first}")
    lines += ["  #+end_src", ""]
    return "\n".join(lines)


def append_greenfield_seed(domain_model_path: Path, seed: str) -> None:
    """Idempotently (re)write the greenfield-seed appendix in domain_model.org.

    If the appendix already exists, its own section is excised in place (from
    the seed heading up to the next top-level ``* `` heading, or EOF) and the
    fresh block is re-inserted at the same spot; otherwise it is appended at the
    end. Bounding the strip to the appendix's own section means a re-run never
    clobbers a following section (e.g. Changelog) even if the appendix isn't
    last.
    """
    text = domain_model_path.read_text()
    idx = text.find(SEED_HEADING)
    if idx != -1:
        rest = text[idx + len(SEED_HEADING) :]
        nxt = re.search(r"\n\* ", rest)
        end = idx + len(SEED_HEADING) + nxt.start() + 1 if nxt else len(text)
        head, tail = text[:idx].rstrip() + "\n", text[end:]
        block = seed if tail else seed.rstrip() + "\n"
        domain_model_path.write_text(head + "\n" + block + tail)
        return
    if not text.endswith("\n"):
        text += "\n"
    domain_model_path.write_text(text + "\n" + seed.rstrip() + "\n")


def generate_etl_template(content: str) -> str:
    """Generate ETL mapping template from domain model."""
    lines = [
        "#+TITLE: ETL Mapping: [PARTNER] → Domain Ontology",
        "#+DATE: [DATE]",
        "",
        "* Instructions",
        "",
        "  Fill in this mapping when partner data arrives.",
        "  For each partner file/table, map columns to the domain ontology.",
        "",
        "* Partner Data Inventory",
        "",
        "  | File/Table | Rows (est) | Columns | Format | Notes |",
        "  |------------+------------+---------+--------+-------|",
        "  |            |            |         |        |       |",
        "",
        "* Entity Mapping",
        "",
    ]

    entity_tables = extract_tables_from_section(content, "Primary Entities")
    if entity_tables:
        for row in entity_tables[0]:
            etype = row.get("Entity Type", "").strip()
            eid = row.get("Identifier", "").strip()
            attrs = row.get("Key Attributes", row.get("Attributes", "")).strip()
            if etype:
                lines.extend(
                    [
                        f"** {etype}",
                        "",
                        f"   Domain identifier: {eid}",
                        f"   Expected attributes: {attrs}",
                        "",
                        "   | Partner Column | Maps To | Transform |",
                        "   |----------------+---------+-----------|",
                        f"   |                | source_id ({eid}) |           |",
                    ]
                )
                for attr in (a.strip() for a in attrs.split(",") if a.strip()):
                    lines.append(f"   |                | {attr} |           |")
                lines.append("")

    lines.extend(
        [
            "* Event Mapping",
            "",
        ]
    )

    event_tables = extract_tables_from_section(content, "Event Catalog")
    if event_tables:
        for row in event_tables[0]:
            etype = row.get("Event Type", "").strip()
            attrs = row.get("Key Attributes", "").strip()
            delay = row.get("Avg Reporting Delay", "").strip()
            if etype:
                lines.extend(
                    [
                        f"** {etype}",
                        "",
                        f"   Expected reporting delay: {delay}",
                        "",
                        "   | Partner Column | Maps To | Transform |",
                        "   |----------------+---------+-----------|",
                        "   |                | occurred_at |           |",
                        "   |                | knowledge_date |           |",
                    ]
                )
                for attr in (a.strip() for a in attrs.split(",") if a.strip()):
                    lines.append(
                        f"   |                | attributes.{attr} |           |"
                    )
                lines.append("")

    lines.extend(
        [
            "* Data Quality Notes",
            "",
            "  [Document issues found during initial data inspection.]",
            "",
            "* Unmapped Partner Columns",
            "",
            "  [Columns in partner data that don't map to the domain model.",
            "   May indicate missing ontology elements or irrelevant data.]",
        ]
    )

    return "\n".join(lines)


def generate_dashboard_spec(content: str) -> dict:
    """Generate dashboard specification YAML from domain model."""
    spec = {
        "metadata": {
            "generated_from": "domain_model.org",
            "generated_at": datetime.now().isoformat(),
            "status": "pre-data scaffold — review when data arrives",
        },
        "kpis": [],
        "panels": [],
        "suggested_charts": [],
    }

    # Extract KPIs from executive audience section
    kpi_tables = extract_tables_from_section(content, "KPIs")
    if kpi_tables:
        for row in kpi_tables[0]:
            kpi = row.get("KPI", "").strip()
            definition = row.get("Definition", "").strip()
            target = row.get("Target/Baseline", row.get("Target", "")).strip()
            viz = row.get("Visualization", "").strip()
            if kpi:
                spec["kpis"].append(
                    {
                        "name": kpi,
                        "definition": definition,
                        "target": target,
                        "visualization": viz or "metric_card",
                    }
                )

    # Extract dashboard panels from operational audience
    panel_tables = extract_tables_from_section(content, "Dashboard specification")
    if panel_tables:
        for row in panel_tables[0]:
            panel = row.get("Panel", "").strip()
            metrics = row.get("Metrics", "").strip()
            refresh = row.get("Refresh", "").strip()
            alert = row.get("Alert Threshold", "").strip()
            if panel:
                spec["panels"].append(
                    {
                        "name": panel,
                        "metrics": metrics,
                        "refresh_interval": refresh,
                        "alert_threshold": alert,
                    }
                )

    # Suggest charts from domain model elements
    # State breakdown from entity states
    state_section = extract_section(content, "State Transition Diagram")
    if state_section:
        spec["suggested_charts"].append(
            {
                "type": "state_breakdown",
                "title": "Entity count by state",
                "source": "ontology.entities + state tracking",
                "chart_type": "stacked_bar",
            }
        )

    # Time series from event types
    event_tables = extract_tables_from_section(content, "Event Catalog")
    if event_tables:
        event_types = [
            r.get("Event Type", "").strip()
            for r in event_tables[0]
            if r.get("Event Type", "").strip()
        ]
        if event_types:
            spec["suggested_charts"].append(
                {
                    "type": "time_series",
                    "title": "Event rates over time",
                    "source": "ontology.events",
                    "event_types": event_types,
                    "chart_type": "line",
                }
            )

    # Histograms from expected distributions
    dist_tables = extract_tables_from_section(content, "Expected Distributions")
    if dist_tables:
        for row in dist_tables[0]:
            quantity = row.get("Quantity", "").strip()
            dist = row.get("Distribution", "").strip()
            if quantity:
                spec["suggested_charts"].append(
                    {
                        "type": "histogram",
                        "title": f"Distribution of {quantity}",
                        "expected_distribution": dist,
                        "chart_type": "histogram",
                    }
                )

    # Heatmaps from temporal patterns
    pattern_tables = extract_tables_from_section(content, "Temporal Patterns")
    if pattern_tables:
        for row in pattern_tables[0]:
            pattern = row.get("Pattern", "").strip()
            period = row.get("Period", "").strip()
            if pattern:
                spec["suggested_charts"].append(
                    {
                        "type": "heatmap",
                        "title": f"{pattern} pattern",
                        "period": period,
                        "chart_type": "heatmap",
                    }
                )

    return spec


def generate_presentation_outline(content: str) -> str:
    """Generate presentation outline org-mode file from domain model."""
    lines = [
        "#+TITLE: Presentation Outline: [PROJECT NAME]",
        "#+DATE: [DATE]",
        "#+OPTIONS: toc:2 num:t",
        "",
        "# Generated from domain_model.org by domain_to_pipeline.py",
        "# Customize for each audience before producing deliverables.",
        "",
    ]

    # Extract problem statement for context
    problem = extract_section(content, "Problem Statement")

    # Executive section
    lines.extend(
        [
            "* Executive Deliverables",
            "",
            "** Slide Deck",
            "",
            "*** Context",
            "",
        ]
    )
    if problem:
        lines.append(f"    {problem.strip()}")
    else:
        lines.append("    [Problem statement from domain model]")
    lines.append("")

    # Key narrative from executive audience
    narrative = extract_section(content, "Key narrative")
    lines.extend(
        [
            "*** Key Findings",
            "",
        ]
    )
    if narrative:
        lines.append(f"    {narrative.strip()}")
    else:
        lines.append("    [Key findings — fill after analysis]")
    lines.append("")

    # KPIs
    kpi_tables = extract_tables_from_section(content, "KPIs")
    lines.extend(
        [
            "*** KPI Summary",
            "",
        ]
    )
    if kpi_tables:
        lines.append("    | KPI | Definition | Target/Baseline | Visualization |")
        lines.append("    |-----+------------+-----------------+---------------|")
        for row in kpi_tables[0]:
            kpi = row.get("KPI", "").strip()
            defn = row.get("Definition", "").strip()
            target = row.get("Target/Baseline", row.get("Target", "")).strip()
            viz = row.get("Visualization", "").strip()
            if kpi:
                lines.append(f"    | {kpi} | {defn} | {target} | {viz} |")
    else:
        lines.append("    [KPIs — define in domain model Presentation Layer section]")
    lines.append("")

    lines.extend(
        [
            "*** Recommendations",
            "",
            "    [What should change based on findings]",
            "",
            "*** Appendix: Methodology",
            "",
            "    [Methods, caveats, data sources]",
            "",
        ]
    )

    # Technical section
    lines.extend(
        [
            "* Technical Deliverables",
            "",
            "** Analysis Notebooks",
            "",
        ]
    )
    analysis_tables = extract_tables_from_section(content, "Analyses")
    if analysis_tables:
        for row in analysis_tables[0]:
            analysis = row.get("Analysis", "").strip()
            method = row.get("Method", "").strip()
            output = row.get("Output", "").strip()
            tool = row.get("Tool", "").strip()
            if analysis:
                lines.extend(
                    [
                        f"*** {analysis}",
                        "",
                        f"    Method: {method}",
                        f"    Output: {output}",
                        f"    Tool: {tool}",
                        "",
                    ]
                )
    else:
        lines.extend(
            [
                "*** [Analysis 1]",
                "",
                "    Method: [approach]",
                "    Output: [deliverable]",
                "    Tool: [org-mode / Jupyter]",
                "",
            ]
        )

    lines.extend(
        [
            "** Technical Report Structure",
            "",
            "*** Objective",
            "",
            "    [Research question]",
            "",
            "*** Data",
            "",
            "    [Sources, time range, filters]",
            "",
            "*** Methodology",
            "",
            "    [Approach, assumptions, validation strategy]",
            "",
            "*** Results",
            "",
            "    [Findings with tables and charts]",
            "",
            "*** Discussion",
            "",
            "    [Interpretation, limitations, next steps]",
            "",
        ]
    )

    # Operational section
    lines.extend(
        [
            "* Operational Deliverables",
            "",
            "** Dashboard Specification",
            "",
        ]
    )
    panel_tables = extract_tables_from_section(content, "Dashboard specification")
    if panel_tables:
        lines.append("   | Panel | Metrics | Refresh | Alert Threshold |")
        lines.append("   |-------+---------+---------+-----------------|")
        for row in panel_tables[0]:
            panel = row.get("Panel", "").strip()
            metrics = row.get("Metrics", "").strip()
            refresh = row.get("Refresh", "").strip()
            alert = row.get("Alert Threshold", "").strip()
            if panel:
                lines.append(f"   | {panel} | {metrics} | {refresh} | {alert} |")
    else:
        lines.append(
            "   [Dashboard panels — define in domain model Presentation Layer section]"
        )
    lines.append("")

    lines.extend(
        [
            "** Alert Rules",
            "",
            "   [Threshold-based alerts from constraint monitoring]",
            "",
            "* Partner/Client Deliverables",
            "",
            "** Domain Specification Brief",
            "",
            "   [Simplified version of domain_model.org for partner review]",
            "",
            "** Data Request",
            "",
            "   [Columns and tables needed, derived from observation model]",
            "",
        ]
    )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Generate pipeline artifacts from domain model"
    )
    parser.add_argument(
        "--domain-model", required=True, help="Path to domain_model.org"
    )
    parser.add_argument(
        "--output-dir", default="./pipeline_artifacts", help="Output directory"
    )

    args = parser.parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    with open(args.domain_model, "r") as f:
        content = f.read()

    # Generate ontology SQL
    sql = generate_ontology_sql(content)
    sql_path = output_dir / "ontology_scaffold.sql"
    with open(sql_path, "w") as f:
        f.write(sql)
    print(f"Generated: {sql_path}")

    # Append the greenfield-seed appendix to the domain model itself. This is
    # raw material for ml-formalization, NOT a standalone config (which would
    # re-create the two-owner problem the triage-pg retarget removed).
    seed = generate_greenfield_seed(content)
    append_greenfield_seed(Path(args.domain_model), seed)
    print(f"Appended: greenfield-seed appendix -> {args.domain_model}")

    # Generate ETL mapping template
    etl = generate_etl_template(content)
    etl_path = output_dir / "etl_mapping_template.org"
    with open(etl_path, "w") as f:
        f.write(etl)
    print(f"Generated: {etl_path}")

    # Generate dashboard spec
    dashboard = generate_dashboard_spec(content)
    dashboard_path = output_dir / "dashboard_spec.yaml"
    with open(dashboard_path, "w") as f:
        yaml.dump(
            dashboard,
            f,
            default_flow_style=False,
            sort_keys=False,
            allow_unicode=True,
            width=100,
        )
    print(f"Generated: {dashboard_path}")

    # Generate presentation outline
    presentation = generate_presentation_outline(content)
    presentation_path = output_dir / "presentation_outline.org"
    with open(presentation_path, "w") as f:
        f.write(presentation)
    print(f"Generated: {presentation_path}")

    print(f"\nAll artifacts written to {output_dir}/")
    print("Review and adjust before using with pg-data-discovery and pg-ml-pipeline.")


if __name__ == "__main__":
    main()
