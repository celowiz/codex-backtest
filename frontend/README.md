# Quant Research Agent Frontend

Institutional-grade quantitative research dashboard built with Vite, React, TypeScript, TailwindCSS, shadcn-style UI components, Recharts, React Hook Form, Zod, Axios, and TanStack Query.

## Stack

- Vite + React + TypeScript
- TailwindCSS
- shadcn-style component architecture (`src/components/ui`)
- lucide-react icons
- Recharts
- React Hook Form + Zod validation
- Axios API client
- TanStack Query mutation state

## Folder Structure

```text
frontend/
  components.json
  index.html
  package.json
  postcss.config.js
  tailwind.config.ts
  tsconfig.app.json
  tsconfig.json
  tsconfig.node.json
  vite.config.ts
  src/
    App.tsx
    index.css
    main.tsx
    components/
      backtest/
        BacktestConfigurationCard.tsx
        DownloadTearsheetButton.tsx
        EquityCurveChartCard.tsx
        MetricsGrid.tsx
        TradesTableCard.tsx
      layout/
        AppHeader.tsx
        AppShell.tsx
        AppSidebar.tsx
      ui/
        alert.tsx
        avatar.tsx
        badge.tsx
        button.tsx
        card.tsx
        input.tsx
        label.tsx
        select.tsx
        skeleton.tsx
        switch.tsx
        table.tsx
    hooks/
      use-theme.tsx
    lib/
      api.ts
      format.ts
      utils.ts
    pages/
      DashboardPage.tsx
      StrategiesPage.tsx
      HistoryPage.tsx
      SettingsPage.tsx
    types/
      backtest.ts
      history.ts
      navigation.ts
      settings.ts
      strategy.ts
```

## Install

From repository root:

```bash
cd frontend
npm install
```

## Run in Dev

```bash
npm run dev
```

The app runs by default on [http://localhost:5173](http://localhost:5173).

## Run Frontend + Backend in One Terminal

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

## Build

```bash
npm run build
npm run preview
```

## Connect to Backend

1. Ensure backend runs on port `8000`:

```bash
cd ../backend
uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000
```

2. Configure frontend API base URL:

```bash
cd ../frontend
cp .env.example .env
```

3. If backend URL differs, edit `.env`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

## API Integration

- Run backtest: `POST /backtest`
- Backtest history list: `GET /backtest/history`
- Backtest history details: `GET /backtest/{id}`
- Download report: `GET /backtest/{id}/report`
- Strategy catalog: `GET /strategies/catalog`
- Strategy templates CRUD:
  - `GET /strategies/templates`
  - `POST /strategies/templates`
  - `PUT /strategies/templates/{id}`
  - `DELETE /strategies/templates/{id}`

Supported strategy builder presets:
- `RSI Mean Reversion`
- `Price vs Moving Average` (`SMA`, `EMA`, `Weighted EWMA`)
- `Moving Average Crossover` (`SMA`, `EMA`, `Weighted EWMA`)

## Troubleshooting

`POST /backtest` now triggers automatic sync in backend when prices are missing.

If frontend still shows `No prices found for symbol ...`, force a manual sync to inspect the response:

```bash
curl -X POST http://localhost:8000/assets/PETR4.SA/sync
```

Then retry the backtest.
