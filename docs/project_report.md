# Ferry Capacity Utilization & Operational Efficiency Analytics System

**Project Report** · Jack Layton Ferry Terminal, Toronto (Centre Island · Hanlan's Point · Ward's Island)  
*All numerical figures in this report are generated directly from [`docs/metrics_summary.json`](metrics_summary.json) by running `scripts/generate_metrics.py`.*

---

## 1. Problem Statement
Municipal ferry operations at Jack Layton Ferry Terminal serve seasonal tourism and year-round island residents. Without granular operational telemetry (vessel load sensors, route-level counts, staffing rosters), planners still need a transparent, reproducible way to analyze historical ticket activity patterns, identify recurring pressure windows and sustained low-activity periods, and flag data anomalies before making operational inquiries.

## 2. Objectives
1. Validate and profile 10+ years of 15-minute ticket sales and redemption logs without altering raw records.
2. Engineer transparent, proxy-based activity and load indicators.
3. Define five documented KPIs with explicit formulas, units, denominators, and limitations.
4. Build an interactive Streamlit + Plotly dashboard for self-service exploration across time scales and seasons.
5. Flag data gaps and extreme spikes transparently without silent deletion.

## 3. Scope & Non-Claims
- **In scope:** Historical ticket activity analysis (May 2015 – Dec 21, 2025), proxy load/idle indicators, seasonality/time-of-day comparisons, anomaly flagging, interactive visualization.
- **Out of scope:** Vessel occupancy, safety compliance, boarding queue lengths, route-specific allocation (Centre Island vs Hanlan's Point vs Ward's Island), staffing optimization, and cost/savings calculations. These require external operational data not present in the CSV.

## 4. Data Preparation & Quality Audit
Source file: `data/Toronto_Island_Ferry_Tickets.csv` (raw file stored newest-first; sorted chronologically on load).

| Metric | Verified Value |
|---|---|
| Raw observed rows | **261,538** |
| Date range (interval end) | **2015-05-01 13:30** to **2025-12-21 22:30** |
| Null values (`_id`, `Timestamp`, `Redemption Count`, `Sales Count`) | **0** across all columns |
| Unparseable timestamps | **0** |
| Duplicate timestamps / duplicate rows | **0 / 0** |
| Negative counts (redemptions / sales) | **0 / 0** |
| Observed rows with both Sales = 0 and Redemptions = 0 | **0** |
| Expected 15-min slots (full range) | **373,189** |
| Missing 15-min slots | **111,651 (29.92%)** |
| Gap events (> 15 min) / Longest gap | **25,275 events / 72.0 hours** (2015-05-01 16:00 → 2015-05-04 16:00) |
| Total ticket activity sum | **25,757,344** (12,972,051 sales + 12,785,293 redemptions) |

**Missing-slot policy:** Absent 15-minute slots are **not** imputed as zero by default, because missingness combines overnight closures, service pauses, and zero-ticket intervals. Users can opt into zero-filling in the sidebar for sensitivity testing.

**Non-destructive anomaly flags (all rows retained):**
- IQR upper fence (`209.5` tickets): **35,057** intervals flagged.
- Modified Z-score (> 3.5; median `24.0`, MAD `21.0`): **49,920** intervals flagged.
- P99.5 extreme spikes (`> 1,112.0` tickets): **1,307** intervals flagged.
- Suspected batch-sync bursts (`Total ≥ 2,000` and `|Sales − Redemptions| / Total ≤ 5%`): **36** intervals flagged.

Top 5 largest observed spikes (all flagged as suspected batch-sync bursts):
| Timestamp | Sales | Redemptions | Total Activity | RPR |
|---|---|---|---|---|
| 2023-08-15 20:15:00 | 7,229 | 7,216 | 14,445 | 0.998 |
| 2023-10-10 14:00:00 | 5,518 | 5,535 | 11,053 | 1.003 |
| 2024-06-19 19:00:00 | 5,342 | 5,341 | 10,683 | 1.000 |
| 2025-09-01 17:30:00 | 5,218 | 5,256 | 10,474 | 1.007 |
| 2024-08-05 22:00:00 | 4,995 | 4,973 | 9,968 | 0.995 |

## 5. Exploratory Data Analysis (EDA)

