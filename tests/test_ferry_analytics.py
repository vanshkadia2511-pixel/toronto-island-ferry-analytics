"""Unit tests for feature engineering, KPI formulas, filtering, aggregation, and data loading."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from src.config import (
    COL_IS_BATCH_SYNC,
    COL_IS_MISSING_SLOT,
    COL_IS_SUSTAINED_IDLE,
    COL_LOAD_INDEX,
    COL_PRESSURE_RATIO,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
)
from src.data_loader import load_and_validate_data
from src.features import aggregate_data, engineer_features, filter_data
from src.kpis import calculate_kpis, generate_alerts, generate_insights


def _sample_raw_df() -> pd.DataFrame:
    """Create a synthetic 8-slot chronological DataFrame covering idle and peak states."""
    ts = pd.date_range("2024-07-06 08:00:00", periods=8, freq="15min")  # Saturday (Summer)
    return pd.DataFrame(
        {
            "source_id": range(1, 9),
            COL_TIMESTAMP: ts,
            COL_REDEMPTIONS: [1, 2, 1, 0, 50, 95, 100, 10],
            COL_SALES: [1, 0, 1, 2, 50, 5, 100, 10],
            COL_IS_MISSING_SLOT: [False] * 8,
            COL_IS_BATCH_SYNC: [False] * 8,
        }
    )


def test_feature_formulas_exact() -> None:
    df = _sample_raw_df()
    # Add total column as data_loader would
    df[COL_TOTAL] = df[COL_REDEMPTIONS] + df[COL_SALES]
    feat, bench = engineer_features(
        df,
        proxy_benchmark=200.0,
        high_util_pct=75.0,
        strain_pct=90.0,
        idle_pct=5.0,  # <= 10 tickets is idle
        sustained_idle_slots=4,
    )
    assert bench == 200.0
    # Total Activity = Sales + Redemptions
    assert list(feat[COL_TOTAL]) == [2, 2, 2, 2, 100, 100, 200, 20]

    # Redemption Pressure Ratio = Redemptions / (Sales + 1)
    assert feat.loc[0, COL_PRESSURE_RATIO] == pytest.approx(1 / 2)
    assert feat.loc[1, COL_PRESSURE_RATIO] == pytest.approx(2 / 1)
    assert feat.loc[5, COL_PRESSURE_RATIO] == pytest.approx(95 / 6)

    # Operational Load Index: 0.70 * min(total/bench, 1)*100 + 0.30 * min(rpr/5, 1)*100
    expected_idx_6 = (0.70 * 1.0 + 0.30 * (100 / 101 / 5.0)) * 100.0
    assert feat.loc[6, COL_LOAD_INDEX] == pytest.approx(expected_idx_6)
    # Row 5: total=100 (0.5 util), rpr=95/6 > 5.0 (capped at 1.0)
    assert feat.loc[5, COL_LOAD_INDEX] == pytest.approx((0.70 * 0.5 + 0.30 * 1.0) * 100.0)

    # First 4 consecutive slots have total=2 <= 10 -> sustained idle; last 4 are not
    assert list(feat[COL_IS_SUSTAINED_IDLE]) == [True, True, True, True, False, False, False, False]


def test_kpi_calculations_exact() -> None:
    df = _sample_raw_df()
    df[COL_TOTAL] = df[COL_REDEMPTIONS] + df[COL_SALES]
    feat, bench = engineer_features(
        df,
        proxy_benchmark=100.0,
        high_util_pct=75.0,
        strain_pct=90.0,
        idle_pct=5.0,  # <= 5 tickets is idle
        sustained_idle_slots=4,
    )
    kpis = calculate_kpis(feat, proxy_benchmark=bench)

    # Totals: 2+2+2+2+100+100+200+20 = 428; mean = 53.5
    assert kpis["total_activity_sum"] == 428
    assert kpis["capacity_utilization_proxy"] == pytest.approx(53.5)
    assert kpis["idle_capacity_pct"] == pytest.approx(50.0)
    assert kpis["sustained_idle_pct"] == pytest.approx(50.0)
    # Slots >= 90 tickets: 100, 100, 200 -> 3 slots = 0.75 hours
    assert kpis["peak_strain_intervals"] == 3
    assert kpis["peak_strain_hours"] == pytest.approx(0.75)
    assert kpis["high_load_pct"] == pytest.approx(37.5)
    assert kpis["operational_variability_cv"] > 0


def test_empty_dataframe_handling() -> None:
    empty = _sample_raw_df().iloc[0:0]
    empty[COL_TOTAL] = []
    feat, bench = engineer_features(empty, proxy_benchmark=500.0)
    assert feat.empty
    assert bench == 500.0

    kpis = calculate_kpis(feat, proxy_benchmark=bench)
    assert kpis["row_count"] == 0
    assert kpis["capacity_utilization_proxy"] is None

    alerts = generate_alerts(kpis)
    assert len(alerts) == 1
    assert alerts[0]["level"] == "info"

    insights = generate_insights(feat, kpis)
    assert len(insights) == 1


def test_filter_and_invalid_date_range() -> None:
    df = _sample_raw_df()
    df[COL_TOTAL] = df[COL_REDEMPTIONS] + df[COL_SALES]
    feat, _ = engineer_features(df, proxy_benchmark=100.0)

    # Valid filter
    res = filter_data(feat, start_date=date(2024, 7, 6), end_date=date(2024, 7, 6), seasons=["Summer"], day_types=["Weekend"])
    assert len(res) == 8

    # Empty season selection
    assert filter_data(feat, seasons=[]).empty
    # Mismatched day type (Saturday is Weekend)
    assert filter_data(feat, day_types=["Weekday"]).empty
    # Invalid date range (start > end)
    assert filter_data(feat, start_date=date(2024, 7, 10), end_date=date(2024, 7, 1)).empty


def test_aggregation_granularities() -> None:
    df = _sample_raw_df()
    df[COL_TOTAL] = df[COL_REDEMPTIONS] + df[COL_SALES]
    feat, _ = engineer_features(df, proxy_benchmark=100.0)

    assert len(aggregate_data(feat, "15-minute")) == 8
    hourly = aggregate_data(feat, "Hourly")
    assert len(hourly) == 2
    assert hourly[COL_TOTAL].sum() == feat[COL_TOTAL].sum()
    assert list(hourly[COL_TOTAL]) == [8, 420]

    daily = aggregate_data(feat, "Daily")
    assert len(daily) == 1
    assert int(daily.loc[0, COL_TOTAL]) == 428


def test_loader_preserves_rows_and_respects_missing_slot_option(tmp_path: Path) -> None:
    csv_path = tmp_path / "sample_ferry.csv"
    # Newest first, missing 08:15 slot, plus a large balanced spike
    csv_content = "\n".join(
        [
            "_id,Timestamp,Redemption Count,Sales Count",
            "1,2024-07-06T08:45:00,1500,1500",
            "2,2024-07-06T08:30:00,5,5",
            "3,2024-07-06T08:00:00,2,3",
        ]
    )
    csv_path.write_text(csv_content, encoding="utf-8")

    # Default: do NOT fill missing slot
    df_obs, rep_obs = load_and_validate_data(csv_path, fill_missing_zeros=False)
    assert len(df_obs) == 3
    assert df_obs[COL_TIMESTAMP].is_monotonic_increasing
    assert rep_obs["missing_15min_slots"] == 1
    assert rep_obs["suspected_batch_sync_count"] == 1
    assert int(df_obs[COL_IS_BATCH_SYNC].sum()) == 1  # Flagged, NOT deleted

    # Opt-in zero fill
    df_zero, rep_zero = load_and_validate_data(csv_path, fill_missing_zeros=True)
    assert len(df_zero) == 4
    assert int(df_zero[COL_IS_MISSING_SLOT].sum()) == 1
    assert rep_zero["raw_row_count"] == 3
    assert int(df_zero.loc[df_zero[COL_IS_MISSING_SLOT], COL_TOTAL].iloc[0]) == 0
