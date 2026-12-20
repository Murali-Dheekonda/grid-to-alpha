import math
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import duckdb
import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

load_dotenv()

DB_PATH = Path(os.getenv("DUCKDB_PATH", "data/warehouse/grid_to_alpha.duckdb"))

app = FastAPI(
    title="Grid-to-Alpha API",
    version="1.0.0",
    description="Read-only analytics API serving DuckDB + dbt marts for AI infrastructure, equities, SEC filings, and EIA hourly grid load.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["*"],
)


def _df_to_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        clean: dict[str, Any] = {}
        for k, v in row.items():
            if v is None:
                clean[k] = None
            elif isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                clean[k] = None
            elif isinstance(v, pd.Timestamp):
                clean[k] = (
                    v.strftime("%Y-%m-%d")
                    if (v.hour == 0 and v.minute == 0 and v.second == 0)
                    else v.isoformat()
                )
            elif isinstance(v, (date, datetime)):
                clean[k] = v.isoformat()
            elif pd.isna(v):
                clean[k] = None
            elif hasattr(v, "item"):
                clean[k] = v.item()
            else:
                clean[k] = v
        records.append(clean)
    return records


def _query(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    if not DB_PATH.exists():
        raise HTTPException(status_code=503, detail=f"Warehouse not found at {DB_PATH}")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        df = con.execute(sql, params or []).fetchdf()
    return _df_to_records(df)


def _parse_csv_upper(raw: str, default: list[str]) -> list[str]:
    items = [x.strip().upper() for x in raw.split(",") if x.strip()]
    return items if items else default


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.get("/api/health")
def health() -> dict[str, Any]:
    tables = [
        "dim_entity",
        "fct_equity_daily",
        "fct_sec_cashflow_vintages",
        "fct_grid_daily",
        "mart_ai_infra_overview",
        "mart_equity_stats",
        "mart_return_correlations",
        "mart_10k_risk_nlp",
        "mart_grid_profile",
    ]
    counts: dict[str, int] = {}
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        for t in tables:
            counts[t] = int(con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
        date_bounds = con.execute(
            """
            SELECT
                (SELECT MAX(trade_date) FROM fct_equity_daily) AS max_equity_date,
                (SELECT MAX(grid_date) FROM fct_grid_daily WHERE is_complete_day) AS max_grid_complete_date,
                (SELECT MAX(filing_date) FROM fct_sec_cashflow_vintages) AS max_sec_filing_date
            """
        ).fetchdf()
    return {
        "status": "ok",
        "db_path": str(DB_PATH),
        "row_counts": counts,
        "freshness": _df_to_records(date_bounds)[0],
    }


@app.get("/api/entities")
def entities() -> dict[str, Any]:
    return {"data": _query("SELECT * FROM dim_entity ORDER BY asset_class, ticker")}


@app.get("/api/overview")
def overview(
    window: Literal["full_2022_2026", "ai_cycle_2024_2026", "recent_1y"] = "full_2022_2026",
) -> dict[str, Any]:
    pit_latest = _query(
        """
        SELECT trade_date, reporting_hyperscalers_count,
               hyperscaler_fy_capex_usd_b, hyperscaler_fy_ocf_usd_b,
               hyperscaler_fy_fcf_usd_b, hyperscaler_capex_to_ocf_pct,
               latest_hyperscaler_filing_date
        FROM mart_ai_infra_overview
        WHERE is_full_hyperscaler_panel AND ticker = 'SPY'
        ORDER BY trade_date DESC
        LIMIT 1
        """
    )
    pit_timeline = _query(
        """
        SELECT trade_date, hyperscaler_fy_capex_usd_b,
               hyperscaler_fy_ocf_usd_b, hyperscaler_fy_fcf_usd_b,
               hyperscaler_capex_to_ocf_pct, latest_hyperscaler_filing_date
        FROM mart_ai_infra_overview
        WHERE is_full_hyperscaler_panel AND ticker = 'SPY'
        ORDER BY trade_date
        """
    )
    top_stats = _query(
        """
        SELECT ticker, entity_name, asset_class, total_return_pct,
               cagr_pct, ann_vol_pct, sharpe_rf0, max_drawdown_pct,
               spy_beta, ann_alpha_pct
        FROM mart_equity_stats
        WHERE window_label = ?
        ORDER BY sharpe_rf0 DESC NULLS LAST
        """,
        [window],
    )
    grid_snapshot = _query(
        """
        SELECT respondent, MAX(respondent_name) AS respondent_name,
               COUNT(*) AS complete_days,
               ROUND(AVG(total_mwh), 0) AS avg_daily_mwh,
               ROUND(AVG(clean_share_pct), 1) AS avg_clean_pct,
               ROUND(AVG(peak_to_avg_ratio), 3) AS avg_peak_ratio
        FROM fct_grid_daily
        WHERE is_complete_day
        GROUP BY respondent
        ORDER BY avg_daily_mwh DESC
        """
    )
    smh_corr = _query(
        """
        SELECT ticker_b AS ticker, pearson_corr, n_obs
        FROM mart_return_correlations
        WHERE window_label = 'trailing_252d' AND ticker_a = 'SMH'
        ORDER BY pearson_corr DESC
        """
    )
    return {
        "window": window,
        "hyperscaler_pit_latest": pit_latest[0] if pit_latest else None,
        "hyperscaler_pit_timeline": pit_timeline,
        "equity_leaderboard": top_stats,
        "grid_snapshot": grid_snapshot,
        "smh_trailing_corr": smh_corr,
    }


@app.get("/api/equities/stats")
def equity_stats(
    window: Literal["full_2022_2026", "ai_cycle_2024_2026", "recent_1y"] = "full_2022_2026",
) -> dict[str, Any]:
    rows = _query(
        """
        SELECT *
        FROM mart_equity_stats
        WHERE window_label = ?
        ORDER BY sharpe_rf0 DESC NULLS LAST
        """,
        [window],
    )
    return {"window": window, "data": rows}


@app.get("/api/equities/correlations")
def equity_correlations(
    window: Literal["full_2022_2026", "trailing_252d"] = "trailing_252d",
) -> dict[str, Any]:
    rows = _query(
        """
        SELECT ticker_a, ticker_b, pearson_corr, n_obs
        FROM mart_return_correlations
        WHERE window_label = ?
        ORDER BY ticker_a, ticker_b
        """,
        [window],
    )
    return {"window": window, "data": rows}


@app.get("/api/equities/series")
def equity_series(
    tickers: str = Query(default="SMH,NVDA,AVGO,SPY,MSFT,ORCL"),
    start: str = Query(default="2022-01-03", pattern=r"^\d{4}-\d{2}-\d{2}$"),
) -> dict[str, Any]:
    ticker_list = _parse_csv_upper(tickers, ["SMH", "SPY"])
    placeholders = ", ".join(["?"] * len(ticker_list))
    sql = f"""
        SELECT
            trade_date,
            ticker,
            entity_name,
            asset_class,
            close_price,
            daily_return,
            indexed_close_100,
            ROUND(
                100.0 * close_price / NULLIF(
                    FIRST_VALUE(close_price) OVER (PARTITION BY ticker ORDER BY trade_date),
                    0
                ),
                2
            ) AS rebased_100,
            drawdown_pct,
            rolling_vol_30d_ann
        FROM mart_ai_infra_overview
        WHERE ticker IN ({placeholders})
          AND trade_date >= CAST(? AS DATE)
        ORDER BY trade_date, ticker
    """
    rows = _query(sql, [*ticker_list, start])
    return {"tickers": ticker_list, "start": start, "data": rows}


@app.get("/api/fundamentals")
def fundamentals(
    basis: Literal["FY", "TTM", "all"] = "FY",
    deduped: bool = True,
) -> dict[str, Any]:
    if basis == "FY":
        where_clause = "WHERE form = '10-K' AND period_basis = 'FY' AND capex_usd_b IS NOT NULL AND ocf_usd_b IS NOT NULL"
    elif basis == "TTM":
        where_clause = "WHERE period_basis = 'TTM' AND capex_usd_b IS NOT NULL AND ocf_usd_b IS NOT NULL"
    else:
        where_clause = "WHERE capex_usd_b IS NOT NULL AND ocf_usd_b IS NOT NULL"

    qualify_clause = (
        """
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY ticker, period_basis, period_end_date
            ORDER BY filing_date DESC
        ) = 1
        """
        if deduped
        else ""
    )

    rows = _query(
        f"""
        SELECT ticker, form, period_type, period_basis,
               period_end_date, filing_date, accession_no, is_primary_period,
               capex_usd_b, ocf_usd_b, free_cash_flow_usd_b, capex_to_ocf_pct
        FROM fct_sec_cashflow_vintages
        {where_clause}
        {qualify_clause}
        ORDER BY ticker, period_end_date ASC, filing_date DESC
        """
    )

    latest_fy = _query(
        """
        SELECT ticker, period_end_date, filing_date,
               capex_usd_b, ocf_usd_b, free_cash_flow_usd_b, capex_to_ocf_pct
        FROM fct_sec_cashflow_vintages
        WHERE form = '10-K' AND period_basis = 'FY'
          AND capex_usd_b IS NOT NULL AND ocf_usd_b IS NOT NULL
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY ticker ORDER BY period_end_date DESC, filing_date DESC
        ) = 1
        ORDER BY capex_usd_b DESC
        """
    )
    return {"basis": basis, "deduped": deduped, "latest_fy": latest_fy, "data": rows}


@app.get("/api/nlp")
def nlp_risk() -> dict[str, Any]:
    rows = _query(
        """
        SELECT *
        FROM mart_10k_risk_nlp
        ORDER BY ticker, period_of_report ASC
        """
    )
    return {"data": rows}


@app.get("/api/grid/daily")
def grid_daily(
    respondents: str = Query(default="MIDA,CISO,CAR,NYIS"),
) -> dict[str, Any]:
    resp_list = _parse_csv_upper(respondents, ["MIDA", "CISO", "CAR", "NYIS"])
    placeholders = ", ".join(["?"] * len(resp_list))
    rows = _query(
        f"""
        SELECT *
        FROM fct_grid_daily
        WHERE is_complete_day
          AND respondent IN ({placeholders})
        ORDER BY grid_date, respondent
        """,
        resp_list,
    )
    return {
        "respondents": resp_list,
        "timezone_note": "Dates/hours follow EIA-930 UTC reporting.",
        "data": rows,
    }


@app.get("/api/grid/profile")
def grid_profile() -> dict[str, Any]:
    rows = _query(
        """
        SELECT *
        FROM mart_grid_profile
        ORDER BY respondent, grid_hour
        """
    )
    return {"timezone": "UTC", "data": rows}


@app.get("/api/quality")
def quality_audit() -> dict[str, Any]:
    latest = _query(
        """
        SELECT run_id, run_ts, source_name, table_name, row_count, null_row_pct,
               duplicate_key_count, negative_value_count, min_date, max_date,
               validation_status, notes
        FROM dq_audit_log
        WHERE run_ts = (SELECT MAX(run_ts) FROM dq_audit_log)
        ORDER BY table_name
        """
    )
    return {"latest_run": latest}
