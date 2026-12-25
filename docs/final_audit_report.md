# Final Independent Re-Audit & Release Readiness Report

**Project:** Toronto Island Ferry Analytics System (`d:\anti_backup\PROJECT2`)  
**Scope:** Full remediation & recheck of BUG-01 through BUG-17, **Morning/Afternoon/Evening/Overnight efficiency bands**, **Client-Brief Name Mapping & Scope Table**, `pyproject.toml`, `requirements-dev.txt`, `p90_total` `NaN` safety, compact 14-column efficiency-band table UX, performance optimization, full Ruff lint, expanded DuckDB SQL reconciliation (`52/52`), regression tests (`22/22`), and refreshed docs/screenshots (Modes A–F).  
**Evidence basis:** Executed local commands (`pytest`, full `ruff`, `generate_metrics.py`, `validate_with_sql.py`, `statistical_analysis.py`, Streamlit `AppTest`, Chrome CDP screenshots).

---

## 1. Requirements & Defect Recheck

| ID | Finding | Current Status | Verification Evidence |
|---|---|---|---|
| **A-01** | `Redemption Pressure Ratio` removed | **RESOLVED** | Restored as standalone `redemption_pressure_ratio = R/(S+1)` in `src/features.py` (excluded from `Activity Intensity Index`); documented in `app.py` Methodology tab & `docs/data_dictionary.md`. |
| **A-02** | Live Streamlit deployment & 2 videos missing | **RESOLVED (Links Added)** | Live at [toronto-island-ferry-analytics-ktzy76yrrwevy5gkw4ekwd.streamlit.app](https://toronto-island-ferry-analytics-ktzy76yrrwevy5gkw4ekwd.streamlit.app/) (HTTP `200` verified `2026-12-25`); Part A ([Drive](https://drive.google.com/file/d/1EZ4L3vw4yDSzFjWYmnxogBIxrrTbdEHa/view?usp=drive_link)) & Part B ([Drive](https://drive.google.com/file/d/13oO_XYNs9Po5QvNPS3fqDTsC0PhM_wHR/view?usp=sharing)) added *(playback/sharing permissions not independently verified)*. |
| **A-03** | Low-activity default (`5%` P99 = `48.08`) > 2× median | **RESOLVED** | Tightened to `1.0%` of P99 (`9.62` tx/15-min) with fractional `0.5%` slider (`0.5%–25.0%`); dynamic `PERCENTILE_CONT(0.99)` CTE sweep in `sql/analysis_queries.sql`. |
| **BUG-01** | `aggregate_data` double-subtracted 15 min (shifting Daily to `hour=23` prior day) | **RESOLVED** | Resamples on `interval_start` (`label="left", closed="left"`) and populates calendar columns directly without double subtraction (`test_bug01_aggregate_data_no_double_subtraction_at_midnight`). |
| **BUG-02** | Non-numeric/blank/`NaT`/empty CSV crashed (`IntCastingNaNError`) & warned | **RESOLVED** | Warning-free `format="mixed"` parsing, numeric coercion, invalid-row accounting in `quality_report`, empty CSV safe path (`test_bug02_loader_and_features_handle_invalid_and_empty_csv`). |
| **BUG-04 / 05** | `compute_top_daily_peaks`, `compute_rolling_daily_trends`, and `filter_data` used `interval_end` | **RESOLVED** | Unified on `interval_start` (`test_bug04_bug05_interval_start_unified_in_peaks_rolling_and_filter`). |
| **BUG-06** | `build_timeline_chart` naive `iloc[::step]` dropped peaks/bursts on >10k 15-min views | **RESOLVED** | Replaced with bucket min/max envelope + union of ALL `is_suspected_batch_sync` & `is_anomaly_p995` rows; verified max `14,445` and `36/36` flagged bursts preserved on real CSV (`test_bug06_real_dataset_preserves_max_14445_and_36_bursts`). |
| **BUG-07** | `compute_missingness_breakdown` / `compute_year_completeness` used `interval_end`; `.nunique()` vs `.sum()` duplicate bug; hardcoded strings in `app.py` | **RESOLVED** | Unified `interval_start`, deduplicated timestamps before counting daytime slots, removed redundant `df[COL_IS_DAYTIME]` in `data_loader.py`, replaced hardcoded strings in `app.py` with dynamic `quality_report` values (`test_bug07_missingness_and_duplicate_timestamp_completeness`). |
| **BUG-08..17** | Empty `st.date_input` tuple, full-dataset IQR fence, `generate_alerts` `None` crash, integer-only slider, row 2025 clipped, absolute `D:\...` path in JSON, hardcoded P99 in SQL | **RESOLVED** | Empty tuple guard; filtered IQR fence; `_fmt_num` `None` guard (`test_bug10_generate_alerts_handles_none_values`); `0.5` step slider; `height=430` completeness table; relative `source_file` in `docs/metrics_summary.json`; dynamic P99 CTE in `sql/analysis_queries.sql`. |
| **PERF** | Unbounded cache & eager `60.17 MB` CSV serialization on 15-min reruns | **RESOLVED** | `@st.cache_data(max_entries=2/4)` + lazy callable `st.download_button` (`get_csv_download_bytes`). |
| **GAP-01** | Explicit Morning / Afternoon / Evening / Overnight efficiency bands missing | **RESOLVED** | Added `EFFICIENCY_BAND_ORDER` & `TIME_BAND_OPTIONS` (`src/config.py`), `efficiency_band` & `compute_efficiency_band_summary()` (`src/features.py`), sidebar filter + chart + table (`app.py`, `src/charts.py`), DuckDB SQL check (`4/4`), `docs/metrics_summary.json`, `docs/data_dictionary.md`, and boundary tests (`00:00`/`06:00`/`12:00`/`18:00`). |
| **GAP-02** | Client-brief metric name mapping table missing | **RESOLVED** | Added `CLIENT_BRIEF_METRIC_MAPPING` (9 exact terms) in `src/config.py`, rendered in `app.py` **Methodology & Limits** tab and `docs/project_report.md`, verified by `test_client_brief_metric_mapping_complete`. |
| **MINOR** | Bare `pytest` `ModuleNotFoundError`, missing `requirements-dev.txt`, `P99 (962)` touching dashed line, stale `01_overview_timeline.png` comma, stale `docs/deployment_and_videos.md` counts, `p90_total` `NaN`-poisoning, clipped 14-column efficiency-band table | **RESOLVED** | Added `pyproject.toml` (`pythonpath = ["."]`) & `requirements-dev.txt` (`duckdb`, `websockets`); added `xshift=±8` on distribution `add_vline` annotations; guarded `p90_total` with `s.dropna()` (`test_efficiency_band_boundaries_on_interval_start`); added compact `column_config` in `app.py`; synced `docs/deployment_and_videos.md` (`22/22`, `52/52`); refreshed all 5 screenshots via Chrome CDP. |

---

## 2. Independent Verification Summary

| Check | Result |
|---|---|
| `pytest -v` (bare, via `pyproject.toml`) | **22 / 22 passed** (including BUG-01/02/04/05/06/07/10, `inf`/`-inf`, same-bucket `NaN` envelope, lazy CSV export, efficiency-band boundaries, distribution `xshift`, and client-brief mapping completeness) |
| `ruff check src tests scripts app.py` (full ruleset) | **All checks passed! (0 errors)** |
| `scripts/validate_with_sql.py` (DuckDB vs Pandas) | **52 / 52 exact matches, 0 mismatches** (core 10, yearly 11, YoY 11, seasonal 4, day-type 2, Top-10 daily peaks 10, efficiency bands 4) |
| `scripts/statistical_analysis.py` (Bootstrap CIs & Cliff's delta) | **Executed cleanly** — Summer `3.99×`/slot & `4.92×`/day (`δ=0.756`, large), Weekend `1.79×` (`δ=0.124`, negligible), daily `r=0.9810` |
| Streamlit `AppTest` | **0 exceptions** across default run and all 6 `Time Band` options (`All hours`, `Daytime`, `Overnight`, `Morning`, `Afternoon`, `Evening`) |
| Live Chrome CDP screenshots (5 tabs, expanded heights) | **0 errors, 16/16 plots rendered across DOM** (`01_overview_timeline.png`, `02_heatmaps.png`, `03_patterns_comparisons.png`, `04_anomalies_data_quality.png`, `05_methodology_limits.png` — visually inspected at `1440px` desktop; all 14 efficiency-band table columns visible without horizontal scroll; `P99 (962)` and `Filtered IQR fence (210)` padded from lines; zero clipping) |
| GitHub Actions CI run status | **PASSING** — Run [`51767337907`](https://github.com/vanshkadia2511-pixel/toronto-island-ferry-analytics/actions/runs/51767337907) (`6d6df46`) → **`success`** |
| `pip-audit` dependency CVE scan | **RUN (`pip-audit 2.10.1`)** — **0 CVEs** in direct deps (`pandas`, `numpy`, `plotly`, `streamlit`, `pytest`, `ruff`); **1 transitive CVE**: `pillow 13.0.0` (`CVE-2026-137940`, Medium CVSS `5.7`, `ImageMath` `INT32_MIN / -1` overflow; fixed in `13.1.0`, not yet published on PyPI as of `2026-12-25`). **Not reachable** in `PROJECT2` (no image upload or `ImageMath` call). |
| Dark mode & mobile-width screenshot check | **UNVERIFIED** (desktop `1440px` light mode inspected) |

---

## 3. Release Readiness Verdict
- **Code, Analytics & Documentation:** **READY** — analytically defensible, bug-remediated, client-brief mapped, tested (`22/22`), full-`ruff` clean, SQL-reconciled (`52/52`), CI verified **GREEN**, `pip-audit` documented, license-attributed, and strictly consistent across docs.
- **External / Upstream Items:**
  1. **Verify Google Drive video sharing** in an incognito window (*"Anyone with the link can view"*) for both Part A and Part B before submitting.
  2. **Upstream `pillow >= 13.1.0`:** Upgrade once published on PyPI and re-run `pip-audit`.
  3. *(Note: Live Streamlit URL verified HTTP `200`; full interactive browser click-through on the cloud URL was not run because `chrome-devtools` MCP is unavailable in this session.)*
