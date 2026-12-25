"""Feature engineering, filtering, time-granularity aggregation, and EDA tables."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

import numpy as np
import pandas as pd

from src.config import (
    COL_ACTIVITY_INDEX,
    COL_INTERVAL_START,
    COL_IS_ANOMALY_IQR,
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_IS_DAYTIME,
    COL_IS_HIGH_LOAD,
    COL_IS_LOW_ACTIVITY,
    COL_IS_MISSING_SLOT,
    COL_IS_STRAIN,
    COL_IS_SUSTAINED_LOW,
    COL_NET_BALANCE,
    COL_PRESSURE_RATIO,
    COL_REDEMPTION_SHARE,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    COL_UTIL_UNCLIPPED,
    DAY_ORDER,
    DAYTIME_START_HOUR,
    DEFAULT_CAPACITY_PERCENTILE,
    DEFAULT_HIGH_UTIL_THRESHOLD_PCT,
    DEFAULT_LOW_ACTIVITY_THRESHOLD_PCT,
    DEFAULT_STRAIN_THRESHOLD_PCT,
    DEFAULT_SUSTAINED_LOW_SLOTS,
    EFFICIENCY_BAND_ORDER,
    GRANULARITY_MAP,
    MONTH_TO_SEASON,
    PARTIAL_YEARS,
)


def compute_proxy_benchmark(
    df: pd.DataFrame,
    percentile: float = DEFAULT_CAPACITY_PERCENTILE,
    override_value: float | None = None,
) -> float:
    """Compute the proxy benchmark from observed (non-filler) 15-min Combined Transactions."""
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


def _get_interval_start(df: pd.DataFrame) -> pd.Series:
    """Return `interval_start` series, computing `timestamp - 15 min` if absent."""
    if COL_INTERVAL_START in df.columns:
        return pd.to_datetime(df[COL_INTERVAL_START], format="mixed", errors="coerce")
    return pd.to_datetime(df[COL_TIMESTAMP], format="mixed", errors="coerce") - pd.Timedelta(
        minutes=15
    )


def _assign_efficiency_band(hours: pd.Series) -> pd.Categorical:
    """Map interval_start hours (0-23) to ordered operational efficiency bands."""
    h = pd.to_numeric(hours, errors="coerce")
    labels = np.select(
        [
            h.between(0, 5).fillna(False).to_numpy(dtype=bool),
            h.between(6, 11).fillna(False).to_numpy(dtype=bool),
            h.between(12, 17).fillna(False).to_numpy(dtype=bool),
            h.between(18, 23).fillna(False).to_numpy(dtype=bool),
        ],
        EFFICIENCY_BAND_ORDER,
        default=None,
    )
    return pd.Categorical(labels, categories=EFFICIENCY_BAND_ORDER, ordered=True)


def _populate_calendar_from_start(out: pd.DataFrame, ts: pd.Series) -> pd.DataFrame:
    """Derive calendar columns directly from an interval_start timestamp series."""
    out[COL_INTERVAL_START] = ts
    out["date"] = ts.dt.date
    if ts.isna().any():
        out["year"] = ts.dt.year.astype("Int16")
        out["month"] = ts.dt.month.astype("Int8")
        out["hour"] = ts.dt.hour.astype("Int8")
    else:
        out["year"] = ts.dt.year.astype("int16")
        out["month"] = ts.dt.month.astype("int8")
        out["hour"] = ts.dt.hour.astype("int8")
    out[COL_IS_DAYTIME] = out["hour"].ge(DAYTIME_START_HOUR).fillna(False)
    out["time_band"] = np.where(out[COL_IS_DAYTIME], "Daytime (06–23)", "Overnight (00–05)")
    out["efficiency_band"] = _assign_efficiency_band(out["hour"])
    out["day_of_week"] = pd.Categorical(
        ts.dt.day_name(), categories=DAY_ORDER, ordered=True
    )
    out["is_weekend"] = ts.dt.day_of_week.ge(5).fillna(False)
    out["day_type"] = np.where(out["is_weekend"], "Weekend", "Weekday")
    out["season"] = out["month"].map(MONTH_TO_SEASON)
    out["period_type"] = np.where(
        out["season"] == "Summer", "Summer (Jun–Aug)", "Off-Season (Sep–May)"
    )
    return out


def add_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add calendar features derived from interval_start (timestamp - 15 min).

    Source `timestamp` is the 15-min interval END, so e.g. 00:00 represents
    23:45-00:00 of the previous day and 06:00 represents 05:45-06:00 (overnight).
    """
    out = df.copy()
    ts = pd.to_datetime(out[COL_TIMESTAMP], format="mixed", errors="coerce") - pd.Timedelta(
        minutes=15
    )
    return _populate_calendar_from_start(out, ts)


