# Ferry Capacity Utilization & Operational Efficiency Analytics System

An interactive Python + Streamlit analytics dashboard examining ticket-activity patterns, proxy capacity pressure, sustained low-activity periods, and data anomalies at **Jack Layton Ferry Terminal, Toronto** (Centre Island, Hanlan's Point, Ward's Island).

> **Important Proxy Notice:** This dataset contains only 15-minute aggregate ticket sales and redemptions. It has **no route, vessel ID, vessel capacity, staffing, or cost fields**. Every utilization metric is an **activity proxy**, not physical vessel occupancy. Do not interpret results as proof of over-capacity, safety risk, or financial savings.

## Features
- **Engineered features:**
  - `Total Activity = Sales Count + Redemption Count`
  - `Redemption Pressure Ratio (RPR) = Redemption Count / (Sales Count + 1)`
  - `Operational Load Index (0–100)` = `0.70 × min(Total / Benchmark, 1) × 100 + 0.30 × min(RPR / 5, 1) × 100`
  - `Sustained Idle Indicator` (consecutive 15-min intervals below idle threshold, default 4 slots = 1 hour)
- **Five documented KPIs** (formula, unit, and limits displayed in the app):
  - Capacity Utilization (Proxy) %
  - Congestion Pressure Index (0–100)
  - Idle Capacity % (Low-Activity Share + Sustained Idle Share)
  - Peak Strain Duration (cumulative hours above threshold)
  - Operational Variability (Coefficient of Variation, std / mean)
- **Interactive Streamlit Dashboard (`app.py`):**
  - Sidebar filters: Date range, Season, Day type (Weekday/Weekend), Granularity (`15-minute` / `Hourly` / `Daily`), adjustable proxy benchmark & thresholds.
  - Opt-in toggle for missing 15-minute slots (`fill_missing_zeros=False` by default).
  - Five tabs: **Overview & Timeline**, **Congestion & Idle Heatmaps**, **Patterns & Comparisons**, **Anomalies & Data Quality**, and **Methodology & Limits**.
  - Rule-based threshold alerts, plain-language insights, CSV download, and graceful empty/invalid filter handling.
- **Non-destructive anomaly handling:** Retains and flags IQR outliers, Modified Z-score outliers, P99.5 spikes, and suspected batch-sync bursts (`Total ≥ 2,000` and `|Sales − Redemptions| / Total ≤ 5%`). Never silently deletes records.

## Tech Stack
- **Python 3.12+**, **Pandas**, **NumPy**, **Plotly**, **Streamlit** (no database required)
- Testing & linting: **pytest**, **ruff**

## Project Structure
```text
PROJECT2/
├── app.py                        # Streamlit dashboard entrypoint
├── requirements.txt              # Runtime & dev dependencies
├── .streamlit/config.toml        # UI theme & server config
├── .gitignore                    # Excludes secrets, caches, raw CSV
├── data/
│   └── Toronto_Island_Ferry_Tickets.csv   # Local dataset (gitignored)
├── src/
│   ├── config.py                 # Constants, thresholds, KPI metadata
│   ├── data_loader.py            # Validation, gap analysis, anomaly flags
│   ├── features.py               # Feature engineering, filters, aggregation
│   ├── kpis.py                   # KPI calculations, alerts, insights
│   └── charts.py                 # Plotly visualization builders
├── scripts/
│   └── generate_metrics.py       # Produces verified docs/metrics_summary.json
├── tests/
│   └── test_ferry_analytics.py   # Unit tests for features, KPIs, filters
└── docs/
    ├── metrics_summary.json      # Code-generated summary figures
    ├── project_report.md         # Full internship project report
    ├── executive_summary.md      # 1–2 page stakeholder brief
    └── deployment_and_videos.md  # GitHub/Cloud guide & video talking points
```

## Setup & Run Locally
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# Generate verified metrics JSON
python scripts\generate_metrics.py

# Run unit tests
pytest -v

# Launch dashboard
streamlit run app.py
```

## Data Source & License Attribution
- Input file: `data/Toronto_Island_Ferry_Tickets.csv` (`261,538` rows, `8.6 MB`, `2015-05-01 13:30` to `2025-12-21 22:30`, newest first in raw file).
- **License:** **Open Government Licence – Toronto** (permits copying, modification, and redistribution with attribution, including for commercial/derivative uses).
  - *Contains information licensed under the [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).*
  - Derived metrics, proxy KPIs, aggregations, and anomaly flags in this repository are **adaptations** created for analytical demonstration and do not imply endorsement by the City of Toronto. Data is provided "as is".

## Key Limitations
1. **No physical capacity data:** Cannot calculate real vessel load factor or safety limits.
2. **No route breakdown:** Aggregate counts combine Centre Island, Hanlan's Point, and Ward's Island.
3. **Absent 15-minute slots:** 111,651 of 373,189 expected slots (29.92%) are missing from the raw feed (and zero observed rows have both Sales and Redemptions equal to 0).
4. **Extreme balanced spikes:** 36 intervals are flagged as suspected batch-sync / upload bursts (e.g., 14,445 tickets in one 15-min slot on 2023-08-15 20:15).
5. **Partial boundary years:** 2015 starts May 1; 2025 ends December 21.
