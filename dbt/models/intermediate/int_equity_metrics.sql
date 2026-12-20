WITH base AS (
    SELECT
        trade_date,
        ticker,
        close_price,
        volume,
        LAG(close_price) OVER (PARTITION BY ticker ORDER BY trade_date) AS prev_close,
        FIRST_VALUE(close_price) OVER (PARTITION BY ticker ORDER BY trade_date) AS first_close,
        MAX(close_price) OVER (
            PARTITION BY ticker
            ORDER BY trade_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS running_peak_close
    FROM {{ ref('stg_equities_daily') }}
),
returns AS (
    SELECT
        *,
        CASE
            WHEN prev_close > 0 THEN (close_price / prev_close) - 1.0
            ELSE NULL
        END AS daily_return
    FROM base
)
SELECT
    trade_date,
    ticker,
    close_price,
    volume,
    ROUND(daily_return, 6) AS daily_return,
    ROUND(100.0 * close_price / NULLIF(first_close, 0), 2) AS indexed_close_100,
    ROUND((close_price / NULLIF(running_peak_close, 0)) - 1.0, 6) AS drawdown_pct,
    CASE
        WHEN COUNT(daily_return) OVER (
            PARTITION BY ticker
            ORDER BY trade_date
            ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
        ) >= 20
        THEN ROUND(
            STDDEV_SAMP(daily_return) OVER (
                PARTITION BY ticker
                ORDER BY trade_date
                ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
            ) * SQRT(252.0),
            6
        )
        ELSE NULL
    END AS rolling_vol_30d_ann
FROM returns
