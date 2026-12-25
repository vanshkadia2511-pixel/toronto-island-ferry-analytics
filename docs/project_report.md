# Ferry Activity & Operational Efficiency Analytics System

**Project Report (Updated After Phases 1–3 Analytical Audit)**  
Jack Layton Ferry Terminal, Toronto (Centre Island · Hanlan's Point · Ward's Island)  
*Numeric figures below are generated from [`docs/metrics_summary.json`](metrics_summary.json) (`scripts/generate_metrics.py`), [`docs/sql_validation_results.json`](sql_validation_results.json) (`scripts/validate_with_sql.py`), and [`docs/statistical_analysis.json`](statistical_analysis.json) (`scripts/statistical_analysis.py`). The single historical reference to Winter's legacy RPR share (`87.3%`) comes from the pre-Phase-1 baseline audit prior to refactoring `activity_intensity_index`.*

---

## 1. Problem Statement
Municipal ferry operations at Jack Layton Ferry Terminal serve heavy seasonal tourism and year-round island residents. Without vessel passenger counters, route-level splits, staffing rosters, or cost feeds, planners still need a rigorous, reproducible analysis of historical 15-minute ticket logs to identify recurring demand windows, low-activity periods, and data-quality anomalies — without overstating what ticket counts can prove.

## 2. Objectives
1. Audit and validate 10+ years of 15-minute ticket sales and redemption records non-destructively.
2. Correct proxy KPI design so low-volume `Sales = 0` intervals cannot distort load indicators.
3. Separate `Sales`, `Redemptions`, and `Combined Transactions` to prevent passenger double-counting.
4. Deliver an interactive, cached Streamlit + Plotly dashboard with explicit methodology and limits.
5. Flag gaps (daytime vs overnight) and extreme spikes transparently without silent deletion.

## 3. Scope & Non-Claims
- **In scope:** Historical ticket-transaction patterns (`2015-05-01` – `2025-12-21`), corrected activity proxies, missingness/completeness audit, anomaly sensitivity, interactive dashboard, automated tests & CI.
- **Out of scope:** Vessel occupancy, safety compliance, dock queue wait times, route-specific allocation (Centre Island vs Hanlan's Point vs Ward's Island), staffing optimization, and cost/savings estimates.

## 4. Data Preparation, Missingness & Quality Audit
Source: `data/Toronto_Island_Ferry_Tickets.csv` (see [`data_dictionary.md`](data_dictionary.md) for full schema).

| Metric | Verified Value |
|---|---|
| Raw observed rows | **261,538** |
| Timestamp range (interval end) | **2015-05-01 13:30** to **2025-12-21 22:30** |
| Null values / Unparseable timestamps / Duplicates | **0 / 0 / 0** |
| Negative counts (redemptions / sales) | **0 / 0** |
| Zero-sales rows (`sales_count == 0`) | **20,548** (`7.86%`) |
| Zero-redemption rows (`redemption_count == 0`) | **27,830** (`10.64%`) |
| Observed rows with both counts = 0 | **0** |
| Sales total / Redemptions total | **12,972,051** / **12,785,293** |
| Combined Transactions (`Sales + Redemptions`) | **25,757,344** *(events, NOT unique riders)* |
| Net Ticket Balance (`Sales − Redemptions`) | **+186,758** (Redemption Share: **49.64%**) |

### Daytime vs Overnight Missingness Decomposition (`interval_start`)
| Time Band | Observed | Expected | Missing | Missing Rate | Share of All Missing |
|---|---:|---:|---:|---:|---:|
| **Daytime (06:00–23:59)** | 246,676 | 279,901 | 33,225 | **11.87%** | 29.76% |
| **Overnight (00:00–05:59)** | 14,862 | 93,288 | 78,426 | **84.07%** | 70.24% |
| **Full Timeline** | 261,538 | 373,189 | 111,651 | **29.92%** | 100.00% |

Over **70%** of absent slots occur overnight (`00:00–05:59`), consistent with expected reduced/closed terminal hours rather than uniform random loss. Gap events (> 15 min): **25,275**; longest gap: **72.0 hours** (`2015-05-01 16:00` → `2015-05-04 16:00`).

