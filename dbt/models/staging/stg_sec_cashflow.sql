SELECT
    UPPER(TRIM(ticker)) AS ticker,
    TRIM(form) AS form,
    CAST(filing_date AS DATE) AS filing_date,
    CAST(period_of_report AS DATE) AS period_of_report,
    TRIM(accession_no) AS accession_no,
    TRIM(concept) AS concept,
    TRIM(label) AS label,
    TRIM(metric) AS metric,
    CAST(period_end_date AS DATE) AS period_end_date,
    TRIM(period_type) AS period_type,
    CASE
        WHEN TRIM(form) = '10-Q' AND TRIM(period_type) = 'FY' THEN 'TTM'
        ELSE TRIM(period_type)
    END AS period_basis,
    CAST(value_usd_raw AS DOUBLE) AS value_usd_raw,
    CAST(value_usd_normalized AS DOUBLE) AS value_usd_normalized
FROM {{ source('raw', 'raw_sec_cashflow_long') }}
