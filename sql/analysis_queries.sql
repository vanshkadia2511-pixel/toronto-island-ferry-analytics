-- =============================================================================
-- Toronto Island Ferry Ticket Analytics — DuckDB SQL Validation Queries
-- =============================================================================
-- Source file : data/Toronto_Island_Ferry_Tickets.csv
-- Grain       : 1 row per observed 15-minute interval END timestamp
-- Keys        : _id (unique integer), Timestamp (unique ISO-8601 interval end)
-- Assumptions :
--   * Source Timestamp is the 15-min interval END. Calendar attributes
--     (date, year, month, hour, season, day type) use
--     interval_start = Timestamp - INTERVAL 15 MINUTE.
--   * Combined Transactions = Sales Count + Redemption Count
--     (counts both purchase and scan events — NOT unique passengers).
--   * Missing 15-min slots (~29.92%) are NOT imputed as zero in SQL views.
--   * No route, vessel capacity, staffing, or cost columns exist.
-- Usage       : Executed locally via DuckDB in scripts/validate_with_sql.py
-- =============================================================================

-- Base CTE (reusable view definition — created in DuckDB before querying)
CREATE OR REPLACE TEMP VIEW ferry_base AS
SELECT
    CAST("_id" AS INTEGER) AS source_id,
    CAST("Timestamp" AS TIMESTAMP) AS interval_end,
    CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE AS interval_start,
    CAST("Sales Count" AS INTEGER) AS sales_count,
    CAST("Redemption Count" AS INTEGER) AS redemption_count,
    CAST("Sales Count" AS BIGINT) + CAST("Redemption Count" AS BIGINT) AS total_activity,
    CAST("Sales Count" AS BIGINT) - CAST("Redemption Count" AS BIGINT) AS net_ticket_balance,
    CAST("Redemption Count" AS DOUBLE) / (CAST("Sales Count" AS DOUBLE) + 1.0) AS rpr,
    EXTRACT(YEAR FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) AS start_year,
    EXTRACT(MONTH FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) AS start_month,
    EXTRACT(HOUR FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) AS start_hour,
    CAST((CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE) AS DATE) AS service_date,
    EXTRACT(ISODOW FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) AS iso_dow,
    CASE
        WHEN EXTRACT(MONTH FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) IN (12, 1, 2) THEN 'Winter'
        WHEN EXTRACT(MONTH FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) IN (3, 4, 5) THEN 'Spring'
        WHEN EXTRACT(MONTH FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) IN (6, 7, 8) THEN 'Summer'
        ELSE 'Fall'
    END AS season,
    CASE
        WHEN EXTRACT(ISODOW FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) >= 6 THEN 'Weekend'
        ELSE 'Weekday'
    END AS day_type,
    CASE
        WHEN EXTRACT(HOUR FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) < 6 THEN 'Overnight (00–05)'
        WHEN EXTRACT(HOUR FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) < 12 THEN 'Morning (06–11)'
        WHEN EXTRACT(HOUR FROM (CAST("Timestamp" AS TIMESTAMP) - INTERVAL 15 MINUTE)) < 18 THEN 'Afternoon (12–17)'
        ELSE 'Evening (18–23)'
    END AS efficiency_band,
    CASE
        WHEN (CAST("Sales Count" AS BIGINT) + CAST("Redemption Count" AS BIGINT)) >= 2000
         AND ABS(CAST("Sales Count" AS DOUBLE) - CAST("Redemption Count" AS DOUBLE))
             / NULLIF(CAST("Sales Count" AS DOUBLE) + CAST("Redemption Count" AS DOUBLE), 0) <= 0.05
        THEN TRUE ELSE FALSE
    END AS is_suspected_balanced_burst
FROM read_csv_auto('data/Toronto_Island_Ferry_Tickets.csv', header=true);

-- 1. Core profile & aggregate totals (cross-check against Pandas)
SELECT
    COUNT(*) AS row_count,
    COUNT(DISTINCT interval_end) AS distinct_timestamps,
    MIN(interval_end) AS min_interval_end,
    MAX(interval_end) AS max_interval_end,
    SUM(sales_count) AS sales_sum,
    SUM(redemption_count) AS redemptions_sum,
    SUM(total_activity) AS combined_sum,
    SUM(net_ticket_balance) AS net_balance_sum,
    ROUND(SUM(redemption_count) * 100.0 / NULLIF(SUM(total_activity), 0), 2) AS redemption_share_pct,
    ROUND(AVG(total_activity), 2) AS mean_total,
    MEDIAN(total_activity) AS median_total,
    ROUND(PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY total_activity), 2) AS p99_benchmark,
    SUM(CASE WHEN is_suspected_balanced_burst THEN 1 ELSE 0 END) AS balanced_burst_count
