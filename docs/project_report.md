# Ferry Activity & Operational Efficiency Analytics System

**Project Report (Updated After Phases 1–3 Analytical Audit)**  
Jack Layton Ferry Terminal, Toronto (Centre Island · Hanlan's Point · Ward's Island)  
*Every numeric figure below is generated directly from [`docs/metrics_summary.json`](metrics_summary.json) by `scripts/generate_metrics.py`.*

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

### Daytime vs Overnight Missingness Decomposition
| Time Band | Observed | Expected | Missing | Missing Rate | Share of All Missing |
|---|---:|---:|---:|---:|---:|
| **Daytime (06:00–23:59)** | 245,946 | 279,901 | 33,955 | **12.13%** | 30.41% |
| **Overnight (00:00–05:59)** | 15,592 | 93,288 | 77,696 | **83.29%** | 69.59% |
| **Full Timeline** | 261,538 | 373,189 | 111,651 | **29.92%** | 100.00% |

Nearly **70%** of absent slots occur overnight (`00:00–05:59`), consistent with expected reduced/closed terminal hours rather than uniform random loss. Gap events (> 15 min): **25,275**; longest gap: **72.0 hours** (`2015-05-01 16:00` → `2015-05-04 16:00`).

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

### Seasonality (with Corrected Activity Intensity Index)
| Season | Slots | Sales | Redemptions | Combined | Net (S−R) | Red. Share | Mean/Slot | Median/Slot | Mean Index (0–100) | Sales=0 % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Winter | 53,079 | 438,480 | 513,179 | 951,659 | −74,699 | 53.92% | 17.93 | 10.0 | **1.85** | 17.73% |
| Spring | 60,940 | 1,693,899 | 1,664,773 | 3,358,672 | +29,126 | 49.57% | 55.11 | 19.0 | **5.68** | 9.42% |
| Summer | 79,220 | 8,341,015 | 8,000,961 | 16,341,976 | +340,054 | 48.96% | 206.29 | 88.0 | **20.76** | 1.38% |
| Fall | 68,299 | 2,498,657 | 2,606,380 | 5,105,037 | −107,723 | 51.06% | 74.75 | 26.0 | **7.63** | 6.30% |

### Summer vs Off-Season & Weekday vs Weekend
- **Summer (Jun–Aug):** `206.29` mean / `88.0` median / index `20.76` (`16,341,976` combined = **63.4%** of total).
- **Off-Season (Sep–May):** `51.64` mean / `17.0` median / index `5.29` (`9,415,368` combined). Summer averages **3.99×** higher per slot.
- **Weekend:** `143.94` mean / `30.0` median / index `14.39` (`10,755,122` combined).
- **Weekday:** `80.30` mean / `23.0` median / index `8.22` (`15,002,222` combined). Weekends average **1.79×** higher per slot.

### Hourly Profile: Mean vs Median vs P90
- **Peak mean hour:** **`12:00`** (`mean = 194.76`, `median = 57.0`, `P90 = 618.0`, index `19.41`).
- **Peak median hour:** **`14:00`** (`mean = 187.78`, `median = 65.0`, `P90 = 549.0`, index `18.84`).
- **Lowest mean hour:** **`05:00`** (`mean = 4.72`, `median = 2.0`, `P90 = 7.0`, index `0.49`).

### Rolling Daily Trends
- Highest 7-day rolling mean: **`31,600.0` tx/day** ending **`2016-08-07`**.
- Highest 30-day rolling mean: **`26,589.9` tx/day** ending **`2016-08-07`**.