### Non-Destructive Anomaly Flags (All Rows Retained)
- IQR upper fence (`Q1 = 7.0`, `Q3 = 88.0`, fence `209.5`): **35,057** intervals.
- Modified Z-score (`> 3.5`; median `24.0`, MAD `21.0`): **49,920** intervals.
- P99.5 extreme spikes (`> 1,112.0`): **1,307** intervals.
- Suspected batch-sync bursts (`Combined ≥ 2,000` and `|Sales − Redemptions| / Combined ≤ 5%`): **36** intervals (**191,730** events = `0.74%` of total; **all 36 fall inside P99.5**).

Top 5 flagged batch-sync bursts vs Top 5 *non-flagged* high-activity intervals:
- **Flagged batch-sync:** `2023-08-15 20:15` (**14,445**: 7,229 S / 7,216 R), `2023-10-10 14:00` (**11,053**), `2024-06-19 19:00` (**10,683**), `2025-09-01 17:30` (**10,474**), `2024-08-05 22:00` (**9,968**).
- **Non-flagged highest intervals:** `2015-05-19 16:30` (**3,017**: 3,017 S / 0 R), `2016-09-08 12:45` (**2,605**: 2,569 S / 36 R), `2015-05-12 14:00` (**2,514**: 2,512 S / 2 R), `2016-06-30 17:00` (**2,267**: 2,136 S / 131 R), `2016-08-01 11:15` (**2,247**: 1,631 S / 616 R). Note that the top 4 non-flagged intervals are heavily sales-dominated (e.g., bulk/advance sales postings rather than symmetric sync bursts).

### Spike Sensitivity Analysis
| Scenario | Count | Mean | Std | CV | P99 | Max |
|---|---:|---:|---:|---:|---:|---:|
| All Observed Intervals | 261,538 | 98.48 | 200.19 | **2.033** | 961.63 | 14,445 |
| Excluding 36 Suspected Batch-Sync | 261,502 | 97.76 | 187.06 | **1.913** | 957.99 | 3,017 |

Excluding the 36 flagged bursts reduces `std` by **13.13** (`-6.6%`) and `CV` by **0.120**, while barely moving `P99` (`961.63` → `957.99`) — confirming why **P99** is a more stable proxy benchmark than the raw maximum.

## 5. Exploratory Data Analysis (EDA)

### Distribution & Skewness (Observed 15-Min Combined Transactions)
`min = 1`, `P05 = 2.0`, `P25 = 7.0`, `median = 24.0`, `P75 = 88.0`, `P90 = 288.0`, `P95 = 494.0`, `P99 = 961.63`, `P99.5 = 1,112.0`, `max = 14,445`, `mean = 98.48`, `std = 200.19`, **skewness = `8.40`**.

### Correlation: Sales vs Redemptions
- **Observed intervals (`n = 261,538`):** Pearson `r = 0.9182`, Spearman `ρ = 0.7944`.
- **Zero-filled sensitivity (`n = 373,189`):** Pearson `r = 0.9234`, Spearman `ρ = 0.8640`.
This strong co-movement confirms that summing `Sales + Redemptions` double-counts the ticket lifecycle rather than representing independent riders.

### Seasonality (with Corrected Activity Intensity Index, `interval_start`)
| Season | Slots | Sales | Redemptions | Combined | Net (S−R) | Red. Share | Mean/Slot | Median/Slot | Mean Index (0–100) | Sales=0 % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Winter | 53,078 | 438,478 | 513,179 | 951,657 | −74,701 | 53.92% | 17.93 | 10.0 | **1.85** | 17.73% |
| Spring | 60,946 | 1,693,967 | 1,664,773 | 3,358,740 | +29,194 | 49.57% | 55.11 | 19.0 | **5.67** | 9.42% |
| Summer | 79,225 | 8,341,136 | 8,000,961 | 16,342,097 | +340,175 | 48.96% | 206.27 | 88.0 | **20.76** | 1.38% |
| Fall | 68,289 | 2,498,470 | 2,606,380 | 5,104,850 | −107,910 | 51.06% | 74.75 | 26.0 | **7.63** | 6.31% |

