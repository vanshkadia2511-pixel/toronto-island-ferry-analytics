"""Cross-check Pandas KPIs and aggregates against DuckDB SQL queries."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import duckdb  # noqa: E402

from src.config import DATA_PATH  # noqa: E402
from src.data_loader import load_and_validate_data  # noqa: E402
from src.features import compute_proxy_benchmark, engineer_features  # noqa: E402
from src.kpis import calculate_kpis  # noqa: E402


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

    # Compare against Pandas pipeline
    raw_df, _ = load_and_validate_data(DATA_PATH, fill_missing_zeros=False)
    bench = compute_proxy_benchmark(raw_df, percentile=99.0)
    feat_df, bench = engineer_features(raw_df, proxy_benchmark=bench)
    kpis_pd = calculate_kpis(feat_df, proxy_benchmark=bench)

    checks = [
        ("row_count", int(core_sql["row_count"]), kpis_pd["row_count"]),
        ("sales_sum", int(core_sql["sales_sum"]), kpis_pd["sales_sum"]),
        ("redemptions_sum", int(core_sql["redemptions_sum"]), kpis_pd["redemptions_sum"]),
        ("combined_sum", int(core_sql["combined_sum"]), kpis_pd["total_activity_sum"]),
        ("net_balance_sum", int(core_sql["net_balance_sum"]), kpis_pd["net_ticket_balance_sum"]),
        (
            "redemption_share_pct",
            float(core_sql["redemption_share_pct"]),
            kpis_pd["redemption_share_pct"],
        ),
        ("mean_total", float(core_sql["mean_total"]), kpis_pd["mean_total_activity"]),
        ("median_total", float(core_sql["median_total"]), kpis_pd["median_total_activity"]),
        ("p99_benchmark", float(core_sql["p99_benchmark"]), kpis_pd["proxy_benchmark"]),
        ("balanced_burst_count", int(core_sql["balanced_burst_count"]), kpis_pd["batch_sync_count"]),
    ]

    mismatches = []
    for name, sql_val, pd_val in checks:
        if sql_val != pd_val:
            mismatches.append((name, sql_val, pd_val))
        print(f"  [{('OK' if sql_val == pd_val else 'MISMATCH')}] {name}: DuckDB={sql_val} | Pandas={pd_val}")

    report = {
        "checks_run": len(checks),
        "mismatches": len(mismatches),
        "mismatch_details": mismatches,
        "core_sql": {k: str(v) for k, v in core_sql.items()},
        "low_activity_sensitivity_pct": {k: float(v) for k, v in low_sens_sql.items()},
        "season_sql": season_sql.to_dict(orient="records"),
        "day_type_sql": daytype_sql.to_dict(orient="records"),
        "top_10_days_sql": top10_sql.assign(service_date=top10_sql["service_date"].astype(str)).to_dict(orient="records"),
        "yearly_sql_rows": len(yearly_sql),
    }

    out_path = PROJECT_ROOT / "docs" / "sql_validation_results.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nWrote SQL validation results to {out_path}")
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
