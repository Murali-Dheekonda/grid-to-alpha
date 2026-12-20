from fastapi.testclient import TestClient

from src.api.main import app

client = TestClient(app)


def test_health_ok() -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["row_counts"]["dim_entity"] == 16
    assert body["row_counts"]["mart_equity_stats"] == 48


def test_endpoints_return_200() -> None:
    paths = [
        "/api/entities",
        "/api/overview",
        "/api/equities/stats?window=full_2022_2026",
        "/api/equities/correlations?window=trailing_252d",
        "/api/equities/series?tickers=SMH,NVDA,SPY&start=2024-01-01",
        "/api/fundamentals?basis=FY",
        "/api/fundamentals?basis=TTM",
        "/api/nlp",
        "/api/grid/daily?respondents=MIDA,CISO",
        "/api/grid/profile",
        "/api/quality",
    ]
    for path in paths:
        res = client.get(path)
        assert res.status_code == 200, f"{path} failed with {res.status_code}"