"""Feature engineering, filtering, and time-granularity aggregation."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

import numpy as np
import pandas as pd

from src.config import (
    COL_IS_ANOMALY_IQR,
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_IS_HIGH_LOAD,
    COL_IS_IDLE,
    COL_IS_MISSING_SLOT,
    COL_IS_STRAIN,
    COL_IS_SUSTAINED_IDLE,
    COL_LOAD_INDEX,
    COL_PRESSURE_RATIO,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    DAY_ORDER,
    DEFAULT_CAPACITY_PERCENTILE,
    DEFAULT_HIGH_UTIL_THRESHOLD_PCT,
    DEFAULT_IDLE_THRESHOLD_PCT,
    DEFAULT_STRAIN_THRESHOLD_PCT,
    DEFAULT_SUSTAINED_IDLE_SLOTS,
    GRANULARITY_MAP,
    LOAD_WEIGHT_PRESSURE,
    LOAD_WEIGHT_UTILIZATION,
    MONTH_TO_SEASON,
    PRESSURE_RATIO_CAP,
)


def compute_proxy_benchmark(
    df: pd.DataFrame,
    percentile: float = DEFAULT_CAPACITY_PERCENTILE,
    override_value: float | None = None,
) -> float:
    """Compute the proxy capacity benchmark from observed (non-filler) 15-min Total Activity."""
    if override_value is not None and override_value > 0:
        return float(override_value)
    if df.empty:
        return 1.0
    if COL_IS_MISSING_SLOT in df.columns:
        obs = df.loc[~df[COL_IS_MISSING_SLOT], COL_TOTAL]
    else:
        obs = df[COL_TOTAL]
    if obs.empty:
        return 1.0
    bench = float(np.percentile(obs.to_numpy(dtype=float), percentile))
    return max(bench, 1.0)


def add_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add date/time, weekday/weekend, season, and summer/off-season features."""
    out = df.copy()
    ts = out[COL_TIMESTAMP]
    out["date"] = ts.dt.date
    out["year"] = ts.dt.year
    out["month"] = ts.dt.month
    out["month_name"] = ts.dt.strftime("%b")
    out["hour"] = ts.dt.hour
    out["day_of_week"] = ts.dt.day_name()
    out["day_of_week_num"] = ts.dt.day_of_week
    out["is_weekend"] = out["day_of_week_num"] >= 5
    out["day_type"] = np.where(out["is_weekend"], "Weekend", "Weekday")
    out["season"] = out["month"].map(MONTH_TO_SEASON)
    out["period_type"] = np.where(out["season"] == "Summer", "Summer (Jun–Aug)", "Off-Season (Sep–May)")
    out["day_of_week"] = pd.Categorical(out["day_of_week"], categories=DAY_ORDER, ordered=True)
    return out


def engineer_features(
    df: pd.DataFrame,
    proxy_benchmark: float | None = None,
    high_util_pct: float = DEFAULT_HIGH_UTIL_THRESHOLD_PCT,
    strain_pct: float = DEFAULT_STRAIN_THRESHOLD_PCT,
    idle_pct: float = DEFAULT_IDLE_THRESHOLD_PCT,
    sustained_idle_slots: int = DEFAULT_SUSTAINED_IDLE_SLOTS,
) -> tuple[pd.DataFrame, float]:
    """Compute analytical features and operational indicators on 15-minute data.

    Features:
      - total_activity = sales_count + redemption_count
      - redemption_pressure_ratio = redemption_count / (sales_count + 1)
      - operational_load_index (0-100):
            70% × min(total_activity / proxy_benchmark, 1) × 100
          + 30% × min(redemption_pressure_ratio / 5.0, 1) × 100
      - is_idle: total_activity <= proxy_benchmark * (idle_pct / 100)
      - is_sustained_idle: at least `sustained_idle_slots` consecutive idle intervals
      - is_high_load / is_strain: utilization >= high_util_pct / strain_pct
    """
    if df.empty:
        return df.copy(), float(proxy_benchmark or 1.0)

    out = add_calendar_features(df)
    out[COL_TOTAL] = out[COL_REDEMPTIONS] + out[COL_SALES]
    out[COL_PRESSURE_RATIO] = out[COL_REDEMPTIONS] / (out[COL_SALES] + 1.0)

    benchmark = compute_proxy_benchmark(out, override_value=proxy_benchmark)
    util_frac = np.clip(out[COL_TOTAL] / benchmark, 0.0, 1.0)
    pressure_frac = np.clip(out[COL_PRESSURE_RATIO] / PRESSURE_RATIO_CAP, 0.0, 1.0)
    out["utilization_pct"] = (out[COL_TOTAL] / benchmark) * 100.0
    out[COL_LOAD_INDEX] = (
        LOAD_WEIGHT_UTILIZATION * util_frac + LOAD_WEIGHT_PRESSURE * pressure_frac
    ) * 100.0

    idle_threshold = benchmark * (idle_pct / 100.0)
    high_threshold = benchmark * (high_util_pct / 100.0)
    strain_threshold = benchmark * (strain_pct / 100.0)

    out[COL_IS_IDLE] = out[COL_TOTAL] <= idle_threshold
    out[COL_IS_HIGH_LOAD] = out[COL_TOTAL] >= high_threshold
    out[COL_IS_STRAIN] = out[COL_TOTAL] >= strain_threshold

    # Identify sustained idle runs (contiguous timestamps separated by exactly 15 min)
    out = out.sort_values(COL_TIMESTAMP).reset_index(drop=True)
    is_consecutive = out[COL_TIMESTAMP].diff().eq(pd.Timedelta(minutes=15)).fillna(False)
    run_break = (~out[COL_IS_IDLE]) | (~is_consecutive)
    run_id = run_break.cumsum()
    idle_run_len = out.groupby(run_id)[COL_IS_IDLE].transform("sum")
    out[COL_IS_SUSTAINED_IDLE] = out[COL_IS_IDLE] & (idle_run_len >= max(int(sustained_idle_slots), 1))

    return out, benchmark


