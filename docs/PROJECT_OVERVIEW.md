# StockLens Agent

StockLens Agent is a Dockerized stock market analysis MVP. It combines market data search, AI-powered streaming analysis, and lightweight storage for analysis history.

## What It Does

- Searches stock quotes and recent daily price data through Alpha Vantage.
- Streams AI analysis through an Aliyun Bailian / DashScope OpenAI-compatible model.
- Provides two simple frontend views: market search and market analysis.
- Stores conversations, messages, market snapshots, and analysis reports.
- Runs locally with SQLite, or with PostgreSQL and Redis through Docker Compose.

## Main Architecture

- Frontend: static HTML, CSS, and JavaScript.
- Backend gateway: FastAPI.
- Market data adapter: Alpha Vantage.
- LLM adapter: Aliyun OpenAI-compatible chat completions.
- Storage: SQLite for local development, PostgreSQL in Docker Compose.

## Quick Start

```powershell
docker compose up --build
```

Then open:

- Frontend: http://localhost:5173
- Backend health check: http://localhost:8000/health

Keep real API keys in `.env`. Use `.env.example` as the shareable configuration template.
