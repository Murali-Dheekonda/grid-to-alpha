# Grid-to-Alpha

Grid-to-Alpha is a read-only financial and energy analytics platform that connects AI-infrastructure equities, SEC 10-K/10-Q disclosures, and EIA-930 balancing-authority grid telemetry inside a single DuckDB and `dbt-duckdb` warehouse, served through FastAPI and an editorial Next.js interface.

## Core Theory & Understanding

The platform is built around one central premise: physical power constraints and filing-date vintages govern how AI-infrastructure capital expenditure translates into durable equity risk and return. To keep that thesis auditable, every layer enforces a strict boundary—Python ingestion (`src/ingest`) and quality checks (`src/quality`) land raw data and audit logs, `dbt` models materialize dimensional and fact marts without look-ahead bias, read-only DuckDB connections prevent accidental mutation during serving, `10-K` full-year (`FY`) figures stay separated from `10-Q` trailing twelve-month (`TTM`) views, Newey-West HAC adjustments account for serial correlation across `22-26`, `24+`, and `1Y` horizons, tightened Item 1A regular expressions filter out generic "utility" noise, and FastAPI (`src/api/main.py`, redirecting `/` to `/docs`) feeds the Next.js, Tailwind, and Recharts workspace (`web/`) across **Overview**, **Equities & HAC**, **CapEx / FCF**, **10-K Text**, **EIA-930**, and **Audit**.

## Repository Structure

* `src/api/main.py` — Read-only FastAPI endpoints, CORS policy, and root redirect to `/docs`.
* `src/analytics/` — Research scripts and econometric calculations.
* `src/ingest/` — Equity, SEC EDGAR, EIA-930, and DuckDB loader modules.
* `src/quality/` — Validation checks and audit logging.
* `dbt/` — `dbt-duckdb` staging, fact, and mart models.
* `web/` — Next.js App Router frontend (Tailwind CSS and Recharts).
* `tests/test_api.py` — `pytest` API contract and health checks.

## Local Setup & Verification

Local artifacts (`.env`, `web/.env.local`, and `data/warehouse/*.duckdb`) stay out of Git; configure local credentials and warehouse paths before starting the services.

```powershell
uv run python -m pytest -v
uv run uvicorn src.api.main:app --port 8000 --reload
cd web && npm run dev

3. Commit to `main`, then run `git pull` locally in `C:\Users\Mural\grid-to-alpha` to sync.
uv run python -m pytest -v
uv run uvicorn src.api.main:app --port 8000 --reload
cd web && npm run dev
