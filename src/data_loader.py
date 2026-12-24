"""Data loading, validation, missingness decomposition, and anomaly flagging."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    BATCH_SYNC_MAX_REL_DIFF,
    BATCH_SYNC_MIN_TOTAL,
    COL_INTERVAL_START,
    COL_IS_ANOMALY_IQR,
    COL_IS_ANOMALY_MODZ,
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_IS_MISSING_SLOT,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    DATA_PATH,
    DAYTIME_START_HOUR,
    EXPECTED_COLUMNS,
    FALLBACK_DATA_PATH,
    PARTIAL_YEARS,
)


def resolve_data_path(path: str | Path | None = None) -> Path:
    """Resolve the CSV path, falling back to the original root CSV if needed."""
    if path is not None:
        return Path(path)
    if DATA_PATH.exists():
        return DATA_PATH
    if FALLBACK_DATA_PATH.exists():
        return FALLBACK_DATA_PATH
    raise FileNotFoundError(
        f"Dataset not found at {DATA_PATH} or {FALLBACK_DATA_PATH}. "
        "Place Toronto_Island_Ferry_Tickets.csv inside data/."
    )


def compute_missingness_breakdown(
    observed_timestamps: pd.Series,
    ts_min: pd.Timestamp | None = None,
    ts_max: pd.Timestamp | None = None,
    timestamps_are_interval_end: bool = True,
) -> dict[str, Any]:
    """Decompose missing 15-min slots into daytime (06:00-23:59) vs overnight (00:00-05:59).

    Classifies hours using `interval_start = timestamp - 15 min` when source timestamps
    represent interval END (matching `src/features.py` calendar features).
    """
    ts = pd.to_datetime(observed_timestamps, format="mixed", errors="coerce").dropna()
    if ts.empty:
        return {
            "expected_total": 0,
            "observed_total": 0,
            "missing_total": 0,
            "missing_total_pct": 0.0,
            "daytime_expected": 0,
            "daytime_observed": 0,
            "daytime_missing": 0,
            "daytime_missing_pct": 0.0,
            "overnight_expected": 0,
            "overnight_observed": 0,
            "overnight_missing": 0,
            "overnight_missing_pct": 0.0,
            "overnight_share_of_missing_pct": 0.0,
            "daytime_share_of_missing_pct": 0.0,
        }

    if timestamps_are_interval_end:
        offset = pd.Timedelta(minutes=15)
        ts_eval = ts - offset
        start = (ts.min() if ts_min is None else pd.Timestamp(ts_min)) - offset
        end = (ts.max() if ts_max is None else pd.Timestamp(ts_max)) - offset
    else:
        ts_eval = ts
        start = ts.min() if ts_min is None else pd.Timestamp(ts_min)
        end = ts.max() if ts_max is None else pd.Timestamp(ts_max)

    full_range = pd.date_range(start=start, end=end, freq="15min")

    obs_unique = pd.DatetimeIndex(ts_eval.unique())
    missing_idx = full_range.difference(obs_unique)

    day_exp = int((full_range.hour >= DAYTIME_START_HOUR).sum())
    night_exp = int((full_range.hour < DAYTIME_START_HOUR).sum())
    day_obs = int((obs_unique.hour >= DAYTIME_START_HOUR).sum())
    night_obs = int((obs_unique.hour < DAYTIME_START_HOUR).sum())
    day_miss = int((missing_idx.hour >= DAYTIME_START_HOUR).sum())
    night_miss = int((missing_idx.hour < DAYTIME_START_HOUR).sum())

    total_exp = len(full_range)
    total_obs = len(obs_unique)
    total_miss = len(missing_idx)

    return {
        "expected_total": total_exp,
        "observed_total": total_obs,
        "missing_total": total_miss,
        "missing_total_pct": round(total_miss / total_exp * 100.0, 2) if total_exp else 0.0,
        "daytime_expected": day_exp,
        "daytime_observed": day_obs,
        "daytime_missing": day_miss,
        "daytime_missing_pct": round(day_miss / day_exp * 100.0, 2) if day_exp else 0.0,
        "overnight_expected": night_exp,
        "overnight_observed": night_obs,
        "overnight_missing": night_miss,
        "overnight_missing_pct": round(night_miss / night_exp * 100.0, 2) if night_exp else 0.0,
        "overnight_share_of_missing_pct": (
            round(night_miss / total_miss * 100.0, 2) if total_miss else 0.0
        ),
        "daytime_share_of_missing_pct": (
            round(day_miss / total_miss * 100.0, 2) if total_miss else 0.0
        ),
    }


def compute_year_completeness(df: pd.DataFrame) -> pd.DataFrame:
    """Compute observed vs expected full-calendar 15-min slots for each year.

    Uses `interval_start` (timestamp - 15 min) and deduplicates timestamps before counting
    both total and daytime observed slots so duplicate rows never skew daytime coverage.
    """
    if df.empty:
        return pd.DataFrame(
            columns=[
                "year",
                "observed_slots",
                "expected_slots",
                "coverage_pct",
                "daytime_coverage_pct",
                "is_partial_year",
                "note",
            ]
        )

    obs_mask = ~df[COL_IS_MISSING_SLOT] if COL_IS_MISSING_SLOT in df.columns else pd.Series(True, index=df.index)
    if COL_INTERVAL_START in df.columns:
        ts_start = pd.to_datetime(df.loc[obs_mask, COL_INTERVAL_START], format="mixed", errors="coerce").dropna()
    else:
        ts_start = (
            pd.to_datetime(df.loc[obs_mask, COL_TIMESTAMP], format="mixed", errors="coerce").dropna()
            - pd.Timedelta(minutes=15)
        )
    if ts_start.empty:
        return pd.DataFrame(
            columns=[
                "year",
                "observed_slots",
                "expected_slots",
                "coverage_pct",
                "daytime_coverage_pct",
                "is_partial_year",
                "note",
            ]
        )

    obs = pd.DataFrame({"_ts_start": ts_start})
    obs["year"] = obs["_ts_start"].dt.year
    rows = []
    for year, group in obs.groupby("year"):
        y = int(year)
        full_yr = pd.date_range(f"{y}-01-01 00:00:00", f"{y}-12-31 23:45:00", freq="15min")
        exp_total = len(full_yr)
        obs_unique = pd.DatetimeIndex(group["_ts_start"].unique())
        obs_total = len(obs_unique)
        exp_day = int((full_yr.hour >= DAYTIME_START_HOUR).sum())
        obs_day = int((obs_unique.hour >= DAYTIME_START_HOUR).sum())
        is_partial = y in PARTIAL_YEARS
        rows.append(
            {
                "year": y,
                "observed_slots": obs_total,
                "expected_slots": exp_total,
                "coverage_pct": round(obs_total / exp_total * 100.0, 2),
                "daytime_coverage_pct": round(obs_day / exp_day * 100.0, 2),
                "is_partial_year": is_partial,
                "note": PARTIAL_YEARS.get(y, "Full calendar year"),
            }
        )
    return pd.DataFrame(rows).sort_values("year").reset_index(drop=True)


def load_and_validate_data(
    path: str | Path | None = None,
    fill_missing_zeros: bool = False,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load, sort chronologically, validate schema, and flag anomalies without deleting rows.

    Uses compact numeric dtypes (int32/float32) to stay lightweight on 8 GB RAM machines.
    """
    csv_path = resolve_data_path(path)
    raw = pd.read_csv(csv_path)

    missing_cols = [c for c in EXPECTED_COLUMNS if c not in raw.columns]
    if missing_cols:
        raise ValueError(f"Missing expected columns: {missing_cols}")

    raw_row_count = len(raw)
    null_counts = {col: int(raw[col].isna().sum()) for col in EXPECTED_COLUMNS}

    parsed_ts = pd.to_datetime(raw["Timestamp"], format="mixed", errors="coerce")
    unparseable_ts = int(parsed_ts.isna().sum())
    dup_ts = int(parsed_ts.dropna().duplicated().sum())
    dup_rows = int(raw.duplicated().sum())

    red_num = pd.to_numeric(raw["Redemption Count"], errors="coerce")
    sales_num = pd.to_numeric(raw["Sales Count"], errors="coerce")
    red_finite = np.isfinite(red_num.to_numpy(dtype="float64", na_value=np.nan))
    sales_finite = np.isfinite(sales_num.to_numpy(dtype="float64", na_value=np.nan))
    invalid_redemptions = int((~red_finite).sum())
    invalid_sales = int((~sales_finite).sum())

    valid_mask = (
        parsed_ts.notna()
        & pd.Series(red_finite, index=raw.index)
        & pd.Series(sales_finite, index=raw.index)
    )
    invalid_rows_excluded = int((~valid_mask).sum())

    df = pd.DataFrame(
        {
            "source_id": pd.to_numeric(raw.loc[valid_mask, "_id"], errors="coerce").astype("Int32"),
            COL_TIMESTAMP: parsed_ts.loc[valid_mask],
            COL_REDEMPTIONS: red_num.loc[valid_mask].round().astype("int32"),
            COL_SALES: sales_num.loc[valid_mask].round().astype("int32"),
        }
    )

    neg_redemptions = int((df[COL_REDEMPTIONS] < 0).sum())
    neg_sales = int((df[COL_SALES] < 0).sum())

    # Sort chronologically (raw file is newest first)
    df = df.sort_values(COL_TIMESTAMP, ascending=True).reset_index(drop=True)
    df[COL_IS_MISSING_SLOT] = False

    if df.empty:
        df[COL_TOTAL] = pd.Series(dtype="int32")
        df[COL_IS_ANOMALY_IQR] = pd.Series(dtype="bool")
        df[COL_IS_ANOMALY_MODZ] = pd.Series(dtype="bool")
        df[COL_IS_ANOMALY_P995] = pd.Series(dtype="bool")
        df[COL_IS_BATCH_SYNC] = pd.Series(dtype="bool")
        missingness = compute_missingness_breakdown(pd.Series(dtype="datetime64[ns]"))
        empty_report: dict[str, Any] = {
            "source_file": str(csv_path),
            "raw_row_count": raw_row_count,
            "loaded_row_count": 0,
            "invalid_rows_excluded": invalid_rows_excluded,
            "invalid_redemptions": invalid_redemptions,
            "invalid_sales": invalid_sales,
            "fill_missing_zeros": fill_missing_zeros,
            "null_counts": null_counts,
            "unparseable_timestamps": unparseable_ts,
            "duplicate_timestamps": dup_ts,
            "duplicate_rows": dup_rows,
            "negative_redemptions": 0,
            "negative_sales": 0,
            "zero_redemption_rows": 0,
            "zero_sales_rows": 0,
            "both_zero_rows_observed": 0,
            "min_timestamp": None,
            "max_timestamp": None,
            "expected_15min_slots": 0,
            "observed_15min_slots": 0,
            "missing_15min_slots": 0,
            "missing_15min_pct": 0.0,
            "missingness_breakdown": missingness,
            "gap_event_count": 0,
            "max_gap_hours": 0.0,
            "iqr_q1": None,
            "iqr_q3": None,
            "iqr_upper_fence": None,
            "p995_threshold": None,
            "observed_median": None,
            "observed_mad": None,
            "anomaly_iqr_count": 0,
            "anomaly_modz_count": 0,
            "anomaly_p995_count": 0,
            "suspected_batch_sync_count": 0,
            "batch_sync_in_p995_count": 0,
            "batch_sync_ticket_sum": 0,
            "sum_total_activity": 0,
            "sum_sales": 0,
            "sum_redemptions": 0,
            "sum_net_balance": 0,
        }
        return df, empty_report

    ts_min = df[COL_TIMESTAMP].min()
    ts_max = df[COL_TIMESTAMP].max()
    missingness = compute_missingness_breakdown(
        df[COL_TIMESTAMP],
        ts_min=ts_min,
        ts_max=ts_max,
        timestamps_are_interval_end=True,
    )

    # Gap distribution from consecutive observed timestamps
    diffs = df[COL_TIMESTAMP].diff().dropna()
    gap_gt_15 = diffs[diffs > pd.Timedelta(minutes=15)]
    max_gap_hours = float(diffs.max().total_seconds() / 3600.0) if len(diffs) else 0.0
    n_gap_events = len(gap_gt_15)

    both_zero_raw = int(((df[COL_REDEMPTIONS] == 0) & (df[COL_SALES] == 0)).sum())
    zero_redemptions = int((df[COL_REDEMPTIONS] == 0).sum())
    zero_sales = int((df[COL_SALES] == 0).sum())

    if fill_missing_zeros and missingness["missing_total"] > 0:
        full_range = pd.date_range(start=ts_min, end=ts_max, freq="15min")
        obs_unique = pd.DatetimeIndex(df[COL_TIMESTAMP].unique())
        missing_ts = full_range.difference(obs_unique)
        filler = pd.DataFrame(
            {
                "source_id": pd.Series(pd.NA, index=range(len(missing_ts)), dtype="Int32"),
                COL_TIMESTAMP: missing_ts,
                COL_REDEMPTIONS: np.zeros(len(missing_ts), dtype="int32"),
                COL_SALES: np.zeros(len(missing_ts), dtype="int32"),
                COL_IS_MISSING_SLOT: True,
            }
        )
        df = (
            pd.concat([df, filler], ignore_index=True)
            .sort_values(COL_TIMESTAMP, ascending=True)
            .reset_index(drop=True)
        )

    df[COL_TOTAL] = (df[COL_REDEMPTIONS].astype("int64") + df[COL_SALES].astype("int64")).astype(
        "int32"
    )

    # Flag anomalies on observed rows only (never delete records)
    obs_mask = ~df[COL_IS_MISSING_SLOT]
    obs_total = df.loc[obs_mask, COL_TOTAL]

    q1 = float(obs_total.quantile(0.25))
    q3 = float(obs_total.quantile(0.75))
    iqr = q3 - q1
    iqr_upper = q3 + 1.5 * iqr

    median = float(obs_total.median())
    mad = float(np.median(np.abs(obs_total - median)))
    p995 = float(obs_total.quantile(0.995))

    df[COL_IS_ANOMALY_IQR] = obs_mask & (df[COL_TOTAL] > iqr_upper)
    if mad > 0:
        mod_z = 0.6745 * (df[COL_TOTAL] - median) / mad
        df[COL_IS_ANOMALY_MODZ] = obs_mask & (mod_z > 3.5)
    else:
        df[COL_IS_ANOMALY_MODZ] = False
    df[COL_IS_ANOMALY_P995] = obs_mask & (df[COL_TOTAL] > p995)

    total_f = df[COL_TOTAL].to_numpy(dtype="float64")
    diff_abs = np.abs(
        df[COL_SALES].to_numpy(dtype="float64") - df[COL_REDEMPTIONS].to_numpy(dtype="float64")
    )
    rel_diff = np.divide(diff_abs, total_f, out=np.ones_like(total_f), where=total_f > 0)
    df[COL_IS_BATCH_SYNC] = (
        obs_mask & (df[COL_TOTAL] >= BATCH_SYNC_MIN_TOTAL) & (rel_diff <= BATCH_SYNC_MAX_REL_DIFF)
    )

    bs_in_p995 = int((df[COL_IS_BATCH_SYNC] & df[COL_IS_ANOMALY_P995]).sum())
    bs_total_tickets = int(df.loc[df[COL_IS_BATCH_SYNC], COL_TOTAL].sum())

    quality_report: dict[str, Any] = {
        "source_file": str(csv_path),
        "raw_row_count": raw_row_count,
        "loaded_row_count": len(df),
        "invalid_rows_excluded": invalid_rows_excluded,
        "invalid_redemptions": invalid_redemptions,
        "invalid_sales": invalid_sales,
        "fill_missing_zeros": fill_missing_zeros,
        "null_counts": null_counts,
        "unparseable_timestamps": unparseable_ts,
        "duplicate_timestamps": dup_ts,
        "duplicate_rows": dup_rows,
        "negative_redemptions": neg_redemptions,
        "negative_sales": neg_sales,
        "zero_redemption_rows": zero_redemptions,
        "zero_sales_rows": zero_sales,
        "both_zero_rows_observed": both_zero_raw,
        "min_timestamp": str(ts_min),
        "max_timestamp": str(ts_max),
        "expected_15min_slots": missingness["expected_total"],
        "observed_15min_slots": missingness["observed_total"],
        "missing_15min_slots": missingness["missing_total"],
        "missing_15min_pct": missingness["missing_total_pct"],
        "missingness_breakdown": missingness,
        "gap_event_count": n_gap_events,
        "max_gap_hours": round(max_gap_hours, 2),
        "iqr_q1": round(q1, 2),
        "iqr_q3": round(q3, 2),
        "iqr_upper_fence": round(iqr_upper, 2),
        "p995_threshold": round(p995, 2),
        "observed_median": round(median, 2),
        "observed_mad": round(mad, 2),
        "anomaly_iqr_count": int(df[COL_IS_ANOMALY_IQR].sum()),
        "anomaly_modz_count": int(df[COL_IS_ANOMALY_MODZ].sum()),
        "anomaly_p995_count": int(df[COL_IS_ANOMALY_P995].sum()),
        "suspected_batch_sync_count": int(df[COL_IS_BATCH_SYNC].sum()),
        "batch_sync_in_p995_count": bs_in_p995,
        "batch_sync_ticket_sum": bs_total_tickets,
        "sum_total_activity": int(df[COL_TOTAL].sum()),
        "sum_sales": int(df[COL_SALES].sum()),
        "sum_redemptions": int(df[COL_REDEMPTIONS].sum()),
        "sum_net_balance": int(df[COL_SALES].sum()) - int(df[COL_REDEMPTIONS].sum()),
    }

    return df, quality_report


def summarize_missing_gaps(df: pd.DataFrame) -> pd.DataFrame:
    """Return a summary table of missing 15-minute slot gaps from observed rows."""
    obs = df.loc[~df[COL_IS_MISSING_SLOT], [COL_TIMESTAMP]].sort_values(COL_TIMESTAMP)
    if len(obs) < 2:
        return pd.DataFrame(columns=["gap_start", "gap_end", "duration_hours", "missing_slots"])

    next_ts = obs[COL_TIMESTAMP].shift(-1)
    diff = next_ts - obs[COL_TIMESTAMP]
    mask = diff > pd.Timedelta(minutes=15)
    gaps = pd.DataFrame(
        {
            "gap_start": obs.loc[mask, COL_TIMESTAMP].to_numpy(),
            "gap_end": next_ts.loc[mask].to_numpy(),
            "duration_hours": (diff.loc[mask].dt.total_seconds() / 3600.0).round(2).to_numpy(),
            "missing_slots": (
                (diff.loc[mask].dt.total_seconds() / 900.0).round().astype(int) - 1
            ).to_numpy(),
        }
    )
    return gaps.sort_values("missing_slots", ascending=False).reset_index(drop=True)
