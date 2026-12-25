<div align="center">

# ⛴️ Toronto Island Ferry Analytics System

**Evidence-grounded ticket-transaction analytics, proxy activity monitoring, and data-quality auditing for Jack Layton Ferry Terminal (Centre Island · Hanlan's Point · Ward's Island).**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Charts-Plotly-3F4F75?logo=plotly&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-22%2F22%20passing-brightgreen)
![SQL](https://img.shields.io/badge/Cross--Check-DuckDB%2052%2F52%20exact-0EA5E9)
![Lint](https://img.shields.io/badge/ruff-0%20errors-brightgreen)
![License](https://img.shields.io/badge/Data-OGL%20Toronto-blue)
[![Live App](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-FF4B4B?logo=streamlit&logoColor=white)](https://toronto-island-ferry-analytics-ktzy76yrrwevy5gkw4ekwd.streamlit.app/)

[Live App](https://toronto-island-ferry-analytics-ktzy76yrrwevy5gkw4ekwd.streamlit.app/) · [Overview](#-what-this-project-does) · [Architecture](#️-architecture--workflow) · [Screenshots](#-dashboard-preview) · [Key Findings](#-verified-key-findings) · [Quick Start](#-quick-start) · [Docs](#-documentation)

</div>

---

> **Important Scope & Double-Counting Notice:** This dataset contains only 15-minute aggregate ticket **sales** and **redemptions** (`2015-05-01` to `2025-12-21`) — **no route, vessel ID, vessel capacity, staffing, weather, or cost fields**. Adding `Sales + Redemptions` produces **Combined Transactions** (`25,757,344` events — *not* unique passengers). Every load/utilization indicator is an **activity proxy**, never physical occupancy, safety risk, or cost savings.

---

## 💡 What This Project Does

| Capability | Details |
|---|---|
| **Non-destructive data auditing** | Sorts newest-first CSV chronologically, checks nulls/duplicates/invalid cells/gaps, splits missingness on `interval_start` into **daytime (`11.87%`)** vs **overnight (`84.07%`)**, and **retains + flags** extreme spikes (zero silent deletions). |
| **Interval-end boundary unification** | Uses `interval_start = timestamp - 15 min` across calendar features, filtering, aggregation, rolling trends, Top-10 daily peaks, missingness, and year completeness (prevents `00:00` and `06:00` misattribution). |
| **Audited proxy KPIs & client-brief mapping** | Clipped **Activity Intensity Index (0–100)** (no `RPR` distortion), **Low-Activity Interval %** (default `≤1.0%` of P99 ≈ `9.62` tx/15-min, fractional `0.5%` slider), **Peak Strain Duration**, **Operational Variability (CV + QCD)**, standalone **`Redemption Share`** & **`Redemption Pressure Ratio`**, plus an explicit **Client-Brief Name Mapping & Scope Table**. |
| **Interactive Streamlit dashboard** | 5 tabs, **16 Plotly charts** (incl. **Overnight / Morning / Afternoon / Evening** efficiency bands on `interval_start`), opt-in zero-fill toggle, empty-safe date/season/day-type/time-band filters, `15-min / Hourly / Daily` aggregation (min/max envelope downsampling preserving max `14,445` & `36/36` flagged bursts), lazy cached CSV export, and bounded `@st.cache_data`. |
| **Dual validation (SQL + Stats)** | **DuckDB SQL** cross-checks (**`52/52` exact matches** vs Pandas: core 10, yearly 11, YoY 11, seasonal 4, day-type 2, Top-10 daily peaks 10, efficiency bands 4) + **bootstrap 95% CIs & Cliff's delta** effect sizes on daily totals. |

---

## 🏗️ Architecture & Workflow

```mermaid
flowchart LR
    A["Raw CSV<br/>261,538 rows (OGL Toronto)"] --> B["src/data_loader.py<br/>Validate + Flag Anomalies"]
    B --> C["src/features.py<br/>interval_start + Proxy KPIs"]
    C --> D["src/kpis.py<br/>Metrics, Spike Sensitivity, Alerts"]
    D --> E["src/charts.py + app.py<br/>Cached 5-Tab Streamlit UI"]
    A --> F["sql/analysis_queries.sql<br/>DuckDB 52/52 Cross-Check"]
    C --> G["scripts/statistical_analysis.py<br/>Bootstrap CIs + Cliff's Delta"]
```

---

## 📸 Dashboard Preview

*(Captured locally from the live Streamlit app in headless Chrome, `1440px` desktop viewport.)*

| Overview & Timeline | Activity & Low-Activity Heatmaps |
|---|---|
| ![Overview and Timeline](docs/screenshots/01_overview_timeline.png) | ![Activity and Low-Activity Heatmaps](docs/screenshots/02_heatmaps.png) |

| Patterns & Distributions | Anomalies & Data Quality |
|---|---|
| ![Patterns and Distributions](docs/screenshots/03_patterns_comparisons.png) | ![Anomalies and Data Quality](docs/screenshots/04_anomalies_data_quality.png) |

---

## 📊 Verified Key Findings

| Metric / Comparison | Verified Value | Analytical Note |
|---|---|---|
| Observed rows / Date span | `261,538` / `2015-05-01` – `2025-12-21` | `0` nulls, `0` dupes, `0` negatives |
| Sales / Redemptions / Combined | `12,972,051` / `12,785,293` / `25,757,344` | Daily Pearson `r = 0.9810`, Spearman `ρ = 0.9738` |
| Missing 15-min slots | `111,651` (`29.92%`) | `70.24%` overnight (`84.07%` rate) vs `11.87%` daytime (`interval_start`) |
| **Summer vs Off-Season** *(per slot / daily)* | `206.27` vs `51.64` (**`3.99×`** / slot) · `16,148` vs `3,281` tx/day (**`4.92×`** / day) | Cliff's delta = **`0.756` (large)**; 95% CI daily ratio `[4.593, 5.263]` |
| **Weekend vs Weekday** *(per slot / daily)* | `144.05` vs `80.29` / slot · `9,704` vs `5,409` tx/day (**`1.79×`**) | Cliff's delta = **`0.124` (negligible)** — driven by peak summer skew |
| **Hourly mean vs median peak** | Mean `11:00` (`195.00`) vs Median `15:00` (`65.00`) | Strong right-skewness (`skewness = 8.40`); lowest mean `04:00` (`5.11`) |
| **Efficiency bands** (`interval_start`) | Afternoon `158.88`/slot (`55.5%` share) · Morning `100.12` (`32.2%`) · Evening `41.39` (`11.9%`) · Overnight `7.17` (`0.4%`) | Overnight `14.64%` redemption share vs Afternoon `51.02%` |
| **Low-Activity Interval %** (`≤1%` P99) | `29.86%` observed (`26.67%` daytime / `82.77%` overnight) | Zero-filled sensitivity: `50.84%` (`35.38%` daytime / `97.25%` overnight) |
| **Spike sensitivity** (`36` flagged) | CV **`2.033` → `1.913`** excl. bursts | `P99` barely moves (`961.63` → `957.99`); *balanced bursts are unverified hypotheses* |
| **DuckDB SQL cross-check** | **`52 / 52` exact matches** | Zero mismatches vs Pandas ([`docs/sql_validation_results.json`](docs/sql_validation_results.json)) |

---

## 🚀 Quick Start

```powershell
# 1. Clone and create virtual environment
git clone https://github.com/vanshkadia2511-pixel/toronto-island-ferry-analytics.git
cd toronto-island-ferry-analytics
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies (runtime + optional dev/validation tools)
python -m pip install -r requirements.txt
# Optional for DuckDB SQL cross-check & Chrome CDP screenshots:
# python -m pip install -r requirements-dev.txt

# 3. Verify tests & full linting
ruff check src tests scripts app.py
pytest -v

# 4. Run dashboard locally
streamlit run app.py
```

### Optional Analytical Scripts
```powershell
python scripts\generate_metrics.py      # Regenerates docs/metrics_summary.json
python scripts\statistical_analysis.py  # Bootstrap CIs & Cliff's delta (pure NumPy/Pandas)
python scripts\validate_with_sql.py     # DuckDB SQL cross-check (requires optional `duckdb`)
```

---

## 📁 Project Structure

```text
├── .github/workflows/ci.yml        # Automated ruff + pytest on push/PR
├── .streamlit/config.toml          # UI theme & server config
├── app.py                          # Cached 5-tab Streamlit dashboard
├── pyproject.toml                  # pytest pythonpath configuration
├── requirements.txt                # Runtime & test dependencies
├── requirements-dev.txt            # Optional validation/screenshot tools (duckdb, websockets)
├── data/
│   └── Toronto_Island_Ferry_Tickets.csv
├── sql/
│   └── analysis_queries.sql        # Documented DuckDB validation queries
├── src/
│   ├── config.py                   # Constants, thresholds, KPI & client-brief mapping metadata
│   ├── data_loader.py              # Validation, missingness split, anomaly flags
│   ├── features.py                 # interval_start, efficiency bands, KPIs, RPR, rolling/YoY helpers
│   ├── kpis.py                     # KPI summaries, spike sensitivity, alerts, insights
│   └── charts.py                   # 16 accessible Plotly chart builders
├── scripts/
│   ├── generate_metrics.py         # Single source of truth → docs/metrics_summary.json
│   ├── validate_with_sql.py        # DuckDB vs Pandas reconciliation
│   ├── statistical_analysis.py     # Daily bootstrap CIs & Cliff's delta
│   └── capture_screenshots.py      # Headless Chrome CDP screenshot utility
├── tests/
│   └── test_ferry_analytics.py     # 22 unit, boundary, regression & chart smoke tests
└── docs/
    ├── data_dictionary.md          # Raw, engineered & deprecated column reference
    ├── project_report.md           # Full technical report & References
    ├── executive_summary.md        # 1–2 page stakeholder brief
    ├── video_scripts_and_qa.md     # Timed Video A/B scripts, cue cards & Q&A prep
    ├── final_audit_report.md       # Independent re-audit & release-readiness summary
    ├── deployment_and_videos.md    # Streamlit Community Cloud deployment steps
    ├── metrics_summary.json        # Code-generated verified metrics
    ├── sql_validation_results.json # DuckDB vs Pandas check output
    ├── statistical_analysis.json   # Bootstrap CIs & effect sizes
    └── screenshots/                # Live desktop screenshots
```

---

## 📚 Documentation

- **[Data Dictionary](docs/data_dictionary.md)** — schema, types, validation rules, deprecated fields.
- **[Project Report](docs/project_report.md)** — full methodology, EDA, KPIs, testing, recommendations & citations.
- **[Executive Summary](docs/executive_summary.md)** — concise 1–2 page stakeholder brief.
- **[Final Audit Report](docs/final_audit_report.md)** — independent re-audit & release-readiness checklist.
- **[Video Scripts & Q&A](docs/video_scripts_and_qa.md)** — timed scripts (100–130 WPM), cue cards & Q&A prep.

## ⚖️ Data License & Attribution

*Contains information licensed under the [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).*  
All KPIs, aggregations, visualizations, and anomaly flags are independent analytical adaptations and do not imply endorsement by the City of Toronto. Data is provided "as is".

## Status & Limitations
- **Public Streamlit deployment:** **LIVE** at [toronto-island-ferry-analytics-ktzy76yrrwevy5gkw4ekwd.streamlit.app](https://toronto-island-ferry-analytics-ktzy76yrrwevy5gkw4ekwd.streamlit.app/) *(HTTP `200` verified on `2026-12-25`; full interactive cloud browser walkthrough not executed in this session)*.
- **GitHub Actions CI:** **PASSING** (`ruff` + `pytest` — see [`docs/final_audit_report.md`](docs/final_audit_report.md)).
- **`pip-audit 2.10.1`:** `0` CVEs in direct dependencies; `1` transitive CVE (`pillow 13.0.0`, `CVE-2026-137940`, Medium, not reachable here; `13.1.0` not yet on PyPI).
- **Feedback videos (Part A & B):**
  - **Part A — Project Explanation Video:** [Google Drive](https://drive.google.com/file/d/1EZ4L3vw4yDSzFjWYmnxogBIxrrTbdEHa/view?usp=drive_link)
  - **Part B — Internship Experience & Feedback Video:** [Google Drive](https://drive.google.com/file/d/13oO_XYNs9Po5QvNPS3fqDTsC0PhM_wHR/view?usp=sharing)
  - *(Playback/public-sharing permissions were not independently verified from this environment; confirm "Anyone with the link can view".)*
- **No operational telemetry:** Route splits, vessel passenger limits, staffing, and cost data are outside this dataset.
