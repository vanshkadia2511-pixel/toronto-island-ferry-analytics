# Executive Summary: Toronto Island Ferry Activity & Efficiency Analytics

**Audience:** Municipal Transit & Parks Stakeholders  
**Facility:** Jack Layton Ferry Terminal, Toronto (Centre Island · Hanlan's Point · Ward's Island)  
**Data Span:** May 1, 2015 – December 21, 2025 (**261,538** observed 15-minute intervals)  
**Source:** Aggregate ticket sales and redemption logs (`Toronto_Island_Ferry_Tickets.csv`)

---

## Key Takeaway
Over more than ten years of records (**25.76 million** total ticket sales and redemptions), ferry ticket activity at Jack Layton Ferry Terminal is **highly concentrated** in Summer months (**3.99×** higher per slot than Off-Season), weekends (**1.79×** higher than weekdays), and midday (**12:00** peak). At the same time, **64.7%** of observed 15-minute intervals sit below 5% of the P99 activity benchmark.

> **Important Caveat:** This analysis uses ticket sales and redemptions as an **activity proxy** — **not** vessel occupancy. Because the dataset lacks route breakdowns, vessel capacities, boarding counts, staffing, and cost figures, these results **cannot** confirm physical over-capacity, safety risk, or financial savings.

---

## Snapshot of Verified Metrics (Observed Intervals Only)
| Metric | Value | Operational Meaning |
|---|---|---|
| Total Ticket Activity | **25,757,344** | 12,972,051 sales + 12,785,293 redemptions |
| Proxy Capacity Benchmark (P99) | **961.6 tickets / 15-min** | Reference ceiling used instead of raw max to reduce spike distortion |
| Capacity Utilization (Proxy) | **10.2%** | Mean activity relative to P99 benchmark (not empty-seat %!) |
| Congestion Pressure Index | **13.7 / 100** | Weighted blend of activity intensity (70%) and redemption ratio (30%) |
| Low-Activity Share (Idle Proxy) | **64.7%** (**48.5%** sustained ≥1 hr) | Share of observed intervals ≤ 5% of P99 benchmark |
| Cumulative Peak Strain Duration | **925.5 hrs** (3,702 slots) | Cumulative time ≥ 90% of P99 benchmark |
| Operational Variability (CV) | **2.03** | High dispersion reflecting sharp seasonal and hourly swings |

*(Sensitivity check: treating the 111,651 absent 15-min slots [29.92%] as zero lowers proxy utilization from 10.2% to 7.2% and raises low-activity share from 64.7% to 75.3%.)*

---

## Operational Patterns Observed
1. **Summer Concentration:** Summer (Jun–Aug) generated **16.34M** tickets (**63.4%** of total volume) at **206.3** tickets/slot — **11.5×** higher than Winter (**17.9** tickets/slot).
2. **Weekend Demand Surge:** Weekends average **143.9** tickets/slot vs **80.3** on weekdays (**1.79×**).
3. **Predictable Daily Rhythm:** Peak average activity occurs around **12:00** (**194.8** tickets/slot); lowest activity occurs at **05:00** (**4.7** tickets/slot).
4. **Recovery After 2020:** Activity dipped sharply in **2020** (**741,152** tickets) and recovered to **2.99M** in **2023**, **2.76M** in **2024**, and **3.03M** in partial **2025** (through Dec 21). Note that **2015** is also partial (starting May 1).

---

## Data Quality & Anomaly Considerations
- **No missing field values, unparseable dates, or duplicates** in the 261,538 observed rows.
- **29.92% of 15-minute slots are absent** (zero observed rows have both Sales and Redemptions equal to 0).
- **36 extreme spikes flagged (never deleted):** Intervals with ≥ 2,000 tickets where Sales ≈ Redemptions (max **14,445** tickets on `2023-08-15 20:15`). These strongly suggest delayed uploads or batch-sync events and should be audited against ticketing-system logs before informing infrastructure sizing.

---

## Recommended Next Steps for Stakeholders
1. **Audit data feeds:** Verify the 36 flagged batch-sync spikes and clarify whether absent 15-minute slots represent overnight closures, outages, or suppressed zero-ticket rows.
2. **Pair with operational telemetry:** Combine ticket data with **route-level boarding counts, vessel capacities, departure schedules, staffing rosters, and weather** to measure true occupancy and service efficiency.
3. **Target detailed review:** Focus operational review on **Summer weekend midday windows (11:00–14:00)** for potential queue-management insights, and **Winter / early-morning low-activity windows** alongside minimum-service commitments.
4. **Confirm public-data licensing:** Verify redistribution terms before publishing the raw CSV with any public-facing dashboard.
