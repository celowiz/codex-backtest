# Quant Research Agent Backend Scaffold

Production-ready backend scaffold for the Quant Research Agent project.

## Tech Stack

- Python 3.12
- FastAPI
- SQLAlchemy 2.0
- SQLite (MVP)
- Pydantic v2
- Pytest
- Docker
- `uv` as package/dependency manager

## Architecture Notes

- Domain layer is isolated from infrastructure concerns.
- Database connection/session setup is centralized.
- Configuration is environment-variable driven.
- Structure is prepared for:
  - Multiple strategies and assets
  - PostgreSQL migration
  - Asynchronous workers
  - Optimization workflows
  - WebSocket streaming
  - Authentication and multi-user support

## Environment Variables

- `APP_NAME` (default: `Quant Research Agent`)
- `APP_ENV` (default: `local`)
- `DATABASE_URL` (default: `sqlite+pysqlite:///./quant_research_agent.db`)
- `LOG_LEVEL` (default: `INFO`)
- `CORS_ALLOW_ORIGINS` (default: `http://localhost:5173,http://127.0.0.1:5173`)

## Run Locally

```bash
uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000
```

## Main Endpoints

- Backtesting:
  - `POST /backtest`
  - `GET /backtest/history`
  - `GET /backtest/{id}`
  - `GET /backtest/{id}/report`
- Strategy templates:
  - `GET /strategies/catalog`
  - `GET /strategies/templates`
  - `POST /strategies/templates`
  - `PUT /strategies/templates/{id}`
  - `DELETE /strategies/templates/{id}`

Current built-in strategy catalog:
- `rsi` (RSI mean reversion)
- `price_vs_ma` (price above/below moving average with `ma_type`: `sma`, `ema`, `weighted_ewma`)
- `ma_crossover` (fast/slow moving-average crossover with `ma_type`: `sma`, `ema`, `weighted_ewma`)

## Run Backend + Frontend in One Terminal

From repository root:

```bash
cd /Users/marcelowizenberg/Developer/codex-backtest

npx concurrently -n backend,frontend -c blue,green \
"cd backend && uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000" \
"cd frontend && npm run dev"
```

Check:

- Frontend: [http://localhost:5173](http://localhost:5173)
- Backend health: [http://localhost:8000/health](http://localhost:8000/health)

## Run Tests

```bash
uv run pytest
```

Run focused API checks:

```bash
uv run pytest tests/test_backtest_api.py tests/test_health.py
```

## Troubleshooting Backtest

`POST /backtest` now tries automatic sync when prices are missing:

- Attempts the requested symbol.
- For common B3 ticker format (`PETR4`), also attempts `PETR4.SA`.
- If `benchmark_symbol` is provided, it also tries to sync benchmark candidates.

If frontend still shows `No prices found for symbol ...`, run manual sync to inspect provider response:

```bash
curl -X POST http://localhost:8000/assets/PETR4.SA/sync
```

Then retry the backtest.

## Price Capture Workflow

1. Frontend submits `POST /backtest`.
2. Backend loads prices from local DB.
3. If not found, backend auto-syncs from Yahoo (`/assets` logic reused).
4. Backend retries backtest with newly persisted rows.
5. If still empty, backend returns `404` with actionable detail.

## Logs and Debugging

Use debug logs locally:

```bash
LOG_LEVEL=DEBUG uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000
```

Useful backend log events:
- `asset_sync_request` / `asset_sync_success` / `asset_sync_failed`
- `backtest_request` / `backtest_not_found` / `backtest_success`

## Docker

Build image:

```bash
docker build -t quant-research-agent-backend .
```

Run compose:

```bash
docker compose up --build
```

Health check:

- [http://localhost:8000/health](http://localhost:8000/health)
