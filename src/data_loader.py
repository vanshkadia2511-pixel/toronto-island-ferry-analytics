"""Data loading, validation, missing-slot analysis, and anomaly flagging."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    BATCH_SYNC_MAX_REL_DIFF,
    BATCH_SYNC_MIN_TOTAL,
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
    EXPECTED_COLUMNS,
    FALLBACK_DATA_PATH,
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


def load_and_validate_data(
    path: str | Path | None = None,
    fill_missing_zeros: bool = False,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load, sort chronologically, validate schema, and flag anomalies without deleting rows.

    Returns:
        df: Chronologically sorted DataFrame with standardized columns and anomaly flags.
        quality_report: Dictionary with raw & missing-slot data-quality metrics.
    """
    csv_path = resolve_data_path(path)
    raw = pd.read_csv(csv_path)

    missing_cols = [c for c in EXPECTED_COLUMNS if c not in raw.columns]
    if missing_cols:
        raise ValueError(f"Missing expected columns: {missing_cols}")

    raw_row_count = len(raw)
    null_counts = {col: int(raw[col].isna().sum()) for col in EXPECTED_COLUMNS}

    parsed_ts = pd.to_datetime(raw["Timestamp"], errors="coerce")
    unparseable_ts = int(parsed_ts.isna().sum())
    dup_ts = int(parsed_ts.dropna().duplicated().sum())
    dup_rows = int(raw.duplicated().sum())

    df = pd.DataFrame(
        {
            "source_id": raw["_id"].to_numpy(),
            COL_TIMESTAMP: parsed_ts,
            COL_REDEMPTIONS: pd.to_numeric(raw["Redemption Count"], errors="coerce"),
            COL_SALES: pd.to_numeric(raw["Sales Count"], errors="coerce"),
        }
    )

    neg_redemptions = int((df[COL_REDEMPTIONS] < 0).sum())
    neg_sales = int((df[COL_SALES] < 0).sum())

    # Sort chronologically (raw file is newest first)
    df = df.sort_values(COL_TIMESTAMP, ascending=True).reset_index(drop=True)
    df[COL_IS_MISSING_SLOT] = False

    # Missing 15-minute slot inventory (calculated against full timeline)
    ts_min = df[COL_TIMESTAMP].min()
    ts_max = df[COL_TIMESTAMP].max()
    full_range = pd.date_range(start=ts_min, end=ts_max, freq="15min")
    expected_slots = len(full_range)
    observed_slots = int(df[COL_TIMESTAMP].nunique())
    missing_slots = expected_slots - observed_slots
    missing_pct = (missing_slots / expected_slots * 100.0) if expected_slots > 0 else 0.0

    # Gap distribution from consecutive timestamps
    diffs = df[COL_TIMESTAMP].diff().dropna()
    gap_gt_15 = diffs[diffs > pd.Timedelta(minutes=15)]
    max_gap_hours = float(diffs.max().total_seconds() / 3600.0) if len(diffs) else 0.0
    n_gap_events = int(len(gap_gt_15))

    both_zero_raw = int(((df[COL_REDEMPTIONS] == 0) & (df[COL_SALES] == 0)).sum())
    zero_redemptions = int((df[COL_REDEMPTIONS] == 0).sum())
    zero_sales = int((df[COL_SALES] == 0).sum())

    if fill_missing_zeros and missing_slots > 0:
        existing_ts = set(df[COL_TIMESTAMP])
        missing_ts = full_range[~full_range.isin(existing_ts)]
        filler = pd.DataFrame(
            {
                "source_id": np.nan,
                COL_TIMESTAMP: missing_ts,
                COL_REDEMPTIONS: 0.0,
                COL_SALES: 0.0,
                COL_IS_MISSING_SLOT: True,
            }
        )
        df = (
            pd.concat([df, filler], ignore_index=True)
            .sort_values(COL_TIMESTAMP, ascending=True)
            .reset_index(drop=True)
        )

    # Total activity computed here to attach non-destructive anomaly flags
    df[COL_TOTAL] = df[COL_REDEMPTIONS] + df[COL_SALES]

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

    rel_diff = np.where(
        df[COL_TOTAL] > 0,
        np.abs(df[COL_SALES] - df[COL_REDEMPTIONS]) / df[COL_TOTAL],
        1.0,
    )
    df[COL_IS_BATCH_SYNC] = (
        obs_mask
        & (df[COL_TOTAL] >= BATCH_SYNC_MIN_TOTAL)
        & (rel_diff <= BATCH_SYNC_MAX_REL_DIFF)
    )

    quality_report: dict[str, Any] = {
        "source_file": str(csv_path),
        "raw_row_count": raw_row_count,
        "loaded_row_count": int(len(df)),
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
        "expected_15min_slots": expected_slots,
        "observed_15min_slots": observed_slots,
        "missing_15min_slots": missing_slots,
        "missing_15min_pct": round(missing_pct, 2),
        "gap_event_count": n_gap_events,
        "max_gap_hours": round(max_gap_hours, 2),
        "iqr_upper_fence": round(iqr_upper, 2),
        "p995_threshold": round(p995, 2),
        "observed_median": round(median, 2),
        "observed_mad": round(mad, 2),
        "anomaly_iqr_count": int(df[COL_IS_ANOMALY_IQR].sum()),
        "anomaly_modz_count": int(df[COL_IS_ANOMALY_MODZ].sum()),
        "anomaly_p995_count": int(df[COL_IS_ANOMALY_P995].sum()),
        "suspected_batch_sync_count": int(df[COL_IS_BATCH_SYNC].sum()),
        "sum_total_activity": int(df[COL_TOTAL].sum()),
        "sum_sales": int(df[COL_SALES].sum()),
        "sum_redemptions": int(df[COL_REDEMPTIONS].sum()),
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
