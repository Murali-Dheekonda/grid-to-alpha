import math
import os
import re
from collections import Counter
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(os.getenv("DUCKDB_PATH", "data/warehouse/grid_to_alpha.duckdb"))

THEME_PATTERNS: dict[str, re.Pattern[str]] = {
    "power_grid": re.compile(
        r"\b(?:"
        r"electricity|"
        r"electric(?:al)?\s+(?:power|grid|utilit(?:y|ies)|energy|supply|demand|infrastructure|costs?|capacity|generation|consumption)|"
        r"power\s+(?:grid|supply|generation|capacity|constraints?|shortages?|outages?|infrastructure|costs?|requirements?|demand|utilit(?:y|ies)|plants?|purchase\s+agreements?)|"
        r"utility[\s-]scale|"
        r"(?:electric|power|energy|local|regional)\s+utilit(?:y|ies)|"
        r"utilit(?:y|ies)\s+(?:providers?|companies|grids?|interconnections?|commissions?|rates?)|"
        r"transmission\s+(?:lines?|grid|constraints?|capacity|infrastructure|interconnection)|"
        r"interconnection|substation|megawatts?|gigawatts?|mwh|gwh|"
        r"grid\s+(?:constraints?|capacity|reliability|congestion|stability|modernization|infrastructure|operators?)|"
        r"energy\s+(?:supply|costs?|consumption|demand|infrastructure|availability|sources?|transition|shortages?|constraints?|generation|capacity)"
        r")\b",
        re.IGNORECASE,
    ),
    "data_center_capex": re.compile(
        r"\b(?:"
        r"data\s+centers?|capital\s+expenditures?|capex|"
        r"infrastructure\s+(?:investments?|spending|build[\s-]?out|capacity)|"
        r"server\s+farms?|compute\s+capacity|cloud\s+infrastructure"
        r")\b",
        re.IGNORECASE,
    ),
    "ai_chips_supply": re.compile(
        r"\b(?:"
        r"gpus?|semiconductors?|accelerators?|nvidia|custom\s+silicon|specialized\s+chips?|"
        r"chip\s+(?:shortages?|supply)|supply\s+chain\s+(?:constraints?|disruptions?)|"
        r"foundr(?:y|ies)|tsmc|leading[\s-]?edge"
        r")\b",
        re.IGNORECASE,
    ),
    "cooling_water_env": re.compile(
        r"\b(?:"
        r"water\s+(?:usage|consumption|supply|scarcity|stress|rights?)|"
        r"liquid\s+cooling|cooling|carbon\s+emissions?|net[\s-]?zero|"
        r"renewable\s+energy|sustainability|nuclear"
        r")\b",
        re.IGNORECASE,
    ),
    "ai_roi_depreciation": re.compile(
        r"\b(?:"
        r"depreciation|useful\s+(?:life|lives)|impairment|monetiz(?:e|ation|ing)|"
        r"return\s+on\s+(?:capital|investment)|underutiliz(?:e|ed|ation)|"
        r"excess\s+capacity|overcapacity"
        r")\b",
        re.IGNORECASE,
    ),
}

TOKEN_RE = re.compile(r"[a-z]{3,}")


