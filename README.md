# AgriVibe

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Docker with Compose v2
- OpenAI and Pinecone API keys
- Copernicus Data Space OAuth client credentials

## Run locally

```bash
cd fieldsat
uv sync
cp .env.example .env
uv run fieldsat --transport http --port 8001
```

```bash
cd market-mcp          # made-up rice prices (optional: without it, price questions are answered as unavailable)
uv sync
uv run python -m market_mcp --transport http --port 8002
```

```bash
cd backend
uv sync
cp .env.example .env
uv run fastapi dev
```

```bash
cd frontend
uv sync
cp .env.example .env
AGRIVIBE_BACKEND_MODE=lesson2 uv run python app.py
```

## Run with Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

The app runs at http://localhost:7860. Only the frontend is published; the backend, FieldSat and market-mcp are reachable inside the Compose network only.

## Tests

```bash
cd backend && uv run pytest
cd frontend && uv run pytest
cd fieldsat && uv run pytest
cd market-mcp && uv run pytest
```
