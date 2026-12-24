"""KPI calculation, spike sensitivity, threshold alerts, and grounded insights."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    COL_ACTIVITY_INDEX,
    COL_IS_ANOMALY_IQR,
    COL_IS_ANOMALY_MODZ,
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_IS_DAYTIME,
    COL_IS_HIGH_LOAD,
    COL_IS_LOW_ACTIVITY,
    COL_IS_STRAIN,
    COL_IS_SUSTAINED_LOW,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    KPI_METADATA,
)


def _rank_corr(a: pd.Series, b: pd.Series) -> float | None:
    """Compute Spearman rank correlation in pure Pandas (no scipy dependency)."""
    if len(a) < 2 or a.nunique() < 2 or b.nunique() < 2:
        return None
    val = a.rank(method="average").corr(b.rank(method="average"))
    return round(float(val), 4) if pd.notna(val) else None


def _pearson_corr(a: pd.Series, b: pd.Series) -> float | None:
    if len(a) < 2 or a.nunique() < 2 or b.nunique() < 2:
        return None
    val = a.corr(b)
    return round(float(val), 4) if pd.notna(val) else None


def _count_contiguous_runs(ts: pd.Series, flag: pd.Series, min_slots: int = 2) -> int:
    """Count distinct contiguous 15-min runs where `flag` is True and length >= min_slots."""
    if ts.empty or not bool(flag.any()):
        return 0
    order = ts.argsort()
    t_sorted = ts.iloc[order].reset_index(drop=True)
    f_sorted = flag.iloc[order].reset_index(drop=True).astype(bool)
    is_consec = t_sorted.diff().eq(pd.Timedelta(minutes=15)).fillna(False)
    run_id = ((~f_sorted) | (~is_consec)).cumsum()
    run_lengths = f_sorted.groupby(run_id).sum()
    return int((run_lengths >= min_slots).sum())


def compute_spike_sensitivity(df: pd.DataFrame, percentile: float = 99.0) -> dict[str, Any]:
    """Compare mean, std, CV, P99, and max with vs. without suspected batch-sync spikes."""
    if df.empty:
        return {}

    def _stats(sub: pd.DataFrame) -> dict[str, Any]:
        arr = sub[COL_TOTAL].to_numpy(dtype="float64")
        if len(arr) == 0:
            return {"count": 0, "mean": None, "std": None, "cv": None, "p99": None, "max": None}
        mean = float(np.mean(arr))
        std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
        return {
            "count": len(arr),
            "mean": round(mean, 2),
            "std": round(std, 2),
            "cv": round(std / mean, 3) if mean > 0 else 0.0,
            "p99": round(float(np.percentile(arr, percentile)), 2),
            "max": int(np.max(arr)),
        }

    with_spikes = _stats(df)
    if COL_IS_BATCH_SYNC in df.columns:
        without_df = df.loc[~df[COL_IS_BATCH_SYNC]]
    else:
        without_df = df
    without_spikes = _stats(without_df)
    return {
        "with_all_observed": with_spikes,
        "excluding_batch_sync": without_spikes,
        "removed_spike_count": int(len(df) - len(without_df)),
        "cv_delta": (
            round(with_spikes["cv"] - without_spikes["cv"], 3)
            if with_spikes["cv"] is not None and without_spikes["cv"] is not None
            else None
        ),
        "std_delta": (
            round(with_spikes["std"] - without_spikes["std"], 2)
            if with_spikes["std"] is not None and without_spikes["std"] is not None
            else None
        ),
    }


def calculate_kpis(df: pd.DataFrame, proxy_benchmark: float) -> dict[str, Any]:
    """Calculate Phase 1 corrected proxy KPIs on 15-minute intervals."""
    bench = max(float(proxy_benchmark), 1.0)
    if df.empty:
        return {
            "row_count": 0,
            "total_activity_sum": 0,
            "sales_sum": 0,
            "redemptions_sum": 0,
            "net_ticket_balance_sum": 0,
            "redemption_share_pct": None,
            "mean_total_activity": None,
            "median_total_activity": None,
            "p90_total_activity": None,
            "max_total_activity": None,
            "proxy_benchmark": round(bench, 2),
            "activity_intensity_index": None,
            "activity_intensity_median": None,
            "activity_intensity_p90": None,
            "pct_above_benchmark": None,
            "low_activity_pct": None,
            "sustained_low_activity_pct": None,
            "daytime_low_activity_pct": None,
            "overnight_low_activity_pct": None,
            "peak_strain_hours": None,
            "peak_strain_intervals": 0,
            "peak_strain_excl_sync_hours": None,
            "peak_strain_runs_ge_30m": 0,
            "high_load_pct": None,
            "operational_variability_cv": None,
            "operational_variability_cv_excl_spikes": None,
            "std_activity": None,
            "iqr_activity": None,
            "qcd_activity": None,
            "pearson_sales_redemptions": None,
            "spearman_sales_redemptions": None,
            "anomaly_iqr_count": 0,
            "anomaly_modz_count": 0,
            "anomaly_p995_count": 0,
            "batch_sync_count": 0,
            "batch_sync_in_p995_count": 0,
            "metadata": KPI_METADATA,
        }

    total = df[COL_TOTAL].to_numpy(dtype="float64")
    idx_arr = df[COL_ACTIVITY_INDEX].to_numpy(dtype="float64")
    mean_total = float(np.mean(total))
    std_total = float(np.std(total, ddof=1)) if len(total) > 1 else 0.0
    cv = (std_total / mean_total) if mean_total > 0 else 0.0

    q75 = float(np.percentile(total, 75))
    q25 = float(np.percentile(total, 25))
    qcd = ((q75 - q25) / (q75 + q25)) if (q75 + q25) > 0 else 0.0

    sales_sum = int(df[COL_SALES].sum())
    red_sum = int(df[COL_REDEMPTIONS].sum())
    comb_sum = sales_sum + red_sum
    red_share_pct = round(red_sum / comb_sum * 100.0, 2) if comb_sum > 0 else None

    strain_flag = df[COL_IS_STRAIN].astype(bool)
    strain_count = int(strain_flag.sum())
    if COL_IS_BATCH_SYNC in df.columns:
        non_sync_mask = ~df[COL_IS_BATCH_SYNC].astype(bool)
        strain_excl_sync = int((strain_flag & non_sync_mask).sum())
        non_sync_tot = df.loc[non_sync_mask, COL_TOTAL].to_numpy(dtype="float64")
        if len(non_sync_tot) > 1 and np.mean(non_sync_tot) > 0:
            cv_excl = float(np.std(non_sync_tot, ddof=1) / np.mean(non_sync_tot))
        else:
            cv_excl = 0.0
        bs_count = int(df[COL_IS_BATCH_SYNC].sum())
        bs_in_p995 = (
            int((df[COL_IS_BATCH_SYNC] & df[COL_IS_ANOMALY_P995]).sum())
            if COL_IS_ANOMALY_P995 in df.columns
            else 0
        )
    else:
        strain_excl_sync = strain_count
        cv_excl = cv
        bs_count = 0
        bs_in_p995 = 0

    runs_ge_30m = _count_contiguous_runs(df[COL_TIMESTAMP], strain_flag, min_slots=2)

    day_sub = df.loc[df[COL_IS_DAYTIME]] if COL_IS_DAYTIME in df.columns else df
    night_sub = df.loc[~df[COL_IS_DAYTIME]] if COL_IS_DAYTIME in df.columns else df.iloc[0:0]
    day_low_pct = (
        round(float(day_sub[COL_IS_LOW_ACTIVITY].mean() * 100.0), 2) if not day_sub.empty else None
    )
    night_low_pct = (
        round(float(night_sub[COL_IS_LOW_ACTIVITY].mean() * 100.0), 2)
        if not night_sub.empty
        else None
    )

    return {
        "row_count": len(df),
        "total_activity_sum": comb_sum,
        "sales_sum": sales_sum,
        "redemptions_sum": red_sum,
        "net_ticket_balance_sum": sales_sum - red_sum,
        "redemption_share_pct": red_share_pct,
        "mean_total_activity": round(mean_total, 2),
        "median_total_activity": round(float(np.median(total)), 2),
        "p90_total_activity": round(float(np.percentile(total, 90)), 2),
        "max_total_activity": int(np.max(total)),
        "proxy_benchmark": round(bench, 2),
        "activity_intensity_index": round(float(np.mean(idx_arr)), 2),
        "activity_intensity_median": round(float(np.median(idx_arr)), 2),
        "activity_intensity_p90": round(float(np.percentile(idx_arr, 90)), 2),
        "pct_above_benchmark": round(float((total > bench).mean() * 100.0), 2),
        "low_activity_pct": round(float(df[COL_IS_LOW_ACTIVITY].mean() * 100.0), 2),
        "sustained_low_activity_pct": round(float(df[COL_IS_SUSTAINED_LOW].mean() * 100.0), 2),
        "daytime_low_activity_pct": day_low_pct,
        "overnight_low_activity_pct": night_low_pct,
        "peak_strain_hours": round(strain_count * 0.25, 2),
        "peak_strain_intervals": strain_count,
        "peak_strain_excl_sync_hours": round(strain_excl_sync * 0.25, 2),
        "peak_strain_runs_ge_30m": runs_ge_30m,
        "high_load_pct": round(float(df[COL_IS_HIGH_LOAD].mean() * 100.0), 2),
        "operational_variability_cv": round(cv, 3),
        "operational_variability_cv_excl_spikes": round(cv_excl, 3),
        "std_activity": round(std_total, 2),
        "iqr_activity": round(q75 - q25, 2),
        "qcd_activity": round(qcd, 3),
        "pearson_sales_redemptions": _pearson_corr(df[COL_SALES], df[COL_REDEMPTIONS]),
        "spearman_sales_redemptions": _rank_corr(df[COL_SALES], df[COL_REDEMPTIONS]),
        "anomaly_iqr_count": int(df[COL_IS_ANOMALY_IQR].sum()) if COL_IS_ANOMALY_IQR in df else 0,
        "anomaly_modz_count": (
            int(df[COL_IS_ANOMALY_MODZ].sum()) if COL_IS_ANOMALY_MODZ in df else 0
        ),
        "anomaly_p995_count": (
            int(df[COL_IS_ANOMALY_P995].sum()) if COL_IS_ANOMALY_P995 in df else 0
        ),
        "batch_sync_count": bs_count,
        "batch_sync_in_p995_count": bs_in_p995,
        "metadata": KPI_METADATA,
    }


def _fmt_num(val: Any, spec: str) -> str:
    """Safely format an optional numeric value, returning 'N/A' when None or NaN."""
    if val is None or pd.isna(val):
        return "N/A"
    return format(val, spec)


def generate_alerts(kpis: dict[str, Any]) -> list[dict[str, str]]:
    """Generate rule-based proxy threshold alerts with comma formatting."""
    if kpis["row_count"] == 0:
        return [
            {
                "level": "info",
                "title": "No data in current selection",
                "message": "Adjust the date range, season, day-type, or time-band filters.",
            }
        ]

    alerts: list[dict[str, str]] = []

    if (kpis.get("high_load_pct") or 0) >= 10.0:
        alerts.append(
            {
                "level": "warning",
                "title": "Elevated High-Activity Share",
                "message": (
                    f"{_fmt_num(kpis.get('high_load_pct'), '.1f')}% of selected 15-min intervals "
                    "met or exceeded the high-activity threshold. Validate against actual vessel "
                    "boarding logs."
                ),
            }
        )

    if (kpis.get("peak_strain_hours") or 0) >= 50.0:
        alerts.append(
            {
                "level": "warning",
                "title": "Extended Cumulative Peak Strain (Proxy)",
                "message": (
                    f"{_fmt_num(kpis.get('peak_strain_hours'), ',.1f')} cumulative hours "
                    f"({_fmt_num(kpis.get('peak_strain_intervals', 0), ',')} slots; "
                    f"{_fmt_num(kpis.get('peak_strain_excl_sync_hours'), ',.1f')} hrs excl. "
                    f"batch-sync bursts; "
                    f"{_fmt_num(kpis.get('peak_strain_runs_ge_30m', 0), ',')} contiguous runs ≥30 min)."
                ),
            }
        )

    if (kpis.get("sustained_low_activity_pct") or 0) >= 20.0:
        day_pct = kpis.get("daytime_low_activity_pct")
        day_note = (
            f" Daytime (06–23) low-activity share: **{_fmt_num(day_pct, '.1f')}%**."
            if day_pct is not None and not pd.isna(day_pct)
            else ""
        )
        alerts.append(
            {
                "level": "info",
                "title": "Substantial Sustained Low-Activity Periods",
                "message": (
                    f"{_fmt_num(kpis.get('sustained_low_activity_pct'), '.1f')}% of intervals "
                    f"belong to sustained low-activity runs (≥1 hr below threshold).{day_note}"
                ),
            }
        )

    if (kpis.get("batch_sync_count") or 0) > 0:
        alerts.append(
            {
                "level": "info",
                "title": "Suspected Batch-Sync Spikes Flagged",
                "message": (
                    f"{_fmt_num(kpis.get('batch_sync_count'), ',')} intervals are flagged as "
                    "extreme spikes with nearly equal Sales and Redemptions (retained in data, "
                    "never deleted)."
                ),
            }
        )

    if (kpis.get("operational_variability_cv") or 0) >= 1.5:
        alerts.append(
            {
                "level": "info",
                "title": "High Operational Variability",
                "message": (
                    f"CV = {_fmt_num(kpis.get('operational_variability_cv'), '.2f')} "
                    f"({_fmt_num(kpis.get('operational_variability_cv_excl_spikes'), '.2f')} "
                    f"excl. batch-sync bursts; QCD = {_fmt_num(kpis.get('qcd_activity'), '.2f')})."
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
    """Generate short, spike-aware, plain-language insights grounded in filtered data."""
    if df.empty or kpis["row_count"] == 0:
        return ["No records match the current filter selection."]

    insights: list[str] = []

    # 1. Mean vs median peak hour
    by_hour = df.groupby("hour", observed=True)[COL_TOTAL].agg(["mean", "median"])
    if not by_hour.empty:
        peak_mean_h = int(by_hour["mean"].idxmax())
        peak_med_h = int(by_hour["median"].idxmax())
        low_mean_h = int(by_hour["mean"].idxmin())
        if peak_mean_h != peak_med_h:
            insights.append(
                f"Average 15-min transactions peak at **{peak_mean_h:02d}:00** "
                f"({by_hour.loc[peak_mean_h, 'mean']:.1f}/slot), while the **median** peaks at "
                f"**{peak_med_h:02d}:00** ({by_hour.loc[peak_med_h, 'median']:.1f}/slot) — "
                f"reflecting strong right-skewness. Lowest mean hour is **{low_mean_h:02d}:00** "
                f"({by_hour.loc[low_mean_h, 'mean']:.1f}/slot)."
            )
        else:
            insights.append(
                f"15-min transactions peak at **{peak_mean_h:02d}:00** "
                f"(mean {by_hour.loc[peak_mean_h, 'mean']:.1f}, median "
                f"{by_hour.loc[peak_mean_h, 'median']:.1f}) and hit their lowest mean at "
                f"**{low_mean_h:02d}:00** ({by_hour.loc[low_mean_h, 'mean']:.1f}/slot)."
            )

    # 2. Weekday vs weekend
    by_dt = df.groupby("day_type", observed=True)[COL_TOTAL].mean()
    if "Weekend" in by_dt.index and "Weekday" in by_dt.index and by_dt.loc["Weekday"] > 0:
        ratio = by_dt.loc["Weekend"] / by_dt.loc["Weekday"]
        direction = "higher" if ratio >= 1 else "lower"
        insights.append(
            f"Weekend intervals average **{by_dt.loc['Weekend']:.1f}** combined transactions/slot "
            f"vs **{by_dt.loc['Weekday']:.1f}** on weekdays (**{ratio:.2f}×** {direction})."
        )

    # 3. Top vs lowest season
    by_season = df.groupby("season", observed=True)[COL_TOTAL].mean()
    if len(by_season) >= 2:
        top_s = str(by_season.idxmax())
        bot_s = str(by_season.idxmin())
        if by_season.loc[bot_s] > 0:
            s_ratio = by_season.loc[top_s] / by_season.loc[bot_s]
            insights.append(
                f"**{top_s}** averages **{by_season.loc[top_s]:.1f}** transactions/slot — "
                f"**{s_ratio:.1f}×** higher than **{bot_s}** ({by_season.loc[bot_s]:.1f})."
            )

    # 4. Spike-aware peak interval
    peak_row = df.loc[df[COL_TOTAL].idxmax()]
    is_sync = bool(peak_row[COL_IS_BATCH_SYNC]) if COL_IS_BATCH_SYNC in df.columns else False
    peak_ts = pd.Timestamp(peak_row[COL_TIMESTAMP]).strftime("%Y-%m-%d %H:%M")
    if is_sync:
        non_sync = df.loc[~df[COL_IS_BATCH_SYNC]]
        if not non_sync.empty:
            clean_row = non_sync.loc[non_sync[COL_TOTAL].idxmax()]
            clean_ts = pd.Timestamp(clean_row[COL_TIMESTAMP]).strftime("%Y-%m-%d %H:%M")
            insights.append(
                f"Highest interval is **{peak_ts}** (**{int(peak_row[COL_TOTAL]):,}** combined — "
                f"**flagged as suspected batch-sync**). Highest *non-flagged* interval is "
                f"**{clean_ts}** (**{int(clean_row[COL_TOTAL]):,}** combined: "
                f"{int(clean_row[COL_SALES]):,} sales, {int(clean_row[COL_REDEMPTIONS]):,} red.)."
            )
        else:
            insights.append(
                f"Highest interval is **{peak_ts}** (**{int(peak_row[COL_TOTAL]):,}** combined — "
                "**flagged as suspected batch-sync**)."
            )
    else:
        insights.append(
            f"Highest interval (not flagged as batch-sync) is **{peak_ts}** with "
            f"**{int(peak_row[COL_TOTAL]):,}** combined transactions "
            f"({int(peak_row[COL_SALES]):,} sales, {int(peak_row[COL_REDEMPTIONS]):,} redemptions)."
        )

    # 5. Double-counting & correlation reminder
    corr_str = ""
    if kpis["pearson_sales_redemptions"] is not None:
        corr_str = (
            f" Sales and Redemptions correlate strongly "
            f"(Pearson r = **{kpis['pearson_sales_redemptions']:.2f}**, "
            f"Spearman ρ = **{kpis['spearman_sales_redemptions']:.2f}**)."
        )
    insights.append(
        "**Double-counting note:** Combined Transactions = Sales + Redemptions counts both "
        f"purchase and scan events — not unique passengers.{corr_str}"
    )

    return insights
