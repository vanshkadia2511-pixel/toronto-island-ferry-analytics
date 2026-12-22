"""Configuration, constants, and KPI metadata."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "Toronto_Island_Ferry_Tickets.csv"
FALLBACK_DATA_PATH = PROJECT_ROOT / "Toronto Island Ferry Tickets.csv"

EXPECTED_COLUMNS = ["_id", "Timestamp", "Redemption Count", "Sales Count"]

COL_TIMESTAMP = "timestamp"
COL_REDEMPTIONS = "redemption_count"
COL_SALES = "sales_count"
COL_TOTAL = "total_activity"
COL_PRESSURE_RATIO = "redemption_pressure_ratio"
COL_LOAD_INDEX = "operational_load_index"
COL_IS_IDLE = "is_idle"
COL_IS_SUSTAINED_IDLE = "is_sustained_idle"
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

# Default operational thresholds (configurable in the Streamlit sidebar)
DEFAULT_CAPACITY_PERCENTILE = 99.0  # P99 observed 15-min Total Activity as proxy benchmark
DEFAULT_HIGH_UTIL_THRESHOLD_PCT = 75.0  # % of proxy benchmark considered high load
DEFAULT_STRAIN_THRESHOLD_PCT = 90.0  # % of proxy benchmark considered peak strain
DEFAULT_IDLE_THRESHOLD_PCT = 5.0  # % of proxy benchmark considered low/idle interval
DEFAULT_SUSTAINED_IDLE_SLOTS = 4  # 4 consecutive 15-min intervals = 1 hour

# Operational Load Index weights (must sum to 1.0)
LOAD_WEIGHT_UTILIZATION = 0.70
LOAD_WEIGHT_PRESSURE = 0.30
PRESSURE_RATIO_CAP = 5.0  # Cap redemption/(sales+1) at 5.0 before scaling to 0-100

# Batch-sync / upload-burst heuristic thresholds
BATCH_SYNC_MIN_TOTAL = 2000
BATCH_SYNC_MAX_REL_DIFF = 0.05  # |Sales - Redemptions| / Total <= 5%

# Partial year annotations (verified from dataset bounds)
PARTIAL_YEARS = {
    2015: "Partial year (starts May 1, 2015)",
    2025: "Partial year (ends Dec 21, 2025)",
}

KPI_METADATA = {
    "capacity_utilization_proxy": {
        "label": "Capacity Utilization (Proxy)",
        "unit": "% of proxy benchmark",
        "formula": "mean(Total Activity / Proxy Benchmark) × 100",
        "limit": (
            "Proxy only — not vessel occupancy. Uses ticket sales + redemptions "
            "divided by a configurable observed percentile (default P99). "
            "Cannot confirm physical vessel over-capacity or safety risk."
        ),
    },
    "congestion_pressure_index": {
        "label": "Congestion Pressure Index",
        "unit": "index (0–100)",
        "formula": "mean(0.70 × min(Total/Benchmark, 1)×100 + 0.30 × min(RPR/5, 1)×100)",
        "limit": (
            "Composite relative indicator blending activity intensity (70%) and "
            "redemption-to-sales pressure ratio (30%). Sensitive to pre-purchased "
            "redemptions and batch-uploaded ticket counts."
        ),
    },
    "idle_capacity_pct": {
        "label": "Idle Capacity % (Low-Activity Share)",
        "unit": "% of intervals",
        "formula": "(Count of intervals where Total Activity ≤ Idle Threshold / Total intervals) × 100",
        "limit": (
            "Measures low-ticket-activity intervals, not empty seats or idle staff. "
            "Absent 15-min slots (~29.9%) are excluded unless 'Fill missing slots with 0' is enabled."
        ),
    },
    "peak_strain_duration": {
        "label": "Peak Strain Duration",
        "unit": "hours (15-min slots × 0.25)",
        "formula": "Count(Total Activity ≥ Strain Threshold) × 0.25 hr",
        "limit": (
            "Reflects cumulative time above a statistical threshold (default ≥90% of P99). "
            "Not a measure of boarding queue time, vessel delay, or safety exceedance."
        ),
    },
    "operational_variability": {
        "label": "Operational Variability (CV)",
        "unit": "ratio (std / mean)",
        "formula": "std(Total Activity) / mean(Total Activity)",
        "limit": (
            "Higher CV indicates sharper peaks relative to average activity. "
            "Strongly influenced by seasonality, missing slots, and extreme batch spikes."
        ),
    },
}

GRANULARITY_MAP = {
    "15-minute": "15min",
    "Hourly": "1h",
    "Daily": "1D",
}