def write_table(con: duckdb.DuckDBPyConnection, table_name: str, df: pd.DataFrame) -> None:
    con.register("_tmp_df", df)
    con.execute(f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM _tmp_df")
    con.unregister("_tmp_df")
    print(f"[OK] {table_name}: {len(df):,} rows")


def compute_equity_stats(eq: pd.DataFrame, entities: pd.DataFrame) -> pd.DataFrame:
    eq = eq.copy()
    eq["trade_date"] = pd.to_datetime(eq["trade_date"])
    max_date = eq["trade_date"].max()
    windows = {
        "full_2022_2026": eq["trade_date"].min(),
        "ai_cycle_2024_2026": pd.Timestamp("2024-01-01"),
        "recent_1y": max_date - pd.DateOffset(years=1),
    }

    spy_all = (
        eq.loc[eq["ticker"] == "SPY", ["trade_date", "close_price", "daily_return"]]
        .sort_values("trade_date")
        .rename(columns={"daily_return": "spy_ret", "close_price": "spy_close"})
    )
    meta = entities.set_index("ticker")[["entity_name", "asset_class"]].to_dict("index")

    records: list[dict] = []
    for window_label, start_dt in windows.items():
        win_eq = eq.loc[eq["trade_date"] >= start_dt].copy()
        win_spy = spy_all.loc[spy_all["trade_date"] >= start_dt, ["trade_date", "spy_ret"]]

        for ticker, grp in win_eq.groupby("ticker", sort=True):
            grp = grp.sort_values("trade_date").reset_index(drop=True)
            if len(grp) < 30:
                continue

            prices = grp["close_price"].astype(float)
            first_px = float(prices.iloc[0])
            last_px = float(prices.iloc[-1])
            total_ret_pct = (last_px / first_px - 1.0) * 100.0

            ret_series = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
            n_ret = len(ret_series)
            cagr_pct = ((last_px / first_px) ** (252.0 / max(n_ret, 1)) - 1.0) * 100.0
            ann_vol_pct = float(ret_series.std(ddof=1) * np.sqrt(252.0) * 100.0)
            sharpe_rf0 = (
                float((ret_series.mean() / ret_series.std(ddof=1)) * np.sqrt(252.0))
                if ret_series.std(ddof=1) > 0
                else np.nan
            )
            running_peak = prices.cummax()
            max_dd_pct = float(((prices / running_peak) - 1.0).min() * 100.0)

            grp_ret = grp[["trade_date"]].copy()
            grp_ret["asset_ret"] = prices.pct_change()
            aligned = (
                grp_ret.merge(win_spy, on="trade_date", how="inner")
                .replace([np.inf, -np.inf], np.nan)
                .dropna(subset=["asset_ret", "spy_ret"])
            )

            if ticker == "SPY":
                beta, beta_se, beta_t, beta_p = 1.0, 0.0, np.nan, np.nan
                ann_alpha_pct, alpha_t, alpha_p, r_squared = 0.0, np.nan, np.nan, 1.0
            else:
                X = sm.add_constant(aligned["spy_ret"].to_numpy(dtype=float))
                y = aligned["asset_ret"].to_numpy(dtype=float)
                model = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
                ann_alpha_pct = float(model.params[0] * 252.0 * 100.0)
                beta = float(model.params[1])
                beta_se = float(model.bse[1])
                alpha_t = float(model.tvalues[0])
                beta_t = float(model.tvalues[1])
                alpha_p = float(model.pvalues[0])
                beta_p = float(model.pvalues[1])
                r_squared = float(model.rsquared)

            records.append(
                {
                    "ticker": ticker,
                    "entity_name": meta[ticker]["entity_name"],
                    "asset_class": meta[ticker]["asset_class"],
                    "window_label": window_label,
                    "start_date": grp["trade_date"].iloc[0].date(),
                    "end_date": grp["trade_date"].iloc[-1].date(),
                    "n_days": int(len(grp)),
                    "total_return_pct": round(total_ret_pct, 2),
                    "cagr_pct": round(cagr_pct, 2),
                    "ann_vol_pct": round(ann_vol_pct, 2),
                    "sharpe_rf0": round(sharpe_rf0, 3) if np.isfinite(sharpe_rf0) else None,
                    "max_drawdown_pct": round(max_dd_pct, 2),
                    "spy_beta": round(beta, 4),
                    "spy_beta_hac_se": round(beta_se, 4),
                    "spy_beta_tstat": round(beta_t, 2) if np.isfinite(beta_t) else None,
                    "spy_beta_pval": round(beta_p, 6) if np.isfinite(beta_p) else None,
                    "ann_alpha_pct": round(ann_alpha_pct, 2),
                    "alpha_hac_tstat": round(alpha_t, 2) if np.isfinite(alpha_t) else None,
                    "alpha_hac_pval": round(alpha_p, 6) if np.isfinite(alpha_p) else None,
                    "r_squared": round(r_squared, 4),
                }
            )

    return pd.DataFrame(records).sort_values(
        ["window_label", "sharpe_rf0"], ascending=[True, False], na_position="last"
    ).reset_index(drop=True)


def compute_return_correlations(eq: pd.DataFrame) -> pd.DataFrame:
    piv = eq.pivot(index="trade_date", columns="ticker", values="daily_return").sort_index()
    windows = {
        "full_2022_2026": piv,
        "trailing_252d": piv.tail(252),
    }

    rows: list[dict] = []
    for window_label, sub in windows.items():
        corr = sub.corr(min_periods=30)
        not_null = sub.notna().astype(int)
        counts = not_null.T @ not_null
        tickers = list(corr.columns)
        for ta in tickers:
            for tb in tickers:
                val = corr.loc[ta, tb]
                if pd.isna(val):
                    continue
                rows.append(
                    {
                        "window_label": window_label,
                        "ticker_a": ta,
                        "ticker_b": tb,
                        "pearson_corr": round(float(val), 4),
                        "n_obs": int(counts.loc[ta, tb]),
                    }
                )
    return pd.DataFrame(rows)


def compute_tfidf_vectors(texts: list[str]) -> list[dict[str, float]]:
    doc_counts = [Counter(TOKEN_RE.findall(t.lower())) for t in texts]
    n_docs = len(doc_counts)
    df_counts: Counter[str] = Counter()
    for cnt in doc_counts:
        df_counts.update(cnt.keys())

    idf = {
        term: math.log((1.0 + n_docs) / (1.0 + df)) + 1.0
        for term, df in df_counts.items()
    }

    vectors: list[dict[str, float]] = []
    for cnt in doc_counts:
        raw_vec = {t: (1.0 + math.log(c)) * idf[t] for t, c in cnt.items()}
        norm = math.sqrt(sum(v * v for v in raw_vec.values()))
        if norm > 0:
            vectors.append({t: v / norm for t, v in raw_vec.items()})
        else:
            vectors.append({})
    return vectors


def extract_snippet(text: str, pattern: re.Pattern[str], window: int = 110) -> str | None:
    match = pattern.search(text)
    if not match:
        return None
    start = max(0, match.start() - window)
    end = min(len(text), match.end() + window)
    snippet = re.sub(r"\s+", " ", text[start:end]).strip()
    return snippet


def compute_10k_nlp(risk_df: pd.DataFrame) -> pd.DataFrame:
    df = risk_df.copy()
    df["filing_date"] = pd.to_datetime(df["filing_date"]).dt.date
    df["period_of_report"] = pd.to_datetime(df["period_of_report"]).dt.date
    df = df.sort_values(["ticker", "period_of_report", "filing_date"]).reset_index(drop=True)

    tfidf_vecs = compute_tfidf_vectors(df["risk_text"].tolist())
    prev_vec_by_ticker: dict[str, dict[str, float]] = {}
    prev_power_by_ticker: dict[str, float] = {}

    records: list[dict] = []
    for idx, row in df.iterrows():
        ticker = str(row["ticker"])
        text = str(row["risk_text"])
        words = max(int(row["word_count"]), 1)

        vec = tfidf_vecs[idx]
        if ticker in prev_vec_by_ticker:
            prev_vec = prev_vec_by_ticker[ticker]
            cos_sim = sum(vec[t] * prev_vec[t] for t in (vec.keys() & prev_vec.keys()))
            cos_sim = max(0.0, min(1.0, cos_sim))
            novelty = 1.0 - cos_sim
        else:
            cos_sim = None
            novelty = None
        prev_vec_by_ticker[ticker] = vec

        rec: dict = {
            "ticker": ticker,
            "form": str(row["form"]),
            "period_of_report": row["period_of_report"],
            "filing_date": row["filing_date"],
            "accession_no": str(row["accession_no"]),
            "word_count": int(row["word_count"]),
            "char_count": int(row["char_count"]),
            "yoy_cosine_sim_prev": round(cos_sim, 4) if cos_sim is not None else None,
            "yoy_novelty_score": round(novelty, 4) if novelty is not None else None,
        }

        for theme, pat in THEME_PATTERNS.items():
            hits = len(pat.findall(text))
            per_10k = round(10000.0 * hits / words, 2)
            rec[f"{theme}_hits"] = int(hits)
            rec[f"{theme}_per_10k_words"] = per_10k

        curr_pg = rec["power_grid_per_10k_words"]
        rec["power_grid_yoy_delta_per_10k"] = (
            round(curr_pg - prev_power_by_ticker[ticker], 2)
            if ticker in prev_power_by_ticker
            else None
        )
        prev_power_by_ticker[ticker] = curr_pg
        rec["sample_power_snippet"] = extract_snippet(text, THEME_PATTERNS["power_grid"])
        records.append(rec)

    return pd.DataFrame(records)


def build_grid_profile(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """
        WITH complete_days AS (
            SELECT grid_date, respondent
            FROM fct_grid_daily
            WHERE is_complete_day
        ),
        hourly_pivoted AS (
            SELECT
                g.grid_date,
                g.respondent,
                g.respondent_name,
                g.grid_hour,
                SUM(COALESCE(g.mwh_value, 0)) AS total_mwh,
                SUM(CASE WHEN g.fueltype = 'SUN' THEN COALESCE(g.mwh_value, 0) ELSE 0 END) AS solar_mwh,
                SUM(CASE WHEN g.fueltype = 'WND' THEN COALESCE(g.mwh_value, 0) ELSE 0 END) AS wind_mwh,
                SUM(CASE WHEN g.fueltype = 'NUC' THEN COALESCE(g.mwh_value, 0) ELSE 0 END) AS nuclear_mwh,
                SUM(CASE WHEN g.fueltype = 'NG'  THEN COALESCE(g.mwh_value, 0) ELSE 0 END) AS gas_mwh,
                SUM(CASE WHEN g.fueltype = 'COL' THEN COALESCE(g.mwh_value, 0) ELSE 0 END) AS coal_mwh,
                SUM(CASE WHEN g.fueltype IN ('BAT', 'PS') THEN COALESCE(g.mwh_value, 0) ELSE 0 END) AS battery_net_mwh,
                SUM(CASE WHEN g.fueltype IN ('NUC', 'SUN', 'WND', 'WAT', 'GEO') THEN COALESCE(g.mwh_value, 0) ELSE 0 END) AS clean_mwh
            FROM stg_grid_hourly g
            INNER JOIN complete_days c
                ON g.grid_date = c.grid_date AND g.respondent = c.respondent
            GROUP BY g.grid_date, g.respondent, g.respondent_name, g.grid_hour
        )
        SELECT
            respondent,
            respondent_name,
            CAST(grid_hour AS INTEGER) AS grid_hour,
            COUNT(*) AS days_obs,
            ROUND(AVG(total_mwh), 2) AS avg_total_mwh,
            ROUND(QUANTILE_CONT(total_mwh, 0.90), 2) AS p90_total_mwh,
            ROUND(AVG(solar_mwh), 2) AS avg_solar_mwh,
            ROUND(AVG(wind_mwh), 2) AS avg_wind_mwh,
            ROUND(AVG(nuclear_mwh), 2) AS avg_nuclear_mwh,
            ROUND(AVG(gas_mwh), 2) AS avg_gas_mwh,
            ROUND(AVG(coal_mwh), 2) AS avg_coal_mwh,
            ROUND(AVG(battery_net_mwh), 2) AS avg_battery_net_mwh,
            ROUND(100.0 * AVG(clean_mwh) / NULLIF(AVG(total_mwh), 0), 2) AS avg_clean_share_pct
        FROM hourly_pivoted
        GROUP BY respondent, respondent_name, grid_hour
        ORDER BY respondent, grid_hour
        """
    ).fetchdf()


def main() -> None:
    with duckdb.connect(str(DB_PATH)) as con:
        eq = con.execute(
            "SELECT trade_date, ticker, close_price, daily_return FROM fct_equity_daily"
        ).fetchdf()
        entities = con.execute(
            "SELECT ticker, entity_name, asset_class FROM dim_entity"
        ).fetchdf()
        risk_df = con.execute(
            "SELECT ticker, form, filing_date, period_of_report, accession_no, risk_text, char_count, word_count FROM stg_sec_risk_text"
        ).fetchdf()

        eq_stats = compute_equity_stats(eq, entities)
        corr_df = compute_return_correlations(eq)
        nlp_df = compute_10k_nlp(risk_df)
        grid_prof = build_grid_profile(con)

        write_table(con, "mart_equity_stats", eq_stats)
        write_table(con, "mart_return_correlations", corr_df)
        write_table(con, "mart_10k_risk_nlp", nlp_df)
        write_table(con, "mart_grid_profile", grid_prof)

    print("\n=== 1. Equity Risk/Return & HAC Beta vs SPY (full_2022_2026) ===")
    cols = [
        "ticker", "asset_class", "total_return_pct", "cagr_pct", "ann_vol_pct",
        "sharpe_rf0", "max_drawdown_pct", "spy_beta", "spy_beta_tstat", "ann_alpha_pct", "r_squared",
    ]
    print(eq_stats.loc[eq_stats["window_label"] == "full_2022_2026", cols].to_string(index=False))

    print("\n=== 2. Top Return Correlations vs SMH (trailing_252d) ===")
    smh_corr = (
        corr_df.loc[(corr_df["window_label"] == "trailing_252d") & (corr_df["ticker_a"] == "SMH")]
        .sort_values("pearson_corr", ascending=False)
    )
    print(smh_corr.to_string(index=False))

    print("\n=== 3. 10-K Item 1A Risk-Term Intensity (per 10k words) & YoY TF-IDF Novelty ===")
    nlp_cols = [
        "ticker", "period_of_report", "filing_date", "word_count",
        "power_grid_per_10k_words", "power_grid_yoy_delta_per_10k",
        "data_center_capex_per_10k_words", "ai_chips_supply_per_10k_words",
        "cooling_water_env_per_10k_words", "ai_roi_depreciation_per_10k_words",
        "yoy_novelty_score",
    ]
    print(nlp_df[nlp_cols].to_string(index=False))

    print("\n=== 4. Sample Power/Grid Evidence Snippet (latest 10-K per ticker) ===")
    latest_nlp = nlp_df.sort_values("period_of_report").groupby("ticker", as_index=False).tail(1)
    for _, r in latest_nlp.iterrows():
        print(f"[{r['ticker']} {r['period_of_report']}] ...{r['sample_power_snippet']}...")

    print("\n=== 5. Diurnal Grid Peak vs Trough Hours (complete days) ===")
    summary_rows = []
    for resp, g in grid_prof.groupby("respondent"):
        peak = g.loc[g["avg_total_mwh"].idxmax()]
        trough = g.loc[g["avg_total_mwh"].idxmin()]
        summary_rows.append(
            {
                "respondent": resp,
                "trough_hr": int(trough["grid_hour"]),
                "trough_mwh": round(float(trough["avg_total_mwh"]), 0),
                "peak_hr": int(peak["grid_hour"]),
                "peak_mwh": round(float(peak["avg_total_mwh"]), 0),
                "peak_to_trough_x": round(float(peak["avg_total_mwh"] / trough["avg_total_mwh"]), 2),
                "peak_clean_pct": float(peak["avg_clean_share_pct"]),
            }
        )
    print(pd.DataFrame(summary_rows).to_string(index=False))


if __name__ == "__main__":
    main()