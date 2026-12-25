"""Streamlit dashboard: Ferry Activity & Operational Efficiency Analytics."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.charts import (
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
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_NET_BALANCE,
    COL_REDEMPTION_SHARE,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    DEFAULT_CAPACITY_PERCENTILE,
    DEFAULT_HIGH_UTIL_THRESHOLD_PCT,
    DEFAULT_LOW_ACTIVITY_THRESHOLD_PCT,
    DEFAULT_STRAIN_THRESHOLD_PCT,
    DEFAULT_SUSTAINED_LOW_SLOTS,
    KPI_METADATA,
    SEASON_ORDER,
    TIME_BAND_OPTIONS,
)
from src.data_loader import (
    compute_year_completeness,
    load_and_validate_data,
    summarize_missing_gaps,
)
from src.features import (
    aggregate_data,
    compute_efficiency_band_summary,
    compute_hourly_profile,
    compute_proxy_benchmark,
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

st.set_page_config(
    page_title="Toronto Island Ferry Analytics",
    page_icon="⛴️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(max_entries=2, show_spinner=False)
def get_base_data(fill_missing_zeros: bool):
    """Cache raw validated CSV loading keyed by missing-slot policy."""
    return load_and_validate_data(fill_missing_zeros=fill_missing_zeros)


@st.cache_data(max_entries=4, show_spinner=False)
def get_featured_data(
    fill_missing_zeros: bool,
    cap_percentile: float,
    high_util_pct: float,
    strain_pct: float,
    low_activity_pct: float,
    sustained_slots: int,
):
    """Cache feature engineering keyed on all threshold & data parameters."""
    raw_df, _ = get_base_data(fill_missing_zeros=fill_missing_zeros)
    base_benchmark = compute_proxy_benchmark(raw_df, percentile=cap_percentile)
    return engineer_features(
        raw_df,
        proxy_benchmark=base_benchmark,
        high_util_pct=high_util_pct,
        strain_pct=strain_pct,
        idle_pct=low_activity_pct,
        sustained_idle_slots=sustained_slots,
    )


@st.cache_data(max_entries=4, show_spinner=False)
def get_csv_download_bytes(
    fill_missing_zeros: bool,
    cap_percentile: float,
    high_util_pct: float,
    strain_pct: float,
    low_activity_pct: float,
    sustained_slots: int,
    start_date_str: str,
    end_date_str: str,
    seasons_key: tuple[str, ...],
    day_types_key: tuple[str, ...],
    time_band: str,
    granularity: str,
) -> bytes:
    """Lazily serialize and cache CSV export bytes keyed by lightweight filter primitives."""
    featured_df, _ = get_featured_data(
        fill_missing_zeros=fill_missing_zeros,
        cap_percentile=cap_percentile,
        high_util_pct=high_util_pct,
        strain_pct=strain_pct,
        low_activity_pct=low_activity_pct,
        sustained_slots=sustained_slots,
    )
    filtered_df = filter_data(
        featured_df,
        start_date=start_date_str,
        end_date=end_date_str,
        seasons=seasons_key,
        day_types=day_types_key,
        time_band=None if time_band == "All hours" else time_band,
    )
    export_df = aggregate_data(filtered_df, granularity=granularity)
    return export_df.to_csv(index=False).encode("utf-8")


def main() -> None:
    st.title("⛴️ Ferry Activity & Operational Efficiency Analytics")
    st.caption(
        "Jack Layton Ferry Terminal, Toronto (Centre Island · Hanlan's Point · Ward's Island) — "
        "**Ticket-transaction proxy dashboard** (no route, vessel capacity, staffing, or cost data)."
    )

    with st.sidebar:
        st.header("Data & Filter Controls")
        fill_zeros = st.checkbox(
            "Fill missing 15-min slots with 0",
            value=False,
            help=(
                "Absent 15-min slots are predominantly overnight. "
                "Keep unchecked unless you explicitly want absent slots imputed as zero."
            ),
        )
        if fill_zeros:
            st.warning("Absent 15-min slots are imputed as **0** (includes overnight closures).")

    try:
        raw_df, quality_report = get_base_data(fill_missing_zeros=fill_zeros)
    except (FileNotFoundError, ValueError, OSError, pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        st.error(f"Could not load ferry dataset: {exc}")
        st.stop()

    if raw_df.empty:
        st.error("Loaded ferry dataset contains zero valid records.")
        st.stop()

    miss_global = quality_report["missingness_breakdown"]
    interval_starts = raw_df[COL_TIMESTAMP] - pd.Timedelta(minutes=15)
    min_date = interval_starts.min().date()
    max_date = interval_starts.max().date()

    with st.sidebar:
        st.caption(
            f"Missing slots: **{quality_report['missing_15min_pct']:.2f}%** "
            f"({miss_global['overnight_missing_pct']:.2f}% overnight vs "
            f"{miss_global['daytime_missing_pct']:.2f}% daytime)."
        )
        date_selection = st.date_input(
            "Date Range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
        if isinstance(date_selection, tuple):
            if len(date_selection) == 2:
                start_date, end_date = date_selection
            elif len(date_selection) == 1:
                start_date, end_date = date_selection[0], date_selection[0]
            else:
                start_date, end_date = min_date, max_date
        elif date_selection is None:
            start_date, end_date = min_date, max_date
        else:
            start_date, end_date = date_selection, date_selection

        seasons = st.multiselect("Season", options=SEASON_ORDER, default=SEASON_ORDER)
        day_types = st.multiselect(
            "Day Type", options=["Weekday", "Weekend"], default=["Weekday", "Weekend"]
        )
        time_band = st.selectbox(
            "Time Band",
            options=TIME_BAND_OPTIONS,
            index=0,
        )
        granularity = st.selectbox(
            "Timeline Granularity", options=["Daily", "Hourly", "15-minute"], index=0
        )
        show_rolling = st.checkbox(
            "Overlay 7d / 30d rolling means (Daily)", value=True
        )

        st.divider()
        st.subheader("Proxy Thresholds")
        cap_percentile = st.slider(
            "Proxy Benchmark Percentile",
            min_value=90.0,
            max_value=99.9,
            value=DEFAULT_CAPACITY_PERCENTILE,
            step=0.1,
            help="Observed 15-min Combined Transactions percentile used as the proxy ceiling.",
        )
        high_util_pct = st.slider(
            "High-Activity Threshold (% of benchmark)",
            min_value=50,
            max_value=100,
            value=int(DEFAULT_HIGH_UTIL_THRESHOLD_PCT),
        )
        strain_pct = st.slider(
            "Peak Strain Threshold (% of benchmark)",
            min_value=60,
            max_value=120,
            value=int(DEFAULT_STRAIN_THRESHOLD_PCT),
        )
        low_activity_pct = st.slider(
            "Low-Activity Threshold (% of benchmark)",
            min_value=0.5,
            max_value=25.0,
            value=float(DEFAULT_LOW_ACTIVITY_THRESHOLD_PCT),
            step=0.5,
        )
        sustained_slots = st.number_input(
            "Sustained Low-Activity Slots (×15 min)",
            min_value=2,
            max_value=16,
            value=DEFAULT_SUSTAINED_LOW_SLOTS,
            help="Minimum consecutive low-activity 15-min intervals (4 = 1 hour).",
        )

    if start_date > end_date:
        st.error(
            "Invalid date range: **Start date** is after **End date**. Fix it in the sidebar."
        )
        st.stop()

    featured_df, benchmark = get_featured_data(
        fill_missing_zeros=fill_zeros,
        cap_percentile=float(cap_percentile),
        high_util_pct=float(high_util_pct),
        strain_pct=float(strain_pct),
        low_activity_pct=float(low_activity_pct),
        sustained_slots=int(sustained_slots),
    )

    filtered_df = filter_data(
        featured_df,
        start_date=start_date,
        end_date=end_date,
        seasons=seasons,
        day_types=day_types,
        time_band=None if time_band == "All hours" else time_band,
    )

    st.info(
        f"**Active Filter:** {start_date} to {end_date} · "
        f"Seasons: {', '.join(seasons) if seasons else 'None'} · "
        f"Day types: {', '.join(day_types) if day_types else 'None'} · "
        f"Time band: {time_band} · "
        f"Rows: **{len(filtered_df):,}** · "
        f"Benchmark (P{cap_percentile:.1f}): **{benchmark:,.1f} tx/15-min**"
    )

    if filtered_df.empty:
        st.warning(
            "No records match your current selection. "
            "Select at least one Season, Day Type, or a wider Date Range."
        )
        st.stop()

    kpis = calculate_kpis(filtered_df, proxy_benchmark=benchmark)
    alerts = generate_alerts(kpis)
    insights = generate_insights(filtered_df, kpis)
    agg_df = aggregate_data(filtered_df, granularity=granularity)
    rolling_df = compute_rolling_daily_trends(filtered_df)
    hourly_df = compute_hourly_profile(filtered_df)
    yearly_df = compute_yearly_summary(filtered_df)

    tab_overview, tab_heatmaps, tab_patterns, tab_anomalies, tab_method = st.tabs(
        [
            "Overview & Timeline",
            "Activity & Low-Activity Heatmaps",
            "Patterns & Distributions",
            "Anomalies & Data Quality",
            "Methodology & Limits",
        ]
    )

    with tab_overview:
        # Phase 1: Explicitly separate Sales, Redemptions, and Combined Transactions
        st.warning(
            f"**Double-Counting Notice (Current Filter):** "
            f"Sales = **{kpis['sales_sum']:,}** · "
            f"Redemptions = **{kpis['redemptions_sum']:,}** · "
            f"Combined Transactions (Sales + Redemptions) = **{kpis['total_activity_sum']:,}**. "
            "Adding sales and redemptions counts *both* purchase and scan events — **not unique passengers**."
        )

        c1, c2, c3, c4, c5 = st.columns(5)
        with c1:
            st.metric(
                "Activity Intensity Index",
                f"{kpis['activity_intensity_index']:.1f} / 100",
                help=(
                    f"{KPI_METADATA['activity_intensity_index']['formula']} — "
                    f"{KPI_METADATA['activity_intensity_index']['limit']}"
                ),
            )
            st.caption(
                f"Median: {kpis['activity_intensity_median']:.1f} · "
                f"P90: {kpis['activity_intensity_p90']:.1f}"
            )
        with c2:
            st.metric(
                "Low-Activity Interval %",
                f"{kpis['low_activity_pct']:.1f}%",
                help=(
                    f"{KPI_METADATA['low_activity_interval_pct']['formula']} — "
                    f"{KPI_METADATA['low_activity_interval_pct']['limit']}"
                ),
            )
            day_txt = (
                f"{kpis['daytime_low_activity_pct']:.1f}% daytime"
                if kpis["daytime_low_activity_pct"] is not None
                else "no daytime rows"
            )
            st.caption(f"{kpis['sustained_low_activity_pct']:.1f}% sustained · {day_txt}")
        with c3:
            st.metric(
                "Peak Strain Duration",
                f"{kpis['peak_strain_hours']:,.1f} hrs",
                help=(
                    f"{KPI_METADATA['peak_strain_duration']['formula']} — "
                    f"{KPI_METADATA['peak_strain_duration']['limit']}"
                ),
            )
            st.caption(
                f"{kpis['peak_strain_excl_sync_hours']:,.1f} hrs excl. sync · "
                f"{kpis['peak_strain_runs_ge_30m']:,} runs ≥30m"
            )
        with c4:
            st.metric(
                "Variability (CV)",
                f"{kpis['operational_variability_cv']:.2f}",
                help=(
                    f"{KPI_METADATA['operational_variability']['formula']} — "
                    f"{KPI_METADATA['operational_variability']['limit']}"
                ),
            )
            st.caption(
                f"{kpis['operational_variability_cv_excl_spikes']:.2f} excl. sync · "
                f"QCD: {kpis['qcd_activity']:.2f}"
            )
        with c5:
            red_share_str = (
                f"{kpis['redemption_share_pct']:.1f}%"
                if kpis["redemption_share_pct"] is not None
                else "N/A"
            )
            st.metric(
                "Redemption Share",
                red_share_str,
                help=(
                    f"{KPI_METADATA['redemption_share']['formula']} — "
                    f"{KPI_METADATA['redemption_share']['limit']}"
                ),
            )
            st.caption(f"Net balance (S−R): {kpis['net_ticket_balance_sum']:+,}")

        st.plotly_chart(
            build_timeline_chart(
                agg_df,
                granularity=granularity,
                proxy_benchmark=benchmark,
                rolling_df=rolling_df if (granularity == "Daily" and show_rolling) else None,
            ),
            width="stretch",
        )

        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("Threshold Alerts")
            for alert in alerts:
                fn = getattr(st, alert["level"], st.info)
                fn(f"**{alert['title']}:** {alert['message']}")
        with col_b:
            st.subheader("Plain-Language Insights")
            for item in insights:
                st.markdown(f"- {item}")

        st.download_button(
            label=f"Download {granularity} Aggregated Data (CSV)",
            data=lambda: get_csv_download_bytes(
                fill_missing_zeros=fill_zeros,
                cap_percentile=float(cap_percentile),
                high_util_pct=float(high_util_pct),
                strain_pct=float(strain_pct),
                low_activity_pct=float(low_activity_pct),
                sustained_slots=int(sustained_slots),
                start_date_str=str(start_date),
                end_date_str=str(end_date),
                seasons_key=tuple(seasons),
                day_types_key=tuple(day_types),
                time_band=time_band,
                granularity=granularity,
            ),
            file_name=f"ferry_transactions_{granularity.lower().replace('-', '')}.csv",
            mime="text/csv",
        )

    with tab_heatmaps:
        st.plotly_chart(build_congestion_heatmap(filtered_df), width="stretch")
        st.plotly_chart(build_idle_heatmap(filtered_df), width="stretch")
        st.caption(
            "Heatmaps use the **clipped Activity Intensity Index (0–100, no RPR)** so low-volume "
            "Winter intervals are no longer inflated by zero-sales ratios."
        )

    with tab_patterns:
        st.plotly_chart(build_rolling_trend_chart(rolling_df), width="stretch")

        c_left, c_right = st.columns(2)
        with c_left:
            st.plotly_chart(build_hourly_mean_median_chart(hourly_df), width="stretch")
            st.plotly_chart(build_seasonal_comparison_chart(filtered_df), width="stretch")
            st.plotly_chart(build_yearly_trend_chart(yearly_df), width="stretch")
            q1_f = float(filtered_df[COL_TOTAL].quantile(0.25))
            q3_f = float(filtered_df[COL_TOTAL].quantile(0.75))
            filtered_iqr_upper = q3_f + 1.5 * (q3_f - q1_f)
            st.plotly_chart(
                build_distribution_chart(
                    filtered_df,
                    iqr_upper=filtered_iqr_upper,
                    proxy_benchmark=benchmark,
                ),
                width="stretch",
            )
        with c_right:
            st.plotly_chart(build_weekday_weekend_chart(filtered_df), width="stretch")
            st.plotly_chart(build_summer_offseason_chart(filtered_df), width="stretch")
            st.plotly_chart(build_yoy_change_chart(yearly_df), width="stretch")
            st.plotly_chart(
                build_sales_redemptions_scatter(
                    filtered_df,
                    pearson_r=kpis["pearson_sales_redemptions"],
                    spearman_rho=kpis["spearman_sales_redemptions"],
                ),
                width="stretch",
            )

        st.plotly_chart(build_net_balance_trend_chart(yearly_df), width="stretch")
        st.caption(
            "2015 starts May 1, 2015 and 2025 ends Dec 21, 2025 — annual totals and YoY % changes "
            "for partial years are highlighted in amber."
        )

        st.subheader("Operational Efficiency Bands (interval_start)")
        band_df = compute_efficiency_band_summary(filtered_df)
        st.plotly_chart(build_efficiency_band_chart(band_df), width="stretch")
        st.dataframe(
            band_df,
            width="stretch",
            hide_index=True,
            column_config={
                "efficiency_band": st.column_config.TextColumn("Band", width="medium"),
                "slots": st.column_config.NumberColumn("Slots", format="%d"),
                "share_of_slots_pct": st.column_config.NumberColumn("Slot %", format="%.1f%%"),
                "sales_sum": st.column_config.NumberColumn("Sales", format="%d"),
                "redemptions_sum": st.column_config.NumberColumn("Redemp.", format="%d"),
                "total_sum": st.column_config.NumberColumn("Combined", format="%d"),
                "net_balance": st.column_config.NumberColumn("Net (S−R)", format="%d"),
                "share_of_total_pct": st.column_config.NumberColumn("Vol %", format="%.1f%%"),
                "mean_total": st.column_config.NumberColumn("Mean", format="%.1f"),
                "median_total": st.column_config.NumberColumn("Med", format="%.1f"),
                "p90_total": st.column_config.NumberColumn("P90", format="%.0f"),
                "mean_activity_index": st.column_config.NumberColumn("Index", format="%.2f"),
                "low_activity_pct": st.column_config.NumberColumn("Low-Act %", format="%.1f%%"),
                "redemption_share_pct": st.column_config.NumberColumn("Red. %", format="%.1f%%"),
            },
        )

        st.subheader("Top 10 Daily Combined Transaction Peaks (Current Filter)")
        st.dataframe(compute_top_daily_peaks(filtered_df, n=10), width="stretch", hide_index=True)

    with tab_anomalies:
        st.subheader("Data Quality & Missingness Summary (Full Raw Dataset)")
        miss = quality_report["missingness_breakdown"]
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Raw Observed Rows", f"{quality_report['raw_row_count']:,}")
        with q2:
            st.metric("Missing 15-min Slots", f"{quality_report['missing_15min_slots']:,}")
            st.caption(f"{quality_report['missing_15min_pct']:.2f}% of expected timeline")
        with q3:
            st.metric("Daytime Missing (06–23)", f"{miss['daytime_missing_pct']:.2f}%")
            st.caption(f"{miss['daytime_missing']:,} / {miss['daytime_expected']:,} slots")
        with q4:
            st.metric("Overnight Missing (00–05)", f"{miss['overnight_missing_pct']:.2f}%")
            st.caption(f"{miss['overnight_missing']:,} / {miss['overnight_expected']:,} slots")

        st.plotly_chart(build_missingness_split_chart(miss), width="stretch")

        st.subheader("Year-Level Data Completeness (Full Raw Dataset)")
        st.dataframe(
            compute_year_completeness(raw_df),
            width="stretch",
            hide_index=True,
            height=430,
        )

        st.divider()
        st.subheader("Outlier & Anomaly Flags (Current Filter)")
        f1, f2, f3, f4 = st.columns(4)
        f1.metric("IQR Upper Outliers", f"{kpis['anomaly_iqr_count']:,}")
        f2.metric("Modified Z (>3.5)", f"{kpis['anomaly_modz_count']:,}")
        f3.metric("P99.5 Spikes (Flagged)", f"{kpis['anomaly_p995_count']:,}")
        with f4:
            st.metric("Suspected Batch-Sync", f"{kpis['batch_sync_count']:,}")
            st.caption(f"{kpis['batch_sync_in_p995_count']:,} also inside P99.5")

        st.info(
            "All spikes and outliers are **retained and flagged** — zero records are silently "
            "deleted. Suspected batch-sync intervals satisfy Combined Transactions ≥ 2,000 and "
            "|Sales − Redemptions| / Combined ≤ 5%."
        )

        st.plotly_chart(build_anomaly_scatter_chart(filtered_df), width="stretch")

        st.subheader("Spike Sensitivity Analysis (Current Filter)")
        sens = compute_spike_sensitivity(filtered_df, percentile=float(cap_percentile))
        if sens:
            sens_df = pd.DataFrame(
                [
                    {"Scenario": "All Observed Intervals", **sens["with_all_observed"]},
                    {"Scenario": "Excluding Suspected Batch-Sync", **sens["excluding_batch_sync"]},
                ]
            )
            st.dataframe(sens_df, width="stretch", hide_index=True)

        st.subheader("Top 20 Highest-Activity Intervals (Current Filter · Retained & Flagged)")
        top_spikes = filtered_df.nlargest(20, COL_TOTAL)[
            [
                COL_TIMESTAMP,
                COL_SALES,
                COL_REDEMPTIONS,
                COL_TOTAL,
                COL_NET_BALANCE,
                COL_REDEMPTION_SHARE,
                COL_IS_ANOMALY_P995,
                COL_IS_BATCH_SYNC,
            ]
        ].copy()
        top_spikes[COL_REDEMPTION_SHARE] = (top_spikes[COL_REDEMPTION_SHARE] * 100.0).round(1)
        st.dataframe(top_spikes, width="stretch", hide_index=True)

        st.subheader("Largest Missing 15-Minute Slot Gaps (Full Raw Dataset)")
        st.dataframe(summarize_missing_gaps(raw_df).head(15), width="stretch", hide_index=True)

    with tab_method:
        st.subheader("KPI Definitions, Formulas, Units & Limitations")
        table_lines = [
            "| KPI | Formula | Unit | Limitations |",
            "|---|---|---|---|",
        ]
        for meta in KPI_METADATA.values():
            table_lines.append(
                f"| **{meta['label']}** | `{meta['formula']}` | {meta['unit']} | {meta['limit']} |"
            )
        st.markdown("\n".join(table_lines))

        st.subheader("Client-Brief Name Mapping & Scope Table")
        mapping_lines = [
            "| Client-Brief Term | Audited Proxy Metric | Status | Scope Limit / Why External Data Is Needed |",
            "|---|---|---|---|",
        ]
        for row in CLIENT_BRIEF_METRIC_MAPPING:
            mapping_lines.append(
                f"| **{row['brief_term']}** | {row['proxy_metric']} | "
                f"{row['status']} | {row['scope_limit']} |"
            )
        st.markdown("\n".join(mapping_lines))
        st.caption(
            "Time-of-day efficiency bands (`Overnight 00–05`, `Morning 06–11`, "
            "`Afternoon 12–17`, `Evening 18–23`) are classified from `interval_start` "
            "(`timestamp − 15 min`). Vessel occupancy, safety compliance, staffing rosters, "
            "route splits, and cost-savings claims require external operational data not present "
            "in the Toronto Open Data CSV."
        )

        st.subheader("Phase 1 KPI Corrections (Audit Remediation)")
        st.markdown(
            """
            - **Removed unstable `RPR` from congestion/load scoring (kept standalone):**
              `redemption_pressure_ratio = Redemptions / (Sales + 1)` exploded when `Sales = 0`,
              driving **87.3%** of Winter's legacy Load Index despite low Winter volume.
              It is **restored as a standalone diagnostic feature** in `src/features.py` (strictly
              excluded from scoring) and replaced in load scoring by the clipped
              **Activity Intensity Index (0–100)**.
            - **Separated transaction streams:** `Sales`, `Redemptions`, and `Combined Transactions`
              are displayed separately with an explicit double-counting warning.
            - **Renamed `Idle Capacity %` → `Low-Activity Interval %`:** Avoids implying vessel
              capacity or empty seats; default tightened to **1.0% of P99** and broken down by
              daytime (`06–23`) vs overnight (`00–05`).
            - **Added bounded `Redemption Share` (`0–100%`) and `Net Ticket Balance` (`Sales − Redemptions`)**
              as standalone diagnostic indicators.
            - **Spike-aware insights & sensitivity:** CV, std, and peak strain hours are reported
              both *with* and *without* suspected balanced-burst anomalies.
            """
        )

        st.subheader("Critical Data Limitations & License Attribution")
        st.markdown(
            f"""
            - **Activity ≠ Occupancy:** Contains aggregate ticket counts across Jack Layton Ferry
              Terminal — **no route**, **no vessel ID/capacity**, **no staffing**, and **no cost** fields.
            - **Do not claim** physical over-capacity, safety violations, or financial savings.
            - **Missing slots:** `{quality_report['missing_15min_slots']:,}` of
              `{quality_report['expected_15min_slots']:,}` 15-min slots
              (`{quality_report['missing_15min_pct']:.2f}%`) are absent
              (`{miss_global['overnight_missing_pct']:.2f}%` overnight vs
              `{miss_global['daytime_missing_pct']:.2f}%` daytime, classified by `interval_start`);
              `{quality_report['both_zero_rows_observed']:,}` observed rows have both counts equal to 0.
            - **Data attribution:** *Contains information licensed under the
              [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).*
              Derived KPIs and visualizations are independent adaptations and do not imply endorsement
              by the City of Toronto.
            """
        )


if __name__ == "__main__":
    main()
