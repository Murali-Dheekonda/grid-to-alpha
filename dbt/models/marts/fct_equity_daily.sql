SELECT
    trade_date,
    ticker,
    close_price,
    volume,
    daily_return,
    indexed_close_100,
    drawdown_pct,
    rolling_vol_30d_ann
FROM {{ ref('int_equity_metrics') }}
ORDER BY ticker, trade_date
