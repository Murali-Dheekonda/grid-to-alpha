WITH pivoted AS (
    SELECT
        ticker,
        form,
        filing_date,
        period_of_report,
        accession_no,
        period_end_date,
        period_type,
        period_basis,
        MAX(CASE WHEN metric = 'capex' THEN value_usd_normalized END) / 1e9 AS capex_usd_b,
        MAX(CASE WHEN metric = 'operating_cash_flow' THEN value_usd_normalized END) / 1e9 AS ocf_usd_b
    FROM {{ ref('stg_sec_cashflow') }}
    GROUP BY
        ticker, form, filing_date, period_of_report,
        accession_no, period_end_date, period_type, period_basis
)
SELECT
    ticker,
    form,
    filing_date,
    period_of_report,
    accession_no,
    period_end_date,
    period_type,
    period_basis,
    (period_end_date = period_of_report) AS is_primary_period,
    ROUND(capex_usd_b, 3) AS capex_usd_b,
    ROUND(ocf_usd_b, 3) AS ocf_usd_b,
    ROUND(ocf_usd_b - capex_usd_b, 3) AS free_cash_flow_usd_b,
    ROUND(100.0 * capex_usd_b / NULLIF(ocf_usd_b, 0), 2) AS capex_to_ocf_pct
FROM pivoted
ORDER BY ticker, period_end_date DESC, filing_date DESC
