"""Generate verified metrics JSON from the Toronto Island Ferry dataset."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import COL_LOAD_INDEX, COL_PRESSURE_RATIO, COL_REDEMPTIONS, COL_SALES, COL_TIMESTAMP, COL_TOTAL, SEASON_ORDER
from src.data_loader import load_and_validate_data, summarize_missing_gaps
from src.features import compute_proxy_benchmark, engineer_features
from src.kpis import calculate_kpis


def main() -> None:
    raw_obs, quality_obs = load_and_validate_data(fill_missing_zeros=False)
    bench_obs = compute_proxy_benchmark(raw_obs, percentile=99.0)
    feat_obs, bench_obs = engineer_features(raw_obs, proxy_benchmark=bench_obs)
    kpis_obs = calculate_kpis(feat_obs, proxy_benchmark=bench_obs)

    # Sensitivity check with missing slots filled as 0
    raw_zero, quality_zero = load_and_validate_data(fill_missing_zeros=True)
    feat_zero, _ = engineer_features(raw_zero, proxy_benchmark=bench_obs)
    kpis_zero = calculate_kpis(feat_zero, proxy_benchmark=bench_obs)

    by_season = (
        feat_obs.groupby("season", observed=True)
        .agg(
            slots=(COL_TOTAL, "count"),
            total_sum=(COL_TOTAL, "sum"),
            mean_total=(COL_TOTAL, "mean"),
            median_total=(COL_TOTAL, "median"),
            mean_load_index=(COL_LOAD_INDEX, "mean"),
            mean_rpr=(COL_PRESSURE_RATIO, "mean"),
        )
        .reindex(SEASON_ORDER)
        .round(2)
        .to_dict(orient="index")
    )

    by_period = (
        feat_obs.groupby("period_type", observed=True)
        .agg(
            slots=(COL_TOTAL, "count"),
            total_sum=(COL_TOTAL, "sum"),
            mean_total=(COL_TOTAL, "mean"),
            median_total=(COL_TOTAL, "median"),
            mean_load_index=(COL_LOAD_INDEX, "mean"),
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
            mean_load_index=(COL_LOAD_INDEX, "mean"),
        )
        .round(2)
        .to_dict(orient="index")
    )

    by_hour = (
        feat_obs.groupby("hour", observed=True)
        .agg(slots=(COL_TOTAL, "count"), mean_total=(COL_TOTAL, "mean"), mean_load=(COL_LOAD_INDEX, "mean"))
        .round(2)
    )
    peak_hour = int(by_hour["mean_total"].idxmax())
    low_hour = int(by_hour["mean_total"].idxmin())

    by_year = (
        feat_obs.groupby("year", observed=True)
        .agg(
            slots=(COL_TOTAL, "count"),
            total_sum=(COL_TOTAL, "sum"),
            sales_sum=(COL_SALES, "sum"),
            redemptions_sum=(COL_REDEMPTIONS, "sum"),
            mean_total=(COL_TOTAL, "mean"),
            median_total=(COL_TOTAL, "median"),
            max_total=(COL_TOTAL, "max"),
        )
        .round(2)
        .to_dict(orient="index")
    )

    top_spikes = feat_obs.nlargest(5, COL_TOTAL)[
        [COL_TIMESTAMP, COL_SALES, COL_REDEMPTIONS, COL_TOTAL, COL_PRESSURE_RATIO, "is_suspected_batch_sync"]
    ].copy()
    top_spikes[COL_TIMESTAMP] = top_spikes[COL_TIMESTAMP].astype(str)
    top_spikes[COL_PRESSURE_RATIO] = top_spikes[COL_PRESSURE_RATIO].round(3)

    gaps = summarize_missing_gaps(raw_obs).head(5).copy()
    gaps["gap_start"] = gaps["gap_start"].astype(str)
    gaps["gap_end"] = gaps["gap_end"].astype(str)

    # Remove nested metadata dict for compact JSON
    kpis_obs_clean = {k: v for k, v in kpis_obs.items() if k != "metadata"}
    kpis_zero_clean = {k: v for k, v in kpis_zero.items() if k != "metadata"}

    summary = {
        "data_quality": quality_obs,
        "kpis_observed_only": kpis_obs_clean,
        "kpis_zero_filled_sensitivity": kpis_zero_clean,
        "by_season": by_season,
        "by_period": by_period,
        "by_day_type": by_day_type,
        "peak_hour": {"hour": peak_hour, **by_hour.loc[peak_hour].to_dict()},
        "low_hour": {"hour": low_hour, **by_hour.loc[low_hour].to_dict()},
        "by_year": {str(k): v for k, v in by_year.items()},
        "top_5_spikes": top_spikes.to_dict(orient="records"),
        "top_5_gaps": gaps.to_dict(orient="records"),
        "zero_filled_row_count": quality_zero["loaded_row_count"],
    }

    out_path = PROJECT_ROOT / "docs" / "metrics_summary.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote verified metrics to {out_path}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
