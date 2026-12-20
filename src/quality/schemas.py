import pandera.pandas as pa

EQUITY_TICKERS = [
    "SMH", "SOXX", "SOXQ", "XSD", "AIQ", "BOTZ", "SPY",
    "NVDA", "TSM", "AVGO", "AMD", "MSFT", "AMZN", "GOOGL", "META", "ORCL",
]
HYPERSCALERS = ["MSFT", "AMZN", "GOOGL", "META", "ORCL"]
GRID_RESPONDENTS = ["MIDA", "CISO", "CAR", "NYIS"]

equity_schema = pa.DataFrameSchema(
    columns={
        "trade_date": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "ticker": pa.Column(
            str, checks=pa.Check.isin(EQUITY_TICKERS), nullable=False, coerce=True
        ),
        "close": pa.Column(float, checks=pa.Check.gt(0), nullable=False, coerce=True),
        "volume": pa.Column(float, checks=pa.Check.ge(0), nullable=True, coerce=True),
    },
    unique=["trade_date", "ticker"],
    strict=True,
)

sec_cashflow_schema = pa.DataFrameSchema(
    columns={
        "ticker": pa.Column(
            str, checks=pa.Check.isin(HYPERSCALERS), nullable=False, coerce=True
        ),
        "form": pa.Column(
            str, checks=pa.Check.isin(["10-K", "10-Q"]), nullable=False, coerce=True
        ),
        "filing_date": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "period_of_report": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "accession_no": pa.Column(
            str, checks=pa.Check.str_length(min_value=10), nullable=False, coerce=True
        ),
        "concept": pa.Column(
            str, checks=pa.Check.str_length(min_value=5), nullable=False, coerce=True
        ),
        "label": pa.Column(str, nullable=False, coerce=True),
        "metric": pa.Column(
            str,
            checks=pa.Check.isin(["operating_cash_flow", "capex"]),
            nullable=False,
            coerce=True,
        ),
        "period_end_date": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "period_type": pa.Column(
            str,
            checks=pa.Check.isin(["FY", "Q1", "Q2", "Q3", "Q4", "YTD"]),
            nullable=False,
            coerce=True,
        ),
        "value_usd_raw": pa.Column(float, nullable=False, coerce=True),
        "value_usd_normalized": pa.Column(float, nullable=False, coerce=True),
    },
    checks=[
        pa.Check(
            lambda df: bool((df["filing_date"] >= df["period_end_date"]).all()),
            error="Found filing_date earlier than period_end_date.",
        ),
        pa.Check(
            lambda df: bool(
                (df.loc[df["metric"] == "capex", "value_usd_normalized"] >= 0).all()
            ),
            error="Normalized capex must be non-negative.",
        ),
    ],
    unique=["accession_no", "metric", "period_end_date", "period_type"],
    strict=True,
)

sec_risk_text_schema = pa.DataFrameSchema(
    columns={
        "ticker": pa.Column(
            str, checks=pa.Check.isin(HYPERSCALERS), nullable=False, coerce=True
        ),
        "form": pa.Column(str, checks=pa.Check.isin(["10-K"]), nullable=False, coerce=True),
        "filing_date": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "period_of_report": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "accession_no": pa.Column(
            str, checks=pa.Check.str_length(min_value=10), nullable=False, coerce=True
        ),
        "risk_text": pa.Column(str, nullable=False, coerce=True),
        "char_count": pa.Column(int, checks=pa.Check.gt(100), nullable=False, coerce=True),
        "word_count": pa.Column(int, checks=pa.Check.gt(20), nullable=False, coerce=True),
    },
    checks=[
        pa.Check(
            lambda df: bool((df["filing_date"] >= df["period_of_report"]).all()),
            error="Found risk-text filing_date earlier than period_of_report.",
        ),
    ],
    unique=["accession_no"],
    strict=True,
)

grid_hourly_schema = pa.DataFrameSchema(
    columns={
        "period_ts": pa.Column("datetime64[ns]", nullable=False, coerce=True),
        "respondent": pa.Column(
            str, checks=pa.Check.isin(GRID_RESPONDENTS), nullable=False, coerce=True
        ),
        "respondent_name": pa.Column(str, nullable=False, coerce=True),
        "fueltype": pa.Column(
            str,
            checks=pa.Check.str_length(min_value=1, max_value=10),
            nullable=False,
            coerce=True,
        ),
        "type_name": pa.Column(str, nullable=False, coerce=True),
        "mwh_value": pa.Column(
            float,
            checks=pa.Check.in_range(-20000.0, 250000.0),
            nullable=True,
            coerce=True,
        ),
        "value_units": pa.Column(
            str, checks=pa.Check.isin(["megawatthours"]), nullable=False, coerce=True
        ),
    },
    unique=["period_ts", "respondent", "fueltype"],
    strict=True,
)