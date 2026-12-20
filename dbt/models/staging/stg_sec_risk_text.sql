SELECT
    UPPER(TRIM(ticker)) AS ticker,
    TRIM(form) AS form,
    CAST(filing_date AS DATE) AS filing_date,
    CAST(period_of_report AS DATE) AS period_of_report,
    TRIM(accession_no) AS accession_no,
    risk_text,
    CAST(char_count AS BIGINT) AS char_count,
    CAST(word_count AS BIGINT) AS word_count
FROM {{ source('raw', 'raw_sec_risk_text') }}
