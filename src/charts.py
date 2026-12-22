"""Reusable, accessible Plotly chart builders for the Ferry Analytics dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.config import (
    COL_IS_ANOMALY_P995,
    COL_IS_BATCH_SYNC,
    COL_IS_SUSTAINED_IDLE,
    COL_LOAD_INDEX,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TIMESTAMP,
    COL_TOTAL,
    DAY_ORDER,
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
        font=dict(size=14, color=NEUTRAL_COLOR),
    )
    fig.update_layout(
        title=title,
        template="plotly_white",
        height=340,
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
    )
    return fig


def build_timeline_chart(
    agg_df: pd.DataFrame,
    granularity: str,
    proxy_benchmark: float | None = None,
) -> go.Figure:
    """Build interactive activity timeline (Total, Sales, Redemptions)."""
    if agg_df.empty:
        return _empty_figure(f"Ticket Activity Timeline ({granularity})")

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=agg_df[COL_TIMESTAMP],
            y=agg_df[COL_TOTAL],
            mode="lines",
            name="Total Activity (Sales + Redemptions)",
            line=dict(color=PRIMARY_COLOR, width=1.8),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=agg_df[COL_TIMESTAMP],
            y=agg_df[COL_SALES],
            mode="lines",
            name="Sales Count",
            line=dict(color=SECONDARY_COLOR, width=1.1, dash="dot"),
            opacity=0.8,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=agg_df[COL_TIMESTAMP],
            y=agg_df[COL_REDEMPTIONS],
            mode="lines",
            name="Redemption Count",
            line=dict(color=AMBER_COLOR, width=1.1, dash="dash"),
            opacity=0.8,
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

    fig.update_layout(
        title=f"Ticket Activity Timeline — {granularity} Aggregation",
        xaxis_title="Timestamp (Interval End)",
        yaxis_title="Ticket Count (Sales + Redemptions)",
        template="plotly_white",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        height=420,
        margin=dict(l=50, r=20, t=70, b=50),
    )
    return fig


def build_congestion_heatmap(df: pd.DataFrame) -> go.Figure:
    """Day-of-week × Hour-of-day heatmap of mean Operational Load Index (0–100)."""
    if df.empty:
        return _empty_figure("Congestion Pressure Heatmap (Day × Hour)")

    pivot = (
        df.pivot_table(
            index="day_of_week",
            columns="hour",
            values=COL_LOAD_INDEX,
            aggfunc="mean",
            observed=False,
        )
        .reindex(DAY_ORDER)
    )
    fig = px.imshow(
        pivot,
        aspect="auto",
        color_continuous_scale="YlOrRd",
        labels=dict(x="Hour of Day", y="Day of Week", color="Load Index (0–100)"),
        title="Average Operational Load Index by Day of Week & Hour",
    )
    fig.update_layout(
        template="plotly_white",
        height=390,
        margin=dict(l=50, r=20, t=60, b=50),
        xaxis=dict(dtick=1),
    )
    return fig


def build_idle_heatmap(df: pd.DataFrame) -> go.Figure:
    """Day-of-week × Hour-of-day heatmap of Sustained Idle interval share (%)."""
    if df.empty:
        return _empty_figure("Sustained Idle Share Heatmap (Day × Hour)")

    idle_pct = df.assign(_idle_pct=df[COL_IS_SUSTAINED_IDLE].astype(float) * 100.0)
    pivot = (
        idle_pct.pivot_table(
            index="day_of_week",
            columns="hour",
            values="_idle_pct",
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
        labels=dict(x="Hour of Day", y="Day of Week", color="Sustained Idle %"),
        title="Sustained Low-Activity Share (%) by Day of Week & Hour",
    )
    fig.update_layout(
        template="plotly_white",
        height=390,
        margin=dict(l=50, r=20, t=60, b=50),
        xaxis=dict(dtick=1),
    )
    return fig


def build_weekday_weekend_chart(df: pd.DataFrame) -> go.Figure:
    """Hourly mean Total Activity profile comparing Weekday vs Weekend."""
    if df.empty:
        return _empty_figure("Weekday vs Weekend Hourly Profile")

    grouped = (
        df.groupby(["hour", "day_type"], observed=True)[COL_TOTAL]
        .mean()
        .reset_index()
    )
    fig = px.line(
        grouped,
        x="hour",
        y=COL_TOTAL,
        color="day_type",
        markers=True,
        color_discrete_map={"Weekday": PRIMARY_COLOR, "Weekend": ALERT_COLOR},
        labels=dict(hour="Hour of Day", total_activity="Mean Tickets / 15-min Slot", day_type="Day Type"),
        title="Weekday vs Weekend — Mean 15-Minute Activity by Hour",
    )
    fig.update_layout(
        template="plotly_white",
        height=360,
        xaxis=dict(dtick=2),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title_text=""),
        margin=dict(l=50, r=20, t=70, b=50),
    )
    return fig


def build_seasonal_comparison_chart(df: pd.DataFrame) -> go.Figure:
    """Bar chart comparing mean 15-minute Total Activity by Season."""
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
        labels=dict(season="Season", mean_activity="Mean Tickets / 15-min Slot", intervals="15-min Slots"),
        title="Mean 15-Minute Activity by Season",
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
            load_index=(COL_LOAD_INDEX, "mean"),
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
        hover_data={"load_index": ":.1f", "intervals": ":,"},
        labels=dict(
            period_type="Period",
            mean_activity="Mean Tickets / 15-min Slot",
            load_index="Mean Load Index",
            intervals="15-min Slots",
        ),
        title="Summer (Jun–Aug) vs Off-Season (Sep–May)",
    )
    fig.update_layout(template="plotly_white", showlegend=False, height=360)
    return fig


def build_yearly_trend_chart(df: pd.DataFrame) -> go.Figure:
    """Bar chart of annual Total Activity with partial-year annotations."""
    if df.empty:
        return _empty_figure("Yearly Total Ticket Activity")

    yearly = (
        df.groupby("year", observed=True)
        .agg(total=(COL_TOTAL, "sum"), mean_slot=(COL_TOTAL, "mean"), slots=(COL_TOTAL, "count"))
        .reset_index()
    )
    yearly["note"] = yearly["year"].map(lambda y: PARTIAL_YEARS.get(int(y), "Full year"))
    yearly["color_group"] = yearly["year"].map(lambda y: "Partial Year" if int(y) in PARTIAL_YEARS else "Full Year")

    fig = px.bar(
        yearly,
        x="year",
        y="total",
        color="color_group",
        color_discrete_map={"Full Year": PRIMARY_COLOR, "Partial Year": AMBER_COLOR},
        hover_data={"mean_slot": ":.1f", "slots": ":,", "note": True, "color_group": False},
        labels=dict(year="Year", total="Total Ticket Activity (Sales + Redemptions)", mean_slot="Mean/15-min Slot"),
        title="Annual Total Ticket Activity (Partial Years Highlighted)",
    )
    fig.update_layout(
        template="plotly_white",
        height=380,
        xaxis=dict(dtick=1),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=""),
    )
    return fig


def build_anomaly_scatter_chart(df: pd.DataFrame, max_points: int = 8000) -> go.Figure:
    """Scatter plot highlighting P99.5 spikes and suspected batch-sync intervals."""
    if df.empty:
        return _empty_figure("Flagged Anomalies & Extreme Spikes")

    # Prioritize all flagged spikes + downsample normal points for crisp 8GB RAM performance
    flagged_mask = df[COL_IS_ANOMALY_P995] | df[COL_IS_BATCH_SYNC]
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
            marker=dict(color="#94A3B8", size=3, opacity=0.35),
        )
    )
    only_p995 = flagged.loc[flagged[COL_IS_ANOMALY_P995] & ~flagged[COL_IS_BATCH_SYNC]]
    if not only_p995.empty:
        fig.add_trace(
            go.Scattergl(
                x=only_p995[COL_TIMESTAMP],
                y=only_p995[COL_TOTAL],
                mode="markers",
                name=f"P99.5 Spike ({len(only_p995):,})",
                marker=dict(color=AMBER_COLOR, size=5, opacity=0.85),
            )
        )
    batch = flagged.loc[flagged[COL_IS_BATCH_SYNC]]
    if not batch.empty:
        fig.add_trace(
            go.Scattergl(
                x=batch[COL_TIMESTAMP],
                y=batch[COL_TOTAL],
                mode="markers",
                name=f"Suspected Batch-Sync ({len(batch):,})",
                marker=dict(color=ALERT_COLOR, size=7, symbol="diamond"),
            )
        )

    fig.update_layout(
        title="Observed 15-Minute Activity — Retained & Flagged Spikes",
        xaxis_title="Timestamp (Interval End)",
        yaxis_title="Total Activity (Tickets)",
        template="plotly_white",
        height=400,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    return fig
