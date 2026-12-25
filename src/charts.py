"""Reusable, accessible Plotly chart builders for the Ferry Analytics dashboard."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.config import (
    COL_ACTIVITY_INDEX,
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_IS_SUSTAINED_LOW,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    DAY_ORDER,
    EFFICIENCY_BAND_ORDER,
    PARTIAL_YEARS,
    SEASON_ORDER,
)

PRIMARY_COLOR = "#0B5FA5"
SECONDARY_COLOR = "#2A9D8F"
ALERT_COLOR = "#D64550"
AMBER_COLOR = "#E9A03B"
NEUTRAL_COLOR = "#64748B"


def _empty_figure(title: str, message: str = "No data available for the current selection.") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font={"size": 14, "color": NEUTRAL_COLOR},
    )
    fig.update_layout(
        title=title,
        template="plotly_white",
        height=340,
        xaxis={"visible": False},
        yaxis={"visible": False},
    )
    return fig


def _downsample_envelope_with_spikes(
    df: pd.DataFrame,
    max_buckets: int = 4000,
) -> pd.DataFrame:
    """Downsample via positional bucket min/max envelope plus ALL flagged burst/P99.5 rows."""
    n = len(df)
    if n <= max_buckets * 2:
        return df

    totals = df[COL_TOTAL].to_numpy(dtype="float64")
    bucket_edges = np.linspace(0, n, num=max_buckets + 1, dtype=np.int64)
    keep_idx: list[int] = [0, n - 1]
    for i in range(max_buckets):
        start = int(bucket_edges[i])
        end = int(bucket_edges[i + 1])
        if end <= start:
            continue
        seg = totals[start:end]
        if np.isnan(seg).all():
            continue
        keep_idx.append(start + int(np.nanargmin(seg)))
        keep_idx.append(start + int(np.nanargmax(seg)))

    # Guarantee 100% retention of all batch-sync and P99.5 spike rows
    for flag_col in (COL_IS_BATCH_SYNC, COL_IS_ANOMALY_P995):
        if flag_col in df.columns:
            flag_vals = df[flag_col].fillna(False).to_numpy(dtype=bool)
            flagged_pos = np.flatnonzero(flag_vals)
            if flagged_pos.size:
                keep_idx.extend(flagged_pos.tolist())

    unique_sorted = np.unique(np.asarray(keep_idx, dtype=np.int64))
    return df.iloc[unique_sorted]


def build_timeline_chart(
    agg_df: pd.DataFrame,
    granularity: str,
    proxy_benchmark: float | None = None,
    rolling_df: pd.DataFrame | None = None,
) -> go.Figure:
    """Build interactive activity timeline (Combined, Sales, Redemptions, optional rolling)."""
    if agg_df.empty:
        return _empty_figure(f"Ticket Transaction Timeline ({granularity})")

    plot_df = agg_df
    ds_note = ""
    if granularity == "15-minute" and len(agg_df) > 10_000:
        plot_df = _downsample_envelope_with_spikes(agg_df, max_buckets=4000)
        ds_note = (
            f" (min/max envelope + all flagged spikes; "
            f"{len(plot_df):,} of {len(agg_df):,} pts)"
        )

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=plot_df[COL_TIMESTAMP],
            y=plot_df[COL_TOTAL],
            mode="lines",
            name="Combined (Sales + Redemptions)",
            line={"color": PRIMARY_COLOR, "width": 1.6},
            opacity=0.65 if rolling_df is not None else 1.0,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=plot_df[COL_TIMESTAMP],
            y=plot_df[COL_SALES],
            mode="lines",
            name="Sales Count",
            line={"color": SECONDARY_COLOR, "width": 1.1, "dash": "dot"},
            opacity=0.8,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=plot_df[COL_TIMESTAMP],
            y=plot_df[COL_REDEMPTIONS],
            mode="lines",
            name="Redemption Count",
            line={"color": AMBER_COLOR, "width": 1.1, "dash": "dash"},
            opacity=0.8,
        )
    )

    if rolling_df is not None and not rolling_df.empty:
        fig.add_trace(
            go.Scatter(
                x=rolling_df[COL_TIMESTAMP],
                y=rolling_df["rolling_7d_mean"],
                mode="lines",
                name="7-Day Rolling Mean (Combined)",
                line={"color": "#1E293B", "width": 2.0},
            )
        )
        fig.add_trace(
            go.Scatter(
                x=rolling_df[COL_TIMESTAMP],
                y=rolling_df["rolling_30d_mean"],
                mode="lines",
                name="30-Day Rolling Mean (Combined)",
                line={"color": ALERT_COLOR, "width": 2.2},
            )
        )

    if granularity == "15-minute" and proxy_benchmark is not None:
        fig.add_hline(
            y=proxy_benchmark,
            line_dash="dash",
            line_color=ALERT_COLOR,
            annotation_text=f"Proxy Benchmark ({proxy_benchmark:.0f})",
            annotation_position="top left",
        )

    x_title = (
        "Timestamp (Interval End)"
        if granularity == "15-minute"
        else "Timestamp (Interval Start)"
    )
    fig.update_layout(
        title=f"Ticket Transaction Timeline — {granularity} Aggregation{ds_note}",
        xaxis_title=x_title,
        yaxis_title="Transaction Count (Events, Not Unique Riders)",
        template="plotly_white",
        hovermode="x unified",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
        height=430,
        margin={"l": 50, "r": 20, "t": 75, "b": 50},
    )
    return fig


def build_rolling_trend_chart(rolling_df: pd.DataFrame) -> go.Figure:
    """Daily Combined Transactions with 7-day and 30-day rolling averages."""
    if rolling_df.empty:
        return _empty_figure("Rolling 7-Day & 30-Day Trends")

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=rolling_df[COL_TIMESTAMP],
            y=rolling_df[COL_TOTAL],
            mode="lines",
            name="Daily Combined",
            line={"color": "#94A3B8", "width": 0.9},
            opacity=0.55,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=rolling_df[COL_TIMESTAMP],
            y=rolling_df["rolling_7d_mean"],
            mode="lines",
            name="7-Day Rolling Mean",
            line={"color": PRIMARY_COLOR, "width": 1.8},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=rolling_df[COL_TIMESTAMP],
            y=rolling_df["rolling_30d_mean"],
            mode="lines",
            name="30-Day Rolling Mean",
            line={"color": ALERT_COLOR, "width": 2.2},
        )
    )
    fig.update_layout(
        title="Daily Combined Transactions — 7-Day & 30-Day Rolling Means",
        xaxis_title="Date",
        yaxis_title="Combined Transactions / Day",
        template="plotly_white",
        hovermode="x unified",
        height=370,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
        margin={"l": 50, "r": 20, "t": 70, "b": 50},
    )
    return fig


def build_congestion_heatmap(df: pd.DataFrame) -> go.Figure:
    """Day-of-week × Hour-of-day heatmap of mean Activity Intensity Index (0–100, no RPR)."""
    if df.empty:
        return _empty_figure("Activity Intensity Heatmap (Day × Hour)")

    pivot = (
        df.pivot_table(
            index="day_of_week",
            columns="hour",
            values=COL_ACTIVITY_INDEX,
            aggfunc="mean",
            observed=False,
        )
        .reindex(DAY_ORDER)
    )
    fig = px.imshow(
        pivot,
        aspect="auto",
        color_continuous_scale="YlOrRd",
        labels={"x": "Hour of Day", "y": "Day of Week", "color": "Activity Index (0–100)"},
        title="Average Activity Intensity Index (0–100, Clipped, No RPR) by Day & Hour",
    )
    fig.update_layout(
        template="plotly_white",
        height=390,
        margin={"l": 50, "r": 20, "t": 60, "b": 50},
        xaxis={"dtick": 1},
    )
    return fig


def build_idle_heatmap(df: pd.DataFrame) -> go.Figure:
    """Day-of-week × Hour-of-day heatmap of Sustained Low-Activity interval share (%)."""
    if df.empty:
        return _empty_figure("Sustained Low-Activity Share Heatmap (Day × Hour)")

    low_pct = df.assign(_low_pct=df[COL_IS_SUSTAINED_LOW].astype(float) * 100.0)
    pivot = (
        low_pct.pivot_table(
            index="day_of_week",
            columns="hour",
            values="_low_pct",
            aggfunc="mean",
            observed=False,
        )
        .reindex(DAY_ORDER)
    )
    fig = px.imshow(
        pivot,
        aspect="auto",
        color_continuous_scale="Blues",
        zmin=0,
        zmax=100,
        labels={"x": "Hour of Day", "y": "Day of Week", "color": "Sustained Low %"},
        title="Sustained Low-Activity Share (%) by Day of Week & Hour",
    )
    fig.update_layout(
        template="plotly_white",
        height=390,
        margin={"l": 50, "r": 20, "t": 60, "b": 50},
        xaxis={"dtick": 1},
    )
    return fig


def build_hourly_mean_median_chart(hourly_df: pd.DataFrame) -> go.Figure:
    """Hourly overlay comparing Mean, Median, and P90 15-min Combined Transactions."""
    if hourly_df.empty:
        return _empty_figure("Hourly Profile: Mean vs Median vs P90")

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=hourly_df["hour"],
            y=hourly_df["p90"],
            mode="lines+markers",
            name="P90",
            line={"color": ALERT_COLOR, "width": 1.6, "dash": "dash"},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=hourly_df["hour"],
            y=hourly_df["mean"],
            mode="lines+markers",
            name="Mean",
            line={"color": PRIMARY_COLOR, "width": 2.2},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=hourly_df["hour"],
            y=hourly_df["median"],
            mode="lines+markers",
            name="Median",
            line={"color": SECONDARY_COLOR, "width": 2.2},
        )
    )
    fig.update_layout(
        title="Hourly 15-Min Combined Transactions — Mean vs Median vs P90",
        xaxis_title="Hour of Day",
        yaxis_title="Combined Transactions / 15-min Slot",
        template="plotly_white",
        hovermode="x unified",
        xaxis={"dtick": 2},
        height=360,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
        margin={"l": 50, "r": 20, "t": 70, "b": 50},
    )
    return fig


def build_weekday_weekend_chart(df: pd.DataFrame) -> go.Figure:
    """Hourly mean Combined Transactions comparing Weekday vs Weekend."""
    if df.empty:
        return _empty_figure("Weekday vs Weekend Hourly Profile")

    grouped = df.groupby(["hour", "day_type"], observed=True)[COL_TOTAL].mean().reset_index()
    fig = px.line(
        grouped,
        x="hour",
        y=COL_TOTAL,
        color="day_type",
        markers=True,
        color_discrete_map={"Weekday": PRIMARY_COLOR, "Weekend": ALERT_COLOR},
        labels={
            "hour": "Hour of Day",
            "total_activity": "Mean Combined / 15-min Slot",
            "day_type": "Day Type",
        },
        title="Weekday vs Weekend (Hourly Mean)",
    )
    fig.update_layout(
        template="plotly_white",
        height=360,
        xaxis={"dtick": 2},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "title_text": "",
        },
        margin={"l": 50, "r": 20, "t": 75, "b": 50},
    )
    return fig


def build_seasonal_comparison_chart(df: pd.DataFrame) -> go.Figure:
    """Bar chart comparing mean 15-minute Combined Transactions by Season."""
    if df.empty:
        return _empty_figure("Seasonal Comparison")

    grouped = (
        df.groupby("season", observed=True)
        .agg(mean_activity=(COL_TOTAL, "mean"), intervals=(COL_TOTAL, "count"))
        .reindex([s for s in SEASON_ORDER if s in df["season"].unique()])
        .reset_index()
    )
    fig = px.bar(
        grouped,
        x="season",
        y="mean_activity",
        text_auto=".1f",
        color="season",
        color_discrete_map={
            "Winter": "#4C78A8",
            "Spring": "#54A24B",
            "Summer": "#E45756",
            "Fall": "#F58518",
        },
        hover_data={"intervals": ":,"},
        labels={
            "season": "Season",
            "mean_activity": "Mean Combined / 15-min Slot",
            "intervals": "15-min Slots",
        },
        title="Mean 15-Minute Combined Transactions by Season",
    )
    fig.update_layout(template="plotly_white", showlegend=False, height=360)
    return fig


def build_summer_offseason_chart(df: pd.DataFrame) -> go.Figure:
    """Bar chart comparing Summer (Jun–Aug) vs Off-Season (Sep–May)."""
    if df.empty:
        return _empty_figure("Summer vs Off-Season Comparison")

    grouped = (
        df.groupby("period_type", observed=True)
        .agg(
            mean_activity=(COL_TOTAL, "mean"),
            activity_index=(COL_ACTIVITY_INDEX, "mean"),
            intervals=(COL_TOTAL, "count"),
        )
        .reset_index()
    )
    fig = px.bar(
        grouped,
        x="period_type",
        y="mean_activity",
        text_auto=".1f",
        color="period_type",
        color_discrete_map={
            "Summer (Jun–Aug)": ALERT_COLOR,
            "Off-Season (Sep–May)": PRIMARY_COLOR,
        },
        hover_data={"activity_index": ":.1f", "intervals": ":,"},
        labels={
            "period_type": "Period",
            "mean_activity": "Mean Combined / 15-min Slot",
            "activity_index": "Mean Activity Index",
            "intervals": "15-min Slots",
        },
        title="Summer (Jun–Aug) vs Off-Season (Sep–May)",
    )
    fig.update_layout(template="plotly_white", showlegend=False, height=360)
    return fig


def build_yearly_trend_chart(yearly_df: pd.DataFrame) -> go.Figure:
    """Bar chart of annual Combined Transactions with partial-year annotations."""
    if yearly_df.empty:
        return _empty_figure("Yearly Total Combined Transactions")

    plot_df = yearly_df.copy()
    plot_df["color_group"] = plot_df["year"].map(
        lambda y: "Partial Year" if int(y) in PARTIAL_YEARS else "Full Year"
    )
    fig = px.bar(
        plot_df,
        x="year",
        y="total_sum",
        color="color_group",
        color_discrete_map={"Full Year": PRIMARY_COLOR, "Partial Year": AMBER_COLOR},
        hover_data={
            "mean_total": ":.1f",
            "coverage_pct": ":.1f",
            "note": True,
            "color_group": False,
        },
        labels={
            "year": "Year",
            "total_sum": "Combined Transactions (Sales + Redemptions)",
            "mean_total": "Mean / Slot",
            "coverage_pct": "Coverage %",
        },
        title="Annual Combined Transactions (Partial Years Highlighted)",
    )
    fig.update_layout(
        template="plotly_white",
        height=370,
        xaxis={"dtick": 1},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "title_text": "",
        },
        margin={"l": 50, "r": 20, "t": 70, "b": 50},
    )
    return fig


def build_yoy_change_chart(yearly_df: pd.DataFrame) -> go.Figure:
    """Bar chart of Year-over-Year % change in Combined Transactions."""
    if yearly_df.empty or yearly_df["yoy_change_pct"].dropna().empty:
        return _empty_figure("Year-over-Year % Change")

    plot_df = yearly_df.dropna(subset=["yoy_change_pct"]).copy()
    plot_df["direction"] = np.where(
        plot_df["is_partial_year"],
        "Partial Year",
        np.where(plot_df["yoy_change_pct"] >= 0, "Increase", "Decrease"),
    )
    fig = px.bar(
        plot_df,
        x="year",
        y="yoy_change_pct",
        text_auto=".1f",
        color="direction",
        color_discrete_map={
            "Increase": SECONDARY_COLOR,
            "Decrease": ALERT_COLOR,
            "Partial Year": AMBER_COLOR,
        },
        hover_data={"total_sum": ":,", "note": True, "direction": False},
        labels={"year": "Year", "yoy_change_pct": "YoY Change (%)"},
        title="Year-over-Year % Change (2015/2025 Partial Years Noted)",
    )
    fig.add_hline(y=0, line_color="#475569", line_width=1)
    fig.update_layout(
        template="plotly_white",
        height=360,
        xaxis={"dtick": 1},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "title_text": "",
        },
        margin={"l": 50, "r": 20, "t": 70, "b": 50},
    )
    return fig


def build_net_balance_trend_chart(yearly_df: pd.DataFrame) -> go.Figure:
    """Bar chart of annual Net Ticket Balance (Sales - Redemptions)."""
    if yearly_df.empty:
        return _empty_figure("Annual Net Ticket Balance (Sales − Redemptions)")

    plot_df = yearly_df.copy()
    plot_df["sign"] = np.where(plot_df["net_balance"] >= 0, "Net Sales Surplus", "Net Redemption Surplus")
    fig = px.bar(
        plot_df,
        x="year",
        y="net_balance",
        color="sign",
        color_discrete_map={
            "Net Sales Surplus": PRIMARY_COLOR,
            "Net Redemption Surplus": AMBER_COLOR,
        },
        hover_data={"sales_sum": ":,", "redemptions_sum": ":,", "note": True, "sign": False},
        labels={"year": "Year", "net_balance": "Sales − Redemptions"},
        title="Annual Net Ticket Balance (Sales − Redemptions)",
    )
    fig.add_hline(y=0, line_color="#475569", line_width=1)
    fig.update_layout(
        template="plotly_white",
        height=360,
        xaxis={"dtick": 1},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "title_text": "",
        },
        margin={"l": 50, "r": 20, "t": 70, "b": 50},
    )
    return fig


def build_efficiency_band_chart(band_df: pd.DataFrame) -> go.Figure:
    """Bar chart comparing mean 15-min Combined Transactions across 4 efficiency bands."""
    if band_df.empty:
        return _empty_figure("Operational Efficiency Bands (interval_start)")

    band_colors = {
        "Overnight (00–05)": NEUTRAL_COLOR,
        "Morning (06–11)": AMBER_COLOR,
        "Afternoon (12–17)": ALERT_COLOR,
        "Evening (18–23)": PRIMARY_COLOR,
    }
    ordered = [b for b in EFFICIENCY_BAND_ORDER if b in set(band_df["efficiency_band"])]
    fig = px.bar(
        band_df,
        x="efficiency_band",
        y="mean_total",
        text_auto=".1f",
        color="efficiency_band",
        category_orders={"efficiency_band": ordered},
        color_discrete_map=band_colors,
        hover_data={
            "slots": ":,",
            "share_of_total_pct": ":.1f",
            "median_total": ":.1f",
            "p90_total": ":.1f",
            "mean_activity_index": ":.2f",
            "low_activity_pct": ":.1f",
            "efficiency_band": False,
        },
        labels={
            "efficiency_band": "Efficiency Band (interval_start)",
            "mean_total": "Mean Combined / 15-min Slot",
            "slots": "15-min Slots",
            "share_of_total_pct": "Share of Combined (%)",
            "median_total": "Median / Slot",
            "p90_total": "P90 / Slot",
            "mean_activity_index": "Mean Index",
            "low_activity_pct": "Low-Activity %",
        },
        title="Mean 15-Min Combined Transactions by Operational Efficiency Band (interval_start)",
    )
    fig.update_layout(
        template="plotly_white",
        showlegend=False,
        height=360,
        margin={"l": 50, "r": 20, "t": 65, "b": 45},
    )
    return fig


def build_distribution_chart(
    df: pd.DataFrame,
    iqr_upper: float | None = None,
    proxy_benchmark: float | None = None,
) -> go.Figure:
    """Histogram of 15-min Combined Transactions (log Y-axis to reveal skew + tail)."""
    if df.empty:
        return _empty_figure("Distribution of 15-Minute Combined Transactions")

    sample = df[COL_TOTAL]
    if len(sample) > 50_000:
        sample = sample.sample(n=50_000, random_state=42)
    upper_clip = float(np.percentile(sample, 99.8))
    clipped = sample.clip(upper=upper_clip)

    fig = go.Figure()
    fig.add_trace(
        go.Histogram(
            x=clipped,
            nbinsx=60,
            name="15-min Intervals",
            marker_color=PRIMARY_COLOR,
            opacity=0.85,
        )
    )
    if iqr_upper is not None and iqr_upper <= upper_clip:
        fig.add_vline(
            x=iqr_upper,
            line_dash="dot",
            line_color=AMBER_COLOR,
            annotation_text=f"Filtered IQR fence ({iqr_upper:.0f})",
            annotation_position="top right",
            annotation={"xshift": 8},
        )
    if proxy_benchmark is not None and proxy_benchmark <= upper_clip:
        fig.add_vline(
            x=proxy_benchmark,
            line_dash="dash",
            line_color=ALERT_COLOR,
            annotation_text=f"P99 ({proxy_benchmark:.0f})",
            annotation_position="top left",
            annotation={"xshift": -8},
        )
    fig.update_layout(
        title="Distribution (Log Count, ≤P99.8)",
        xaxis_title="Combined Transactions / 15-min Slot",
        yaxis_title="Interval Count (log scale)",
        yaxis_type="log",
        template="plotly_white",
        height=370,
        margin={"l": 50, "r": 20, "t": 70, "b": 50},
    )
    return fig


def build_sales_redemptions_scatter(
    df: pd.DataFrame,
    pearson_r: float | None = None,
    spearman_rho: float | None = None,
    max_points: int = 6000,
) -> go.Figure:
    """Scatter of Sales vs Redemptions highlighting suspected batch-sync bursts."""
    if df.empty:
        return _empty_figure("Sales vs Redemptions Relationship")

    bs_mask = df[COL_IS_BATCH_SYNC] if COL_IS_BATCH_SYNC in df.columns else pd.Series(False, index=df.index)
    bs = df.loc[bs_mask]
    normal = df.loc[~bs_mask]
    if len(normal) > max_points:
        normal = normal.sample(n=max_points, random_state=42)

    fig = go.Figure()
    fig.add_trace(
        go.Scattergl(
            x=normal[COL_SALES],
            y=normal[COL_REDEMPTIONS],
            mode="markers",
            name=f"Normal (sampled {len(normal):,})",
            marker={"color": PRIMARY_COLOR, "size": 3, "opacity": 0.35},
        )
    )
    if not bs.empty:
        fig.add_trace(
            go.Scattergl(
                x=bs[COL_SALES],
                y=bs[COL_REDEMPTIONS],
                mode="markers",
                name=f"Suspected Batch-Sync ({len(bs):,})",
                marker={"color": ALERT_COLOR, "size": 7, "symbol": "diamond"},
            )
        )

    max_val = max(float(df[COL_SALES].max()), float(df[COL_REDEMPTIONS].max()), 1.0)
    fig.add_trace(
        go.Scatter(
            x=[0, max_val],
            y=[0, max_val],
            mode="lines",
            name="1:1 Reference Line",
            line={"color": "#475569", "width": 1, "dash": "dash"},
        )
    )

    subtitle = ""
    if pearson_r is not None and spearman_rho is not None:
        subtitle = f" (r={pearson_r:.2f}, ρ={spearman_rho:.2f})"

    fig.update_layout(
        title={"text": f"Sales vs Redemptions{subtitle}", "y": 0.96},
        xaxis_title="Sales Count / 15-min Slot",
        yaxis_title="Redemption Count / 15-min Slot",
        template="plotly_white",
        height=390,
        legend={
            "orientation": "h",
            "yanchor": "top",
            "y": -0.22,
            "xanchor": "left",
            "x": 0,
        },
        margin={"l": 50, "r": 20, "t": 55, "b": 90},
    )
    return fig


def build_missingness_split_chart(missingness: dict[str, Any]) -> go.Figure:
    """Bar chart comparing Daytime (06–23) vs Overnight (00–05) missing-slot rates."""
    if not missingness or missingness.get("expected_total", 0) == 0:
        return _empty_figure("Daytime vs Overnight Missingness")

    df_m = pd.DataFrame(
        [
            {
                "band": "Daytime (06:00–23:59)",
                "missing_pct": missingness["daytime_missing_pct"],
                "missing_slots": missingness["daytime_missing"],
                "expected_slots": missingness["daytime_expected"],
            },
            {
                "band": "Overnight (00:00–05:59)",
                "missing_pct": missingness["overnight_missing_pct"],
                "missing_slots": missingness["overnight_missing"],
                "expected_slots": missingness["overnight_expected"],
            },
        ]
    )
    fig = px.bar(
        df_m,
        x="band",
        y="missing_pct",
        text_auto=".2f",
        color="band",
        color_discrete_map={
            "Daytime (06:00–23:59)": AMBER_COLOR,
            "Overnight (00:00–05:59)": PRIMARY_COLOR,
        },
        hover_data={"missing_slots": ":,", "expected_slots": ":,"},
        labels={"band": "Time Band", "missing_pct": "Missing 15-Min Slots (%)"},
        title="Missing 15-Min Slot Rate — Daytime vs Overnight (Full Dataset)",
    )
    fig.update_layout(
        template="plotly_white",
        showlegend=False,
        yaxis={"range": [0, 100]},
        height=330,
        margin={"l": 50, "r": 20, "t": 60, "b": 40},
    )
    return fig


def build_anomaly_scatter_chart(df: pd.DataFrame, max_points: int = 8000) -> go.Figure:
    """Scatter plot highlighting P99.5 spikes and suspected batch-sync intervals."""
    if df.empty:
        return _empty_figure("Flagged Anomalies & Extreme Spikes")

    p995_col = (
        df[COL_IS_ANOMALY_P995]
        if COL_IS_ANOMALY_P995 in df.columns
        else pd.Series(False, index=df.index)
    )
    bs_col = (
        df[COL_IS_BATCH_SYNC]
        if COL_IS_BATCH_SYNC in df.columns
        else pd.Series(False, index=df.index)
    )
    flagged_mask = p995_col | bs_col
    flagged = df.loc[flagged_mask]
    normal = df.loc[~flagged_mask]
    if len(normal) > max_points:
        normal = normal.sample(n=max_points, random_state=42)

    fig = go.Figure()
    fig.add_trace(
        go.Scattergl(
            x=normal[COL_TIMESTAMP],
            y=normal[COL_TOTAL],
            mode="markers",
            name=f"Normal (sampled {len(normal):,})",
            marker={"color": "#94A3B8", "size": 3, "opacity": 0.35},
        )
    )
    only_p995 = flagged.loc[p995_col.loc[flagged.index] & ~bs_col.loc[flagged.index]]
    if not only_p995.empty:
        fig.add_trace(
            go.Scattergl(
                x=only_p995[COL_TIMESTAMP],
                y=only_p995[COL_TOTAL],
                mode="markers",
                name=f"P99.5 Spike Only ({len(only_p995):,})",
                marker={"color": AMBER_COLOR, "size": 5, "opacity": 0.85},
            )
        )
    batch = flagged.loc[bs_col.loc[flagged.index]]
    if not batch.empty:
        fig.add_trace(
            go.Scattergl(
                x=batch[COL_TIMESTAMP],
                y=batch[COL_TOTAL],
                mode="markers",
                name=f"Suspected Batch-Sync ({len(batch):,})",
                marker={"color": ALERT_COLOR, "size": 7, "symbol": "diamond"},
            )
        )

    fig.update_layout(
        title="Observed 15-Minute Activity — Retained & Flagged Spikes",
        xaxis_title="Timestamp (Interval End)",
        yaxis_title="Combined Transactions (Events)",
        template="plotly_white",
        height=400,
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "left", "x": 0},
    )
    return fig
