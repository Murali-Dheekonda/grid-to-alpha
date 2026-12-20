import os
from pathlib import Path
import duckdb
from dotenv import load_dotenv

load_dotenv()
DB_PATH = Path(os.getenv("DUCKDB_PATH", "data/warehouse/grid_to_alpha.duckdb"))


def main() -> None:
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        print("=== 1. Latest 10-K FY per hyperscaler (apples-to-apples annual) ===")
        print(con.execute("""
            SELECT ticker, form, period_basis, period_end_date, filing_date,
                   capex_usd_b, ocf_usd_b, free_cash_flow_usd_b, capex_to_ocf_pct
            FROM fct_sec_cashflow_vintages
            WHERE form = '10-K' AND period_basis = 'FY'
            QUALIFY ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY period_end_date DESC, filing_date DESC) = 1
            ORDER BY ticker
        """).fetchdf().to_string(index=False))

        print("\n=== 2. AMZN 10-Q TTM rows (confirming why we split period_basis) ===")
        print(con.execute("""
            SELECT ticker, form, period_type, period_basis, period_end_date,
                   filing_date, capex_usd_b, ocf_usd_b, free_cash_flow_usd_b
            FROM fct_sec_cashflow_vintages
            WHERE ticker = 'AMZN' AND period_basis = 'TTM'
            ORDER BY period_end_date DESC, filing_date DESC
            LIMIT 6
        """).fetchdf().to_string(index=False))

        print("\n=== 3. Latest Full 5-Hyperscaler Point-in-Time Snapshot ===")
        print(con.execute("""
            SELECT trade_date, reporting_hyperscalers_count, hyperscaler_fy_capex_usd_b,
                   hyperscaler_fy_ocf_usd_b, hyperscaler_fy_fcf_usd_b,
                   hyperscaler_capex_to_ocf_pct, latest_hyperscaler_filing_date
            FROM mart_ai_infra_overview
            WHERE is_full_hyperscaler_panel AND ticker = 'SPY'
            ORDER BY trade_date DESC
            LIMIT 3
        """).fetchdf().to_string(index=False))

        print("\n=== 4. Negative Grid MWh Rows by Fueltype ===")
        print(con.execute("""
            SELECT fueltype, type_name, COUNT(*) AS total_rows,
                   SUM(CASE WHEN mwh_value < 0 THEN 1 ELSE 0 END) AS neg_rows,
                   ROUND(MIN(mwh_value), 1) AS min_mwh,
                   ROUND(MAX(mwh_value), 1) AS max_mwh
            FROM raw_grid_hourly
            GROUP BY fueltype, type_name
            ORDER BY neg_rows DESC, fueltype
        """).fetchdf().to_string(index=False))

        print("\n=== 5. Grid Daily Summary (complete days >= 23h) ===")
        print(con.execute("""
            SELECT respondent, COUNT(*) AS complete_days,
                   ROUND(AVG(total_mwh), 0) AS avg_daily_mwh,
                   ROUND(AVG(clean_share_pct), 1) AS avg_clean_pct,
                   ROUND(AVG(peak_to_avg_ratio), 3) AS avg_peak_ratio
            FROM fct_grid_daily
            WHERE is_complete_day
            GROUP BY respondent
            ORDER BY respondent
        """).fetchdf().to_string(index=False))


if __name__ == "__main__":
    main()
