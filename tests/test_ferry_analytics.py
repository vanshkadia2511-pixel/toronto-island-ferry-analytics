"""Expanded unit tests for Phase 1-3 ferry analytics, KPIs, EDA, alerts, and charts."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.charts import (
    build_anomaly_scatter_chart,
    build_congestion_heatmap,
    build_distribution_chart,
    build_hourly_mean_median_chart,
    build_idle_heatmap,
    build_missingness_split_chart,
    build_net_balance_trend_chart,
    build_rolling_trend_chart,
    build_sales_redemptions_scatter,
    build_seasonal_comparison_chart,
    build_summer_offseason_chart,
    build_timeline_chart,
    build_weekday_weekend_chart,
    build_yearly_trend_chart,
    build_yoy_change_chart,
)
from src.config import (
    COL_ACTIVITY_INDEX,
    COL_INTERVAL_START,
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_IS_DAYTIME,
    COL_IS_MISSING_SLOT,
    COL_IS_SUSTAINED_LOW,
    COL_NET_BALANCE,
    COL_PRESSURE_RATIO,
    COL_REDEMPTION_SHARE,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
)
from src.data_loader import (
    compute_missingness_breakdown,
    compute_year_completeness,
    load_and_validate_data,
)
from src.features import (
    aggregate_data,
    compute_hourly_profile,
    compute_rolling_daily_trends,
    compute_top_daily_peaks,
    compute_yearly_summary,
    engineer_features,
    filter_data,
)
from src.kpis import (
    calculate_kpis,
    compute_spike_sensitivity,
    generate_alerts,
    generate_insights,
)


def _sample_raw_df() -> pd.DataFrame:
    """Create a synthetic 8-slot chronological DataFrame covering idle, zero-sales, and peak."""
    ts = pd.date_range("2024-07-06 08:00:00", periods=8, freq="15min")  # Saturday (Summer)
    return pd.DataFrame(
        {
            "source_id": pd.Series(range(1, 9), dtype="Int32"),
            COL_TIMESTAMP: ts,
            COL_REDEMPTIONS: [1, 2, 1, 0, 50, 95, 100, 10],
            COL_SALES: [1, 0, 1, 2, 50, 0, 100, 10],
            COL_IS_MISSING_SLOT: [False] * 8,
            COL_IS_ANOMALY_P995: [False] * 8,
            COL_IS_BATCH_SYNC: [False] * 8,
        }
    )


def test_zero_sales_cannot_inflate_activity_intensity_index() -> None:
    """Phase 1 regression test: Sales=0 must NOT inflate Activity Intensity Index."""
    ts = pd.date_range("2024-01-10 10:00:00", periods=2, freq="15min")
    df = pd.DataFrame(
        {
            "source_id": pd.Series([1, 2], dtype="Int32"),
            COL_TIMESTAMP: ts,
            COL_SALES: [0, 5],
            COL_REDEMPTIONS: [10, 5],  # Both have Combined = 10
            COL_IS_MISSING_SLOT: [False, False],
            COL_IS_BATCH_SYNC: [False, False],
        }
    )
    feat, _ = engineer_features(df, proxy_benchmark=100.0)
    # Identical total volume (10) => identical Activity Intensity Index (10.0)
    assert feat.loc[0, COL_ACTIVITY_INDEX] == pytest.approx(10.0)
    assert feat.loc[1, COL_ACTIVITY_INDEX] == pytest.approx(10.0)
    # Redemption Share is bounded [0, 1] and tracked separately
    assert feat.loc[0, COL_REDEMPTION_SHARE] == pytest.approx(1.0)
    assert feat.loc[1, COL_REDEMPTION_SHARE] == pytest.approx(0.5)
    # Restored standalone Redemption Pressure Ratio = Redemptions / (Sales + 1)
    assert feat.loc[0, COL_PRESSURE_RATIO] == pytest.approx(10.0)
    assert feat.loc[1, COL_PRESSURE_RATIO] == pytest.approx(5.0 / 6.0)
    # Net Ticket Balance = Sales - Redemptions
    assert feat.loc[0, COL_NET_BALANCE] == -10
    assert feat.loc[1, COL_NET_BALANCE] == 0


def test_interval_end_boundary_assignment() -> None:
    """Source timestamp is interval END: 00:00 -> prior day 23:45; 06:00 -> 05:45 overnight."""
    ts = pd.Series(
        [
            pd.Timestamp("2024-06-01 00:00:00"),  # Actually 2024-05-31 23:45 (Spring)
            pd.Timestamp("2024-06-01 06:00:00"),  # Actually 2024-06-01 05:45 (Overnight)
        ]
    )
    df = pd.DataFrame(
        {
            "source_id": pd.Series([1, 2], dtype="Int32"),
            COL_TIMESTAMP: ts,
            COL_SALES: [5, 5],
            COL_REDEMPTIONS: [5, 5],
            COL_IS_MISSING_SLOT: [False, False],
            COL_IS_ANOMALY_P995: [False, False],
            COL_IS_BATCH_SYNC: [False, False],
        }
    )
    feat, _ = engineer_features(df, proxy_benchmark=100.0)
    assert feat.loc[0, COL_INTERVAL_START] == pd.Timestamp("2024-05-31 23:45:00")
    assert feat.loc[0, "date"] == date(2024, 5, 31)
    assert feat.loc[0, "season"] == "Spring"
    assert feat.loc[1, COL_INTERVAL_START] == pd.Timestamp("2024-06-01 05:45:00")
    assert bool(feat.loc[1, COL_IS_DAYTIME]) is False


def test_activity_index_clipped_and_sustained_low_activity() -> None:
    df = _sample_raw_df()
    feat, bench = engineer_features(
        df,
        proxy_benchmark=100.0,
        high_util_pct=75.0,
        strain_pct=90.0,
        idle_pct=5.0,  # <= 5 tickets
        sustained_idle_slots=4,
    )
    assert bench == 100.0
    # Total = 200 against bench = 100 => clipped at 100.0
    assert feat.loc[6, COL_ACTIVITY_INDEX] == pytest.approx(100.0)
    assert feat[COL_ACTIVITY_INDEX].max() <= 100.0
    assert list(feat[COL_TOTAL]) == [2, 2, 2, 2, 100, 95, 200, 20]
    assert list(feat[COL_IS_SUSTAINED_LOW]) == [
        True,
        True,
        True,
        True,
        False,
        False,
        False,
        False,
    ]


def test_kpi_calculations_exact_and_separated_streams() -> None:
    df = _sample_raw_df()
    feat, bench = engineer_features(
        df,
        proxy_benchmark=100.0,
        high_util_pct=75.0,
        strain_pct=90.0,
        idle_pct=5.0,
        sustained_idle_slots=4,
    )
    kpis = calculate_kpis(feat, proxy_benchmark=bench)

    # Sales: 1+0+1+2+50+0+100+10 = 164; Redemptions: 1+2+1+0+50+95+100+10 = 259
    assert kpis["sales_sum"] == 164
    assert kpis["redemptions_sum"] == 259
    assert kpis["total_activity_sum"] == 423
    assert kpis["net_ticket_balance_sum"] == 164 - 259
    assert kpis["redemption_share_pct"] == pytest.approx(round(259 / 423 * 100.0, 2))
    assert kpis["low_activity_pct"] == pytest.approx(50.0)
    assert kpis["sustained_low_activity_pct"] == pytest.approx(50.0)
    assert kpis["daytime_low_activity_pct"] == pytest.approx(50.0)
    assert kpis["overnight_low_activity_pct"] is None
    # Strain >= 90: rows 4 (100), 5 (95), 6 (200) -> 3 slots = 0.75 hr, 1 contiguous run >= 30m
    assert kpis["peak_strain_intervals"] == 3
    assert kpis["peak_strain_hours"] == pytest.approx(0.75)
    assert kpis["peak_strain_runs_ge_30m"] == 1
    assert kpis["pct_above_benchmark"] == pytest.approx(12.5)  # 1 of 8 (200 > 100)
    assert kpis["pearson_sales_redemptions"] is not None
    assert kpis["spearman_sales_redemptions"] is not None


def test_daytime_vs_overnight_missingness_split() -> None:
    # Span 2024-07-06 00:00 to 2024-07-06 07:45 (32 expected slots: 24 overnight, 8 daytime)
    obs = pd.Series(
        [
            pd.Timestamp("2024-07-06 00:00:00"),
            pd.Timestamp("2024-07-06 06:00:00"),
            pd.Timestamp("2024-07-06 06:15:00"),
            pd.Timestamp("2024-07-06 07:45:00"),
        ]
    )
    mb = compute_missingness_breakdown(obs)
    assert mb["expected_total"] == 32
    assert mb["observed_total"] == 4
    assert mb["missing_total"] == 28
    assert mb["overnight_expected"] == 24
    assert mb["overnight_observed"] == 1
    assert mb["overnight_missing"] == 23
    assert mb["daytime_expected"] == 8
    assert mb["daytime_observed"] == 3
    assert mb["daytime_missing"] == 5
    assert mb["daytime_missing_pct"] == pytest.approx(62.5)


def test_empty_dataframe_and_filters() -> None:
    empty = _sample_raw_df().iloc[0:0]
    feat, bench = engineer_features(empty, proxy_benchmark=500.0)
    assert feat.empty
    assert bench == 500.0

    kpis = calculate_kpis(feat, proxy_benchmark=bench)
    assert kpis["row_count"] == 0
    assert kpis["activity_intensity_index"] is None
    assert kpis["redemption_share_pct"] is None
    assert len(generate_alerts(kpis)) == 1
    assert len(generate_insights(feat, kpis)) == 1

    # Valid + invalid filters
    full_feat, _ = engineer_features(_sample_raw_df(), proxy_benchmark=100.0)
    assert len(filter_data(full_feat, seasons=["Summer"], day_types=["Weekend"])) == 8
    assert filter_data(full_feat, seasons=[]).empty
    assert filter_data(full_feat, day_types=["Weekday"]).empty
    assert filter_data(full_feat, time_band="Overnight (00–05)").empty
    assert len(filter_data(full_feat, time_band="Daytime (06–23)")) == 8
    assert filter_data(full_feat, start_date=date(2024, 7, 10), end_date=date(2024, 7, 1)).empty


def test_spike_sensitivity_and_spike_aware_insights() -> None:
    ts = pd.date_range("2024-08-01 10:00:00", periods=6, freq="15min")
    df = pd.DataFrame(
        {
            "source_id": pd.Series(range(1, 7), dtype="Int32"),
            COL_TIMESTAMP: ts,
            COL_SALES: [10, 12, 15, 11, 20, 5000],
            COL_REDEMPTIONS: [10, 11, 14, 12, 18, 5000],
            COL_IS_MISSING_SLOT: [False] * 6,
            COL_IS_BATCH_SYNC: [False, False, False, False, False, True],
        }
    )
    feat, bench = engineer_features(df, proxy_benchmark=100.0)
    sens = compute_spike_sensitivity(feat)
    assert sens["removed_spike_count"] == 1
    assert sens["with_all_observed"]["cv"] > sens["excluding_batch_sync"]["cv"]
    assert sens["with_all_observed"]["std"] > sens["excluding_batch_sync"]["std"]

    kpis = calculate_kpis(feat, proxy_benchmark=bench)
    insights = generate_insights(feat, kpis)
    joined = " ".join(insights)
    assert "suspected batch-sync" in joined
    assert "non-flagged" in joined
    assert "Double-counting note" in joined

    alerts = generate_alerts(kpis)
    titles = [a["title"] for a in alerts]
    assert "Suspected Batch-Sync Spikes Flagged" in titles


def test_aggregation_rolling_yearly_and_top_days() -> None:
    df = _sample_raw_df()
    feat, _ = engineer_features(df, proxy_benchmark=100.0)

    assert len(aggregate_data(feat, "15-minute")) == 8
    hourly = aggregate_data(feat, "Hourly")
    assert len(hourly) == 2
    assert int(hourly[COL_TOTAL].sum()) == int(feat[COL_TOTAL].sum())
    daily = aggregate_data(feat, "Daily")
    assert len(daily) == 1
    assert int(daily.loc[0, COL_TOTAL]) == 423

    rolling = compute_rolling_daily_trends(feat)
    assert len(rolling) == 1
    assert "rolling_7d_mean" in rolling.columns
    assert "rolling_30d_mean" in rolling.columns

    hp = compute_hourly_profile(feat)
    assert set(["hour", "mean", "median", "p90"]).issubset(hp.columns)

    yearly = compute_yearly_summary(feat)
    assert len(yearly) == 1
    assert int(yearly.loc[0, "year"]) == 2024
    assert int(yearly.loc[0, "total_sum"]) == 423

    comp = compute_year_completeness(feat)
    assert int(comp.loc[0, "year"]) == 2024
    assert comp.loc[0, "coverage_pct"] < 1.0

    top_days = compute_top_daily_peaks(feat, n=5)
    assert len(top_days) == 1
    assert int(top_days.loc[0, COL_TOTAL]) == 423


def test_loader_preserves_rows_and_respects_missing_slot_option(tmp_path: Path) -> None:
    csv_path = tmp_path / "sample_ferry.csv"
    csv_content = (
        "_id,Timestamp,Redemption Count,Sales Count\n"
        "1,2024-07-06T08:45:00,1500,1500\n"
        "2,2024-07-06T08:30:00,5,5\n"
        "3,2024-07-06T08:00:00,2,3\n"
    )
    csv_path.write_text(csv_content, encoding="utf-8")

    df_obs, rep_obs = load_and_validate_data(csv_path, fill_missing_zeros=False)
    assert len(df_obs) == 3
    assert df_obs[COL_TIMESTAMP].is_monotonic_increasing
    assert rep_obs["missing_15min_slots"] == 1
    assert rep_obs["missingness_breakdown"]["daytime_missing"] == 1
    assert rep_obs["suspected_batch_sync_count"] == 1
    assert int(df_obs[COL_IS_BATCH_SYNC].sum()) == 1

    df_zero, rep_zero = load_and_validate_data(csv_path, fill_missing_zeros=True)
    assert len(df_zero) == 4
    assert int(df_zero[COL_IS_MISSING_SLOT].sum()) == 1
    assert rep_zero["raw_row_count"] == 3
    assert int(df_zero.loc[df_zero[COL_IS_MISSING_SLOT], COL_TOTAL].iloc[0]) == 0


def test_all_chart_builders_smoke() -> None:
    feat, bench = engineer_features(_sample_raw_df(), proxy_benchmark=100.0)
    daily = aggregate_data(feat, "Daily")
    rolling = compute_rolling_daily_trends(feat)
    hourly = compute_hourly_profile(feat)
    yearly = compute_yearly_summary(feat)
    miss = compute_missingness_breakdown(feat[COL_TIMESTAMP])

    figs = [
        build_timeline_chart(daily, "Daily", bench, rolling),
        build_rolling_trend_chart(rolling),
        build_congestion_heatmap(feat),
        build_idle_heatmap(feat),
        build_hourly_mean_median_chart(hourly),
        build_weekday_weekend_chart(feat),
        build_seasonal_comparison_chart(feat),
        build_summer_offseason_chart(feat),
        build_yearly_trend_chart(yearly),
        build_yoy_change_chart(yearly),
        build_net_balance_trend_chart(yearly),
        build_distribution_chart(feat, iqr_upper=150.0, proxy_benchmark=bench),
        build_sales_redemptions_scatter(feat, pearson_r=0.9, spearman_rho=0.8),
        build_missingness_split_chart(miss),
        build_anomaly_scatter_chart(feat),
    ]
    for fig in figs:
        assert fig is not None
        assert hasattr(fig, "data")

    # Verify empty-df safety for charts
    empty = feat.iloc[0:0]
    assert build_timeline_chart(empty, "Daily") is not None
    assert build_distribution_chart(empty) is not None
    assert build_rolling_trend_chart(empty) is not None
