"""Cross-check Pandas KPIs and aggregates against DuckDB SQL queries."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import duckdb

from src.config import (
    COL_NET_BALANCE,
    COL_REDEMPTIONS,
    COL_SALES,
    COL_TOTAL,
    DATA_PATH,
)
from src.data_loader import load_and_validate_data
from src.features import (
    compute_efficiency_band_summary,
    compute_proxy_benchmark,
    compute_top_daily_peaks,
    compute_yearly_summary,
    engineer_features,
)
from src.kpis import calculate_kpis


def main() -> None:
    sql_text = (PROJECT_ROOT / "sql" / "analysis_queries.sql").read_text(encoding="utf-8")
    # Execute view creation and analytical statements directly in DuckDB
    con = duckdb.connect(database=":memory:")
    csv_sql_path = str(DATA_PATH).replace("\\", "/")
    sql_text = sql_text.replace("data/Toronto_Island_Ferry_Tickets.csv", csv_sql_path)

    statements = [s.strip() for s in sql_text.split(";") if s.strip()]
    results = []
    for stmt in statements:
        non_comment = "\n".join(
            line for line in stmt.splitlines() if not line.lstrip().startswith("--")
        ).strip()
        if not non_comment:
            continue
        rel = con.execute(non_comment)
        if non_comment.upper().startswith(("SELECT", "WITH")):
            results.append(rel.fetchdf())

    core_sql = results[0].iloc[0].to_dict()
    yearly_sql = results[1]
    season_sql = results[2]
    daytype_sql = results[3]
    top10_sql = results[4]
    low_sens_sql = results[5].iloc[0].to_dict()
    band_sql = results[6]

    # Compare against Pandas pipeline
    raw_df, _ = load_and_validate_data(DATA_PATH, fill_missing_zeros=False)
    bench = compute_proxy_benchmark(raw_df, percentile=99.0)
    feat_df, bench = engineer_features(raw_df, proxy_benchmark=bench)
    kpis_pd = calculate_kpis(feat_df, proxy_benchmark=bench)

    checks: list[tuple[str, object, object]] = [
        ("core.row_count", int(core_sql["row_count"]), kpis_pd["row_count"]),
        ("core.sales_sum", int(core_sql["sales_sum"]), kpis_pd["sales_sum"]),
        ("core.redemptions_sum", int(core_sql["redemptions_sum"]), kpis_pd["redemptions_sum"]),
        ("core.combined_sum", int(core_sql["combined_sum"]), kpis_pd["total_activity_sum"]),
        (
            "core.net_balance_sum",
            int(core_sql["net_balance_sum"]),
            kpis_pd["net_ticket_balance_sum"],
        ),
        (
            "core.redemption_share_pct",
            float(core_sql["redemption_share_pct"]),
            kpis_pd["redemption_share_pct"],
        ),
        ("core.mean_total", float(core_sql["mean_total"]), kpis_pd["mean_total_activity"]),
        ("core.median_total", float(core_sql["median_total"]), kpis_pd["median_total_activity"]),
        ("core.p99_benchmark", float(core_sql["p99_benchmark"]), kpis_pd["proxy_benchmark"]),
        (
            "core.balanced_burst_count",
            int(core_sql["balanced_burst_count"]),
            kpis_pd["batch_sync_count"],
        ),
    ]

    # Yearly (11) & YoY (11)
    yearly_pd = compute_yearly_summary(feat_df).sort_values("year").reset_index(drop=True)
    yearly_sql_s = yearly_sql.sort_values("year").reset_index(drop=True)
    for idx in range(len(yearly_pd)):
        y = int(yearly_pd.loc[idx, "year"])
        sql_row = yearly_sql_s.loc[yearly_sql_s["year"] == y].iloc[0]
        checks.append((f"yearly.{y}.total_sum", int(sql_row["combined_sum"]), int(yearly_pd.loc[idx, "total_sum"])))
        sql_yoy = None if sql_row["yoy_change_pct"] != sql_row["yoy_change_pct"] else float(sql_row["yoy_change_pct"])
        pd_yoy = None if yearly_pd.loc[idx, "yoy_change_pct"] != yearly_pd.loc[idx, "yoy_change_pct"] else float(yearly_pd.loc[idx, "yoy_change_pct"])
        checks.append((f"yoy.{y}.pct", sql_yoy, pd_yoy))

    # Seasonal (4)
    season_pd = (
        feat_df.groupby("season", observed=True)
        .agg(combined_sum=(COL_TOTAL, "sum"), mean_total=(COL_TOTAL, "mean"))
        .round(2)
    )
    for _, srow in season_sql.iterrows():
        s = str(srow["season"])
        checks.append(
            (
                f"season.{s}",
                (int(srow["combined_sum"]), float(srow["mean_total"])),
                (int(season_pd.loc[s, "combined_sum"]), float(season_pd.loc[s, "mean_total"])),
            )
        )

    # Day type (2)
    dt_pd = (
        feat_df.groupby("day_type", observed=True)
        .agg(combined_sum=(COL_TOTAL, "sum"), mean_total=(COL_TOTAL, "mean"))
        .round(2)
    )
    for _, drow in daytype_sql.iterrows():
        dt = str(drow["day_type"])
        checks.append(
            (
                f"day_type.{dt}",
                (int(drow["combined_sum"]), float(drow["mean_total"])),
                (int(dt_pd.loc[dt, "combined_sum"]), float(dt_pd.loc[dt, "mean_total"])),
            )
        )

    # Top 10 daily peaks (10/10)
    top10_pd = compute_top_daily_peaks(feat_df, n=10).reset_index(drop=True)
    top10_sql_s = top10_sql.reset_index(drop=True)
    for i in range(10):
        sql_d = str(top10_sql_s.loc[i, "service_date"])[:10]
        pd_d = str(top10_pd.loc[i, "date"])[:10]
        sql_vals = (
            sql_d,
            int(top10_sql_s.loc[i, "combined_sum"]),
            int(top10_sql_s.loc[i, "sales_sum"]),
            int(top10_sql_s.loc[i, "redemptions_sum"]),
            int(top10_sql_s.loc[i, "net_balance"]),
        )
        pd_vals = (
            pd_d,
            int(top10_pd.loc[i, COL_TOTAL]),
            int(top10_pd.loc[i, COL_SALES]),
            int(top10_pd.loc[i, COL_REDEMPTIONS]),
            int(top10_pd.loc[i, COL_NET_BALANCE]),
        )
        checks.append((f"top10_day.{i + 1}", sql_vals, pd_vals))

    # Operational efficiency bands (4)
    band_pd = compute_efficiency_band_summary(feat_df).set_index("efficiency_band")
    for _, brow in band_sql.iterrows():
        b = str(brow["efficiency_band"])
        sql_vals = (
            int(brow["slots"]),
            int(brow["sales_sum"]),
            int(brow["redemptions_sum"]),
            int(brow["combined_sum"]),
            int(brow["net_balance"]),
            float(brow["mean_total"]),
            float(brow["median_total"]),
            float(brow["redemption_share_pct"]),
        )
        pd_vals = (
            int(band_pd.loc[b, "slots"]),
            int(band_pd.loc[b, "sales_sum"]),
            int(band_pd.loc[b, "redemptions_sum"]),
            int(band_pd.loc[b, "total_sum"]),
            int(band_pd.loc[b, "net_balance"]),
            float(band_pd.loc[b, "mean_total"]),
            float(band_pd.loc[b, "median_total"]),
            float(band_pd.loc[b, "redemption_share_pct"]),
        )
        checks.append((f"efficiency_band.{b}", sql_vals, pd_vals))

    mismatches = []
    for name, sql_val, pd_val in checks:
        ok = sql_val == pd_val
        if not ok:
            mismatches.append((name, sql_val, pd_val))
        print(f"  [{('OK' if ok else 'MISMATCH')}] {name}: DuckDB={sql_val} | Pandas={pd_val}")

    report = {
        "checks_run": len(checks),
        "mismatches": len(mismatches),
        "groups": {
            "core": 10,
            "yearly": len(yearly_pd),
            "yoy": len(yearly_pd),
            "seasonal": len(season_sql),
            "day_type": len(daytype_sql),
            "top_10_daily_peaks": 10,
            "efficiency_band": len(band_sql),
        },
        "mismatch_details": mismatches,
        "core_sql": {k: str(v) for k, v in core_sql.items()},
        "low_activity_sensitivity_pct": {k: float(v) for k, v in low_sens_sql.items()},
        "yearly_sql": json.loads(yearly_sql_s.to_json(orient="records")),
        "season_sql": json.loads(season_sql.to_json(orient="records")),
        "day_type_sql": json.loads(daytype_sql.to_json(orient="records")),
        "efficiency_band_sql": json.loads(band_sql.to_json(orient="records")),
        "top_10_days_sql": top10_sql_s.assign(
            service_date=top10_sql_s["service_date"].astype(str)
        ).to_dict(orient="records"),
        "yearly_sql_rows": len(yearly_sql_s),
    }

    out_path = PROJECT_ROOT / "docs" / "sql_validation_results.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nWrote SQL validation results ({len(checks) - len(mismatches)}/{len(checks)} OK) to {out_path}")
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
