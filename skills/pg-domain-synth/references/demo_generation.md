# Synthetic Identifiers & Demo Generation

## Identifier Strategy

Synthetic identifiers must be **realistic enough for demos** but
**distinguishable on inspection** from real identifiers.

### Approach: Reserved Ranges

Each identifier type uses a range or prefix that is structurally valid
but known not to conflict with real identifiers:

| ID Type | Real Format | Synthetic Range | Why Safe |
|---|---|---|---|
| Container (ISO 6346) | MSCU1234567 | SXT*, SYN*, DEM*, SXC* prefixes | Not registered with BIC |
| Mexican CURP | AAAA######H/M##CCC## | Valid structure, random names | Combinatorially unlikely to collide |
| Mexican RFC | AAAA######CCC | Valid structure, random names | Same as CURP |
| Vessel IMO | IMO####### | IMO8xxxxxx range | 8-prefix reserved in our system |
| Port codes (UN/LOCODE) | MXMAN | Real codes used | Ports are public data, no privacy concern |
| Booking numbers | BK######### | Standard format | No global registry to collide with |
| Electoral sections | ########  | Valid state/district/section | Random combination, not tied to real sections |

### Metadata watermarking

Every synthetic record carries:

```csv
entity_id,event_type,...,_is_synthetic,_generation_id,_generated_at
SXTU1234567,arrival,...,true,gen_abc123,2026-03-08T12:00:00
```

- `_is_synthetic`: always `true` — column present in every file
- `_generation_id`: UUID linking to the generation run metadata
- `_generated_at`: timestamp of generation

### Database-level separation

When loaded into PostgreSQL, synthetic data goes to a separate schema:

```sql
-- Synthetic data uses raw_synthetic.* instead of raw.*
create schema if not exists raw_synthetic;
-- pg-data-discovery loads here when _is_synthetic is detected
```

## Demo Generation

### What makes a good demo

1. **Visual density**: enough data points that charts look real (>1000 entities)
2. **Temporal coverage**: at least 6 months to show patterns
3. **Variation**: include edge cases, outliers, seasonal effects
4. **Narratability**: the data should tell a story ("here's what normal looks
   like, here's the anomaly, here's what the model catches")
5. **Interactivity**: let the partner filter by their relevant dimensions
   (their port, their region, their case type)

### Demo artifact generation

From synthetic data loaded in PostgreSQL, generate:

**Dashboard (Streamlit)**

```bash
python3 scripts/populate_demo.py \
    --database-url "$DATABASE_URL" \
    --domain-model domain_model.org \
    --template streamlit \
    --output demo_dashboard.py
```

The dashboard scaffold reads KPIs from the domain model's presentation
layer and queries synthetic data in PostgreSQL.

**Slides (PPTX)**

```bash
python3 scripts/populate_demo.py \
    --database-url "$DATABASE_URL" \
    --domain-model domain_model.org \
    --template slides \
    --output demo_slides.pptx
```

Slides include:
1. System overview (from domain model boundary diagram)
2. KPI cards (computed from synthetic data)
3. Key visualizations (time series, distributions, maps)
4. Model performance preview (if ML pipeline was run on synthetic data)
5. "With your data, we could..." slide

**Notebooks**

```bash
python3 scripts/populate_demo.py \
    --database-url "$DATABASE_URL" \
    --domain-model domain_model.org \
    --template notebook \
    --output demo_analysis.org
```

Org-mode notebook with pre-computed analyses on synthetic data:
- Exploratory analysis (distributions, patterns, anomalies)
- Feature importance (if ML pipeline was run)
- Model diagnostics
- All clearly labeled as synthetic

### What-if demo

The most powerful demo technique: show the partner two scenarios.

```bash
# Generate baseline
python3 generate_synthetic.py --config synth_config.yaml --scenario baseline \
    --output-dir ./synth_baseline/

# Generate stress scenario
python3 generate_synthetic.py --config synth_config.yaml --scenario high_demand \
    --output-dir ./synth_high_demand/

# Load both to different schemas
psql -c "create schema if not exists demo_baseline"
psql -c "create schema if not exists demo_high_demand"

# Populate dashboards for both
python3 populate_demo.py --schema demo_baseline --template streamlit
python3 populate_demo.py --schema demo_high_demand --template streamlit
```

In the meeting: "Here's what your port looks like under normal operations.
Now here's what happens with 30% more traffic. See how dwell times
increase nonlinearly? That's the congestion feedback loop. Our model
can predict which containers will be affected and prioritize them."

### Proposal screenshots

For written proposals, generate static screenshots:

```python
# In populate_demo.py
import plotly.io as pio

fig = create_kpi_chart(data)
pio.write_image(fig, "proposal_images/kpi_trend.png", scale=2)
```

Include in DOCX/LaTeX proposals with caption:
"Figure: Simulated container dwell time trends (synthetic data).
With real operational data, this dashboard updates daily."

### Labeling for trust

Always include visible labels in demo materials:

- Dashboard header: "⚠ DEMO — Synthetic Data — [Domain] Prototype"
- Slide footer: "Data shown is synthetic, generated to match expected patterns"
- Notebook: first cell is a warning block
- Screenshot captions: always mention "synthetic data"

This builds trust rather than undermining it — it shows you understand
the domain well enough to simulate it, and that you're transparent about
what's real and what isn't.
