# Executive Summary: Toronto Island Ferry Activity & Efficiency Analytics

**Audience:** Municipal Transit & Parks Stakeholders  
**Facility:** Jack Layton Ferry Terminal, Toronto (Centre Island · Hanlan's Point · Ward's Island)  
**Data Span:** May 1, 2015 – December 21, 2025 (**261,538** observed 15-minute intervals)  
**License:** *Contains information licensed under the [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).*

---

## Key Takeaway
Across 10+ years of logs (all calendar fields classified on `interval_start = timestamp - 15 min`), ferry ticket activity is heavily concentrated in **Summer** (**`3.99×`** Off-Season **per 15-min slot**; **`4.92×`** **per service day**, Cliff's delta = `0.756`, *large*), **weekends** (**`1.79×`** weekdays per slot and per day; Cliff's delta = `0.124`, *negligible* due to peak-summer skew), and **late morning / afternoon** (mean peak `11:00`; median peak `15:00`). Under the tightened **`1.0%` of P99** threshold (`≤9.62` tx/15-min), **`26.67%`** of daytime observed intervals (`06:00–23:59`) are low-activity.

> **Important Double-Counting & Proxy Notice:**  
> - **Sales** (`12,972,051`) and **Redemptions** (`12,785,293`) correlate strongly (15-min Pearson `r = 0.92`, Spearman `ρ = 0.79`; daily Pearson `r = 0.98`, Spearman `ρ = 0.97`). Adding them into **Combined Transactions (`25,757,344`)** counts *both* purchase and scan events — **not unique passengers**.  
> - Because the dataset lacks route, vessel capacity, boarding, staffing, and cost data, all metrics are **ticket-activity proxies**, not vessel occupancy. Do not infer over-capacity, safety risks, or cost savings.

---

## Verified KPI Snapshot (Observed Intervals Only · P99 Benchmark = `961.63` tx/15-min)

| KPI | Value | Interpretation |
|---|---:|---|
| **Activity Intensity Index (0–100, clipped)** | **9.98** mean (`2.50` med, `29.95` P90) | Pure volume intensity vs P99 (*no unstable RPR blend*) |
| **Low-Activity Interval %** (≤1% P99 ≈ `9.62` tx) | **29.86%** (**26.67%** daytime / **82.77%** overnight) | Renamed from "Idle Capacity %"; `6.29%` sustained ≥1 hr |
| **Peak Strain Duration (Proxy)** | **925.5 hrs** (`916.5` excl. sync; **389** runs ≥30m) | Cumulative time ≥90% of P99 benchmark |
| **Operational Variability (CV)** | **2.033** (**1.913** excl. 36 flagged spikes) | High dispersion; robust `QCD = 0.853` |
| **Redemption Share / Net Balance** | **49.64%** / **+186,758** (S−R) | Standalone transaction balance indicator |

*(Zero-filled sensitivity check treating absent slots as 0: Activity Intensity Index = `6.99`, Low-Activity = `50.84%` all / `35.38%` daytime / `97.25%` overnight, sustained = `38.79%`, CV = `2.514`.)*

---

## Core Operational Findings
1. **Seasonal concentration:** Summer (Jun–Aug) drives **63.4%** of combined transactions (`206.27`/slot vs `51.64` Off-Season = **`3.99×` per 15-min slot**; `16,148.32` vs `3,280.57` tx/day = **`4.92×` per service day**).
2. **Weekend uplift:** Weekends average `144.05`/slot vs `80.29` on weekdays (**`1.79×`**; daily `9,704.48` vs `5,409.08` tx/day). All **top 10 peak days** (`43,260`–`49,496` combined tx/day) fall in June–August with zero flagged balanced-burst intervals.
3. **Skewed daily peak & efficiency bands (`interval_start`):** Mean peaks at **`11:00`** (`195.00`/slot), whereas median peaks at **`15:00`** (`65.00`/slot), highlighting right-skewness (`skewness = 8.40`). Across the four efficiency bands, **Afternoon (12–17)** drives **`55.53%`** of combined volume (`158.88`/slot, `14.57%` low-activity), **Morning (06–11)** **`32.20%`** (`100.12`/slot), **Evening (18–23)** **`11.86%`** (`41.39`/slot), and **Overnight (00–05)** **`0.41%`** (`7.17`/slot, `14.64%` redemption share).
4. **Overnight-dominated missingness (`interval_start`):** Of `111,651` absent 15-min slots (`29.92%`), **70.24%** occur overnight (`00:00–05:59`, `84.07%` missing rate) vs **`11.87%`** missing during daytime (`06:00–23:59`).
5. **Anomalies & regime shifts flagged:** `36` symmetric high-volume bursts (max `14,445` on `2023-08-15 20:15`) resemble batch uploads (*unverified hypothesis*); `2015–2016` also show positive Net Ticket Balances (`+210,913`, `+92,649`) versus negative balances in `2017–2025` (except `2021`). Major volume drops occurred in `2017` (`-53.09%` YoY) and `2020` (`-70.68%` YoY).

---

## Recommended Next Steps
1. **Audit ticketing feeds:** Investigate the `36` flagged balanced-burst intervals, the `2015–2016` sales-only spikes, and the post-2016 Net Balance shift.
2. **Integrate operational data:** Pair ticket logs with route-level boarding counts, vessel capacities, schedules, staffing rosters, and weather to measure true occupancy.
3. **Prioritize operational reviews:** Examine Summer weekend midday windows (`11:00–15:00`) with real dock logs, and review sustained low-activity windows alongside minimum-service commitments.