FROM ferry_base;

-- 2. Annual totals, Net Ticket Balance, and YoY % change (using LAG window)
WITH yearly AS (
    SELECT
        start_year AS year,
        COUNT(*) AS observed_slots,
        SUM(sales_count) AS sales_sum,
        SUM(redemption_count) AS redemptions_sum,
        SUM(total_activity) AS combined_sum,
        SUM(net_ticket_balance) AS net_balance,
        ROUND(AVG(total_activity), 2) AS mean_total
    FROM ferry_base
    GROUP BY start_year
)
SELECT
    year,
    observed_slots,
    sales_sum,
    redemptions_sum,
    combined_sum,
    net_balance,
    mean_total,
    ROUND(
        (combined_sum - LAG(combined_sum) OVER (ORDER BY year)) * 100.0
        / NULLIF(LAG(combined_sum) OVER (ORDER BY year), 0),
        2
    ) AS yoy_change_pct
FROM yearly
ORDER BY year;

-- 3. Seasonal comparison (using interval_start month)
SELECT
    season,
    COUNT(*) AS slots,
    SUM(total_activity) AS combined_sum,
    ROUND(AVG(total_activity), 2) AS mean_total,
    MEDIAN(total_activity) AS median_total,
    ROUND(SUM(redemption_count) * 100.0 / NULLIF(SUM(total_activity), 0), 2) AS redemption_share_pct
FROM ferry_base
GROUP BY season
ORDER BY mean_total DESC;

-- 4. Weekday vs Weekend comparison
SELECT
    day_type,
    COUNT(*) AS slots,
    SUM(total_activity) AS combined_sum,
    ROUND(AVG(total_activity), 2) AS mean_total,
    MEDIAN(total_activity) AS median_total
FROM ferry_base
GROUP BY day_type
ORDER BY day_type;

-- 5. Top 10 daily combined transaction peaks
SELECT
    service_date,
    COUNT(*) AS slots,
    SUM(sales_count) AS sales_sum,
    SUM(redemption_count) AS redemptions_sum,
    SUM(total_activity) AS combined_sum,
    SUM(net_ticket_balance) AS net_balance,
    BOOL_OR(is_suspected_balanced_burst) AS has_burst_flag
FROM ferry_base
GROUP BY service_date
ORDER BY combined_sum DESC
LIMIT 10;

-- 6. Low-activity sensitivity sweep across candidate thresholds (dynamic P99 CTE)
WITH bench AS (
    SELECT PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY total_activity) AS p99
    FROM ferry_base
)
SELECT
    ROUND(SUM(CASE WHEN total_activity <= 5 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS pct_le_5,
    ROUND(SUM(CASE WHEN total_activity <= 0.01 * bench.p99 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS pct_le_1pct_p99,
    ROUND(SUM(CASE WHEN total_activity <= 10 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS pct_le_10,
    ROUND(SUM(CASE WHEN total_activity <= 24 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS pct_le_24_median,
    ROUND(SUM(CASE WHEN total_activity <= 0.05 * bench.p99 THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) AS pct_le_5pct_p99
FROM ferry_base, bench;

-- 7. Operational efficiency bands (Morning / Afternoon / Evening / Overnight on interval_start)
SELECT
    efficiency_band,
    COUNT(*) AS slots,
    SUM(sales_count) AS sales_sum,
    SUM(redemption_count) AS redemptions_sum,
    SUM(total_activity) AS combined_sum,
    SUM(net_ticket_balance) AS net_balance,
    ROUND(AVG(total_activity), 2) AS mean_total,
    MEDIAN(total_activity) AS median_total,
    ROUND(SUM(redemption_count) * 100.0 / NULLIF(SUM(total_activity), 0), 2) AS redemption_share_pct
FROM ferry_base
GROUP BY efficiency_band
ORDER BY
    CASE efficiency_band
        WHEN 'Overnight (00–05)' THEN 1
        WHEN 'Morning (06–11)' THEN 2
        WHEN 'Afternoon (12–17)' THEN 3
        ELSE 4
    END;
