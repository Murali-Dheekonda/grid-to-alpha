WITH hourly_system_load AS (
    SELECT
        grid_date,
        respondent,
        respondent_name,
        period_ts,
        SUM(COALESCE(mwh_value, 0)) AS hourly_total_mwh
    FROM {{ ref('stg_grid_hourly') }}
    GROUP BY grid_date, respondent, respondent_name, period_ts
),
daily_load_stats AS (
    SELECT
        grid_date,
        respondent,
        respondent_name,
        COUNT(*) AS hours_reported,
        ROUND(SUM(hourly_total_mwh), 2) AS total_mwh,
        ROUND(AVG(hourly_total_mwh), 2) AS avg_hour_mwh,
        ROUND(MAX(hourly_total_mwh), 2) AS peak_hour_mwh,
        ROUND(MIN(hourly_total_mwh), 2) AS min_hour_mwh
    FROM hourly_system_load
    GROUP BY grid_date, respondent, respondent_name
),
daily_fuel_mix AS (
    SELECT
        grid_date,
        respondent,
        SUM(CASE WHEN fueltype = 'NUC' THEN COALESCE(mwh_value, 0) ELSE 0 END) AS nuclear_mwh,
        SUM(CASE WHEN fueltype IN ('SUN', 'WND', 'WAT', 'GEO') THEN COALESCE(mwh_value, 0) ELSE 0 END) AS renewable_mwh,
        SUM(CASE WHEN fueltype IN ('NG', 'COL', 'OIL') THEN COALESCE(mwh_value, 0) ELSE 0 END) AS fossil_mwh,
        SUM(CASE WHEN fueltype IN ('BAT', 'PS') THEN COALESCE(mwh_value, 0) ELSE 0 END) AS battery_net_mwh,
        SUM(CASE WHEN fueltype NOT IN ('NUC', 'SUN', 'WND', 'WAT', 'GEO', 'NG', 'COL', 'OIL', 'BAT', 'PS') THEN COALESCE(mwh_value, 0) ELSE 0 END) AS other_mwh
    FROM {{ ref('stg_grid_hourly') }}
    GROUP BY grid_date, respondent
)
SELECT
    l.grid_date,
    l.respondent,
    l.respondent_name,
    l.hours_reported,
    (l.hours_reported >= 23) AS is_complete_day,
    l.total_mwh,
    l.avg_hour_mwh,
    l.peak_hour_mwh,
    l.min_hour_mwh,
    ROUND(l.peak_hour_mwh / NULLIF(l.avg_hour_mwh, 0), 4) AS peak_to_avg_ratio,
    ROUND(f.nuclear_mwh, 2) AS nuclear_mwh,
    ROUND(f.renewable_mwh, 2) AS renewable_mwh,
    ROUND(f.fossil_mwh, 2) AS fossil_mwh,
    ROUND(f.battery_net_mwh, 2) AS battery_net_mwh,
    ROUND(f.other_mwh, 2) AS other_mwh,
    ROUND(100.0 * f.nuclear_mwh / NULLIF(l.total_mwh, 0), 2) AS nuclear_share_pct,
    ROUND(100.0 * f.renewable_mwh / NULLIF(l.total_mwh, 0), 2) AS renewable_share_pct,
    ROUND(100.0 * f.fossil_mwh / NULLIF(l.total_mwh, 0), 2) AS fossil_share_pct,
    ROUND(100.0 * (f.nuclear_mwh + f.renewable_mwh) / NULLIF(l.total_mwh, 0), 2) AS clean_share_pct
FROM daily_load_stats l
INNER JOIN daily_fuel_mix f
    ON l.grid_date = f.grid_date
    AND l.respondent = f.respondent
