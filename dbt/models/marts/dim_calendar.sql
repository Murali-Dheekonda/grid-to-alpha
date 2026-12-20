WITH spine AS (
    SELECT CAST(range AS DATE) AS date_day
    FROM range(DATE '2022-01-01', DATE '2030-01-01', INTERVAL 1 DAY)
),
bounds AS (
    SELECT GREATEST(
        (SELECT MAX(trade_date) FROM {{ ref('stg_equities_daily') }}),
        (SELECT MAX(grid_date) FROM {{ ref('int_grid_daily') }})
    ) AS max_date
),
trading_days AS (
    SELECT DISTINCT trade_date AS date_day
    FROM {{ ref('stg_equities_daily') }}
)
SELECT
    s.date_day,
    EXTRACT(YEAR FROM s.date_day)::INTEGER AS calendar_year,
    EXTRACT(QUARTER FROM s.date_day)::INTEGER AS calendar_quarter,
    EXTRACT(MONTH FROM s.date_day)::INTEGER AS calendar_month,
    EXTRACT(ISODOW FROM s.date_day)::INTEGER AS iso_day_of_week,
    (EXTRACT(ISODOW FROM s.date_day) IN (6, 7)) AS is_weekend,
    (td.date_day IS NOT NULL) AS is_trading_day,
    CAST(DATE_TRUNC('quarter', s.date_day) AS DATE) AS quarter_start_date
FROM spine s
CROSS JOIN bounds b
LEFT JOIN trading_days td
    ON s.date_day = td.date_day
WHERE s.date_day <= b.max_date
ORDER BY s.date_day
