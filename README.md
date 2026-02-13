# Quant Research Agent

Setup do ambiente Python com `uv` para o backend em `backend/` e frontend em `frontend/`.

**Status atual**
- Estrutura do backend e `pyproject.toml` prontos em `backend/`.
- Dependências instaladas e lockfile gerado com `uv`.

**Instalar o uv**

macOS / Linux:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows (PowerShell):
```powershell
irm https://astral.sh/uv/install.ps1 | iex
```

**Criar/entrar no ambiente virtual**
```bash
cd backend
uv venv
# macOS/Linux
source .venv/bin/activate
# Windows
# .venv\Scripts\activate
```

Se quiser fixar explicitamente Python 3.14 (mais recente no projeto):
```bash
cd backend
uv python install 3.14
uv venv --python 3.14
```

**Inicializar projeto com uv (quando começar do zero)**
```bash
mkdir -p backend && cd backend
uv init --python 3.14
```

**Sincronizar dependências**
```bash
cd backend
uv sync
```

**Adicionar dependências**
```bash
# Produção
uv add <pacote>

# Desenvolvimento
uv add --dev <pacote>
```

**Rodar servidor FastAPI (dev)**
```bash
cd backend
uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000
```

**Rodar frontend (Vite)**
```bash
cd frontend
npm install
npm run dev
```

**Rodar backend + frontend juntos (mesmo terminal)**
```bash
cd /Users/marcelowizenberg/Developer/codex-backtest

npx concurrently -n backend,frontend -c blue,green \
"cd backend && uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000" \
"cd frontend && npm run dev"
```

**Rodar tudo de uma vez (backend + frontend + redis + celery)**

Opção recomendada (infra via Docker Compose + frontend local):
```bash
cd /Users/marcelowizenberg/Developer/codex-backtest

npx concurrently -n infra,frontend -c blue,green \
"cd backend && docker compose up --build" \
"cd frontend && npm run dev"
```

Opção alternativa (um comando único, sem compose para backend/worker):
```bash
cd /Users/marcelowizenberg/Developer/codex-backtest

npx concurrently -n redis,backend,worker,frontend -c cyan,blue,magenta,green \
"docker run --rm -p 6379:6379 redis:7-alpine" \
"cd backend && uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000" \
"cd backend && uv run celery -A app.async_jobs.worker worker --loglevel=INFO" \
"cd frontend && npm run dev"
```

URLs:
- Frontend: [http://localhost:5173](http://localhost:5173)
- Backend health: [http://localhost:8000/health](http://localhost:8000/health)

**Configuração da conexão frontend -> backend**
```bash
cd frontend
cp .env.example .env
```

`frontend/.env.example` já aponta para:
```env
VITE_API_BASE_URL=http://localhost:8000
VITE_JOBS_API_KEY=
```

**Pré-requisito para otimização (Optuna no frontend)**
Os endpoints de jobs/otimização usam Celery + Redis. Além do backend HTTP, suba também Redis e worker:

```bash
cd backend

# Terminal 1: API
uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000

# Terminal 2: Redis (via Docker)
docker run --rm -p 6379:6379 redis:7-alpine

# Terminal 3: Worker Celery
uv run celery -A app.async_jobs.worker worker --loglevel=INFO
```

Alternativa com Docker Compose (backend + worker + redis):

```bash
cd backend
docker compose up --build
```

**Troubleshooting rápido**
```bash
# 1) O /backtest tenta auto-sync automaticamente.
#    Se ainda falhar, sincronize manualmente (exemplo B3):
curl -X POST http://localhost:8000/assets/PETR4.SA/sync

# 2) Rode testes focados de API
cd backend
uv run pytest tests/test_backtest_api.py tests/test_health.py

# 3) Suba backend com logs detalhados
LOG_LEVEL=DEBUG uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000
```

**Comandos de teste, lint e format**
```bash
cd backend

# Testes
uv run pytest

# Lint (ruff)
uv run ruff check .
uv run ruff check . --fix

# Formatadores
uv run black .
uv run isort .

# Type checking
uv run mypy src
```

**Estrutura base**
```text
backend/
  pyproject.toml
  README.md
  .env.example
  src/quant_research_agent/
    __init__.py
    app.py
    cli.py
  tests/
    test_smoke.py
```

**Notas**
- Dependências principais: FastAPI, SQLAlchemy, Pydantic, Typer, python-decouple, uvicorn.
- Ferramentas de dev: pytest, pytest-asyncio, pytest-cov, black, ruff, isort, mypy.
- O layout `src/` já está pronto para fases seguintes do projeto.