def engineer_features(
    df: pd.DataFrame,
    proxy_benchmark: float | None = None,
    high_util_pct: float = DEFAULT_HIGH_UTIL_THRESHOLD_PCT,
    strain_pct: float = DEFAULT_STRAIN_THRESHOLD_PCT,
    idle_pct: float = DEFAULT_LOW_ACTIVITY_THRESHOLD_PCT,
    sustained_idle_slots: int = DEFAULT_SUSTAINED_LOW_SLOTS,
) -> tuple[pd.DataFrame, float]:
    """Compute Phase 1 corrected analytical features on 15-minute data.

    Key corrections (audit Phase 1):
      - Removed unstable RPR = Redemptions / (Sales + 1) from load/congestion scoring.
      - Replaced composite Load Index with pure clipped Activity Intensity Index (0-100):
            clip(Combined Transactions / Proxy Benchmark, 0, 1) × 100
      - Added bounded Redemption Share = Redemptions / (Sales + Redemptions) (NaN if total=0)
        and Net Ticket Balance = Sales - Redemptions as separate indicators.
      - Renamed idle flags to Low-Activity / Sustained Low-Activity.
    """
    if df.empty:
        return df.copy(), float(proxy_benchmark or 1.0)

    out = add_calendar_features(df)
    sales_num = pd.to_numeric(out[COL_SALES], errors="coerce")
    red_num = pd.to_numeric(out[COL_REDEMPTIONS], errors="coerce")
    sales_finite = pd.Series(
        np.isfinite(sales_num.to_numpy(dtype="float64", na_value=np.nan)), index=out.index
    )
    red_finite = pd.Series(
        np.isfinite(red_num.to_numpy(dtype="float64", na_value=np.nan)), index=out.index
    )
    has_invalid_num = bool((~sales_finite).any() or (~red_finite).any())

    if has_invalid_num or out[COL_INTERVAL_START].isna().any():
        valid_mask = sales_finite & red_finite & out[COL_INTERVAL_START].notna()
        out = out.loc[valid_mask].copy()
        if out.empty:
            return out, float(proxy_benchmark or 1.0)
        sales_num = sales_num.loc[valid_mask]
        red_num = red_num.loc[valid_mask]

    sales_i = sales_num.round().astype("int64")
    red_i = red_num.round().astype("int64")
    total_i = sales_i + red_i
    out[COL_SALES] = sales_i.astype("int32")
    out[COL_REDEMPTIONS] = red_i.astype("int32")
    out[COL_TOTAL] = total_i.astype("int32")
    out[COL_NET_BALANCE] = (sales_i - red_i).astype("int32")

    total_f = total_i.to_numpy(dtype="float64")
    red_f = red_i.to_numpy(dtype="float64")
    out[COL_REDEMPTION_SHARE] = np.divide(
        red_f,
        total_f,
        out=np.full(len(out), np.nan, dtype="float64"),
        where=total_f > 0,
    ).astype("float32")
    # Restored standalone diagnostic feature (kept strictly OUT of Activity Intensity Index)
    out[COL_PRESSURE_RATIO] = (red_f / (sales_i.to_numpy(dtype="float64") + 1.0)).astype("float32")

    benchmark = compute_proxy_benchmark(out, override_value=proxy_benchmark)
    unclipped = (total_f / benchmark) * 100.0
    out[COL_UTIL_UNCLIPPED] = unclipped.astype("float32")
    out[COL_ACTIVITY_INDEX] = np.clip(unclipped, 0.0, 100.0).astype("float32")

    low_threshold = benchmark * (idle_pct / 100.0)
    high_threshold = benchmark * (high_util_pct / 100.0)
    strain_threshold = benchmark * (strain_pct / 100.0)

    out[COL_IS_LOW_ACTIVITY] = total_f <= low_threshold
    out[COL_IS_HIGH_LOAD] = total_f >= high_threshold
    out[COL_IS_STRAIN] = total_f >= strain_threshold

    # Identify sustained low-activity runs (contiguous 15-min timestamps)
    out = out.sort_values(COL_TIMESTAMP).reset_index(drop=True)
    is_consecutive = out[COL_TIMESTAMP].diff().eq(pd.Timedelta(minutes=15)).fillna(False)
    run_break = (~out[COL_IS_LOW_ACTIVITY]) | (~is_consecutive)
    run_id = run_break.cumsum()
    low_run_len = out.groupby(run_id)[COL_IS_LOW_ACTIVITY].transform("sum")
    out[COL_IS_SUSTAINED_LOW] = out[COL_IS_LOW_ACTIVITY] & (
        low_run_len >= max(int(sustained_idle_slots), 1)
    )

    return out, benchmark


