"""Generate verified Phase 1–2 metrics JSON from the Toronto Island Ferry dataset."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import (
    COL_ACTIVITY_INDEX,
    COL_IS_BATCH_SYNC,
    COL_NET_BALANCE,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    SEASON_ORDER,
)
from src.data_loader import (
    compute_year_completeness,
    load_and_validate_data,
    summarize_missing_gaps,
)
from src.features import (
    compute_efficiency_band_summary,
    compute_hourly_profile,
    compute_proxy_benchmark,
    compute_rolling_daily_trends,
    compute_top_daily_peaks,
    compute_yearly_summary,
    engineer_features,
)
from src.kpis import calculate_kpis, compute_spike_sensitivity


def _season_table(df) -> dict:
    grouped = (
        df.groupby("season", observed=True)
        .agg(
            slots=(COL_TOTAL, "count"),
            sales_sum=(COL_SALES, "sum"),
            redemptions_sum=(COL_REDEMPTIONS, "sum"),
            total_sum=(COL_TOTAL, "sum"),
            net_balance=(COL_NET_BALANCE, "sum"),
            mean_total=(COL_TOTAL, "mean"),
            median_total=(COL_TOTAL, "median"),
            mean_activity_index=(COL_ACTIVITY_INDEX, "mean"),
            sales_zero_pct=(COL_SALES, lambda s: float((s == 0).mean() * 100.0)),
        )
        .reindex(SEASON_ORDER)
        .round(2)
    )
    grouped["redemption_share_pct"] = (
        grouped["redemptions_sum"] / grouped["total_sum"] * 100.0
    ).round(2)
    return grouped.to_dict(orient="index")


def main() -> None:
    raw_obs, quality_obs = load_and_validate_data(fill_missing_zeros=False)
    try:
        quality_obs["source_file"] = str(
            Path(quality_obs["source_file"]).resolve().relative_to(PROJECT_ROOT)
        ).replace("\\", "/")
    except ValueError:
        quality_obs["source_file"] = Path(quality_obs["source_file"]).name
    bench_obs = compute_proxy_benchmark(raw_obs, percentile=99.0)
    feat_obs, bench_obs = engineer_features(raw_obs, proxy_benchmark=bench_obs)
    kpis_obs = calculate_kpis(feat_obs, proxy_benchmark=bench_obs)

    # Sensitivity check with missing slots filled as 0
    raw_zero, quality_zero = load_and_validate_data(fill_missing_zeros=True)
    feat_zero, _ = engineer_features(raw_zero, proxy_benchmark=bench_obs)
    kpis_zero = calculate_kpis(feat_zero, proxy_benchmark=bench_obs)

    by_season = _season_table(feat_obs)

    by_period = (
        feat_obs.groupby("period_type", observed=True)
        .agg(
            slots=(COL_TOTAL, "count"),
            sales_sum=(COL_SALES, "sum"),
            redemptions_sum=(COL_REDEMPTIONS, "sum"),
            total_sum=(COL_TOTAL, "sum"),
            mean_total=(COL_TOTAL, "mean"),
            median_total=(COL_TOTAL, "median"),
            mean_activity_index=(COL_ACTIVITY_INDEX, "mean"),
        )
        .round(2)
        .to_dict(orient="index")
    )

    by_day_type = (
        feat_obs.groupby("day_type", observed=True)
        .agg(
            slots=(COL_TOTAL, "count"),
            total_sum=(COL_TOTAL, "sum"),
            mean_total=(COL_TOTAL, "mean"),
            median_total=(COL_TOTAL, "median"),
            mean_activity_index=(COL_ACTIVITY_INDEX, "mean"),
        )
        .round(2)
        .to_dict(orient="index")
    )

    band_df = compute_efficiency_band_summary(feat_obs)
    by_efficiency_band = band_df.set_index("efficiency_band").to_dict(orient="index")

    hourly_df = compute_hourly_profile(feat_obs)
    peak_mean_row = hourly_df.loc[hourly_df["mean"].idxmax()].to_dict()
    peak_med_row = hourly_df.loc[hourly_df["median"].idxmax()].to_dict()
    low_mean_row = hourly_df.loc[hourly_df["mean"].idxmin()].to_dict()

    yearly_df = compute_yearly_summary(feat_obs)
    yearly_records = {}
    for row in yearly_df.to_dict(orient="records"):
        y = str(int(row.pop("year")))
        row["yoy_change_pct"] = (
            None if row["yoy_change_pct"] != row["yoy_change_pct"] else row["yoy_change_pct"]
        )
        yearly_records[y] = row

    completeness_df = compute_year_completeness(raw_obs)

    top_days = compute_top_daily_peaks(feat_obs, n=10).copy()
    top_days["date"] = top_days["date"].astype(str)

    top_spikes = feat_obs.nlargest(5, COL_TOTAL)[
        [
            COL_TIMESTAMP,
            COL_SALES,
            COL_REDEMPTIONS,
            COL_TOTAL,
            COL_NET_BALANCE,
            COL_IS_BATCH_SYNC,
        ]
    ].copy()
    top_spikes[COL_TIMESTAMP] = top_spikes[COL_TIMESTAMP].astype(str)

    non_sync = feat_obs.loc[~feat_obs[COL_IS_BATCH_SYNC]]
    top_non_sync = non_sync.nlargest(5, COL_TOTAL)[
        [COL_TIMESTAMP, COL_SALES, COL_REDEMPTIONS, COL_TOTAL, COL_NET_BALANCE]
    ].copy()
    top_non_sync[COL_TIMESTAMP] = top_non_sync[COL_TIMESTAMP].astype(str)

    gaps = summarize_missing_gaps(raw_obs).head(5).copy()
    gaps["gap_start"] = gaps["gap_start"].astype(str)
    gaps["gap_end"] = gaps["gap_end"].astype(str)

    rolling_df = compute_rolling_daily_trends(feat_obs)
    rolling_summary = {
        "daily_count": len(rolling_df),
        "max_7d_rolling_mean": round(float(rolling_df["rolling_7d_mean"].max()), 2),
        "max_7d_rolling_date": str(
            rolling_df.loc[rolling_df["rolling_7d_mean"].idxmax(), COL_TIMESTAMP].date()
        ),
        "max_30d_rolling_mean": round(float(rolling_df["rolling_30d_mean"].max()), 2),
        "max_30d_rolling_date": str(
            rolling_df.loc[rolling_df["rolling_30d_mean"].idxmax(), COL_TIMESTAMP].date()
        ),
    }

    # Distribution stats on observed Combined Transactions
    tot_obs = feat_obs[COL_TOTAL]
    distribution = {
        "min": int(tot_obs.min()),
        "p05": round(float(tot_obs.quantile(0.05)), 2),
        "p25": round(float(tot_obs.quantile(0.25)), 2),
        "p50": round(float(tot_obs.quantile(0.50)), 2),
        "p75": round(float(tot_obs.quantile(0.75)), 2),
        "p90": round(float(tot_obs.quantile(0.90)), 2),
        "p95": round(float(tot_obs.quantile(0.95)), 2),
        "p99": round(float(tot_obs.quantile(0.99)), 2),
        "p995": round(float(tot_obs.quantile(0.995)), 2),
        "max": int(tot_obs.max()),
        "mean": round(float(tot_obs.mean()), 2),
        "std": round(float(tot_obs.std(ddof=1)), 2),
        "skewness": round(float(tot_obs.skew()), 3),
    }

    kpis_obs_clean = {k: v for k, v in kpis_obs.items() if k != "metadata"}
    kpis_zero_clean = {k: v for k, v in kpis_zero.items() if k != "metadata"}

    # Zero-sales check verifying Phase 1 fix
    s0 = feat_obs.loc[feat_obs[COL_SALES] == 0]
    zero_sales_audit = {
        "zero_sales_rows": len(s0),
        "zero_sales_pct": round(len(s0) / len(feat_obs) * 100.0, 2),
        "mean_total_when_sales_zero": round(float(s0[COL_TOTAL].mean()), 2),
        "mean_activity_index_when_sales_zero": round(float(s0[COL_ACTIVITY_INDEX].mean()), 2),
        "mean_activity_index_all": round(float(feat_obs[COL_ACTIVITY_INDEX].mean()), 2),
    }

    summary = {
        "data_quality": quality_obs,
        "year_completeness": completeness_df.to_dict(orient="records"),
        "distribution": distribution,
        "kpis_observed_only": kpis_obs_clean,
        "kpis_zero_filled_sensitivity": kpis_zero_clean,
        "spike_sensitivity": compute_spike_sensitivity(feat_obs, percentile=99.0),
        "zero_sales_audit": zero_sales_audit,
        "rolling_trends_summary": rolling_summary,
        "by_season": by_season,
        "by_period": by_period,
        "by_day_type": by_day_type,
        "by_efficiency_band": by_efficiency_band,
        "hourly_peaks": {
            "peak_mean_hour": peak_mean_row,
            "peak_median_hour": peak_med_row,
            "lowest_mean_hour": low_mean_row,
        },
        "by_year": yearly_records,
        "top_10_days": top_days.to_dict(orient="records"),
        "top_5_spikes": top_spikes.to_dict(orient="records"),
        "top_5_non_sync_intervals": top_non_sync.to_dict(orient="records"),
        "top_5_gaps": gaps.to_dict(orient="records"),
        "zero_filled_row_count": quality_zero["loaded_row_count"],
    }

    out_path = PROJECT_ROOT / "docs" / "metrics_summary.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote verified Phase 1-2 metrics to {out_path}")


if __name__ == "__main__":
    main()
