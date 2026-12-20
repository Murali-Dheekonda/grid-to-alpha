import os
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from edgar import Company, set_identity

load_dotenv()

RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)
HYPERSCALERS = ["MSFT", "AMZN", "GOOGL", "META", "ORCL"]
MAX_QUARTERLY_FILINGS = 8


def main() -> None:
    identity = os.getenv("SEC_IDENTITY", "").strip()
    if not identity or "example.com" in identity:
        raise ValueError(
            "Set a real SEC_IDENTITY (e.g. 'Your Name you@domain.com') in .env first."
        )
    set_identity(identity)

    cf_frames: list[pd.DataFrame] = []
    risk_rows: list[dict] = []

    for ticker in HYPERSCALERS:
        company = Company(ticker)
        for form, limit in [("10-K", 3), ("10-Q", MAX_QUARTERLY_FILINGS)]:
            filings = company.get_filings(form=form).head(limit)
            for filing in filings:
                try:
                    obj = filing.obj()
                    if obj.financials is not None:
                        cf_stmt = obj.financials.cash_flow_statement()
                        if cf_stmt is not None:
                            df = cf_stmt.to_dataframe().copy()
                            for col in df.columns:
                                df[col] = df[col].astype(str)
                            df["ticker"] = ticker
                            df["form"] = form
                            df["filing_date"] = str(filing.filing_date)
                            df["period_of_report"] = str(filing.period_of_report)
                            df["accession_no"] = str(filing.accession_no)
                            cf_frames.append(df)

                    risk_text = getattr(obj, "risk_factors", None)
                    if risk_text:
                        risk_rows.append(
                            {
                                "ticker": ticker,
                                "form": form,
                                "filing_date": str(filing.filing_date),
                                "period_of_report": str(filing.period_of_report),
                                "accession_no": str(filing.accession_no),
                                "risk_text": str(risk_text),
                            }
                        )
                    print(f"[OK] {ticker} {form} filed {filing.filing_date}")
                except Exception as exc:
                    print(f"[SKIP] {ticker} {form} {filing.filing_date}: {exc}")

    if cf_frames:
        cf_all = pd.concat(cf_frames, ignore_index=True).astype(str)
        cf_path = RAW_DIR / "sec_cashflow_raw.parquet"
        cf_all.to_parquet(cf_path, index=False)
        print(f"Saved {len(cf_all):,} cash-flow rows -> {cf_path}")

    if risk_rows:
        risk_df = pd.DataFrame(risk_rows)
        risk_path = RAW_DIR / "sec_risk_text_raw.parquet"
        risk_df.to_parquet(risk_path, index=False)
        print(f"Saved {len(risk_df):,} risk-factor docs -> {risk_path}")


if __name__ == "__main__":
    main()