### Annual Completeness, YoY % Change & Net Ticket Balance
| Year | Observed | Coverage % | Daytime Cov % | Combined | YoY % | Net (S−R) | Mean/Slot | Note |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 2015 | 14,995 | 42.79% | 55.41% | 2,168,327 | — | +210,913 | 144.60 | Partial (May 1) |
| 2016 | 23,240 | 66.14% | 83.83% | 2,944,207 | +35.78% | +92,649 | 126.69 | Full |
| 2017 | 22,101 | 63.07% | 81.82% | 1,381,207 | −53.09% | −16,515 | 62.50 | Full (sharp drop) |
| 2018 | 24,665 | 70.39% | 89.43% | 2,957,149 | +114.10% | −29,971 | 119.89 | Full |
| 2019 | 24,670 | 70.41% | 90.00% | 2,528,230 | −14.50% | −28,780 | 102.48 | Full |
| 2020 | 22,741 | 64.72% | 81.13% | 741,152 | −70.68% | −7,940 | 32.59 | Full (sharp drop) |
| 2021 | 25,231 | 72.01% | 87.41% | 1,555,408 | +109.86% | +9,328 | 61.65 | Full |
| 2022 | 25,733 | 73.44% | 90.51% | 2,696,437 | +73.36% | −3,119 | 104.79 | Full |
| 2023 | 26,295 | 75.04% | 93.10% | 2,994,356 | +11.05% | −11,410 | 113.88 | Full |
| 2024 | 26,261 | 74.74% | 92.68% | 2,763,921 | −7.70% | −16,795 | 105.25 | Full |
| 2025 | 25,606 | 73.08% | 89.83% | 3,026,950 | +9.52% | −11,602 | 118.21 | Partial (Dec 21) |

*(Note: 2015–2016 show large positive Net Ticket Balances, shifting to negative balances in 2017–2025 except 2021. Causes of the 2017/2020 volume drops and the post-2016 balance shift cannot be confirmed from this CSV alone without external operational logs.)*

### Top 10 Daily Combined Transaction Peaks
| Date | Day | Sales | Redemptions | Combined | Net (S−R) | Slots | Batch-Sync Flag |
|---|---|---:|---:|---:|---:|---:|:---:|
| 2016-08-01 | Monday | 25,585 | 23,928 | 49,513 | +1,657 | 88 | No |
| 2018-07-01 | Sunday | 23,729 | 25,748 | 49,477 | −2,019 | 92 | No |
| 2015-07-18 | Saturday | 23,354 | 23,889 | 47,243 | −535 | 66 | No |
| 2025-07-12 | Saturday | 22,500 | 24,341 | 46,841 | −1,841 | 90 | No |
| 2018-08-05 | Sunday | 22,634 | 23,399 | 46,033 | −765 | 86 | No |
| 2016-07-16 | Saturday | 23,181 | 22,690 | 45,871 | +491 | 88 | No |
| 2016-06-18 | Saturday | 21,844 | 23,584 | 45,428 | −1,740 | 90 | No |
| 2018-08-11 | Saturday | 21,792 | 23,260 | 45,052 | −1,468 | 85 | No |
| 2016-07-17 | Sunday | 20,661 | 22,694 | 43,355 | −2,033 | 83 | No |
| 2022-07-16 | Saturday | 20,498 | 22,798 | 43,296 | −2,300 | 92 | No |

All 10 highest-volume days occur in June–August and contain **zero** flagged batch-sync bursts.

## 6. Methodology & Phase 1 KPI Corrections
1. **Removed unstable `RPR = Redemptions / (Sales + 1)`** from congestion/load calculations. Previously, `Sales = 0` intervals (`7.86%` of rows) drove **87.3%** of Winter's composite score.
2. **Verified zero-sales safety:** On the corrected **Activity Intensity Index**, the `20,548` `Sales = 0` rows average **`0.45 / 100`** (matching their `4.37` mean transactions), well below the overall mean of **`9.98 / 100`**.
3. **Renamed `Idle Capacity %` → `Low-Activity Interval %`** and added daytime (`06:00–23:59`) vs overnight (`00:00–05:59`) splits.
4. **Introduced `Redemption Share (%)` and `Net Ticket Balance`** as standalone diagnostic indicators.

