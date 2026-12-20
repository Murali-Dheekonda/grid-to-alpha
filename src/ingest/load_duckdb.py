import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd
import pandera.pandas as pa
from dotenv import load_dotenv

from src.quality.schemas import (
    equity_schema,
    grid_hourly_schema,
    sec_cashflow_schema,
    sec_risk_text_schema,
)

load_dotenv()

RAW_DIR = Path("data/raw")
DB_PATH = Path(os.getenv("DUCKDB_PATH", "data/warehouse/grid_to_alpha.duckdb"))

PERIOD_COL_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\s+\((FY|Q[1-4]|YTD)\)$")

# Exact cash-flow XBRL concepts confirmed across all 5 hyperscalers.
# Explicitly excludes us-gaap_CapitalExpendituresIncurredButNotYetPaid (accrued/non-cash).
CONCEPT_TO_METRIC = {
    "us-gaap_NetCashProvidedByUsedInOperatingActivities": "operating_cash_flow",
    "us-gaap_PaymentsToAcquirePropertyPlantAndEquipment": "capex",
    "us-gaap_PaymentsToAcquireProductiveAssets": "capex",  # AMZN
}


def prepare_equities(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path).copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"]).astype("datetime64[ns]")
    df["ticker"] = df["ticker"].astype(str).str.strip().str.upper()
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce")
    return df[["trade_date", "ticker", "close", "volume"]].reset_index(drop=True)


def prepare_sec_cashflow(path: Path) -> pd.DataFrame:
    raw = pd.read_parquet(path).copy()
    is_abstract = raw["abstract"].astype(str).str.strip().str.lower() == "true"
    is_dimension = raw["dimension"].astype(str).str.strip().str.lower() == "true"

    filtered = raw.loc[
        (~is_abstract) & (~is_dimension) & (raw["concept"].isin(CONCEPT_TO_METRIC))
    ].copy()
    filtered["metric"] = filtered["concept"].map(CONCEPT_TO_METRIC)

    period_cols = [c for c in filtered.columns if PERIOD_COL_RE.match(c)]
    if not period_cols:
        raise RuntimeError("No matching SEC period columns found in raw cash-flow file.")

    id_vars = [
        "ticker", "form", "filing_date", "period_of_report",
        "accession_no", "concept", "label", "metric",
    ]
    long_df = filtered.melt(
        id_vars=id_vars,
        value_vars=period_cols,
        var_name="period_col",
        value_name="value_str",
    )
    long_df["value_usd_raw"] = pd.to_numeric(long_df["value_str"], errors="coerce")
    long_df = long_df.dropna(subset=["value_usd_raw"]).copy()

    extracted = long_df["period_col"].str.extract(PERIOD_COL_RE)
    long_df["period_end_date"] = pd.to_datetime(extracted[0]).astype("datetime64[ns]")
    long_df["period_type"] = extracted[1].astype(str)

    for col in ["filing_date", "period_of_report"]:
        long_df[col] = pd.to_datetime(long_df[col]).astype("datetime64[ns]")

    long_df["value_usd_normalized"] = long_df["value_usd_raw"].where(
        long_df["metric"] != "capex", long_df["value_usd_raw"].abs()
    )

    out_cols = [
        "ticker", "form", "filing_date", "period_of_report", "accession_no",
        "concept", "label", "metric", "period_end_date", "period_type",
        "value_usd_raw", "value_usd_normalized",
    ]
    long_df = long_df[out_cols].sort_values(
        ["ticker", "metric", "period_end_date", "filing_date"]
    ).reset_index(drop=True)

    dups = long_df[
        long_df.duplicated(
            subset=["accession_no", "metric", "period_end_date", "period_type"],
            keep=False,
        )
    ]
    if not dups.empty:
        print("[WARN] Duplicate SEC keys detected:")
        print(
            dups[["ticker", "form", "accession_no", "metric", "period_end_date", "period_type", "label", "value_usd_raw"]]
            .head(20)
            .to_string(index=False)
        )

    return long_df


def prepare_sec_risk_text(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path).copy()
    df["filing_date"] = pd.to_datetime(df["filing_date"]).astype("datetime64[ns]")
    df["period_of_report"] = pd.to_datetime(df["period_of_report"]).astype("datetime64[ns]")
    df["risk_text"] = df["risk_text"].astype(str)
    df["char_count"] = df["risk_text"].str.len().astype("int64")
    df["word_count"] = df["risk_text"].str.split().str.len().astype("int64")
    return df[
        ["ticker", "form", "filing_date", "period_of_report", "accession_no", "risk_text", "char_count", "word_count"]
    ].reset_index(drop=True)


def prepare_grid_hourly(path: Path) -> pd.DataFrame:
    raw = pd.read_parquet(path).copy()
    grid = raw.rename(
        columns={
            "respondent-name": "respondent_name",
            "type-name": "type_name",
            "value": "mwh_value",
            "value-units": "value_units",
        }
    ).copy()
    grid["period_ts"] = pd.to_datetime(grid["period"], format="%Y-%m-%dT%H").astype(
        "datetime64[ns]"
    )
    grid["mwh_value"] = pd.to_numeric(grid["mwh_value"], errors="coerce")
    return grid[
        ["period_ts", "respondent", "respondent_name", "fueltype", "type_name", "mwh_value", "value_units"]
    ].reset_index(drop=True)


