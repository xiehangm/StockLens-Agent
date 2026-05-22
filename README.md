# StockLens Agent

Dockerized stock analysis Agent MVP with:

- Alpha Vantage market data adapter
- Aliyun Bailian / DashScope OpenAI-compatible chat model adapter
- FastAPI gateway with SSE streaming chat
- Local SQLite for development and PostgreSQL in Docker Compose
- Static frontend with chat, quote lookup, and stored analysis visualization

## Quick Start

```powershell
docker compose up --build
```

Then open:

- Frontend: http://localhost:5173
- Backend health: http://localhost:8000/health

For local development without Docker:

```powershell
# terminal 1
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# terminal 2
python -m http.server 5173 --directory frontend
```

## Configuration

Copy `.env.example` to `.env` and fill in the API keys. Keep `.env` private.

## Project Overview

See [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md) for a short introduction.
