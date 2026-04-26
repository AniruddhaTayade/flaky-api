# Flaky API

FastAPI backend for Flaky — AI-powered E2E test generator.

## Setup

1. Clone the repo
2. Create .env from .env.example
3. Add your OpenRouter API key (free at openrouter.ai)

## Run locally

```bash
pip install -r requirements.txt
playwright install chromium
uvicorn app.main:app --reload --port 8000
```

## Endpoints

- `POST /api/generate` — Generate tests from URL or screenshot
- `GET /health` — Health check

## Environment variables

- `OPENROUTER_API_KEY` — Required. Get free at openrouter.ai
