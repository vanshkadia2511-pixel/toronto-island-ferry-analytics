"""Streamlit dashboard: Ferry Capacity Utilization & Operational Efficiency Analytics."""

from __future__ import annotations

import streamlit as st

from src.charts import (
    build_anomaly_scatter_chart,
    build_congestion_heatmap,
    build_idle_heatmap,
    build_seasonal_comparison_chart,
    build_summer_offseason_chart,
    build_timeline_chart,
    build_weekday_weekend_chart,
    build_yearly_trend_chart,
)
from src.config import (
    COL_IS_ANOMALY_IQR,
    COL_IS_ANOMALY_MODZ,
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_PRESSURE_RATIO,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    DEFAULT_CAPACITY_PERCENTILE,
    DEFAULT_HIGH_UTIL_THRESHOLD_PCT,
    DEFAULT_IDLE_THRESHOLD_PCT,
    DEFAULT_STRAIN_THRESHOLD_PCT,
    DEFAULT_SUSTAINED_IDLE_SLOTS,
    KPI_METADATA,
    SEASON_ORDER,
)
from src.data_loader import load_and_validate_data, summarize_missing_gaps
from src.features import aggregate_data, compute_proxy_benchmark, engineer_features, filter_data
from src.kpis import calculate_kpis, generate_alerts, generate_insights