def filter_data(
    df: pd.DataFrame,
    start_date: date | pd.Timestamp | None = None,
    end_date: date | pd.Timestamp | None = None,
    seasons: Iterable[str] | None = None,
    day_types: Iterable[str] | None = None,
    years: Iterable[int] | None = None,
) -> pd.DataFrame:
    """Filter DataFrame by date range, seasons, day types, and years safely."""
    if df.empty:
        return df.copy()

    mask = pd.Series(True, index=df.index)

    if start_date is not None:
        start_ts = pd.Timestamp(start_date)
        mask &= df[COL_TIMESTAMP] >= start_ts
    if end_date is not None:
        # Include full end date up to 23:59:59
        end_ts = pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        mask &= df[COL_TIMESTAMP] <= end_ts
    if start_date is not None and end_date is not None:
        if pd.Timestamp(start_date) > pd.Timestamp(end_date):
            return df.iloc[0:0].copy()

    if seasons is not None:
        season_list = list(seasons)
        if len(season_list) == 0:
            return df.iloc[0:0].copy()
        mask &= df["season"].isin(season_list)

    if day_types is not None:
        dt_list = list(day_types)
        if len(dt_list) == 0:
            return df.iloc[0:0].copy()
        mask &= df["day_type"].isin(dt_list)

    if years is not None:
        yr_list = list(years)
        if len(yr_list) == 0:
            return df.iloc[0:0].copy()
        mask &= df["year"].isin(yr_list)

    return df.loc[mask].copy()


def aggregate_data(df: pd.DataFrame, granularity: str = "Daily") -> pd.DataFrame:
    """Aggregate 15-minute data to 15-minute, Hourly, or Daily resolution."""
    if df.empty:
        return df.copy()

    if granularity == "15-minute":
        return df.copy()

    rule = GRANULARITY_MAP.get(granularity)
    if rule is None:
        raise ValueError(f"Unsupported granularity: {granularity}")

    agg_dict: dict[str, tuple[str, str]] = {
        COL_SALES: (COL_SALES, "sum"),
        COL_REDEMPTIONS: (COL_REDEMPTIONS, "sum"),
        COL_TOTAL: (COL_TOTAL, "sum"),
        COL_LOAD_INDEX: (COL_LOAD_INDEX, "mean"),
        "utilization_pct": ("utilization_pct", "mean"),
        "intervals": (COL_TOTAL, "count"),
        "idle_intervals": (COL_IS_IDLE, "sum"),
        "sustained_idle_intervals": (COL_IS_SUSTAINED_IDLE, "sum"),
        "strain_intervals": (COL_IS_STRAIN, "sum"),
        "high_load_intervals": (COL_IS_HIGH_LOAD, "sum"),
    }
    for flag_col in (COL_IS_ANOMALY_IQR, COL_IS_ANOMALY_P995, COL_IS_BATCH_SYNC, COL_IS_MISSING_SLOT):
        if flag_col in df.columns:
            agg_dict[f"{flag_col}_count"] = (flag_col, "sum")

    grouped = (
        df.set_index(COL_TIMESTAMP)
        .resample(rule)
        .agg(**agg_dict)
        .reset_index()
    )
    # Drop empty resample buckets where no intervals were present
    grouped = grouped.loc[grouped["intervals"] > 0].copy()
    grouped[COL_PRESSURE_RATIO] = grouped[COL_REDEMPTIONS] / (grouped[COL_SALES] + 1.0)
    return add_calendar_features(grouped)