### Seasonality
| Season | Observed Slots | Total Activity | Mean / Slot | Median / Slot | Mean Load Index | Mean RPR |
|---|---|---|---|---|---|---|
| Winter | 53,079 | 951,659 | 17.93 | 10.0 | 10.19 | 1.69 |
| Spring | 60,940 | 3,358,672 | 55.11 | 19.0 | 11.13 | 1.36 |
| Summer | 79,220 | 16,341,976 | 206.29 | 88.0 | 19.23 | 1.02 |
| Fall | 68,299 | 5,105,037 | 74.75 | 26.0 | 12.16 | 1.23 |

### Summer vs Off-Season
| Period | Observed Slots | Total Activity | Mean / Slot | Median / Slot | Mean Load Index |
|---|---|---|---|---|---|
| Summer (Jun–Aug) | 79,220 | 16,341,976 | 206.29 | 88.0 | 19.23 |
| Off-Season (Sep–May) | 182,318 | 9,415,368 | 51.64 | 17.0 | 11.24 |

Summer averages **3.99×** more activity per observed 15-minute slot than Off-Season and accounts for **63.4%** of cumulative ticket activity across the full dataset.

### Weekday vs Weekend
| Day Type | Observed Slots | Total Activity | Mean / Slot | Median / Slot | Mean Load Index |
|---|---|---|---|---|---|
| Weekday | 186,821 | 15,002,222 | 80.30 | 23.0 | 12.73 |
| Weekend | 74,717 | 10,755,122 | 143.94 | 30.0 | 15.99 |

Weekend intervals average **1.79×** higher activity per slot than weekday intervals.

### Time of Day
- Peak average hour: **12:00** (**194.76** tickets / observed 15-min slot, mean Load Index **20.30**).
- Lowest average hour: **05:00** (**4.72** tickets / observed 15-min slot, mean Load Index **0.83**).

### Annual Trend (Note Partial Years)
| Year | Observed Slots | Total Activity | Mean / Slot | Median / Slot | Max Slot | Note |
|---|---|---|---|---|---|---|
| 2015 | 14,995 | 2,168,327 | 144.60 | 41.0 | 3,017 | Partial (starts May 1) |
| 2016 | 23,240 | 2,944,207 | 126.69 | 26.0 | 2,605 | Full |
| 2017 | 22,101 | 1,381,207 | 62.50 | 16.0 | 3,296 | Full |
| 2018 | 24,665 | 2,957,149 | 119.89 | 27.0 | 5,001 | Full |
| 2019 | 24,670 | 2,528,230 | 102.48 | 24.0 | 5,245 | Full |
| 2020 | 22,741 | 741,152 | 32.59 | 12.0 | 1,037 | Full (pandemic dip) |
| 2021 | 25,231 | 1,555,408 | 61.65 | 20.0 | 4,653 | Full |
| 2022 | 25,733 | 2,696,437 | 104.79 | 28.0 | 6,928 | Full |
| 2023 | 26,295 | 2,994,356 | 113.88 | 32.0 | 14,445 | Full |
| 2024 | 26,261 | 2,763,921 | 105.25 | 32.0 | 10,683 | Full |
| 2025 | 25,606 | 3,026,950 | 118.21 | 32.0 | 10,474 | Partial (ends Dec 21) |

## 6. Methodology & Engineered Features
- `Total Activity = Sales Count + Redemption Count`
- `Redemption Pressure Ratio (RPR) = Redemption Count / (Sales Count + 1)`
- `Operational Load Index (0–100) = 0.70 × min(Total / Benchmark, 1) × 100 + 0.30 × min(RPR / 5.0, 1) × 100`
- `Sustained Idle Indicator`: `True` when `Total Activity ≤ idle threshold` for ≥ 4 consecutive 15-minute intervals (1 hour, configurable in sidebar).
- Default proxy benchmark: **P99 of observed 15-minute Total Activity** = **961.63 tickets / 15-min slot** (chosen over max to avoid distortion from suspected batch-sync spikes).

## 7. KPI Definitions & Baseline Results

| KPI | Formula | Unit | Observed Only (n=261,538) | Zero-Filled Sensitivity (n=373,189) |
|---|---|---|---|---|
| Capacity Utilization (Proxy) | `mean(Total / Benchmark) × 100` | % of P99 benchmark | **10.24%** | 7.18% |
| Congestion Pressure Index | `mean(Operational Load Index)` | index (0–100) | **13.66** | 9.58 |
| Idle Capacity % | `count(Total ≤ 5% bench) / n × 100` | % of intervals | **64.69%** (48.48% sustained) | 75.26% (71.43% sustained) |
| Peak Strain Duration | `count(Total ≥ 90% bench) × 0.25` | cumulative hours | **925.5 hrs** (3,702 slots) | 925.5 hrs (3,702 slots) |
| Operational Variability | `std(Total) / mean(Total)` | CV ratio | **2.033** | 2.514 |