st.set_page_config(
    page_title="Toronto Island Ferry Analytics",
    page_icon="⛴️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(show_spinner=False)
def get_base_data(fill_missing_zeros: bool):
    return load_and_validate_data(fill_missing_zeros=fill_missing_zeros)


def main() -> None:
    st.title("⛴️ Ferry Capacity Utilization & Operational Efficiency Analytics")
    st.caption(
        "Jack Layton Ferry Terminal, Toronto (Centre Island · Hanlan's Point · Ward's Island) — "
        "**Ticket activity proxy dashboard** (no route, vessel capacity, staffing, or cost data)."
    )

    # Sidebar — Data options & filters
    with st.sidebar:
        st.header("Data & Filter Controls")
        fill_zeros = st.checkbox(
            "Fill missing 15-min slots with 0",
            value=False,
            help=(
                "About 30% of 15-minute slots are absent from the source CSV. "
                "Keep unchecked unless you explicitly want absent slots treated as zero activity."
            ),
        )
        if fill_zeros:
            st.warning("Absent 15-min slots are currently imputed as **0** (includes overnight/closures).")

    try:
        raw_df, quality_report = get_base_data(fill_missing_zeros=fill_zeros)
    except Exception as exc:
        st.error(f"Could not load ferry dataset: {exc}")
        st.stop()

    min_date = raw_df[COL_TIMESTAMP].min().date()
    max_date = raw_df[COL_TIMESTAMP].max().date()

    with st.sidebar:
        date_selection = st.date_input(
            "Date Range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
        if isinstance(date_selection, tuple) and len(date_selection) == 2:
            start_date, end_date = date_selection
        elif isinstance(date_selection, tuple) and len(date_selection) == 1:
            start_date, end_date = date_selection[0], date_selection[0]
        else:
            start_date, end_date = date_selection, date_selection

        seasons = st.multiselect(
            "Season",
            options=SEASON_ORDER,
            default=SEASON_ORDER,
        )
        day_types = st.multiselect(
            "Day Type",
            options=["Weekday", "Weekend"],
            default=["Weekday", "Weekend"],
        )
        granularity = st.selectbox(
            "Timeline Granularity",
            options=["Daily", "Hourly", "15-minute"],
            index=0,
        )

        st.divider()
        st.subheader("Proxy Thresholds")
        cap_percentile = st.slider(
            "Proxy Capacity Percentile",
            min_value=90.0,
            max_value=99.9,
            value=DEFAULT_CAPACITY_PERCENTILE,
            step=0.1,
            help="Observed 15-min Total Activity percentile used as the denominator proxy.",
        )
        high_util_pct = st.slider(
            "High-Load Threshold (% of proxy)",
            min_value=50,
            max_value=100,
            value=int(DEFAULT_HIGH_UTIL_THRESHOLD_PCT),
        )
        strain_pct = st.slider(
            "Peak Strain Threshold (% of proxy)",
            min_value=60,
            max_value=120,
            value=int(DEFAULT_STRAIN_THRESHOLD_PCT),
        )
        idle_pct = st.slider(
            "Idle Threshold (% of proxy)",
            min_value=1,
            max_value=25,
            value=int(DEFAULT_IDLE_THRESHOLD_PCT),
        )
        sustained_slots = st.number_input(
            "Sustained Idle Slots (×15 min)",
            min_value=2,
            max_value=16,
            value=DEFAULT_SUSTAINED_IDLE_SLOTS,
            help="Minimum consecutive low-activity 15-min intervals (4 = 1 hour).",
        )

    # Validate invalid date order gracefully
    if start_date > end_date:
        st.error("Invalid date range: **Start date** is after **End date**. Please fix it in the sidebar.")
        st.stop()

    # Compute proxy benchmark on full observed dataset so comparisons stay consistent across filters
    base_benchmark = compute_proxy_benchmark(raw_df, percentile=cap_percentile)
    featured_df, benchmark = engineer_features(
        raw_df,
        proxy_benchmark=base_benchmark,
        high_util_pct=float(high_util_pct),
        strain_pct=float(strain_pct),
        idle_pct=float(idle_pct),
        sustained_idle_slots=int(sustained_slots),
    )

    filtered_df = filter_data(
        featured_df,
        start_date=start_date,
        end_date=end_date,
        seasons=seasons,
        day_types=day_types,
    )

    st.info(
        f"**Active Filter:** {start_date} to {end_date} · "
        f"Seasons: {', '.join(seasons) if seasons else 'None'} · "
        f"Day types: {', '.join(day_types) if day_types else 'None'} · "
        f"Rows: **{len(filtered_df):,}** · "
        f"Proxy Benchmark (P{cap_percentile:.1f}): **{benchmark:,.1f} tickets/15-min**"
    )

    if filtered_df.empty:
        st.warning(
            "No records match your current selection. "
            "Try selecting at least one Season, Day Type, or a wider Date Range."
        )
        st.stop()

    kpis = calculate_kpis(filtered_df, proxy_benchmark=benchmark)
    alerts = generate_alerts(kpis)
    insights = generate_insights(filtered_df, kpis)
    agg_df = aggregate_data(filtered_df, granularity=granularity)

    tab_overview, tab_heatmaps, tab_patterns, tab_anomalies, tab_method = st.tabs(
        [
            "Overview & Timeline",
            "Congestion & Idle Heatmaps",
            "Patterns & Comparisons",
            "Anomalies & Data Quality",
            "Methodology & Limits",
        ]
    )

    with tab_overview:
        c1, c2, c3, c4, c5 = st.columns(5)
        with c1:
            st.metric(
                "Capacity Util. (Proxy)",
                f"{kpis['capacity_utilization_proxy']:.1f}%",
                help=f"{KPI_METADATA['capacity_utilization_proxy']['formula']} — {KPI_METADATA['capacity_utilization_proxy']['limit']}",
            )
            st.caption("vs P99 proxy benchmark")
        with c2:
            st.metric(
                "Congestion Pressure",
                f"{kpis['congestion_pressure_index']:.1f} / 100",
                help=f"{KPI_METADATA['congestion_pressure_index']['formula']} — {KPI_METADATA['congestion_pressure_index']['limit']}",
            )
            st.caption("weighted load index")
        with c3:
            st.metric(
                "Idle Capacity (Low Act.)",
                f"{kpis['idle_capacity_pct']:.1f}%",
                help=f"{KPI_METADATA['idle_capacity_pct']['formula']} — {KPI_METADATA['idle_capacity_pct']['limit']}",
            )
            st.caption(f"{kpis['sustained_idle_pct']:.1f}% sustained (≥1 hr)")
        with c4:
            st.metric(
                "Peak Strain Duration",
                f"{kpis['peak_strain_hours']:.1f} hrs",
                help=f"{KPI_METADATA['peak_strain_duration']['formula']} — {KPI_METADATA['peak_strain_duration']['limit']}",
            )
            st.caption(f"{kpis['peak_strain_intervals']:,} slots ≥ strain threshold")
        with c5:
            st.metric(
                "Variability (CV)",
                f"{kpis['operational_variability_cv']:.2f}",
                help=f"{KPI_METADATA['operational_variability']['formula']} — {KPI_METADATA['operational_variability']['limit']}",
            )
            st.caption(f"IQR: {kpis['iqr_activity']:.0f} tickets/slot")

        st.caption(
            f"Totals in selection: **{kpis['total_activity_sum']:,}** total tickets "
            f"(**{kpis['sales_sum']:,}** sales + **{kpis['redemptions_sum']:,}** redemptions) · "
            f"Mean RPR: **{kpis['mean_pressure_ratio']:.2f}**"
        )

        st.plotly_chart(
            build_timeline_chart(agg_df, granularity=granularity, proxy_benchmark=benchmark),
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

        csv_bytes = agg_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label=f"Download {granularity} Aggregated Data (CSV)",
            data=csv_bytes,
            file_name=f"ferry_activity_{granularity.lower().replace('-', '')}.csv",
            mime="text/csv",
        )

    with tab_heatmaps:
        st.plotly_chart(build_congestion_heatmap(filtered_df), width="stretch")
        st.plotly_chart(build_idle_heatmap(filtered_df), width="stretch")
        st.caption(
            "Note: Heatmaps summarize observed 15-minute intervals "
            "(or zero-filled slots if enabled in the sidebar). "
            "Late-night hours may contain fewer observations due to terminal closure."
        )

    with tab_patterns:
        c_left, c_right = st.columns(2)
        with c_left:
            st.plotly_chart(build_weekday_weekend_chart(filtered_df), width="stretch")
            st.plotly_chart(build_seasonal_comparison_chart(filtered_df), width="stretch")
        with c_right:
            st.plotly_chart(build_summer_offseason_chart(filtered_df), width="stretch")
            st.plotly_chart(build_yearly_trend_chart(filtered_df), width="stretch")

        st.caption(
            "2015 starts on May 1, 2015 and 2025 ends on Dec 21, 2025 — "
            "annual totals for both years are partial and highlighted in amber."
        )

    with tab_anomalies:
        st.subheader("Data Quality & Integrity Summary (Raw Dataset)")
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Raw Observed Rows", f"{quality_report['raw_row_count']:,}")
        with q2:
            st.metric("Missing 15-min Slots", f"{quality_report['missing_15min_slots']:,}")
            st.caption(f"{quality_report['missing_15min_pct']:.2f}% of expected timeline")
        q3.metric("Duplicate Timestamps", f"{quality_report['duplicate_timestamps']:,}")
        q4.metric("Unparseable Timestamps", f"{quality_report['unparseable_timestamps']:,}")

        q5, q6, q7, q8 = st.columns(4)
        q5.metric("IQR Upper Outliers", f"{int(filtered_df[COL_IS_ANOMALY_IQR].sum()):,}")
        q6.metric("Modified Z (>3.5) Outliers", f"{int(filtered_df[COL_IS_ANOMALY_MODZ].sum()):,}")
        q7.metric("P99.5 Spikes (Flagged)", f"{int(filtered_df[COL_IS_ANOMALY_P995].sum()):,}")
        q8.metric("Suspected Batch-Sync", f"{int(filtered_df[COL_IS_BATCH_SYNC].sum()):,}")

        st.info(
            "All spikes and outliers are **retained and flagged** — zero records are silently deleted. "
            "Suspected batch-sync intervals have Total Activity ≥ 2,000 and |Sales − Redemptions| / Total ≤ 5%."
        )

        st.plotly_chart(build_anomaly_scatter_chart(filtered_df), width="stretch")

        st.subheader("Top 20 Highest-Activity Intervals (Retained & Flagged)")
        top_spikes = (
            filtered_df.nlargest(20, COL_TOTAL)[
                [
                    COL_TIMESTAMP,
                    COL_SALES,
                    COL_REDEMPTIONS,
                    COL_TOTAL,
                    COL_PRESSURE_RATIO,
                    COL_IS_ANOMALY_P995,
                    COL_IS_BATCH_SYNC,
                ]
            ]
            .copy()
        )
        top_spikes[COL_PRESSURE_RATIO] = top_spikes[COL_PRESSURE_RATIO].round(3)
        st.dataframe(top_spikes, width="stretch", hide_index=True)

        st.subheader("Largest Missing 15-Minute Slot Gaps (Observed Feed)")
        gaps_df = summarize_missing_gaps(raw_df)
        st.dataframe(gaps_df.head(15), width="stretch", hide_index=True)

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

        st.subheader("Engineered Features")
        st.markdown(
            """
            - **Total Activity** = `Sales Count + Redemption Count`
            - **Redemption Pressure Ratio (RPR)** = `Redemption Count / (Sales Count + 1)`
            - **Operational Load Index (0–100)** = `0.70 × min(Total / Benchmark, 1) × 100 + 0.30 × min(RPR / 5, 1) × 100`
            - **Sustained Idle Indicator** = `True` when Total Activity ≤ idle threshold for ≥ N consecutive 15-minute slots (default 4 slots = 1 hour)
            """
        )

        st.subheader("Critical Data Limitations & Responsible Use")
        st.markdown(
            """
            - **Activity ≠ Occupancy:** This dataset contains ticket sales and redemptions aggregated across Jack Layton Ferry Terminal — **no route** (Centre Island, Hanlan's Point, Ward's Island), **no vessel ID/capacity**, **no staffing**, and **no operating cost** fields.
            - **Do not claim** physical over-capacity, safety violations, crowding hazards, or financial savings from ticket counts alone.
            - **Absent intervals:** `111,651` of `373,189` 15-minute slots (`29.92%`) are absent from the raw CSV; zero observed rows have both Sales and Redemptions equal to 0.
            - **Data attribution:** *Contains information licensed under the [Open Government Licence – Toronto](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/).* Derived metrics and charts are independent adaptations and do not imply endorsement by the City of Toronto.
            """
        )


if __name__ == "__main__":
    main()
