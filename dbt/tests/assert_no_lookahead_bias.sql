-- Passes only when zero rows are returned.
SELECT 'sec_vintage' AS source_check, ticker, CAST(filing_date AS VARCHAR) AS dt_a, CAST(period_end_date AS VARCHAR) AS dt_b
FROM {{ ref('fct_sec_cashflow_vintages') }}
WHERE filing_date < period_end_date

UNION ALL

SELECT 'pit_overview' AS source_check, ticker, CAST(latest_hyperscaler_filing_date AS VARCHAR) AS dt_a, CAST(trade_date AS VARCHAR) AS dt_b
FROM {{ ref('mart_ai_infra_overview') }}
WHERE latest_hyperscaler_filing_date IS NOT NULL
  AND latest_hyperscaler_filing_date > trade_date