All KPIs carry explicit proxy limitations documented in the dashboard's **Methodology & Limits** tab.

## 8. Architecture & Features
- **Modular Python design:** `src/config.py`, `src/data_loader.py`, `src/features.py`, `src/kpis.py`, `src/charts.py`, orchestrated by `app.py`.
- **Interactive dashboard:** Sidebar controls (date range, season, day type, granularity, opt-in zero fill, configurable thresholds), 5 tabs (Overview & Timeline, Congestion & Idle Heatmaps, Patterns & Comparisons, Anomalies & Data Quality, Methodology & Limits), CSV download, and graceful empty/invalid selection handling.
- **No database required:** Fast in-memory Pandas processing cached via `@st.cache_data`; scatter plot downsamples normal points (while retaining 100% of flagged spikes) to stay responsive on 8 GB RAM machines.

## 9. Screenshots
Real browser screenshots captured from the live Streamlit app (`1440px` desktop viewport via headless Chrome):

- **Overview & Timeline:** ![Overview and Timeline](screenshots/01_overview_timeline.png)
- **Congestion & Idle Heatmaps:** ![Congestion and Idle Heatmaps](screenshots/02_heatmaps.png)
- **Patterns & Comparisons:** ![Patterns and Comparisons](screenshots/03_patterns_comparisons.png)
- **Anomalies & Data Quality:** ![Anomalies and Data Quality](screenshots/04_anomalies_data_quality.png)
- **Methodology & Limits:** ![Methodology and Limits](screenshots/05_methodology_limits.png)

## 10. Testing & Verification
Automated unit tests in `tests/test_ferry_analytics.py` cover:
- Exact feature formulas (`total_activity`, `redemption_pressure_ratio`, `operational_load_index`, `is_sustained_idle`).
- Exact KPI formulas and sensitivity denominators.
- Empty DataFrame and invalid date-range handling.
- Filtering by date, season, and day type.
- `15-minute`, `Hourly`, and `Daily` aggregation consistency.
- Non-destructive anomaly flagging and opt-in missing-slot zero filling.

Latest test run result is recorded in the final handoff summary after running `pytest -v`.

## 11. Key Findings & Evidence-Backed Recommendations
### Findings
1. **Extreme seasonal concentration:** Summer accounts for **16,341,976** of **25,757,344** total tickets (**63.4%**), averaging **206.29** tickets/slot vs **51.64** in Off-Season (**3.99×**).
2. **Weekend uplift:** Weekend intervals average **143.94** tickets/slot vs **80.30** on weekdays (**1.79×**).
3. **Strong midday peak:** Hour **12:00** peaks at **194.76** tickets/slot; hour **05:00** averages **4.72**.
4. **High variability & widespread low-activity windows:** CV is **2.033**, and **48.48%** of observed intervals belong to sustained low-activity runs (≥ 1 hr ≤ 5% of P99 benchmark).
5. **Data anomalies require upstream verification:** **36** extreme balanced spikes (`Sales ≈ Redemptions`, `Total ≥ 2,000`, peaking at **14,445** tickets in 15 min) strongly resemble batch uploads or delayed sync events rather than normal 15-minute ticket flow.

### Recommendations (Subject to Operational Data Integration)
1. **Verify the 36 flagged spikes** with terminal ticketing/IT logs before using single-interval maxima for infrastructure planning.
2. **Integrate vessel, route, and staffing data** (Centre Island, Hanlan's Point, Ward's Island schedules, vessel passenger limits, actual boarding counts) to convert proxy indicators into true occupancy metrics.
3. **Investigate the 12:00 midday peak and Summer weekend windows** alongside actual dock/boarding logs to check whether targeted queuing or schedule adjustments are warranted.
4. **Review sustained low-activity windows (especially Winter/early morning)** against service commitments and maintenance windows before considering any schedule changes.

## 12. Limitations & Data License
- Ticket activity is a **proxy**, not physical occupancy; do not infer safety risks or cost savings.
- Route, vessel, capacity, staffing, and cost data are unavailable.
- **License & Attribution:** *Contains information licensed under the [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).* Redistribution and adaptation are permitted with attribution. Derived KPIs, aggregations, and visualizations are independent adaptations and do not imply endorsement by the City of Toronto.

## 13. Deployment
See [`deployment_and_videos.md`](deployment_and_videos.md) for step-by-step GitHub and Streamlit Community Cloud instructions.
