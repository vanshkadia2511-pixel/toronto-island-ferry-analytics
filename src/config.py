"""Configuration, constants, and KPI metadata."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "Toronto_Island_Ferry_Tickets.csv"
FALLBACK_DATA_PATH = PROJECT_ROOT / "Toronto Island Ferry Tickets.csv"

EXPECTED_COLUMNS = ["_id", "Timestamp", "Redemption Count", "Sales Count"]

COL_TIMESTAMP = "timestamp"
COL_REDEMPTIONS = "redemption_count"
COL_SALES = "sales_count"
# Combined Transaction Volume = Sales Count + Redemption Count
# (counts both purchase and redemption events — NOT unique passengers)
COL_TOTAL = "total_activity"
COL_NET_BALANCE = "net_ticket_balance"
COL_REDEMPTION_SHARE = "redemption_share"
COL_PRESSURE_RATIO = "redemption_pressure_ratio"
COL_INTERVAL_START = "interval_start"
COL_ACTIVITY_INDEX = "activity_intensity_index"
COL_UTIL_UNCLIPPED = "intensity_unclipped_pct"
COL_IS_DAYTIME = "is_daytime"
COL_IS_LOW_ACTIVITY = "is_low_activity"
COL_IS_SUSTAINED_LOW = "is_sustained_low_activity"
COL_IS_HIGH_LOAD = "is_high_load"
COL_IS_STRAIN = "is_strain"
COL_IS_ANOMALY_IQR = "is_anomaly_iqr"
COL_IS_ANOMALY_MODZ = "is_anomaly_modz"
COL_IS_ANOMALY_P995 = "is_anomaly_p995"
COL_IS_BATCH_SYNC = "is_suspected_batch_sync"
COL_IS_MISSING_SLOT = "is_missing_slot"

SEASON_ORDER = ["Winter", "Spring", "Summer", "Fall"]
MONTH_TO_SEASON = {
    12: "Winter",
    1: "Winter",
    2: "Winter",
    3: "Spring",
    4: "Spring",
    5: "Spring",
    6: "Summer",
    7: "Summer",
    8: "Summer",
    9: "Fall",
    10: "Fall",
    11: "Fall",
}

DAY_ORDER = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

# Daytime vs overnight boundary (inclusive hours: 06:00-23:59 daytime, 00:00-05:59 overnight)
DAYTIME_START_HOUR = 6
DAYTIME_END_HOUR = 23

# Four operational efficiency bands derived from interval_start hour
EFFICIENCY_BAND_ORDER = [
    "Overnight (00–05)",
    "Morning (06–11)",
    "Afternoon (12–17)",
    "Evening (18–23)",
]

TIME_BAND_OPTIONS = [
    "All hours",
    "Daytime (06–23)",
    "Overnight (00–05)",
    "Morning (06–11)",
    "Afternoon (12–17)",
    "Evening (18–23)",
]

# Client-brief metric mapping (Unified Mentor / Toronto Parks, Forestry & Recreation)
CLIENT_BRIEF_METRIC_MAPPING = [
    {
        "brief_term": "Total Activity Load",
        "proxy_metric": "Combined Transactions (sales_count + redemption_count)",
        "status": "Adapted (Proxy)",
        "scope_limit": (
            "Counts both purchase and scan events — NOT unique passengers. "
            "No boarding counts or route splits exist in the CSV."
        ),
    },
    {
        "brief_term": "Redemption Pressure Ratio",
        "proxy_metric": "redemption_pressure_ratio (standalone) + Redemption Share (%)",
        "status": "Kept Standalone / Bounded",
        "scope_limit": (
            "R / (S + 1) explodes when Sales = 0, so it is excluded from load scoring. "
            "Bounded Redemption Share = R / (S + R) × 100 tracks ticket-type balance only."
        ),
    },
    {
        "brief_term": "Operational Load Index",
        "proxy_metric": "Activity Intensity Index (0–100, clipped)",
        "status": "Refactored (Proxy)",
        "scope_limit": (
            "Replaced legacy RPR-blended index (RPR inflated Winter scores). "
            "Measures ticket activity vs historical P99, NOT vessel occupancy."
        ),
    },
    {
        "brief_term": "Idle Capacity Indicator",
        "proxy_metric": "is_low_activity / is_sustained_low_activity",
        "status": "Renamed (Proxy)",
        "scope_limit": (
            "Flags 15-min slots ≤1.0% of P99 (default) and contiguous ≥1 hr runs. "
            "Does NOT measure empty seats, idle vessels, or crew availability."
        ),
    },
    {
        "brief_term": "Capacity Utilization Ratio",
        "proxy_metric": "intensity_unclipped_pct = (Combined / P99) × 100",
        "status": "Adapted (Proxy)",
        "scope_limit": (
            "Relative to historical P99 ticket volume — NOT passengers ÷ vessel seats. "
            "True utilization requires vessel ID, passenger limits, and boarding logs."
        ),
    },
    {
        "brief_term": "Congestion Pressure Index",
        "proxy_metric": "Activity Intensity Index + is_high_load (≥75% P99)",
        "status": "Adapted (Proxy)",
        "scope_limit": (
            "Ticket-volume intensity proxy only. Cannot measure dock queue lengths, "
            "wait times, missed sailings, or safety crowding."
        ),
    },
    {
        "brief_term": "Idle Capacity %",
        "proxy_metric": "Low-Activity Interval %",
        "status": "Renamed (Proxy)",
        "scope_limit": (
            "Share of slots ≤ low-activity threshold, split by Daytime/Overnight and "
            "4 efficiency bands. Cannot quantify vessel downtime or cost savings."
        ),
    },
    {
        "brief_term": "Peak Strain Duration",
        "proxy_metric": "Peak Strain Duration (Proxy, hours ≥90% P99)",
        "status": "Adapted (Proxy)",
        "scope_limit": (
            "Cumulative time above a statistical threshold (also excl. batch-sync and "
            "≥30 min contiguous runs). NOT safety exceedance or physical overload."
        ),
    },
    {
        "brief_term": "Operational Variability Score",
        "proxy_metric": "Variability CV (std / mean) + robust QCD",
        "status": "Adapted (Proxy)",
        "scope_limit": (
            "Reported with and without 36 flagged balanced-burst spikes alongside "
            "QCD = (Q3−Q1)/(Q3+Q1). Does NOT measure staffing or financial variance."
        ),
    },
]

# Default operational thresholds (configurable in the Streamlit sidebar)
DEFAULT_CAPACITY_PERCENTILE = 99.0  # P99 observed 15-min Combined Transactions
DEFAULT_HIGH_UTIL_THRESHOLD_PCT = 75.0  # % of proxy benchmark considered high activity
DEFAULT_STRAIN_THRESHOLD_PCT = 90.0  # % of proxy benchmark considered peak strain proxy
DEFAULT_LOW_ACTIVITY_THRESHOLD_PCT = 1.0  # % of P99 (~9.6 tx/15-min; was 5% = 48.1 > 2x median)
DEFAULT_SUSTAINED_LOW_SLOTS = 4  # 4 consecutive 15-min intervals = 1 hour

# Batch-sync / upload-burst heuristic thresholds
BATCH_SYNC_MIN_TOTAL = 2000
BATCH_SYNC_MAX_REL_DIFF = 0.05  # |Sales - Redemptions| / Combined <= 5%

# Partial year annotations (verified from dataset bounds)
PARTIAL_YEARS = {
    2015: "Partial year (starts May 1, 2015)",
    2025: "Partial year (ends Dec 21, 2025)",
}

KPI_METADATA = {
    "activity_intensity_index": {
        "label": "Activity Intensity Index",
        "unit": "index (0–100, clipped)",
        "formula": "mean(clip(Combined Transactions / P99 Benchmark, 0, 1) × 100)",
        "limit": (
            "Relative ticket-activity proxy only — NOT vessel occupancy or congestion. "
            "Replaced the legacy RPR-blended Load Index because RPR exploded when "
            "Sales = 0 (inflating Winter scores). Clipped at 100 so spikes do not push "
            "the index above 100; report median and P90 alongside the mean."
        ),
    },
    "low_activity_interval_pct": {
        "label": "Low-Activity Interval %",
        "unit": "% of intervals",
        "formula": "Count(Combined Transactions ≤ Low-Activity Threshold) / n × 100",
        "limit": (
            "Renamed from 'Idle Capacity %' because the dataset has no vessel capacity "
            "or staffing fields. Measures low-ticket intervals, not empty seats. Report "
            "daytime (06:00–23:59) and overnight (00:00–05:59) separately; absent slots "
            "are excluded unless zero-filling is enabled."
        ),
    },
    "peak_strain_duration": {
        "label": "Peak Strain Duration (Proxy)",
        "unit": "hours (15-min slots × 0.25)",
        "formula": "Count(Combined Transactions ≥ Strain Threshold) × 0.25 hr",
        "limit": (
            "Cumulative time above a statistical threshold (default ≥90% of P99), NOT "
            "queue length or safety exceedance. Also reported excluding suspected "
            "batch-sync spikes and as contiguous multi-slot runs (≥30 min)."
        ),
    },
    "operational_variability": {
        "label": "Operational Variability (CV)",
        "unit": "ratio (std / mean)",
        "formula": "std(Combined Transactions) / mean(Combined Transactions)",
        "limit": (
            "Higher CV reflects sharper swings relative to average activity. Sensitive "
            "to skewness and extreme spikes, so CV excluding suspected batch-sync bursts "
            "and robust QCD = (Q3 − Q1) / (Q3 + Q1) are reported alongside it."
        ),
    },
    "redemption_share": {
        "label": "Redemption Share",
        "unit": "% (bounded 0–100)",
        "formula": "Sum(Redemptions) / Sum(Sales + Redemptions) × 100",
        "limit": (
            "Bounded replacement for unstable RPR = Redemptions / (Sales + 1). Indicates "
            "transaction-type balance (50% = equal sales and redemptions), not passenger "
            "crowding. Kept strictly separate from the Activity Intensity Index."
        ),
    },
    "net_ticket_balance": {
        "label": "Net Ticket Balance",
        "unit": "tickets (signed count)",
        "formula": "Sum(Sales) − Sum(Redemptions)",
        "limit": (
            "Positive values mean more sales than redemptions in the window; negative "
            "values mean more redemptions (e.g., pre-purchased/online tickets redeemed "
            "later). Counts events, not unique passengers."
        ),
    },
}

GRANULARITY_MAP = {
    "15-minute": "15min",
    "Hourly": "1h",
    "Daily": "1D",
}
