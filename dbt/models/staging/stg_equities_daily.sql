SELECT
    CAST(trade_date AS DATE) AS trade_date,
    UPPER(TRIM(ticker)) AS ticker,
    CAST(close AS DOUBLE) AS close_price,
    CAST(volume AS DOUBLE) AS volume
FROM {{ source('raw', 'raw_equities_daily') }}
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY UPPER(TRIM(ticker)), CAST(trade_date AS DATE)
    ORDER BY trade_date DESC
) = 1
