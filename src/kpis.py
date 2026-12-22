"""KPI calculation, threshold alerts, and plain-language insight generation."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_IS_HIGH_LOAD,
    COL_IS_IDLE,
    COL_IS_STRAIN,
    COL_IS_SUSTAINED_IDLE,
    COL_LOAD_INDEX,
    COL_PRESSURE_RATIO,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    KPI_METADATA,
)


def calculate_kpis(df: pd.DataFrame, proxy_benchmark: float) -> dict[str, Any]:
    """Calculate the five core proxy KPIs plus supporting summary totals.

    All KPIs operate on 15-minute intervals so denominators and strain durations remain exact.
    """
    bench = max(float(proxy_benchmark), 1.0)
    if df.empty:
        return {
            "row_count": 0,
            "total_activity_sum": 0,
            "sales_sum": 0,
            "redemptions_sum": 0,
            "mean_total_activity": None,
            "median_total_activity": None,
            "max_total_activity": None,
            "mean_pressure_ratio": None,
            "proxy_benchmark": bench,
            "capacity_utilization_proxy": None,
            "congestion_pressure_index": None,
            "idle_capacity_pct": None,
            "sustained_idle_pct": None,
            "peak_strain_hours": None,
            "peak_strain_intervals": 0,
            "high_load_pct": None,
            "operational_variability_cv": None,
            "iqr_activity": None,
            "anomaly_p995_count": 0,
            "batch_sync_count": 0,
            "metadata": KPI_METADATA,
        }

    total = df[COL_TOTAL].to_numpy(dtype=float)
    mean_total = float(np.mean(total))
    std_total = float(np.std(total, ddof=1)) if len(total) > 1 else 0.0
    cv = (std_total / mean_total) if mean_total > 0 else 0.0

    q75 = float(np.percentile(total, 75))
    q25 = float(np.percentile(total, 25))

    strain_count = int(df[COL_IS_STRAIN].sum())
    high_load_pct = float(df[COL_IS_HIGH_LOAD].mean() * 100.0)
    idle_pct = float(df[COL_IS_IDLE].mean() * 100.0)
    sustained_idle_pct = float(df[COL_IS_SUSTAINED_IDLE].mean() * 100.0)

    return {
        "row_count": int(len(df)),
        "total_activity_sum": int(df[COL_TOTAL].sum()),
        "sales_sum": int(df[COL_SALES].sum()),
        "redemptions_sum": int(df[COL_REDEMPTIONS].sum()),
        "mean_total_activity": round(mean_total, 2),
        "median_total_activity": round(float(np.median(total)), 2),
        "max_total_activity": int(np.max(total)),
        "mean_pressure_ratio": round(float(df[COL_PRESSURE_RATIO].mean()), 3),
        "proxy_benchmark": round(bench, 2),
        "capacity_utilization_proxy": round((mean_total / bench) * 100.0, 2),
        "congestion_pressure_index": round(float(df[COL_LOAD_INDEX].mean()), 2),
        "idle_capacity_pct": round(idle_pct, 2),
        "sustained_idle_pct": round(sustained_idle_pct, 2),
        "peak_strain_hours": round(strain_count * 0.25, 2),
        "peak_strain_intervals": strain_count,
        "high_load_pct": round(high_load_pct, 2),
        "operational_variability_cv": round(cv, 3),
        "iqr_activity": round(q75 - q25, 2),
        "anomaly_p995_count": int(df[COL_IS_ANOMALY_P995].sum()) if COL_IS_ANOMALY_P995 in df else 0,
        "batch_sync_count": int(df[COL_IS_BATCH_SYNC].sum()) if COL_IS_BATCH_SYNC in df else 0,
        "metadata": KPI_METADATA,
    }


def generate_alerts(kpis: dict[str, Any]) -> list[dict[str, str]]:
    """Generate rule-based threshold alerts without claiming safety or over-capacity risk."""
    if kpis["row_count"] == 0:
        return [
            {
                "level": "info",
                "title": "No data in current selection",
                "message": "Adjust the date range, season, or day-type filters to view metrics.",
            }
        ]

    alerts: list[dict[str, str]] = []

    if (kpis["high_load_pct"] or 0) >= 10.0:
        alerts.append(
            {
                "level": "warning",
                "title": "Elevated High-Load Share",
                "message": (
                    f"{kpis['high_load_pct']:.1f}% of selected 15-min intervals met or exceeded "
                    "the high-load threshold. Treat this as a ticket-activity signal for further "
                    "review with actual vessel/boarding logs."
                ),
            }
        )

    if (kpis["peak_strain_hours"] or 0) >= 50.0:
        alerts.append(
            {
                "level": "warning",
                "title": "Extended Cumulative Peak Strain",
                "message": (
                    f"{kpis['peak_strain_hours']:.1f} cumulative hours "
                    f"({kpis['peak_strain_intervals']} intervals) crossed the peak-strain proxy threshold."
                ),
            }
        )

    if (kpis["sustained_idle_pct"] or 0) >= 20.0:
        alerts.append(
            {
                "level": "info",
                "title": "Substantial Sustained Low-Activity Periods",
                "message": (
                    f"{kpis['sustained_idle_pct']:.1f}% of intervals belong to sustained low-activity "
                    "runs (≥1 hour below the idle threshold). These windows may warrant schedule review "
                    "once staffing and vessel data are available."
                ),
            }
        )

    if kpis["batch_sync_count"] > 0:
        alerts.append(
            {
                "level": "info",
                "title": "Possible Batch-Sync / Event Spikes Flagged",
                "message": (
                    f"{kpis['batch_sync_count']} intervals are flagged as extreme spikes with nearly "
                    "equal Sales and Redemption counts (retained in data, never deleted)."
                ),
            }
        )

    if (kpis["operational_variability_cv"] or 0) >= 1.5:
        alerts.append(
            {
                "level": "info",
                "title": "High Operational Variability",
                "message": (
                    f"CV = {kpis['operational_variability_cv']:.2f} (std/mean). "
                    "Activity swings sharply across seasons, days, and hours."
                ),
            }
        )

    if not alerts:
        alerts.append(
            {
                "level": "success",
                "title": "No Threshold Alerts Triggered",
                "message": "Current filtered selection sits within configured proxy thresholds.",
            }
        )

    return alerts


def generate_insights(df: pd.DataFrame, kpis: dict[str, Any]) -> list[str]:
    """Generate short, plain-language insights strictly grounded in filtered data."""
    if df.empty or kpis["row_count"] == 0:
        return ["No records match the current filter selection."]

    insights: list[str] = []

    # 1. Peak hour
    by_hour = df.groupby("hour", observed=True)[COL_TOTAL].mean()
    if not by_hour.empty:
        peak_h = int(by_hour.idxmax())
        low_h = int(by_hour.idxmin())
        insights.append(
            f"Average 15-min ticket activity peaks around **{peak_h:02d}:00** "
            f"({by_hour.loc[peak_h]:.1f} tickets/slot) and is lowest around **{low_h:02d}:00** "
            f"({by_hour.loc[low_h]:.1f} tickets/slot)."
        )

    # 2. Weekday vs weekend
    by_dt = df.groupby("day_type", observed=True)[COL_TOTAL].mean()
    if "Weekend" in by_dt.index and "Weekday" in by_dt.index and by_dt.loc["Weekday"] > 0:
        ratio = by_dt.loc["Weekend"] / by_dt.loc["Weekday"]
        direction = "higher" if ratio >= 1 else "lower"
        insights.append(
            f"Weekend intervals average **{by_dt.loc['Weekend']:.1f}** tickets/slot vs "
            f"**{by_dt.loc['Weekday']:.1f}** on weekdays (**{ratio:.2f}×**, {direction})."
        )

    # 3. Top season
    by_season = df.groupby("season", observed=True)[COL_TOTAL].mean()
    if len(by_season) >= 2:
        top_s = str(by_season.idxmax())
        bot_s = str(by_season.idxmin())
        if by_season.loc[bot_s] > 0:
            s_ratio = by_season.loc[top_s] / by_season.loc[bot_s]
            insights.append(
                f"**{top_s}** has the highest average interval activity "
                f"({by_season.loc[top_s]:.1f}), **{s_ratio:.1f}×** higher than **{bot_s}** "
                f"({by_season.loc[bot_s]:.1f})."
            )

    # 4. Peak timestamp
    peak_idx = df[COL_TOTAL].idxmax()
    peak_row = df.loc[peak_idx]
    insights.append(
        f"The single highest interval in this view occurred on "
        f"**{pd.Timestamp(peak_row[COL_TIMESTAMP]).strftime('%Y-%m-%d %H:%M')}** "
        f"with **{int(peak_row[COL_TOTAL]):,}** total tickets "
        f"({int(peak_row[COL_SALES]):,} sales, {int(peak_row[COL_REDEMPTIONS]):,} redemptions)."
    )

    # 5. Proxy reminder
    insights.append(
        "All utilization values are **activity proxies**, not vessel occupancy, "
        "because route, vessel capacity, and staffing fields are absent from the source CSV."
    )

    return insights