### Summer vs Off-Season & Weekday vs Weekend (Per-Slot vs Per-Day Units)
- **Summer (Jun–Aug):** `206.27` mean / `88.0` median / index `20.76` (`16,342,097` combined = **63.4%** of total).
- **Off-Season (Sep–May):** `51.64` mean / `17.0` median / index `5.29` (`9,415,247` combined).
- **Ratio unit distinction:** Summer averages **`3.99×`** Off-Season **per observed 15-min slot** (`206.27 / 51.64`), versus **`4.92×`** **per service day** (`16,148.32 / 3,280.57` tx/day; bootstrap 95% CI `[4.593, 5.263]`, Cliff's delta **`0.756`**, *large*). The higher daily ratio occurs because Summer service days record more active 15-min intervals than Off-Season days.
- **Weekend:** `144.05` mean / `30.0` median / index `14.40` (`10,752,569` combined). Daily mean `9,704.48` tx/day.
- **Weekday:** `80.29` mean / `23.0` median / index `8.22` (`15,004,775` combined). Daily mean `5,409.08` tx/day. Weekends average **`1.79×`** weekdays both **per slot** and **per service day** (daily Cliff's delta **`0.124`**, *negligible* due to strong seasonal right-skew).

### Hourly Profile: Mean vs Median vs P90 (`interval_start`)
- **Peak mean hour:** **`11:00`** (`mean = 195.00`, `median = 54.0`, `P90 = 640.0`, index `19.57`).
- **Peak median hour:** **`15:00`** (`mean = 159.14`, `median = 65.0`, `P90 = 437.0`, index `16.30`).
- **Lowest mean hour:** **`04:00`** (`mean = 5.11`, `median = 2.0`, `P90 = 6.0`, index `0.53`).

### Operational Efficiency Bands (`interval_start`, Verified 4/4 vs DuckDB)
| Efficiency Band | Slots | Slot Share | Combined | Volume Share | Net (S−R) | Red. Share | Mean/Slot | Median | P90 | Mean Index | Low-Activity % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Overnight (00–05) | 14,862 | 5.68% | 106,496 | 0.41% | +75,322 | 14.64% | 7.17 | 3.0 | 14.0 | 0.75 | 82.77% |
| Morning (06–11) | 82,835 | 31.67% | 8,293,461 | 32.20% | −4,175 | 50.03% | 100.12 | 22.0 | 326.0 | 10.20 | 29.23% |
| Afternoon (12–17) | 90,017 | 34.42% | 14,302,064 | 55.53% | −292,840 | 51.02% | 158.88 | 57.0 | 460.0 | 16.05 | 14.57% |
| Evening (18–23) | 73,824 | 28.23% | 3,055,323 | 11.86% | +408,451 | 43.32% | 41.39 | 16.0 | 106.0 | 4.19 | 38.57% |

Overnight intervals show heavily sales-dominated flow (`14.64%` redemption share, likely advance/online purchases), whereas Afternoon drives over half (`55.53%`) of all ticket events with the lowest low-activity share (`14.57%`).

### Rolling Daily Trends (`interval_start`)
- Highest 7-day rolling mean: **`31,595.86` tx/day** ending **`2016-08-07`**.
- Highest 30-day rolling mean: **`26,589.63` tx/day** ending **`2016-08-07`**.

### Annual Completeness, YoY % Change & Net Ticket Balance (`interval_start`)
| Year | Observed | Coverage % | Daytime Cov % | Combined | YoY % | Net (S−R) | Mean/Slot | Note |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 2015 | 14,995 | 42.79% | 55.51% | 2,168,327 | — | +210,913 | 144.60 | Partial (May 1) |
| 2016 | 23,240 | 66.14% | 84.13% | 2,944,207 | +35.78% | +92,649 | 126.69 | Full |
| 2017 | 22,101 | 63.07% | 81.98% | 1,381,207 | −53.09% | −16,515 | 62.50 | Full (sharp drop) |
| 2018 | 24,665 | 70.39% | 89.70% | 2,957,149 | +114.10% | −29,971 | 119.89 | Full |
| 2019 | 24,670 | 70.41% | 90.29% | 2,528,230 | −14.50% | −28,780 | 102.48 | Full |
| 2020 | 22,741 | 64.72% | 81.34% | 741,152 | −70.68% | −7,940 | 32.59 | Full (sharp drop) |
| 2021 | 25,231 | 72.01% | 87.79% | 1,555,408 | +109.86% | +9,328 | 61.65 | Full |
| 2022 | 25,733 | 73.44% | 90.79% | 2,696,437 | +73.36% | −3,119 | 104.79 | Full |
| 2023 | 26,295 | 75.04% | 93.41% | 2,994,356 | +11.05% | −11,410 | 113.88 | Full |
| 2024 | 26,261 | 74.74% | 92.95% | 2,763,921 | −7.70% | −16,795 | 105.25 | Full |
| 2025 | 25,606 | 73.08% | 90.05% | 3,026,950 | +9.52% | −11,602 | 118.21 | Partial (Dec 21) |

*(Note: 2015–2016 show large positive Net Ticket Balances, shifting to negative balances in 2017–2025 except 2021. Causes of the 2017/2020 volume drops and the post-2016 balance shift cannot be confirmed from this CSV alone without external operational logs.)*

### Top 10 Daily Combined Transaction Peaks (`interval_start`, Verified 10/10 vs DuckDB)
| Date | Day | Sales | Redemptions | Combined | Net (S−R) | Slots | Batch-Sync Flag |
|---|---|---:|---:|---:|---:|---:|:---:|
| 2016-08-01 | Monday | 25,568 | 23,928 | 49,496 | +1,640 | 88 | No |
| 2018-07-01 | Sunday | 23,675 | 25,748 | 49,423 | −2,073 | 92 | No |
| 2015-07-18 | Saturday | 23,354 | 23,889 | 47,243 | −535 | 66 | No |
| 2025-07-12 | Saturday | 22,474 | 24,341 | 46,815 | −1,867 | 90 | No |
| 2018-08-05 | Sunday | 22,571 | 23,399 | 45,970 | −828 | 86 | No |
| 2016-07-16 | Saturday | 23,164 | 22,690 | 45,854 | +474 | 88 | No |
| 2016-06-18 | Saturday | 21,818 | 23,584 | 45,402 | −1,766 | 90 | No |
| 2018-08-11 | Saturday | 21,778 | 23,260 | 45,038 | −1,482 | 85 | No |
| 2016-07-17 | Sunday | 20,647 | 22,694 | 43,341 | −2,047 | 83 | No |
| 2022-07-16 | Saturday | 20,462 | 22,798 | 43,260 | −2,336 | 92 | No |

All 10 highest-volume days occur in June–August and contain **zero** flagged balanced-burst intervals.

## 6. Methodology & Phase 1 KPI Corrections
1. **Removed unstable `RPR = Redemptions / (Sales + 1)`** from congestion/load calculations. Previously, `Sales = 0` intervals (`7.86%` of rows) drove **87.3%** of Winter's composite score.
2. **Verified zero-sales safety:** On the corrected **Activity Intensity Index**, the `20,548` `Sales = 0` rows average **`0.45 / 100`** (matching their `4.37` mean transactions), well below the overall mean of **`9.98 / 100`**.
3. **Renamed `Idle Capacity %` → `Low-Activity Interval %`** and added daytime (`06:00–23:59`) vs overnight (`00:00–05:59`) splits.
4. **Introduced `Redemption Share (%)` and `Net Ticket Balance`** as standalone diagnostic indicators.

### Client-Brief Name Mapping & Scope Table
To link the Unified Mentor / Toronto Parks, Forestry & Recreation project brief to the audited codebase honestly:

| Client-Brief Term | Audited Proxy Metric | Status | Scope Limit / Why External Data Is Needed |
|---|---|---|---|
| **Total Activity Load** | Combined Transactions (`sales_count + redemption_count`) | Adapted (Proxy) | Counts both purchase and scan events — NOT unique passengers. No boarding counts or route splits exist in the CSV. |
| **Redemption Pressure Ratio** | `redemption_pressure_ratio` (standalone) + Redemption Share (%) | Kept Standalone / Bounded | `R / (S + 1)` explodes when `Sales = 0`, so it is excluded from load scoring. Bounded Redemption Share = `R / (S + R) × 100` tracks ticket-type balance only. |
| **Operational Load Index** | Activity Intensity Index (0–100, clipped) | Refactored (Proxy) | Replaced legacy RPR-blended index (RPR inflated Winter scores). Measures ticket activity vs historical P99, NOT vessel occupancy. |
| **Idle Capacity Indicator** | `is_low_activity` / `is_sustained_low_activity` | Renamed (Proxy) | Flags 15-min slots ≤1.0% of P99 (default) and contiguous ≥1 hr runs. Does NOT measure empty seats, idle vessels, or crew availability. |
| **Capacity Utilization Ratio** | `intensity_unclipped_pct` = `(Combined / P99) × 100` | Adapted (Proxy) | Relative to historical P99 ticket volume — NOT passengers ÷ vessel seats. True utilization requires vessel ID, passenger limits, and boarding logs. |
| **Congestion Pressure Index** | Activity Intensity Index + `is_high_load` (≥75% P99) | Adapted (Proxy) | Ticket-volume intensity proxy only. Cannot measure dock queue lengths, wait times, missed sailings, or safety crowding. |
| **Idle Capacity %** | Low-Activity Interval % | Renamed (Proxy) | Share of slots ≤ low-activity threshold, split by Daytime/Overnight and 4 efficiency bands. Cannot quantify vessel downtime or cost savings. |
| **Peak Strain Duration** | Peak Strain Duration (Proxy, hours ≥90% P99) | Adapted (Proxy) | Cumulative time above a statistical threshold (also excl. batch-sync and ≥30 min contiguous runs). NOT safety exceedance or physical overload. |
| **Operational Variability Score** | Variability CV (`std / mean`) + robust QCD | Adapted (Proxy) | Reported with and without 36 flagged balanced-burst spikes alongside `QCD = (Q3−Q1)/(Q3+Q1)`. Does NOT measure staffing or financial variance. |

## 7. Baseline KPI Results (P99 Benchmark = `961.63` tx / 15-min)

| KPI | Observed Only (`n=261,538`) | Zero-Filled Sensitivity (`n=373,189`) |
|---|---:|---:|
| Activity Intensity Index (clipped mean / median / P90) | **9.98** / 2.50 / 29.95 | 6.99 / 0.94 / 20.17 |
| Intervals > P99 Benchmark | **1.00%** | 0.70% |
| Low-Activity Interval % (≤1% P99 ≈ `9.62` tx; all / daytime / overnight) | **29.86%** / 26.67% / 82.77% | 50.84% / 35.38% / 97.25% |
| Sustained Low-Activity % (≥1 hr) | **6.29%** | 38.79% |
| Peak Strain Duration (all / excl. batch-sync / runs ≥30m) | **925.5 hrs** / 916.5 hrs / **389 runs** | 925.5 hrs / 916.5 hrs / 389 runs |
| Operational Variability CV (all / excl. batch-sync) | **2.033** / **1.913** | 2.514 / 2.377 |
| Robust Dispersion (IQR / QCD) | **81.0** / **0.853** | 48.0 / 1.000 |
| Redemption Share / Net Ticket Balance | **49.64%** / **+186,758** | 49.64% / +186,758 |

## 8. Architecture & Performance
- `src/config.py`, `src/data_loader.py`, `src/features.py`, `src/kpis.py`, `src/charts.py`, orchestrated by `app.py`.
- Uses compact `int32`/`float32` dtypes, min/max envelope downsampling on 15-min timelines (preserving global max `14,445` and **36/36** flagged bursts), bounded `@st.cache_data(max_entries=...)` caching, and lazy cached CSV export bytes (`st.download_button` callable) for lean 8 GB RAM and Streamlit Cloud execution.
- Automated CI workflow added at `.github/workflows/ci.yml` (`ruff` + `pytest`).

## 9. Screenshots
*(Refreshed after Phases 1–3 implementation via `scripts/capture_screenshots.py` in headless Chrome, `1440px` viewport.)*
- **Overview & Timeline:** ![Overview and Timeline](screenshots/01_overview_timeline.png)
- **Activity & Low-Activity Heatmaps:** ![Activity and Low-Activity Heatmaps](screenshots/02_heatmaps.png)
- **Patterns & Distributions:** ![Patterns and Distributions](screenshots/03_patterns_comparisons.png)
- **Anomalies & Data Quality:** ![Anomalies and Data Quality](screenshots/04_anomalies_data_quality.png)
- **Methodology & Limits:** ![Methodology and Limits](screenshots/05_methodology_limits.png)

## 10. Testing & Verification
Expanded test suite in `tests/test_ferry_analytics.py` (**22/22 passing** via bare `pytest -v` using `pyproject.toml`) covers: zero-sales regression protection, `interval_start` boundary assignment (including midnight rollover in `aggregate_data`, `compute_top_daily_peaks`, `compute_rolling_daily_trends`, `filter_data`, `compute_missingness_breakdown`, and duplicate-timestamp `compute_year_completeness`), `00:00`/`06:00`/`12:00`/`18:00` efficiency-band boundaries & fallback filtering, `CLIENT_BRIEF_METRIC_MAPPING` completeness (all 9 terms), invalid `NaN`/`NaT`/`inf`/`-inf`/empty CSV handling without warnings, 15-min envelope downsampling preserving max `14,445`, `36/36` flagged bursts, same-bucket `NaN` + peak retention, and nullable flag columns, `generate_alerts` `None`-safety, lazy CSV export bytes parity with `aggregate_data()`, spike sensitivity, distribution annotation `xshift` padding, and smoke tests for all 16 Plotly chart builders. DuckDB SQL reconciliation (`scripts/validate_with_sql.py`) verifies **52/52 exact matches** (10 core, 11 yearly, 11 YoY, 4 seasonal, 2 day-type, 10 Top-10 daily peaks, 4 efficiency bands) and `ruff check src tests scripts app.py` passes cleanly.

## 11. Findings & Actionable Recommendations
1. **Summer concentration & weekend uplift:** Summer drives **63.4%** of transactions (`3.99×` Off-Season per slot; `4.92×` per service day); weekends average **1.79×** weekdays. *Action:* Cross-reference Summer weekend midday windows (`11:00–15:00`) with actual dock/vessel logs.
2. **Audit upstream data feeds:** Verify the `36` symmetric batch-sync bursts (`2023-08-15 20:15` peaking at `14,445`), the top sales-only spikes (`2015-05-19 16:30`: `3,017 S / 0 R`), and the post-2016 shift in Net Ticket Balance.
3. **Integrate operational telemetry:** Pair ticket counts with route-level boarding counts, vessel capacities, departure schedules, staffing rosters, and weather to replace activity proxies with true occupancy KPIs (e.g., TCQSM Passenger Load Factor).

## 12. Limitations, Deployment & Data License
- **Live Public Deployment:** [https://toronto-island-ferry-analytics-ktzy76yrrwevy5gkw4ekwd.streamlit.app/](https://toronto-island-ferry-analytics-ktzy76yrrwevy5gkw4ekwd.streamlit.app/) *(Streamlit Community Cloud, Python `3.12`; HTTP `200` verified on `2026-12-25`)*
- **Project Explanation Video (Part A):** [Google Drive](https://drive.google.com/file/d/1EZ4L3vw4yDSzFjWYmnxogBIxrrTbdEHa/view?usp=drive_link)
- **Internship Experience & Feedback Video (Part B):** [Google Drive](https://drive.google.com/file/d/13oO_XYNs9Po5QvNPS3fqDTsC0PhM_wHR/view?usp=sharing)
- *(Video link permissions/playback not independently verified here; ensure sharing is set to "Anyone with the link can view".)*
- Activity ≠ occupancy; no route, vessel capacity, staffing, or cost data.
- **License & Attribution:** *Contains information licensed under the [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).* Derived metrics and charts are independent adaptations and do not imply endorsement by the City of Toronto.

## 13. References
1. City of Toronto Open Data — *Toronto Island Ferry Ticket Counts* & *Open Government Licence – Toronto*: https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/
2. Transportation Research Board (TRB), TCRP Report 165 — *Transit Capacity and Quality of Service Manual (TCQSM)*: https://www.nationalacademies.org/
3. Federal Transit Administration (FTA) — *National Transit Database (NTD)*: https://www.transit.dot.gov/ntd
4. Microsoft Learn — *PL-300: Power BI Data Analyst Skills Measured*.
5. Google Data Analytics Professional Certificate — 6-Step Framework (*Ask, Prepare, Process, Analyze, Share, Act*).
6. INFORMS — *Analytics Process*: https://www.informs.org/
7. O*NET OnLine — *15-2051.00 Data Scientists*, *15-2041.00 Statisticians*, *15-2031.00 Operations Research Analysts*: https://www.onetonline.org/
