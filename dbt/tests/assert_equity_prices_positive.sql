SELECT trade_date, ticker, close_price
FROM {{ ref('fct_equity_daily') }}
WHERE close_price <= 0
