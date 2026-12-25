# Video Presentation Guide — Timed Scripts, Cue Cards & Q&A Prep

> **Note:** These are speaking scripts for you to **record yourself** (own face and natural voice). No AI-generated voice or video is used. Every figure matches `docs/metrics_summary.json`, `docs/sql_validation_results.json`, and `docs/statistical_analysis.json`.

---

## 1. Quick Learning Summary (Beginner-Friendly)

**What is this project?**  
A Python + Streamlit analytics dashboard examining 10+ years of 15-minute ferry ticket **sales** and **redemptions** (`261,538` rows, May 2015 – Dec 21, 2025) at **Jack Layton Ferry Terminal, Toronto** (Centre Island, Hanlan's Point, Ward's Island).

**The End-to-End Flow:**  
`Raw CSV → Validate & Flag Anomalies → Fix Interval-End Timestamps & Engineer Proxy KPIs → Cross-Check with DuckDB SQL & Bootstrap Stats → Interactive 5-Tab Streamlit Dashboard`

**The Three Things That Make This Project Stand Out:**
1. **Honesty about proxies & double-counting:** Ticket `Sales + Redemptions` (`25.76M` events) counts purchase *and* scan events — NOT unique passengers — and has no vessel capacity or route data.
2. **Self-audit & KPI fix:** We caught that `RPR = Redemptions / (Sales + 1)` exploded on `Sales = 0` rows (`87.3%` of Winter's legacy score!), so we kept `RPR` standalone and switched to a clean clipped **Activity Intensity Index (0–100)**.
3. **Engineering + Statistical rigor:** Unified `interval_start = timestamp - 15 min` across calendar features, efficiency bands (`Overnight / Morning / Afternoon / Evening`), aggregation, filters, missingness, and completeness; verified **`52/52` exact matches** in DuckDB SQL; measured effect sizes (`Cliff's delta = 0.756` Summer `4.92×` daily / `3.99×` per slot vs `0.124` Weekend `1.79×`); and retained/flagged spikes instead of deleting them.

---

## 2. Video A — Project Demo Script (~4 min | ~480 words @ ~120 WPM)

| Segment | Time | Screen Action | Word-for-Word Script |
|---|---:|---|---|
| **1. Hook & Context** | 0:00–0:35 (~70 words) | Face on camera + slide/README title | "Hi everyone! I built the **Toronto Island Ferry Analytics System**, an end-to-end Python and Streamlit project analyzing over ten years of fifteen-minute ticket logs at Jack Layton Ferry Terminal — covering 261,538 intervals from May 2015 through December 2025. My goal was to uncover seasonal demand patterns, low-activity windows, and data-quality issues while staying completely honest about what ticket counts can and cannot prove." |
| **2. Scope & Honesty** | 0:35–1:05 (~60 words) | Show Overview **Double-Counting Notice** | "Right at the top, there's a deliberate warning: this public dataset has no route, vessel capacity, staffing, or cost columns. Adding Sales of 12.97 million and Redemptions of 12.79 million gives 25.76 million *transaction events*, not unique passengers. So every load metric is a ticket-activity proxy — never physical occupancy or a safety claim." |
| **3. Data Hygiene & Self-Audit** | 1:05–1:50 (~90 words) | Click **Anomalies & Data Quality** tab | "Before trusting any chart, I audited data quality. There are zero nulls, duplicates, or negative counts, but 29.9 percent of fifteen-minute slots are absent — and breaking that down on interval start showed 70.2 percent of missing slots happen overnight from midnight to 6 AM, while only 11.9 percent are missing during daytime. I also kept and flagged 36 suspected balanced-burst spikes — like 14,445 tickets in one slot on August 15, 2023 — instead of silently deleting them. Excluding them changes CV from 2.03 to 1.91 while P99 barely moves." |
| **4. Live Dashboard Walkthrough** | 1:50–2:50 (~120 words) | Click **Overview**, **Heatmaps**, **Patterns** | "Let's walk through the five tabs. On Overview, every KPI shows its formula, unit, and limit: Activity Intensity Index, Low-Activity Interval Percent, Peak Strain Duration, Variability CV, and Redemption Share. Switching granularity between Daily, Hourly, and 15-minute updates the timeline using min/max envelope downsampling that keeps all 36 flagged bursts and the 14,445 peak intact. On Patterns, Summer averages 3.99 times Off-Season per 15-minute slot — and 4.92 times per service day, a large effect size with Cliff's delta 0.76 — while Weekends average 1.79 times Weekdays, yet Cliff's delta is only 0.12 because peak summer skews the average." |
| **5. KPI Fix & SQL Check** | 2:50–3:35 (~90 words) | Click **Methodology & Limits** + terminal `validate_with_sql.py` | "The biggest lesson came from auditing my own formulas. Originally, Redemption Pressure Ratio fed into the composite load score — and on zero-sales Winter rows, it inflated Winter noise to 87 percent of the score! So I kept RPR as a standalone diagnostic feature and built a pure clipped Activity Intensity Index from zero to 100. I also unified interval-start boundaries across efficiency bands, aggregations, filters, peaks, and missingness, and cross-checked fifty-two DuckDB SQL assertions — core totals, yearly, YoY, seasonal, day-type, Top-10 daily peaks, and four efficiency bands — with zero mismatches against Pandas." |
| **6. Wrap-Up** | 3:35–4:00 (~50 words) | Face on camera | "All 22 automated pytest checks and full Ruff lint checks pass, and the full code, data dictionary, SQL queries, and documentation are on GitHub under the Open Government Licence – Toronto. Next steps would be integrating real vessel capacities, route logs, and weather data. Thanks for watching!" |

---

## 3. Video B — Unified Mentor Internship Experience (~2.5 min | ~300 words @ ~120 WPM)

| Segment | Time | Word-for-Word Script |
|---|---:|---|
| **1. Intro** | 0:00–0:25 (~50 words) | "Hi everyone, I'm Vansh, and during my Data Analytics internship with Unified Mentor I completed the Toronto Island Ferry Analytics System. I wanted a real-world public-sector dataset that would force me to handle messy timestamps, missing intervals, and honest stakeholder communication — not just clean textbook tables." |
| **2. Biggest Challenge & Growth** | 0:25–1:15 (~100 words) | "My biggest turning point was learning to audit my *own* work skeptically. Early on, my dashboard looked polished, yet an audit uncovered two serious flaws: combining sales and redemptions risked double-counting riders, and using Redemption Pressure Ratio inside a composite index massively distorted Winter scores when sales were zero. Fixing those, checking interval-end boundaries at midnight, and running a DuckDB SQL reconciliation taught me that real analytics is about **correctness and transparency first**, and visuals second." |
| **3. Technical Skills Built** | 1:15–1:55 (~80 words) | "Hands-on, I strengthened my workflow across Python, Pandas, NumPy, Plotly, Streamlit caching, DuckDB SQL validation, bootstrap confidence intervals, automated pytest unit tests, Ruff linting, and GitHub Actions CI. I also learned to verify open-data licensing before publishing any CSV to a public repository." |
| **4. Closing & Thanks** | 1:55–2:30 (~70 words) | "I'm genuinely grateful to the Unified Mentor team for pushing real-world project standards, structured deliverables, and clear stakeholder storytelling. Moving forward, I'm excited to keep building data products that combine strong engineering with honest, defensible analysis. Thank you for watching!" |

---

## 4. Rehearsal Cue Cards (Keep Next to Camera)
- **Card 1 (Numbers):** `261,538` rows · `12.97M` Sales + `12.79M` Redemptions = `25.76M` events (NOT riders)
- **Card 2 (Missingness):** `29.92%` missing overall → `84.07%` overnight (`70.24%` share) vs `11.87%` daytime
- **Card 3 (KPI Fix):** Legacy `RPR` inflated Winter (`87.3%`) → kept standalone; new pure `Activity Intensity Index (0–100)`
- **Card 4 (Effect Sizes):** Summer `3.99×` per slot / `4.92×` daily (`δ=0.76`, **large**) · Weekend `1.79×` (`δ=0.12`, **negligible**)
- **Card 5 (Validation):** `52/52` DuckDB SQL exact · `22/22` pytest · full `ruff` clean

---

## 5. Likely Interview / Evaluator Q&A
1. **Q: Why didn't you delete the `14,445` spike on `2023-08-15 20:15`?**  
   *A:* Neighboring slots were `24` (`20:00`) and `50` (`20:30`), so it strongly looks like a balanced-burst anomaly (`7,229` sales / `7,216` redemptions) — an unverified hypothesis without IT logs. Silently deleting data hides upstream defects; flagging it and reporting `CV` both with (`2.033`) and without (`1.913`) it preserves auditability.
2. **Q: Why is Weekend `1.79×` Weekday in mean but `negligible` in Cliff's delta?**  
   *A:* Because daily ferry volume is strongly right-skewed (`Winter` ≈ `1,000`/day vs `Summer` ≈ `16,000`/day). Peak summer weekends pull the mean way up, while across most of the year weekday and weekend distributions heavily overlap.
3. **Q: What's the difference between `Redemption Share` and `Redemption Pressure Ratio`?**  
   *A:* `Redemption Share = R / (S + R)` is bounded `0–100%` and stable when `S = 0`. `RPR = R / (S + 1)` is kept standalone as a required diagnostic feature, but excluded from the load index because it explodes when `S = 0` (max `755.0`).
4. **Q: What single dataset would unlock true capacity utilization?**  
   *A:* Departure-level boarding counts paired with assigned vessel passenger capacity and route IDs (Centre Island, Hanlan's Point, Ward's Island) — enabling the standard TCQSM Passenger Load Factor (`Passengers / Seats`).