def ensure_audit_table(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS dq_audit_log (
            run_id VARCHAR,
            run_ts TIMESTAMP,
            source_name VARCHAR,
            table_name VARCHAR,
            row_count BIGINT,
            null_row_pct DOUBLE,
            duplicate_key_count BIGINT,
            negative_value_count BIGINT,
            min_date VARCHAR,
            max_date VARCHAR,
            validation_status VARCHAR,
            notes VARCHAR
        )
        """
    )


def log_audit(
    con: duckdb.DuckDBPyConnection,
    run_id: str,
    run_ts: datetime,
    source_name: str,
    table_name: str,
    df: pd.DataFrame,
    key_cols: list[str],
    value_col: str | None,
    date_col: str | None,
    status: str,
    notes: str,
) -> None:
    row_count = int(len(df))
    null_row_pct = round(float(df.isna().any(axis=1).mean() * 100.0), 4) if row_count else 0.0
    dup_count = int(df.duplicated(subset=key_cols).sum()) if row_count and key_cols else 0
    neg_count = (
        int((pd.to_numeric(df[value_col], errors="coerce") < 0).sum())
        if value_col and value_col in df.columns
        else 0
    )
    min_d = str(df[date_col].min().date()) if row_count and date_col and date_col in df.columns else None
    max_d = str(df[date_col].max().date()) if row_count and date_col and date_col in df.columns else None

    con.execute(
        """
        INSERT INTO dq_audit_log (
            run_id, run_ts, source_name, table_name, row_count, null_row_pct,
            duplicate_key_count, negative_value_count, min_date, max_date,
            validation_status, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            run_id, run_ts, source_name, table_name, row_count, null_row_pct,
            dup_count, neg_count, min_d, max_d, status, notes[:500],
        ],
    )


def validate_and_load(
    con: duckdb.DuckDBPyConnection,
    run_id: str,
    run_ts: datetime,
    source_name: str,
    table_name: str,
    df: pd.DataFrame,
    schema: pa.DataFrameSchema,
    key_cols: list[str],
    value_col: str | None,
    date_col: str | None,
) -> None:
    try:
        validated = schema.validate(df, lazy=True)
    except Exception as exc:
        log_audit(
            con, run_id, run_ts, source_name, table_name, df,
            key_cols, value_col, date_col, "FAIL", str(exc),
        )
        print(f"[FAIL] {table_name}: {exc}")
        raise

    con.register("_tmp_load", validated)
    con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM _tmp_load")
    con.unregister("_tmp_load")

    log_audit(
        con, run_id, run_ts, source_name, table_name, validated,
        key_cols, value_col, date_col, "PASS", "Pandera schema validated and loaded.",
    )
    print(f"[PASS] {table_name}: {len(validated):,} rows loaded")


def main() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    run_id = str(uuid.uuid4())[:8]
    run_ts = datetime.now(timezone.utc).replace(tzinfo=None)

    jobs = [
        (
            "yfinance",
            "raw_equities_daily",
            prepare_equities(RAW_DIR / "equities_daily.parquet"),
            equity_schema,
            ["trade_date", "ticker"],
            "close",
            "trade_date",
        ),
        (
            "sec_edgar_xbrl",
            "raw_sec_cashflow_long",
            prepare_sec_cashflow(RAW_DIR / "sec_cashflow_raw.parquet"),
            sec_cashflow_schema,
            ["accession_no", "metric", "period_end_date", "period_type"],
            "value_usd_raw",
            "period_end_date",
        ),
        (
            "sec_edgar_10k_text",
            "raw_sec_risk_text",
            prepare_sec_risk_text(RAW_DIR / "sec_risk_text_raw.parquet"),
            sec_risk_text_schema,
            ["accession_no"],
            None,
            "filing_date",
        ),
        (
            "eia_api_v2",
            "raw_grid_hourly",
            prepare_grid_hourly(RAW_DIR / "grid_hourly_raw.parquet"),
            grid_hourly_schema,
            ["period_ts", "respondent", "fueltype"],
            "mwh_value",
            "period_ts",
        ),
    ]

    with duckdb.connect(str(DB_PATH)) as con:
        ensure_audit_table(con)
        for source_name, table_name, df, schema, key_cols, value_col, date_col in jobs:
            validate_and_load(
                con, run_id, run_ts, source_name, table_name,
                df, schema, key_cols, value_col, date_col,
            )

        print("\n=== dq_audit_log ===")
        print(con.execute("SELECT table_name, row_count, null_row_pct, duplicate_key_count, negative_value_count, min_date, max_date, validation_status FROM dq_audit_log ORDER BY run_ts DESC, table_name").fetchdf().to_string(index=False))

        print("\n=== SEC period_type counts by ticker ===")
        print(con.execute("SELECT ticker, form, period_type, COUNT(*) AS rows FROM raw_sec_cashflow_long GROUP BY ALL ORDER BY ALL").fetchdf().to_string(index=False))

        print("\n=== Latest FY CapEx vs OCF ($B, raw vs normalized) ===")
        print(con.execute("""
            SELECT ticker, period_end_date::DATE AS period_end, metric,
                   ROUND(value_usd_raw / 1e9, 2) AS raw_usd_b,
                   ROUND(value_usd_normalized / 1e9, 2) AS norm_usd_b,
                   filing_date::DATE AS filing_date
            FROM raw_sec_cashflow_long
            WHERE period_type = 'FY'
            QUALIFY ROW_NUMBER() OVER (PARTITION BY ticker, metric ORDER BY period_end_date DESC, filing_date DESC) = 1
            ORDER BY ticker, metric
        """).fetchdf().to_string(index=False))


if __name__ == "__main__":
    main()