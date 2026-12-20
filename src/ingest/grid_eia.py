import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import pandas as pd
from curl_cffi import requests
from dotenv import load_dotenv

load_dotenv()

RAW_DIR = Path("data/raw")
RAW_DIR.mkdir(parents=True, exist_ok=True)

API_URL = "https://api.eia.gov/v2/electricity/rto/fuel-type-data/data/"
RESPONDENTS = ["MIDA", "CISO", "CAR", "NYIS"]
START_DT = datetime(2026, 9, 1, 0)
END_DT = datetime(2026, 12, 19, 23)
CHUNK_DAYS = 10
PAGE_SIZE = 5000


def fetch_window(api_key: str, respondent: str, start_str: str, end_str: str) -> list[dict]:
    rows: list[dict] = []
    offset = 0
    encoded_key = quote(api_key, safe="")

    while True:
        url = (
            f"{API_URL}?api_key={encoded_key}"
            f"&frequency=hourly"
            f"&data[0]=value"
            f"&facets[respondent][]={respondent}"
            f"&start={start_str}"
            f"&end={end_str}"
            f"&sort[0][column]=period"
            f"&sort[0][direction]=asc"
            f"&offset={offset}"
            f"&length={PAGE_SIZE}"
        )
        r = requests.get(
            url,
            impersonate="chrome",
            headers={"Accept": "application/json"},
            timeout=30,
        )
        if r.status_code != 200:
            raise RuntimeError(
                f"HTTP {r.status_code} ({start_str}..{end_str}): "
                f"{r.text[:250].replace(api_key, '***')}"
            )

        resp_obj = r.json().get("response", {})
        data = resp_obj.get("data", [])
        total = int(resp_obj.get("total", 0) or 0)

        if not data:
            break

        rows.extend(data)
        offset += len(data)
        if len(data) < PAGE_SIZE or (total > 0 and offset >= total):
            break
        time.sleep(0.2)

    return rows


def fetch_respondent(api_key: str, respondent: str) -> list[dict]:
    rows: list[dict] = []
    chunk_start = START_DT
    while chunk_start <= END_DT:
        chunk_end = min(chunk_start + timedelta(days=CHUNK_DAYS) - timedelta(hours=1), END_DT)
        start_str = chunk_start.strftime("%Y-%m-%dT%H")
        end_str = chunk_end.strftime("%Y-%m-%dT%H")
        rows.extend(fetch_window(api_key, respondent, start_str, end_str))
        chunk_start = chunk_end + timedelta(hours=1)
        time.sleep(0.2)
    return rows


def main() -> None:
    api_key = os.getenv("EIA_API_KEY", "").strip()
    if not api_key or "replace_with" in api_key:
        raise ValueError("Missing EIA_API_KEY in .env")

    all_rows: list[dict] = []
    for resp in RESPONDENTS:
        try:
            rows = fetch_respondent(api_key, resp)
            all_rows.extend(rows)
            print(f"[OK] {resp}: {len(rows):,} rows")
        except Exception as exc:
            print(f"[SKIP] {resp}: {str(exc).replace(api_key, '***')}")

    if not all_rows:
        raise RuntimeError("No EIA grid data returned.")

    grid = pd.DataFrame(all_rows)
    if "value" in grid.columns:
        grid["value"] = pd.to_numeric(grid["value"], errors="coerce")

    out_path = RAW_DIR / "grid_hourly_raw.parquet"
    grid.to_parquet(out_path, index=False)

    print(f"\nSaved {len(grid):,} total grid rows -> {out_path}")
    print("Cols:", list(grid.columns))
    if "period" in grid.columns:
        print(f"Period range: {grid['period'].min()} to {grid['period'].max()}")
    if "respondent" in grid.columns:
        print("Rows per respondent:", grid["respondent"].value_counts().to_dict())
    print("Exact duplicate rows:", int(grid.duplicated().sum()))
    print(grid.head(3).to_string())


if __name__ == "__main__":
    main()