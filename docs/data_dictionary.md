# Data Dictionary — Toronto Island Ferry Ticket Analytics

Source file: `data/Toronto_Island_Ferry_Tickets.csv`  
License: **Open Government Licence – Toronto** (`https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/`)  
Grain: One row per observed 15-minute interval **end** timestamp (aggregated across Jack Layton Ferry Terminal: Centre Island, Hanlan's Point, Ward's Island).

> **Important:** The source file has **no route, vessel ID, vessel capacity, staffing, weather, or operating cost** columns.

---

## 1. Raw Source Columns

| Raw Column | Standardized Name | Type | Unit / Format | Validation Rules | Notes |
|---|---|---|---|---|---|
| `_id` | `source_id` | `Int32` | Integer ID | Unique; nullable only on opt-in synthetic zero-filled rows | Original row identifier from source export (newest first in raw CSV) |
| `Timestamp` | `timestamp` | `datetime64[ns]` | ISO-8601 (`YYYY-MM-DD HH:MM:SS`) | Non-null, unique, 15-min interval end (`:00`, `:15`, `:30`, `:45`), sorted ascending on load | Local terminal time; 111,651 slots absent across May 2015–Dec 21, 2025 |
| `Redemption Count` | `redemption_count` | `int32` | Count (events) | Non-null, integer ≥ 0 | Tickets redeemed/scanned during the 15-min interval |
| `Sales Count` | `sales_count` | `int32` | Count (events) | Non-null, integer ≥ 0 | Tickets sold during the 15-min interval |

---

## 2. Engineered Columns (`src/data_loader.py` & `src/features.py`)

| Column | Type | Unit | Formula / Derivation | Purpose & Caveats |
|---|---|---|---|---|
| `interval_start` | `datetime64[ns]` | Timestamp | `timestamp - 15 min` | Canonical slot start used for **all** calendar, filtering, aggregation, missingness, and completeness logic (prevents `00:00`/`06:00` shift) |
| `total_activity` | `int32` | Events | `sales_count + redemption_count` | Combined Transaction Volume — **double-counts purchase + redemption events; NOT unique passengers** |
| `net_ticket_balance` | `int32` | Events (signed) | `sales_count − redemption_count` | Positive = net sales surplus; negative = net redemption surplus |
| `redemption_share` | `float32` | Ratio (`0.0–1.0`) | `redemption_count / total_activity` (`NaN` if `total_activity == 0`) | Bounded replacement for legacy unstable `RPR = Redemptions / (Sales + 1)` |
| `redemption_pressure_ratio` | `float32` | Ratio (`≥0`) | `redemption_count / (sales_count + 1)` | **Restored standalone diagnostic feature** (`src/features.py`); strictly **excluded** from `activity_intensity_index` because it explodes when `sales_count == 0` |
| `intensity_unclipped_pct` | `float32` | % | `(total_activity / proxy_benchmark) × 100` | Can exceed 100% on extreme intervals; kept for transparency |
| `activity_intensity_index` | `float32` | Index (`0–100`) | `clip((total_activity / proxy_benchmark) × 100, 0, 100)` | Pure volume intensity proxy (no RPR distortion); **not vessel occupancy** |
| `is_daytime` | `bool` | Flag | `hour >= 6` (`06:00–23:59` on `interval_start`) | Separates daytime vs overnight (`00:00–05:59`) missingness and low-activity metrics |
| `time_band` | `str` | Label | `"Daytime (06–23)"` / `"Overnight (00–05)"` | Coarse daytime/overnight filter & reporting band |
| `efficiency_band` | `category` (ordered) | Label | From `interval_start` hour: `Overnight (00–05)`, `Morning (06–11)`, `Afternoon (12–17)`, `Evening (18–23)` | Four-band operational efficiency comparison & sidebar filter; cross-checked 4/4 in DuckDB SQL and summarized in `docs/metrics_summary.json` (`by_efficiency_band`) |
| `date` | `date` | Date | `interval_start.dt.date` | Daily grouping, date filtering & Top 10 daily peaks |
| `year` / `month` / `hour` | `int16`/`int8`/`int8` | Calendar int | Extracted from `interval_start` | Seasonal, hourly, and annual trend grouping |
| `day_of_week` | `category` | Mon–Sun ordered | `interval_start.dt.day_name()` | Heatmap ordering |
| `is_weekend` / `day_type` | `bool` / `str` | Flag / Label | `interval_start.dt.day_of_week >= 5` → `"Weekend"` else `"Weekday"` | Weekday vs weekend comparison |
| `season` | `str` | Label | Dec–Feb Winter, Mar–May Spring, Jun–Aug Summer, Sep–Nov Fall | Seasonal comparison (from `interval_start` month) |
| `period_type` | `str` | Label | Jun–Aug `"Summer (Jun–Aug)"` else `"Off-Season (Sep–May)"` | Peak vs off-season comparison |
| `is_low_activity` | `bool` | Flag | `total_activity <= benchmark × (low_pct / 100)` (default **`1.0%`** ≈ `9.62` tx/15-min) | Renamed from `is_idle`; does not measure empty seats |
| `is_sustained_low_activity` | `bool` | Flag | `is_low_activity` for ≥ `N` contiguous 15-min slots (default `4` = 1 hr) | Respects timestamp gaps (only truly consecutive 15-min slots count) |
| `is_high_load` | `bool` | Flag | `total_activity >= benchmark × (high_pct / 100)` (default `75%`) | Proxy high-activity flag |
| `is_strain` | `bool` | Flag | `total_activity >= benchmark × (strain_pct / 100)` (default `90%`) | Proxy peak-strain flag |
| `is_missing_slot` | `bool` | Flag | `True` only for synthetic rows inserted when user enables zero-filling | Always `False` in default observed-only mode |
| `is_anomaly_iqr` | `bool` | Flag | Observed row & `total_activity > Q3 + 1.5 × IQR` | Retained, never deleted |
| `is_anomaly_modz` | `bool` | Flag | Observed row & `0.6745 × (x − median) / MAD > 3.5` | Retained, never deleted |
| `is_anomaly_p995` | `bool` | Flag | Observed row & `total_activity > P99.5` | Retained, never deleted |
| `is_suspected_batch_sync` | `bool` | Flag | Observed row & `total_activity >= 2000` & `\|sales − red\| / total <= 0.05` | Heuristic flag for balanced bursts (unverified hypothesis); retained, never deleted |

---

## 3. Deprecated / Removed Legacy Fields

| Legacy Field | Reason Removed / Changed | Replacement |
|---|---|---|
| `redemption_pressure_ratio` inside composite score | Unbounded tail (`max = 755`); exploded when `Sales = 0`, distorting composite scores | **Restored as standalone column**; scoring uses `activity_intensity_index`, balance uses `redemption_share` (`0–100%`) + `net_ticket_balance` |
| `operational_load_index` (`0.70×util + 0.30×RPR`) | `RPR` drove 87.3% of Winter's mean score despite minimal Winter volume (pre-Phase-1 baseline audit) | `activity_intensity_index` (pure clipped `0–100` volume intensity) |
| `is_idle` / `Idle Capacity %` | Implied physical vessel capacity / empty seats not present in the CSV | `is_low_activity` / `Low-Activity Interval %` |
