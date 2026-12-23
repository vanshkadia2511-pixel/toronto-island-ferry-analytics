# Ferry Activity & Operational Efficiency Analytics System

An interactive Python + Streamlit analytics dashboard examining ticket-transaction patterns, proxy activity intensity, sustained low-activity periods, and data anomalies at **Jack Layton Ferry Terminal, Toronto** (Centre Island, Hanlan's Point, Ward's Island).

> **Important Proxy & Double-Counting Notice:** This dataset contains only 15-minute aggregate ticket sales and redemptions — **no route, vessel ID, vessel capacity, staffing, weather, or cost fields**. Adding `Sales + Redemptions` produces **Combined Transactions**, counting *both* purchase and scan events — **not unique passengers**. Every utilization-like indicator is an **activity proxy**, not physical vessel occupancy.

## Key Features (After Audit Remediation — Phases 1–3)
- **Corrected proxy KPIs** (all formulas, units, and limits documented in-app and in [`docs/data_dictionary.md`](docs/data_dictionary.md)):
  - **Activity Intensity Index (0–100, clipped)** = `mean(clip(Combined / P99 Benchmark, 0, 1) × 100)` — *replaced the legacy RPR-blended Load Index after audit showed `RPR` drove 87.3% of Winter's score from `Sales = 0` intervals*. Also reports median, P90, and % above benchmark.
  - **Low-Activity Interval %** *(renamed from "Idle Capacity %")* — includes sustained (≥1 hr) and daytime (`06:00–23:59`) vs overnight (`00:00–05:59`) breakdowns.
  - **Peak Strain Duration (Proxy)** — cumulative hours ≥90% of P99, hours excluding suspected batch-sync bursts, and contiguous runs ≥30 min.
  - **Operational Variability (CV)** — reported with all observed intervals, excluding suspected batch-sync bursts, and alongside robust **QCD = (Q3−Q1)/(Q3+Q1)**.
  - **Redemption Share (%)** *(bounded 0–100%)* and **Net Ticket Balance** (`Sales − Redemptions`) — kept strictly separate from activity intensity.
- **Expanded EDA & diagnostics:**
  - Daytime (`06:00–23:59`: **12.13%** missing) vs overnight (`00:00–05:59`: **83.29%** missing) gap analysis & year-level completeness.
  - Rolling 7-day and 30-day trends, YoY % changes, Net Ticket Balance trend, log-scale distribution histogram, Sales-vs-Redemptions scatter (Pearson r = `0.9182`, Spearman ρ = `0.7944`).
  - Mean vs median vs P90 hourly profiles, Top 10 daily peaks, and non-destructive spike sensitivity analysis.
- **Performance & engineering:**
  - Compact `int32`/`float32` dtypes and `@st.cache_data` caching for both loading and `engineer_features()`.
  - Clear labeling separating **Full Raw Dataset** metrics from **Current Filter** metrics.
  - GitHub Actions CI (`.github/workflows/ci.yml`) running `ruff` and `pytest`.

## Tech Stack
- **Python 3.12**, **Pandas**, **NumPy**, **Plotly**, **Streamlit** (no database required)
- Testing & linting: **pytest**, **ruff**

## Project Structure
```text
PROJECT2/
├── .github/workflows/ci.yml      # Automated ruff + pytest CI
├── .streamlit/config.toml        # UI theme & server config
├── app.py                        # Cached 5-tab Streamlit dashboard
├── requirements.txt              # Tested version ranges
├── data/
│   └── Toronto_Island_Ferry_Tickets.csv
├── src/
│   ├── config.py                 # Constants, thresholds, KPI metadata
│   ├── data_loader.py            # Validation, daytime/overnight missingness, anomaly flags
│   ├── features.py               # Corrected features, filters, rolling/YoY/hourly helpers
│   ├── kpis.py                   # KPI calculations, spike sensitivity, alerts, insights
│   └── charts.py                 # Plotly visualization builders
├── scripts/
│   ├── generate_metrics.py       # Produces verified docs/metrics_summary.json
│   └── capture_screenshots.py    # Headless Chrome screenshot verifier
├── tests/
│   └── test_ferry_analytics.py   # 9 unit & smoke tests
└── docs/
    ├── data_dictionary.md        # Raw + engineered schema & validation rules
    ├── metrics_summary.json      # Code-generated verified metrics
    ├── project_report.md         # Full internship project report & References
    ├── executive_summary.md      # 1–2 page stakeholder brief
    ├── deployment_and_videos.md  # Deploy guide & video talking points
    └── screenshots/              # Verified live browser screenshots
```

## Setup & Run Locally
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

python scripts\generate_metrics.py
ruff check --select F,B src tests scripts app.py
pytest -v
streamlit run app.py
```

## Data Source & License Attribution
- Input file: `data/Toronto_Island_Ferry_Tickets.csv` (`261,538` rows, `2015-05-01 13:30` to `2025-12-21 22:30`, newest first in raw file).
- **License:** **Open Government Licence – Toronto** (`https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/`).
  - *Contains information licensed under the [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).*
  - Derived metrics, proxy KPIs, aggregations, and anomaly flags are independent adaptations and do not imply endorsement by the City of Toronto.

## Key Limitations
1. **No physical capacity, route, staffing, or cost data** — ticket transactions cannot prove over-capacity, safety risk, or financial savings.
2. **Double-counting** — `Sales` (`12,972,051`) + `Redemptions` (`12,785,293`) = `25,757,344` transaction events, not unique passengers.
3. **Missing slots** — `111,651` of `373,189` slots (`29.92%`) absent (`83.29%` overnight vs `12.13%` daytime); zero observed rows have both counts equal to 0.
4. **Flagged spikes retained** — `36` suspected batch-sync bursts (max `14,445` on `2023-08-15 20:15`) remain flagged and retained; `CV` shifts from `2.033` to `1.913` when excluded.
5. **Partial boundary years** — `2015` starts May 1 (`42.79%` calendar coverage); `2025` ends Dec 21 (`73.08%` calendar coverage).
