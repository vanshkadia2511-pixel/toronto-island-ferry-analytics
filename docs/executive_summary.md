# Executive Summary: Toronto Island Ferry Activity & Efficiency Analytics

**Audience:** Municipal Transit & Parks Stakeholders  
**Facility:** Jack Layton Ferry Terminal, Toronto (Centre Island · Hanlan's Point · Ward's Island)  
**Data Span:** May 1, 2015 – December 21, 2025 (**261,538** observed 15-minute intervals)  
**License:** *Contains information licensed under the [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).*

---

## Key Takeaway
Across 10+ years of logs, ferry ticket activity is heavily concentrated in **Summer** (`3.99×` Off-Season per 15-min slot), **weekends** (`1.79×` weekdays), and **midday** (mean peak `12:00`; median peak `14:00`). However, **62.5%** of daytime observed intervals (`06:00–23:59`) remain at or below 5% of the P99 activity benchmark.

> **Important Double-Counting & Proxy Notice:**  
> - **Sales** (`12,972,051`) and **Redemptions** (`12,785,293`) correlate strongly (`Pearson r = 0.92`, `Spearman ρ = 0.79`). Adding them into **Combined Transactions (`25,757,344`)** counts *both* purchase and scan events — **not unique passengers**.  
> - Because the dataset lacks route, vessel capacity, boarding, staffing, and cost data, all metrics are **ticket-activity proxies**, not vessel occupancy. Do not infer over-capacity, safety risks, or cost savings.

---

## Verified KPI Snapshot (Observed Intervals Only · P99 Benchmark = `961.6` tx/15-min)

| KPI | Value | Interpretation |
|---|---:|---|
| **Activity Intensity Index (0–100, clipped)** | **9.98** mean (`2.50` med, `29.95` P90) | Pure volume intensity vs P99 (*no unstable RPR blend*) |
| **Low-Activity Interval %** (≤5% P99) | **64.69%** (**62.54%** daytime / **98.67%** overnight) | Renamed from "Idle Capacity %"; `48.48%` sustained ≥1 hr |
| **Peak Strain Duration (Proxy)** | **925.5 hrs** (`916.5` excl. sync; **389** runs ≥30m) | Cumulative time ≥90% of P99 benchmark |
| **Operational Variability (CV)** | **2.033** (**1.913** excl. 36 flagged spikes) | High dispersion; robust `QCD = 0.853` |
| **Redemption Share / Net Balance** | **49.64%** / **+186,758** (S−R) | Standalone transaction balance indicator |

*(Zero-filled sensitivity check treating absent slots as 0: Activity Intensity Index = `6.99`, Low-Activity = `75.26%` all / `67.09%` daytime, CV = `2.514`.)*

---

## Core Operational Findings
1. **Seasonal concentration:** Summer (Jun–Aug) drives **63.4%** of combined transactions (`206.3`/slot vs `51.6` Off-Season).
2. **Weekend uplift:** Weekends average `143.9`/slot vs `80.3` on weekdays (`1.79×`). All **top 10 peak days** (`43,296`–`49,513` combined tx/day) fall in June–August with zero flagged batch-sync bursts.
3. **Skewed daily peak:** Mean peaks at **`12:00`** (`194.8`/slot), whereas median peaks at **`14:00`** (`65.0`/slot), highlighting right-skewness (`skewness = 8.40`).
4. **Overnight-dominated missingness:** Of `111,651` absent 15-min slots (`29.92%`), **69.6%** occur overnight (`00:00–05:59`, `83.29%` missing rate) vs **`12.13%`** missing during daytime (`06:00–23:59`).
5. **Anomalies & regime shifts flagged:** `36` symmetric high-volume bursts (max `14,445` on `2023-08-15 20:15`) resemble batch uploads; `2015–2016` also show positive Net Ticket Balances (`+210,913`, `+92,649`) versus negative balances in `2017–2025` (except `2021`). Major volume drops occurred in `2017` (`-53.1%` YoY) and `2020` (`-70.7%` YoY).

---

## Recommended Next Steps
1. **Audit ticketing feeds:** Investigate the `36` flagged batch-sync bursts, the `2015–2016` sales-only spikes, and the post-2016 Net Balance shift.
2. **Integrate operational data:** Pair ticket logs with route-level boarding counts, vessel capacities, schedules, staffing rosters, and weather to measure true occupancy.
3. **Prioritize operational reviews:** Examine Summer weekend midday windows (`11:00–14:00`) with real dock logs, and review sustained low-activity windows alongside minimum-service commitments.
