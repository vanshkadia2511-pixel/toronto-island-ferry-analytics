"""Expanded unit tests for Phase 1-3 ferry analytics, KPIs, EDA, alerts, and charts."""

from __future__ import annotations

import warnings
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.charts import (
    _downsample_envelope_with_spikes,
    build_anomaly_scatter_chart,
    build_congestion_heatmap,
    build_distribution_chart,
    build_efficiency_band_chart,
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
    CLIENT_BRIEF_METRIC_MAPPING,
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
    EFFICIENCY_BAND_ORDER,
)
from src.data_loader import (
    compute_missingness_breakdown,
    compute_year_completeness,
    load_and_validate_data,
)
from src.features import (
    aggregate_data,
    compute_efficiency_band_summary,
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
    # _sample_raw_df spans 08:00..09:45 interval_end => 07:45..09:30 interval_start (3 hours: 7, 8, 9)
    assert len(hourly) == 3
    assert list(hourly["hour"]) == [7, 8, 9]
    assert int(hourly[COL_TOTAL].sum()) == int(feat[COL_TOTAL].sum())
    daily = aggregate_data(feat, "Daily")
    assert len(daily) == 1
    assert daily.loc[0, "date"] == date(2024, 7, 6)
    assert int(daily.loc[0, "hour"]) == 0
    assert int(daily.loc[0, COL_TOTAL]) == 423

    rolling = compute_rolling_daily_trends(feat)
    assert len(rolling) == 1
    assert "rolling_7d_mean" in rolling.columns
    assert "rolling_30d_mean" in rolling.columns

    hp = compute_hourly_profile(feat)
    assert {"hour", "mean", "median", "p90"}.issubset(hp.columns)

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


def test_bug01_aggregate_data_no_double_subtraction_at_midnight() -> None:
    """BUG-01: Daily/Hourly resampling on interval_start must not shift rows to hour=23/prior day."""
    ts = pd.Series(
        [
            pd.Timestamp("2024-06-01 00:00:00"),  # interval_start = 2024-05-31 23:45
            pd.Timestamp("2024-06-01 00:15:00"),  # interval_start = 2024-06-01 00:00
            pd.Timestamp("2024-06-01 01:00:00"),  # interval_start = 2024-06-01 00:45
        ]
    )
    df = pd.DataFrame(
        {
            "source_id": pd.Series([1, 2, 3], dtype="Int32"),
            COL_TIMESTAMP: ts,
            COL_SALES: [10, 20, 30],
            COL_REDEMPTIONS: [5, 10, 15],
            COL_IS_MISSING_SLOT: [False] * 3,
            COL_IS_ANOMALY_P995: [False] * 3,
            COL_IS_BATCH_SYNC: [False] * 3,
        }
    )
    feat, _ = engineer_features(df, proxy_benchmark=100.0)
    daily = aggregate_data(feat, "Daily")
    assert list(daily["date"]) == [date(2024, 5, 31), date(2024, 6, 1)]
    assert list(daily["hour"]) == [0, 0]
    assert list(daily[COL_TOTAL]) == [15, 75]

    hourly = aggregate_data(feat, "Hourly")
    assert list(hourly["date"]) == [date(2024, 5, 31), date(2024, 6, 1)]
    assert list(hourly["hour"]) == [23, 0]
    assert list(hourly[COL_TOTAL]) == [15, 75]


def test_bug02_loader_and_features_handle_invalid_and_empty_csv(tmp_path: Path) -> None:
    """BUG-02: Non-numeric strings, blank cells, NaT timestamps, and empty CSV must not crash or warn."""
    dirty_csv = tmp_path / "dirty.csv"
    dirty_csv.write_text(
        "_id,Timestamp,Redemption Count,Sales Count\n"
        "1,2024-07-06T08:00:00,10,5\n"
        "2,not-a-timestamp,10,5\n"
        "3,2024-07-06T08:15:00,abc,5\n"
        "4,2024-07-06T08:30:00,10,\n"
        "5,2024-07-06 08:45:00,20,15\n",
        encoding="utf-8",
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        df_dirty, rep_dirty = load_and_validate_data(dirty_csv)
    bad_warns = [w for w in caught if issubclass(w.category, (UserWarning, RuntimeWarning))]
    assert bad_warns == []
    assert rep_dirty["raw_row_count"] == 5
    assert rep_dirty["loaded_row_count"] == 2
    assert rep_dirty["unparseable_timestamps"] == 1
    assert rep_dirty["invalid_redemptions"] == 1
    assert rep_dirty["invalid_sales"] == 1
    assert rep_dirty["invalid_rows_excluded"] == 3
    assert int(df_dirty[COL_TOTAL].sum()) == 50

    # Empty CSV (header only)
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("_id,Timestamp,Redemption Count,Sales Count\n", encoding="utf-8")
    with warnings.catch_warnings(record=True) as caught_empty:
        warnings.simplefilter("always")
        df_empty, rep_empty = load_and_validate_data(empty_csv)
    bad_empty_warns = [w for w in caught_empty if issubclass(w.category, (UserWarning, RuntimeWarning))]
    assert bad_empty_warns == []
    assert df_empty.empty
    assert rep_empty["loaded_row_count"] == 0
    assert rep_empty["iqr_upper_fence"] is None

    # Direct engineer_features call with NaN/NaT
    raw_with_nan = pd.DataFrame(
        {
            "source_id": pd.Series([1, 2, 3], dtype="Int32"),
            COL_TIMESTAMP: [pd.Timestamp("2024-07-06 08:00:00"), pd.NaT, pd.Timestamp("2024-07-06 08:30:00")],
            COL_SALES: [5.0, 5.0, np.nan],
            COL_REDEMPTIONS: [5.0, 5.0, 5.0],
            COL_IS_MISSING_SLOT: [False, False, False],
        }
    )
    feat_clean, _ = engineer_features(raw_with_nan, proxy_benchmark=100.0)
    assert len(feat_clean) == 1
    assert int(feat_clean.iloc[0][COL_TOTAL]) == 10


def test_bug04_bug05_interval_start_unified_in_peaks_rolling_and_filter() -> None:
    """BUG-04 & BUG-05: top daily peaks, rolling daily trends, and date filters use interval_start."""
    ts = pd.Series(
        [
            pd.Timestamp("2024-06-01 00:00:00"),  # belongs to 2024-05-31 23:45
            pd.Timestamp("2024-06-01 00:15:00"),  # belongs to 2024-06-01 00:00
        ]
    )
    df = pd.DataFrame(
        {
            "source_id": pd.Series([1, 2], dtype="Int32"),
            COL_TIMESTAMP: ts,
            COL_SALES: [100, 10],
            COL_REDEMPTIONS: [50, 5],
            COL_IS_MISSING_SLOT: [False, False],
            COL_IS_BATCH_SYNC: [False, False],
        }
    )
    feat, _ = engineer_features(df, proxy_benchmark=200.0)

    peaks = compute_top_daily_peaks(feat, n=5)
    assert list(peaks["date"]) == [date(2024, 5, 31), date(2024, 6, 1)]
    assert list(peaks[COL_TOTAL]) == [150, 15]

    rolling = compute_rolling_daily_trends(feat)
    assert list(rolling[COL_TIMESTAMP].dt.date) == [date(2024, 5, 31), date(2024, 6, 1)]
    assert list(rolling[COL_TOTAL]) == [150, 15]

    # Filtering for 2024-05-31 only must capture the 2024-06-01 00:00 interval_end row
    may_only = filter_data(feat, start_date=date(2024, 5, 31), end_date=date(2024, 5, 31))
    assert len(may_only) == 1
    assert int(may_only.iloc[0][COL_TOTAL]) == 150

    jun_only = filter_data(feat, start_date=date(2024, 6, 1), end_date=date(2024, 6, 1))
    assert len(jun_only) == 1
    assert int(jun_only.iloc[0][COL_TOTAL]) == 15


def test_bug06_timeline_envelope_preserves_max_and_all_batch_sync_spikes() -> None:
    """BUG-06: 15-min envelope downsampling must preserve global max and 100% of flagged spikes."""
    n = 15_000
    ts = pd.date_range("2023-01-01 00:00:00", periods=n, freq="15min")
    sales = np.full(n, 5, dtype="int32")
    reds = np.full(n, 5, dtype="int32")
    is_sync = np.zeros(n, dtype=bool)
    is_p995 = np.zeros(n, dtype=bool)

    spike_positions = np.linspace(13, n - 17, 36, dtype=int)
    for k, pos in enumerate(spike_positions):
        sales[pos] = 1500 + k
        reds[pos] = 1500 + k
        is_sync[pos] = True
        is_p995[pos] = True
    # Place exact 14,445 max at an awkward prime index
    max_pos = 7331
    sales[max_pos] = 7229
    reds[max_pos] = 7216
    is_sync[max_pos] = True
    is_p995[max_pos] = True

    df = pd.DataFrame(
        {
            "source_id": pd.Series(range(1, n + 1), dtype="Int32"),
            COL_TIMESTAMP: ts,
            COL_SALES: sales,
            COL_REDEMPTIONS: reds,
            COL_IS_MISSING_SLOT: False,
            COL_IS_BATCH_SYNC: is_sync,
            COL_IS_ANOMALY_P995: is_p995,
        }
    )
    feat, bench = engineer_features(df, proxy_benchmark=1000.0)
    fig = build_timeline_chart(feat, granularity="15-minute", proxy_benchmark=bench)
    trace_x = pd.DatetimeIndex(fig.data[0].x)
    trace_y = np.asarray(fig.data[0].y, dtype=float)

    assert len(trace_y) < n
    assert float(trace_y.max()) == pytest.approx(14_445.0)
    flagged_ts = pd.DatetimeIndex(feat.loc[feat[COL_IS_BATCH_SYNC], COL_TIMESTAMP])
    assert flagged_ts.isin(trace_x).all()


def test_bug06_real_dataset_preserves_max_14445_and_36_bursts() -> None:
    """BUG-06 on real CSV (skipped if CSV missing): max 14,445 and 36/36 bursts preserved."""
    from src.config import DATA_PATH

    if not DATA_PATH.exists():
        pytest.skip("Raw CSV not present in CI")
    raw_df, rep = load_and_validate_data(DATA_PATH, fill_missing_zeros=False)
    feat, bench = engineer_features(raw_df)
    fig = build_timeline_chart(feat, granularity="15-minute", proxy_benchmark=bench)
    trace_x = pd.DatetimeIndex(fig.data[0].x)
    trace_y = np.asarray(fig.data[0].y, dtype=float)
    assert float(trace_y.max()) == pytest.approx(14_445.0)
    flagged_ts = pd.DatetimeIndex(feat.loc[feat[COL_IS_BATCH_SYNC], COL_TIMESTAMP])
    assert len(flagged_ts) == rep["suspected_batch_sync_count"]
    assert flagged_ts.isin(trace_x).all()


def test_bug07_missingness_and_duplicate_timestamp_completeness(tmp_path: Path) -> None:
    """BUG-07: Duplicate timestamps must not inflate daytime_coverage_pct, and 06:00 is overnight."""
    dup_df = pd.DataFrame(
        {
            COL_TIMESTAMP: [
                pd.Timestamp("2024-06-01 06:00:00"),  # interval_start 05:45 (overnight)
                pd.Timestamp("2024-06-01 06:15:00"),  # interval_start 06:00 (daytime)
                pd.Timestamp("2024-06-01 06:15:00"),  # duplicate daytime row
                pd.Timestamp("2024-06-01 06:15:00"),  # duplicate daytime row
            ],
            COL_IS_MISSING_SLOT: [False, False, False, False],
        }
    )
    comp = compute_year_completeness(dup_df)
    assert len(comp) == 1
    assert int(comp.loc[0, "observed_slots"]) == 2
    # Only 1 unique daytime slot out of 366 * 72 = 26,352 expected daytime slots
    expected_day = 366 * 72
    assert comp.loc[0, "daytime_coverage_pct"] == pytest.approx(
        round(1 / expected_day * 100.0, 2)
    )

    # Confirm loader does not attach redundant interval-end COL_IS_DAYTIME
    csv_path = tmp_path / "mini.csv"
    csv_path.write_text(
        "_id,Timestamp,Redemption Count,Sales Count\n1,2024-06-01T06:00:00,2,3\n",
        encoding="utf-8",
    )
    loaded, _ = load_and_validate_data(csv_path)
    assert COL_IS_DAYTIME not in loaded.columns


def test_bug10_generate_alerts_handles_none_values() -> None:
    """BUG-10: generate_alerts must not raise TypeError when optional KPI metrics are None."""
    kpis_partial_none = {
        "row_count": 100,
        "high_load_pct": 12.5,
        "peak_strain_hours": 60.0,
        "peak_strain_intervals": 240,
        "peak_strain_excl_sync_hours": None,
        "peak_strain_runs_ge_30m": None,
        "sustained_low_activity_pct": 25.0,
        "daytime_low_activity_pct": None,
        "batch_sync_count": 2,
        "operational_variability_cv": 1.8,
        "operational_variability_cv_excl_spikes": None,
        "qcd_activity": None,
    }
    alerts = generate_alerts(kpis_partial_none)
    assert len(alerts) == 5
    assert any("N/A" in a["message"] for a in alerts)


def test_review_nonfinite_inf_values_excluded_cleanly(tmp_path: Path) -> None:
    """Non-finite inf/-inf counts must be excluded cleanly in loader and engineer_features."""
    inf_csv = tmp_path / "inf.csv"
    inf_csv.write_text(
        "_id,Timestamp,Redemption Count,Sales Count\n"
        "1,2024-07-06 08:00:00,inf,5\n"
        "2,2024-07-06 08:15:00,10,-inf\n"
        "3,2024-07-06 08:30:00,12,8\n",
        encoding="utf-8",
    )
    df_inf, rep_inf = load_and_validate_data(inf_csv)
    assert rep_inf["raw_row_count"] == 3
    assert rep_inf["loaded_row_count"] == 1
    assert rep_inf["invalid_redemptions"] == 1
    assert rep_inf["invalid_sales"] == 1
    assert rep_inf["invalid_rows_excluded"] == 2
    assert int(df_inf[COL_TOTAL].sum()) == 20

    raw_inf_df = pd.DataFrame(
        {
            COL_TIMESTAMP: [
                pd.Timestamp("2024-07-06 08:00:00"),
                pd.Timestamp("2024-07-06 08:15:00"),
            ],
            COL_SALES: [float("inf"), 5.0],
            COL_REDEMPTIONS: [10.0, 5.0],
            COL_IS_MISSING_SLOT: [False, False],
        }
    )
    feat_inf, _ = engineer_features(raw_inf_df)
    assert len(feat_inf) == 1
    assert int(feat_inf[COL_TOTAL].sum()) == 10


def test_review_envelope_downsampling_handles_same_bucket_nan_and_nullable_flags() -> None:
    """Bucket containing both NaN and a peak must still retain the true min/max and flagged rows."""
    n = 10_001
    ts = pd.date_range("2024-01-01 00:00:00", periods=n, freq="15min")
    totals = np.full(n, 10.0, dtype="float64")
    totals[100] = np.nan
    totals[101] = 9999.0  # Same bucket as NaN!
    is_sync = pd.Series([pd.NA] * n, dtype="boolean")
    is_sync.iloc[500] = True
    totals[500] = 5555.0

    df = pd.DataFrame(
        {
            COL_TIMESTAMP: ts,
            COL_TOTAL: totals,
            COL_SALES: 5.0,
            COL_REDEMPTIONS: 5.0,
            COL_IS_BATCH_SYNC: is_sync,
            COL_IS_ANOMALY_P995: np.zeros(n, dtype=bool),
        }
    )
    ds = _downsample_envelope_with_spikes(df)
    assert float(ds[COL_TOTAL].max()) == pytest.approx(9999.0)
    assert ts[500] in set(ds[COL_TIMESTAMP])


def test_review_csv_download_bytes_matches_aggregate_data() -> None:
    """Lazy CSV export helper must return valid UTF-8 CSV matching aggregate_data()."""
    from src.config import DATA_PATH

    if not DATA_PATH.exists():
        pytest.skip("Raw CSV not present in CI")
    import io

    import app as ferry_app

    raw_df, _ = load_and_validate_data(DATA_PATH, fill_missing_zeros=False)
    interval_starts = raw_df[COL_TIMESTAMP] - pd.Timedelta(minutes=15)
    start_str = str(interval_starts.min().date())
    end_str = str(interval_starts.max().date())
    csv_bytes = ferry_app.get_csv_download_bytes(
        fill_missing_zeros=False,
        cap_percentile=99.0,
        high_util_pct=75.0,
        strain_pct=90.0,
        low_activity_pct=1.0,
        sustained_slots=4,
        start_date_str=start_str,
        end_date_str=end_str,
        seasons_key=("Winter", "Spring", "Summer", "Fall"),
        day_types_key=("Weekday", "Weekend"),
        time_band="All hours",
        granularity="Daily",
    )
    parsed = pd.read_csv(io.BytesIO(csv_bytes))
    assert len(parsed) == 3882
    assert int(parsed[COL_TOTAL].sum()) == 25_757_344


def test_efficiency_band_boundaries_on_interval_start() -> None:
    """Efficiency bands classify strictly on interval_start (timestamp - 15 min)."""
    ts = pd.Series(
        [
            pd.Timestamp("2024-07-06 00:00:00"),  # start 2024-07-05 23:45 -> Evening (18–23)
            pd.Timestamp("2024-07-06 00:15:00"),  # start 2024-07-06 00:00 -> Overnight (00–05)
            pd.Timestamp("2024-07-06 06:00:00"),  # start 2024-07-06 05:45 -> Overnight (00–05)
            pd.Timestamp("2024-07-06 06:15:00"),  # start 2024-07-06 06:00 -> Morning (06–11)
            pd.Timestamp("2024-07-06 12:00:00"),  # start 2024-07-06 11:45 -> Morning (06–11)
            pd.Timestamp("2024-07-06 12:15:00"),  # start 2024-07-06 12:00 -> Afternoon (12–17)
            pd.Timestamp("2024-07-06 18:00:00"),  # start 2024-07-06 17:45 -> Afternoon (12–17)
            pd.Timestamp("2024-07-06 18:15:00"),  # start 2024-07-06 18:00 -> Evening (18–23)
        ]
    )
    df = pd.DataFrame(
        {
            "source_id": pd.Series(range(1, 9), dtype="Int32"),
            COL_TIMESTAMP: ts,
            COL_SALES: [0, 1, 2, 10, 20, 30, 40, 5],
            COL_REDEMPTIONS: [0, 1, 2, 15, 25, 35, 45, 5],
            COL_IS_MISSING_SLOT: [False] * 8,
            COL_IS_ANOMALY_P995: [False] * 8,
            COL_IS_BATCH_SYNC: [False] * 8,
        }
    )
    feat, _ = engineer_features(df, proxy_benchmark=100.0, idle_pct=5.0)
    assert list(feat["efficiency_band"]) == [
        "Evening (18–23)",
        "Overnight (00–05)",
        "Overnight (00–05)",
        "Morning (06–11)",
        "Morning (06–11)",
        "Afternoon (12–17)",
        "Afternoon (12–17)",
        "Evening (18–23)",
    ]

    # Filtering across every band (including fallback without precomputed column)
    for band in EFFICIENCY_BAND_ORDER:
        sub = filter_data(feat, time_band=band)
        assert len(sub) == 2
        assert set(sub["efficiency_band"]) == {band}
        sub_fallback = filter_data(feat.drop(columns=["efficiency_band"]), time_band=band)
        assert len(sub_fallback) == 2

    # Summary table ordering, exact totals, zero-sum safety, and empty safety
    summary = compute_efficiency_band_summary(feat)
    assert list(summary["efficiency_band"]) == EFFICIENCY_BAND_ORDER
    assert list(summary["slots"]) == [2, 2, 2, 2]
    assert list(summary["total_sum"]) == [6, 70, 150, 10]
    assert int(summary["total_sum"].sum()) == int(feat[COL_TOTAL].sum())
    assert summary["share_of_total_pct"].sum() == pytest.approx(100.0, abs=0.02)

    zero_df = feat.iloc[0:1].copy()  # sales=0, red=0
    zero_summary = compute_efficiency_band_summary(zero_df)
    assert len(zero_summary) == 1
    assert pd.isna(zero_summary.loc[0, "redemption_share_pct"])

    assert compute_efficiency_band_summary(feat.iloc[0:0]).empty

    # NaN safety: p90_total ignores NaN rather than poisoning the entire band,
    # and an all-NaN band returns NaN cleanly without error.
    nan_df = feat.copy()
    nan_df[COL_TOTAL] = nan_df[COL_TOTAL].astype("float64")
    nan_df.loc[nan_df["efficiency_band"] == "Morning (06–11)", COL_TOTAL] = [25.0, float("nan")]
    nan_df.loc[nan_df["efficiency_band"] == "Evening (18–23)", COL_TOTAL] = float("nan")
    nan_summary = compute_efficiency_band_summary(nan_df).set_index("efficiency_band")
    assert nan_summary.loc["Morning (06–11)", "p90_total"] == pytest.approx(25.0)
    assert pd.isna(nan_summary.loc["Evening (18–23)", "p90_total"])

    # Chart smoke + empty safety
    assert build_efficiency_band_chart(summary) is not None
    assert build_efficiency_band_chart(summary.iloc[0:0]) is not None

    # Distribution chart annotations have non-zero xshift padding away from vertical lines
    dist_fig = build_distribution_chart(feat, iqr_upper=50.0, proxy_benchmark=70.0)
    assert len(dist_fig.layout.annotations) == 2
    xshifts = {ann.text: ann.xshift for ann in dist_fig.layout.annotations}
    assert any("P99" in k and v < 0 for k, v in xshifts.items())
    assert any("IQR" in k and v > 0 for k, v in xshifts.items())


def test_client_brief_metric_mapping_complete() -> None:
    """All 9 client-brief terms must be present in CLIENT_BRIEF_METRIC_MAPPING."""
    required = {
        "Total Activity Load",
        "Redemption Pressure Ratio",
        "Operational Load Index",
        "Idle Capacity Indicator",
        "Capacity Utilization Ratio",
        "Congestion Pressure Index",
        "Idle Capacity %",
        "Peak Strain Duration",
        "Operational Variability Score",
    }
    present = {row["brief_term"] for row in CLIENT_BRIEF_METRIC_MAPPING}
    assert required == present
    assert all(row["scope_limit"].strip() for row in CLIENT_BRIEF_METRIC_MAPPING)
