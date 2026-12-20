from pathlib import Path
import pandas as pd
import yfinance as yf

RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

TICKERS = [
    "SMH", "SOXX", "SOXQ", "XSD", "AIQ", "BOTZ", "SPY",
    "NVDA", "TSM", "AVGO", "AMD", "MSFT", "AMZN", "GOOGL", "META", "ORCL",
]
START_DATE = "2022-01-01"


def main() -> None:
    raw = yf.download(TICKERS, start=START_DATE, auto_adjust=True, progress=False)
    if raw is None or raw.empty:
        raise RuntimeError("yfinance returned empty data - check network or tickers.")

    close_df = raw["Close"].copy()
    close_df.index.name = "trade_date"
    close_long = close_df.reset_index().melt(
        id_vars="trade_date", var_name="ticker", value_name="close"
    )

    vol_df = raw["Volume"].copy()
    vol_df.index.name = "trade_date"
    vol_long = vol_df.reset_index().melt(
        id_vars="trade_date", var_name="ticker", value_name="volume"
    )

    equities = (
        close_long.merge(vol_long, on=["trade_date", "ticker"], how="left")
        .dropna(subset=["close"])
        .copy()
    )
    equities["trade_date"] = pd.to_datetime(equities["trade_date"])
    if equities["trade_date"].dt.tz is not None:
        equities["trade_date"] = equities["trade_date"].dt.tz_localize(None)
    equities["close"] = equities["close"].astype("float64")
    equities["volume"] = equities["volume"].astype("float64")
    equities = equities.sort_values(["ticker", "trade_date"]).reset_index(drop=True)

    out_path = RAW_DIR / "equities_daily.parquet"
    equities.to_parquet(out_path, index=False)

    print(
        f"Saved {len(equities):,} rows | {equities['ticker'].nunique()} tickers | "
        f"{equities['trade_date'].min().date()} to {equities['trade_date'].max().date()} -> {out_path}"
    )


if __name__ == "__main__":
    main()