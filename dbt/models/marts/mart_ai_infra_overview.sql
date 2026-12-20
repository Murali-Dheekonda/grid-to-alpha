-- Strict point-in-time join: uses ONLY annual 10-K FY filings (period_basis = 'FY')
-- so AMZN 10-Q trailing-12-month columns (period_basis = 'TTM') never mix into FY totals.
-- Joins each hyperscaler's latest known 10-K where filing_date <= trade_date (zero look-ahead bias).
WITH trading_dates AS (
    SELECT DISTINCT trade_date
    FROM {{ ref('fct_equity_daily') }}
),
hyperscalers AS (
    SELECT ticker
    FROM {{ ref('dim_entity') }}
    WHERE is_hyperscaler
),
fy_filings AS (
    SELECT
        ticker,
        filing_date,
        period_end_date,
        capex_usd_b,
        ocf_usd_b,
        free_cash_flow_usd_b
    FROM {{ ref('fct_sec_cashflow_vintages') }}
    WHERE form = '10-K'
      AND period_basis = 'FY'
      AND capex_usd_b IS NOT NULL
      AND ocf_usd_b IS NOT NULL
),
pit_per_company AS (
    SELECT
        d.trade_date,
        h.ticker,
        f.filing_date,
        f.period_end_date,
        f.capex_usd_b,
        f.ocf_usd_b,
        f.free_cash_flow_usd_b
    FROM trading_dates d
    CROSS JOIN hyperscalers h
    LEFT JOIN fy_filings f
        ON f.ticker = h.ticker
        AND f.filing_date <= d.trade_date
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY d.trade_date, h.ticker
        ORDER BY f.period_end_date DESC NULLS LAST, f.filing_date DESC NULLS LAST
    ) = 1
),
pit_agg AS (
    SELECT
        trade_date,
        COUNT(capex_usd_b) AS reporting_hyperscalers_count,
        ROUND(SUM(capex_usd_b), 3) AS hyperscaler_fy_capex_usd_b,
        ROUND(SUM(ocf_usd_b), 3) AS hyperscaler_fy_ocf_usd_b,
        ROUND(SUM(free_cash_flow_usd_b), 3) AS hyperscaler_fy_fcf_usd_b,
        MAX(filing_date) AS latest_hyperscaler_filing_date
    FROM pit_per_company
    GROUP BY trade_date
)
SELECT
    e.trade_date,
    e.ticker,
    en.entity_name,
    en.asset_class,
    en.is_hyperscaler,
    en.is_benchmark,
    e.close_price,
    e.volume,
    e.daily_return,
    e.indexed_close_100,
    e.drawdown_pct,
    e.rolling_vol_30d_ann,
    p.reporting_hyperscalers_count,
    (p.reporting_hyperscalers_count = 5) AS is_full_hyperscaler_panel,
    p.hyperscaler_fy_capex_usd_b,
    p.hyperscaler_fy_ocf_usd_b,
    p.hyperscaler_fy_fcf_usd_b,
    ROUND(100.0 * p.hyperscaler_fy_capex_usd_b / NULLIF(p.hyperscaler_fy_ocf_usd_b, 0), 2) AS hyperscaler_capex_to_ocf_pct,
    p.latest_hyperscaler_filing_date
FROM {{ ref('fct_equity_daily') }} e
INNER JOIN {{ ref('dim_entity') }} en
    ON e.ticker = en.ticker
LEFT JOIN pit_agg p
    ON e.trade_date = p.trade_date
ORDER BY e.ticker, e.trade_date