def filter_data(
    df: pd.DataFrame,
    start_date: date | pd.Timestamp | None = None,
    end_date: date | pd.Timestamp | None = None,
    seasons: Iterable[str] | None = None,
    day_types: Iterable[str] | None = None,
    years: Iterable[int] | None = None,
    time_band: str | None = None,
) -> pd.DataFrame:
    """Filter DataFrame safely by date range, seasons, day types, years, and time band."""
    if df.empty:
        return df.copy()

    mask = pd.Series(True, index=df.index)

    if start_date is not None and end_date is not None and (
        pd.Timestamp(start_date) > pd.Timestamp(end_date)
    ):
        return df.iloc[0:0].copy()

    ts_col = _get_interval_start(df)
    if start_date is not None:
        mask &= ts_col >= pd.Timestamp(start_date)
    if end_date is not None:
        end_ts = pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        mask &= ts_col <= end_ts

    if seasons is not None:
        season_list = list(seasons)
        if not season_list:
            return df.iloc[0:0].copy()
        mask &= df["season"].isin(season_list)

    if day_types is not None:
        dt_list = list(day_types)
        if not dt_list:
            return df.iloc[0:0].copy()
        mask &= df["day_type"].isin(dt_list)

    if years is not None:
        yr_list = list(years)
        if not yr_list:
            return df.iloc[0:0].copy()
        mask &= df["year"].isin(yr_list)

    if time_band == "Daytime (06–23)":
        mask &= df[COL_IS_DAYTIME]
    elif time_band == "Overnight (00–05)":
        mask &= ~df[COL_IS_DAYTIME]
    elif time_band in EFFICIENCY_BAND_ORDER:
        if "efficiency_band" in df.columns:
            mask &= df["efficiency_band"].eq(time_band).fillna(False)
        else:
            band_series = _assign_efficiency_band(ts_col.dt.hour)
            mask &= pd.Series(band_series == time_band, index=df.index).fillna(False)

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
        COL_NET_BALANCE: (COL_NET_BALANCE, "sum"),
        COL_ACTIVITY_INDEX: (COL_ACTIVITY_INDEX, "mean"),
        "intervals": (COL_TOTAL, "count"),
        "low_activity_intervals": (COL_IS_LOW_ACTIVITY, "sum"),
        "sustained_low_intervals": (COL_IS_SUSTAINED_LOW, "sum"),
        "strain_intervals": (COL_IS_STRAIN, "sum"),
        "high_load_intervals": (COL_IS_HIGH_LOAD, "sum"),
    }
    for flag_col in (
        COL_IS_ANOMALY_IQR,
        COL_IS_ANOMALY_P995,
        COL_IS_BATCH_SYNC,
        COL_IS_MISSING_SLOT,
    ):
        if flag_col in df.columns:
            agg_dict[f"{flag_col}_count"] = (flag_col, "sum")

    work = df.copy()
    work[COL_INTERVAL_START] = _get_interval_start(work)
    grouped = (
        work.set_index(COL_INTERVAL_START)
        .resample(rule, label="left", closed="left")
        .agg(**agg_dict)
        .reset_index()
    )
    grouped = grouped.loc[grouped["intervals"] > 0].copy()

    # Keep `timestamp` aligned to the resampled bucket start for chart/export compatibility
    grouped[COL_TIMESTAMP] = grouped[COL_INTERVAL_START]

    # Recompute bounded Redemption Share from summed counts (avoid averaging ratios)
    tot_f = grouped[COL_TOTAL].to_numpy(dtype="float64")
    red_f = grouped[COL_REDEMPTIONS].to_numpy(dtype="float64")
    grouped[COL_REDEMPTION_SHARE] = np.divide(
        red_f,
        tot_f,
        out=np.full(len(grouped), np.nan, dtype="float64"),
        where=tot_f > 0,
    )
    return _populate_calendar_from_start(grouped, grouped[COL_INTERVAL_START])


