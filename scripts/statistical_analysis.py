"""Descriptive & effect-size statistical analysis (pure NumPy/Pandas, no scipy)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import COL_INTERVAL_START, COL_REDEMPTIONS, COL_SALES, COL_TOTAL  # noqa: E402
from src.data_loader import load_and_validate_data  # noqa: E402
from src.features import compute_proxy_benchmark, engineer_features  # noqa: E402


def _bootstrap_mean_ci(
    values: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, float]:
    """Non-parametric percentile bootstrap 95% CI for the mean."""
    rng = np.random.default_rng(seed)
    n = len(values)
    idx = rng.integers(0, n, size=(n_boot, n))
    means = values[idx].mean(axis=1)
    return {
        "mean": round(float(values.mean()), 2),
        "ci_low": round(float(np.percentile(means, 100 * alpha / 2)), 2),
        "ci_high": round(float(np.percentile(means, 100 * (1 - alpha / 2))), 2),
        "n": int(n),
    }


def _bootstrap_diff_ci(
    a: np.ndarray,
    b: np.ndarray,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, float]:
    """Bootstrap 95% CI for difference in means (a - b) and ratio of means (a / b)."""
    rng = np.random.default_rng(seed)
    ia = rng.integers(0, len(a), size=(n_boot, len(a)))
    ib = rng.integers(0, len(b), size=(n_boot, len(b)))
    ma = a[ia].mean(axis=1)
    mb = b[ib].mean(axis=1)
    diffs = ma - mb
    ratios = ma / np.where(mb == 0, np.nan, mb)
    return {
        "mean_diff": round(float(a.mean() - b.mean()), 2),
        "diff_ci_low": round(float(np.percentile(diffs, 2.5)), 2),
        "diff_ci_high": round(float(np.percentile(diffs, 97.5)), 2),
        "mean_ratio": round(float(a.mean() / b.mean()), 3),
        "ratio_ci_low": round(float(np.nanpercentile(ratios, 2.5)), 3),
        "ratio_ci_high": round(float(np.nanpercentile(ratios, 97.5)), 3),
    }


def _cliffs_delta(a: np.ndarray, b: np.ndarray) -> float:
    """Exact Cliff's delta effect size in [-1, 1] using rank sum (O((n+m)log(n+m)))."""
    n_a, n_b = len(a), len(b)
    if n_a == 0 or n_b == 0:
        return 0.0
    combined = np.concatenate([a, b])
    ranks = pd.Series(combined).rank(method="average").to_numpy()
    r_a = ranks[:n_a].sum()
    u_a = r_a - n_a * (n_a + 1) / 2.0
    # Cliff's delta = 2*U/(n_a*n_b) - 1
    return round(float(2.0 * u_a / (n_a * n_b) - 1.0), 3)


def _interpret_cliffs(d: float) -> str:
    ad = abs(d)
    if ad < 0.147:
        return "negligible"
    if ad < 0.33:
        return "small"
    if ad < 0.474:
        return "medium"
    return "large"


def main() -> None:
    raw_df, _ = load_and_validate_data(fill_missing_zeros=False)
    bench = compute_proxy_benchmark(raw_df, percentile=99.0)
    feat, _ = engineer_features(raw_df, proxy_benchmark=bench)

    # Aggregate to DAILY level first to avoid pseudo-replication / intraday autocorrelation
    daily = (
        feat.assign(service_date=feat[COL_INTERVAL_START].dt.date)
        .groupby("service_date", observed=True)
        .agg(
            combined=(COL_TOTAL, "sum"),
            sales=(COL_SALES, "sum"),
            redemptions=(COL_REDEMPTIONS, "sum"),
            slots=(COL_TOTAL, "count"),
            day_type=("day_type", "first"),
            season=("season", "first"),
            period_type=("period_type", "first"),
        )
        .reset_index()
    )

    wknd = daily.loc[daily["day_type"] == "Weekend", "combined"].to_numpy(dtype="float64")
    wkdy = daily.loc[daily["day_type"] == "Weekday", "combined"].to_numpy(dtype="float64")
    d_wknd = _cliffs_delta(wknd, wkdy)

    summer = daily.loc[daily["period_type"] == "Summer (Jun–Aug)", "combined"].to_numpy(
        dtype="float64"
    )
    offseason = daily.loc[daily["period_type"] == "Off-Season (Sep–May)", "combined"].to_numpy(
        dtype="float64"
    )
    d_summer = _cliffs_delta(summer, offseason)

    # Daily Sales vs Redemptions correlation
    daily_pearson = round(float(daily["sales"].corr(daily["redemptions"])), 4)
    daily_spearman = round(
        float(daily["sales"].rank().corr(daily["redemptions"].rank())), 4
    )

    # Median & IQR by season (daily level)
    seasonal_daily = {}
    for s in ["Winter", "Spring", "Summer", "Fall"]:
        arr = daily.loc[daily["season"] == s, "combined"].to_numpy(dtype="float64")
        seasonal_daily[s] = {
            **_bootstrap_mean_ci(arr),
            "median": round(float(np.median(arr)), 1),
            "iqr": round(float(np.percentile(arr, 75) - np.percentile(arr, 25)), 1),
        }

    output = {
        "unit_of_analysis": "service_date (daily totals derived from interval_start)",
        "rationale": (
            "Daily aggregation mitigates 15-min intraday autocorrelation (pseudo-replication). "
            "Observations remain serially correlated across consecutive days, so bootstrap CIs "
            "should be interpreted as descriptive uncertainty bounds, not i.i.d. causal tests."
        ),
        "n_service_days": len(daily),
        "weekend_vs_weekday_daily": {
            "weekend": _bootstrap_mean_ci(wknd),
            "weekday": _bootstrap_mean_ci(wkdy),
            "weekend_median": round(float(np.median(wknd)), 1),
            "weekday_median": round(float(np.median(wkdy)), 1),
            **_bootstrap_diff_ci(wknd, wkdy),
            "cliffs_delta": d_wknd,
            "effect_size_label": _interpret_cliffs(d_wknd),
        },
        "summer_vs_offseason_daily": {
            "summer": _bootstrap_mean_ci(summer),
            "offseason": _bootstrap_mean_ci(offseason),
            "summer_median": round(float(np.median(summer)), 1),
            "offseason_median": round(float(np.median(offseason)), 1),
            **_bootstrap_diff_ci(summer, offseason),
            "cliffs_delta": d_summer,
            "effect_size_label": _interpret_cliffs(d_summer),
        },
        "seasonal_daily": seasonal_daily,
        "daily_sales_vs_redemptions_corr": {
            "pearson_r": daily_pearson,
            "spearman_rho": daily_spearman,
        },
    }

    out_path = PROJECT_ROOT / "docs" / "statistical_analysis.json"
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Wrote statistical analysis to {out_path}")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