## 7. Baseline KPI Results (P99 Benchmark = `961.63` tx / 15-min)

| KPI | Observed Only (`n=261,538`) | Zero-Filled Sensitivity (`n=373,189`) |
|---|---:|---:|
| Activity Intensity Index (clipped mean / median / P90) | **9.98** / 2.50 / 29.95 | 6.99 / 0.94 / 20.17 |
| Intervals > P99 Benchmark | **1.00%** | 0.70% |
| Low-Activity Interval % (≤5% P99; all / daytime / overnight) | **64.69%** / 62.54% / 98.67% | 75.26% / 67.09% / 99.78% |
| Sustained Low-Activity % (≥1 hr) | **48.48%** | 71.43% |
| Peak Strain Duration (all / excl. batch-sync / runs ≥30m) | **925.5 hrs** / 916.5 hrs / **389 runs** | 925.5 hrs / 916.5 hrs / 389 runs |
| Operational Variability CV (all / excl. batch-sync) | **2.033** / **1.913** | 2.514 / 2.377 |
| Robust Dispersion (IQR / QCD) | **81.0** / **0.853** | 48.0 / 1.000 |
| Redemption Share / Net Ticket Balance | **49.64%** / **+186,758** | 49.64% / +186,758 |

## 8. Architecture & Performance
- `src/config.py`, `src/data_loader.py`, `src/features.py`, `src/kpis.py`, `src/charts.py`, orchestrated by `app.py`.
- Uses compact `int32`/`float32` dtypes, downsampled scatter plots (retaining 100% of flagged spikes), and `@st.cache_data` on both raw loading and `engineer_features()` for responsive 8 GB RAM and Streamlit Cloud execution.
- Automated CI workflow added at `.github/workflows/ci.yml` (`ruff` + `pytest`).

## 9. Screenshots
*(Refreshed after Phases 1–3 implementation via `scripts/capture_screenshots.py` in headless Chrome, `1440px` viewport.)*
- **Overview & Timeline:** ![Overview and Timeline](screenshots/01_overview_timeline.png)
- **Activity & Low-Activity Heatmaps:** ![Activity and Low-Activity Heatmaps](screenshots/02_heatmaps.png)
- **Patterns & Distributions:** ![Patterns and Distributions](screenshots/03_patterns_comparisons.png)
- **Anomalies & Data Quality:** ![Anomalies and Data Quality](screenshots/04_anomalies_data_quality.png)
- **Methodology & Limits:** ![Methodology and Limits](screenshots/05_methodology_limits.png)

## 10. Testing & Verification
Expanded test suite in `tests/test_ferry_analytics.py` covers: zero-sales regression protection, Activity Intensity clipping & sustained low-activity runs, separated KPI streams, daytime/overnight missingness decomposition, empty/invalid filters, spike sensitivity & spike-aware alerts/insights, rolling/YoY/yearly/completeness/top-day helpers, opt-in zero filling, and smoke tests for all 15 Plotly chart builders. Final verification output is reported in the handoff summary.

## 11. Findings & Actionable Recommendations
1. **Summer concentration & weekend uplift:** Summer drives **63.4%** of transactions (`3.99×` Off-Season per slot); weekends average **1.79×** weekdays. *Action:* Cross-reference Summer weekend midday windows (`11:00–14:00`) with actual dock/vessel logs.
2. **Audit upstream data feeds:** Verify the `36` symmetric batch-sync bursts (`2023-08-15 20:15` peaking at `14,445`), the top sales-only spikes (`2015-05-19 16:30`: `3,017 S / 0 R`), and the post-2016 shift in Net Ticket Balance.
3. **Integrate operational telemetry:** Pair ticket counts with route-level boarding counts, vessel capacities, departure schedules, staffing rosters, and weather to replace activity proxies with true occupancy KPIs (e.g., TCQSM Passenger Load Factor).

## 12. Limitations & Data License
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