def compute_rolling_daily_trends(df: pd.DataFrame) -> pd.DataFrame:
    """Build daily totals with calendar-aware 7-day and 30-day rolling means on interval_start."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                COL_INTERVAL_START,
                COL_TIMESTAMP,
                COL_TOTAL,
                COL_SALES,
                COL_REDEMPTIONS,
                COL_NET_BALANCE,
                "rolling_7d_mean",
                "rolling_30d_mean",
                "intervals",
            ]
        )

    work = df.copy()
    work[COL_INTERVAL_START] = _get_interval_start(work)
    daily = (
        work.set_index(COL_INTERVAL_START)
        .resample("1D", label="left", closed="left")
        .agg(
            total_activity=(COL_TOTAL, "sum"),
            sales_count=(COL_SALES, "sum"),
            redemption_count=(COL_REDEMPTIONS, "sum"),
            net_ticket_balance=(COL_NET_BALANCE, "sum"),
            intervals=(COL_TOTAL, "count"),
        )
    )
    # Keep rolling means NA-aware over calendar days with zero observed slots
    active_total = daily[COL_TOTAL].where(daily["intervals"] > 0, np.nan)
    daily["rolling_7d_mean"] = active_total.rolling(window=7, min_periods=1).mean()
    daily["rolling_30d_mean"] = active_total.rolling(window=30, min_periods=1).mean()
    daily = daily.loc[daily["intervals"] > 0].reset_index()
    daily[COL_TIMESTAMP] = daily[COL_INTERVAL_START]
    return daily


def compute_hourly_profile(df: pd.DataFrame) -> pd.DataFrame:
    """Compute hourly mean, median, P90, and interval counts."""
    if df.empty:
        return pd.DataFrame(columns=["hour", "intervals", "mean", "median", "p90", "mean_index"])

    grouped = (
        df.groupby("hour", observed=True)
        .agg(
            intervals=(COL_TOTAL, "count"),
            mean=(COL_TOTAL, "mean"),
            median=(COL_TOTAL, "median"),
            p90=(COL_TOTAL, lambda s: float(np.percentile(s, 90))),
            mean_index=(COL_ACTIVITY_INDEX, "mean"),
        )
        .reset_index()
        .sort_values("hour")
    )
    return grouped.round(2)


def compute_efficiency_band_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Summarize activity, low-activity share, and balance by 4 efficiency bands (interval_start).

    Expects sub-daily interval records (e.g., 15-min slots); Daily resampled rows sit at 00:00:00.
    """
    cols = [
        "efficiency_band",
        "slots",
        "share_of_slots_pct",
        "sales_sum",
        "redemptions_sum",
        "total_sum",
        "net_balance",
        "share_of_total_pct",
        "mean_total",
        "median_total",
        "p90_total",
        "mean_activity_index",
        "low_activity_pct",
        "redemption_share_pct",
    ]
    if df.empty:
        return pd.DataFrame(columns=cols)

    work = df.copy()
    if "efficiency_band" not in work.columns:
        work["efficiency_band"] = _assign_efficiency_band(_get_interval_start(work).dt.hour)
    else:
        work["efficiency_band"] = pd.Categorical(
            work["efficiency_band"], categories=EFFICIENCY_BAND_ORDER, ordered=True
        )

    agg_spec: dict[str, tuple[str, object]] = {
        "slots": (COL_TOTAL, "count"),
        "sales_sum": (COL_SALES, "sum"),
        "redemptions_sum": (COL_REDEMPTIONS, "sum"),
        "total_sum": (COL_TOTAL, "sum"),
        "net_balance": (COL_NET_BALANCE, "sum"),
        "mean_total": (COL_TOTAL, "mean"),
        "median_total": (COL_TOTAL, "median"),
        "p90_total": (
            COL_TOTAL,
            lambda s: float(np.percentile(s.dropna(), 90)) if s.notna().any() else np.nan,
        ),
        "mean_activity_index": (COL_ACTIVITY_INDEX, "mean"),
    }
    if COL_IS_LOW_ACTIVITY in work.columns:
        agg_spec["low_activity_pct"] = (COL_IS_LOW_ACTIVITY, lambda s: float(s.mean() * 100.0))

    grouped = work.groupby("efficiency_band", observed=True).agg(**agg_spec).reset_index()
    if "low_activity_pct" not in grouped.columns:
        grouped["low_activity_pct"] = np.nan

    total_slots = float(grouped["slots"].sum())
    grand_total = float(grouped["total_sum"].sum())
    grouped["share_of_slots_pct"] = (
        (grouped["slots"] / total_slots * 100.0) if total_slots > 0 else 0.0
    )
    grouped["share_of_total_pct"] = (
        (grouped["total_sum"] / grand_total * 100.0) if grand_total > 0 else 0.0
    )
    tot_f = grouped["total_sum"].to_numpy(dtype="float64")
    red_f = grouped["redemptions_sum"].to_numpy(dtype="float64")
    grouped["redemption_share_pct"] = np.divide(
        red_f * 100.0,
        tot_f,
        out=np.full(len(grouped), np.nan, dtype="float64"),
        where=tot_f > 0,
    )

    order_map = {band: idx for idx, band in enumerate(EFFICIENCY_BAND_ORDER)}
    grouped["_order"] = grouped["efficiency_band"].astype(str).map(order_map)
    grouped = grouped.sort_values("_order").drop(columns=["_order"]).reset_index(drop=True)
    grouped["efficiency_band"] = grouped["efficiency_band"].astype(str)

    round_cols = [
        "share_of_slots_pct",
        "share_of_total_pct",
        "mean_total",
        "median_total",
        "p90_total",
        "mean_activity_index",
        "low_activity_pct",
        "redemption_share_pct",
    ]
    grouped[round_cols] = grouped[round_cols].astype("float64").round(2)
    return grouped[cols]


