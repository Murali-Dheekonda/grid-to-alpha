@echo off
start "Grid-to-Alpha API" cmd /k "cd /d C:\Users\Mural\grid-to-alpha && uv run uvicorn src.api.main:app --port 8000"
start "Grid-to-Alpha Web" cmd /k "cd /d C:\Users\Mural\grid-to-alpha\web && npm run dev"
timeout /t 4 >nul
start "" "http://localhost:3000"