def compute_yearly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Compute annual totals, completeness, Net Ticket Balance, and YoY % change."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "year",
                "observed_slots",
                "expected_slots",
                "coverage_pct",
                "sales_sum",
                "redemptions_sum",
                "total_sum",
                "net_balance",
                "yoy_change_pct",
                "mean_total",
                "median_total",
                "p90_total",
                "max_total",
                "is_partial_year",
                "note",
            ]
        )

    obs = df.loc[~df[COL_IS_MISSING_SLOT]] if COL_IS_MISSING_SLOT in df.columns else df
    if obs.empty:
        obs = df

    obs_slots_col = COL_INTERVAL_START if COL_INTERVAL_START in obs.columns else COL_TIMESTAMP
    rows = []
    for year, grp in obs.groupby("year", observed=True):
        y = int(year)
        exp = len(pd.date_range(f"{y}-01-01 00:00:00", f"{y}-12-31 23:45:00", freq="15min"))
        obs_slots = int(grp[obs_slots_col].nunique())
        sales_s = int(grp[COL_SALES].sum())
        red_s = int(grp[COL_REDEMPTIONS].sum())
        tot_s = sales_s + red_s
        rows.append(
            {
                "year": y,
                "observed_slots": obs_slots,
                "expected_slots": exp,
                "coverage_pct": round(obs_slots / exp * 100.0, 2),
                "sales_sum": sales_s,
                "redemptions_sum": red_s,
                "total_sum": tot_s,
                "net_balance": sales_s - red_s,
                "mean_total": round(float(grp[COL_TOTAL].mean()), 2),
                "median_total": round(float(grp[COL_TOTAL].median()), 2),
                "p90_total": round(float(np.percentile(grp[COL_TOTAL], 90)), 2),
                "max_total": int(grp[COL_TOTAL].max()),
                "is_partial_year": y in PARTIAL_YEARS,
                "note": PARTIAL_YEARS.get(y, "Full year"),
            }
        )

    out = pd.DataFrame(rows).sort_values("year").reset_index(drop=True)
    out["yoy_change_pct"] = (out["total_sum"].pct_change() * 100.0).round(2)
    return out


def compute_top_daily_peaks(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Return top N calendar days by Combined Transactions, flagging days with batch-syncs."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "date",
                "day_of_week",
                "sales_count",
                "redemption_count",
                "total_activity",
                "net_ticket_balance",
                "intervals",
                "has_batch_sync",
            ]
        )

    agg_spec: dict[str, tuple[str, str]] = {
        "sales_count": (COL_SALES, "sum"),
        "redemption_count": (COL_REDEMPTIONS, "sum"),
        "total_activity": (COL_TOTAL, "sum"),
        "net_ticket_balance": (COL_NET_BALANCE, "sum"),
        "intervals": (COL_TOTAL, "count"),
    }
    if COL_IS_BATCH_SYNC in df.columns:
        agg_spec["has_batch_sync"] = (COL_IS_BATCH_SYNC, "any")

    daily = (
        df.assign(date=_get_interval_start(df).dt.date)
        .groupby("date", observed=True)
        .agg(**agg_spec)
        .reset_index()
    )
    if "has_batch_sync" not in daily.columns:
        daily["has_batch_sync"] = False
    daily["day_of_week"] = pd.to_datetime(daily["date"]).dt.day_name()
    return (
        daily.sort_values(COL_TOTAL, ascending=False)
        .head(n)[
            [
                "date",
                "day_of_week",
                "sales_count",
                "redemption_count",
                "total_activity",
                "net_ticket_balance",
                "intervals",
                "has_batch_sync",
            ]
        ]
        .reset_index(drop=True)
    )
