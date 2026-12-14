# market-mcp

Weekly rice prices for AgriVibe's Market Agent, served over MCP with FastMCP.

> **The data is made up.** `src/market_mcp/data/prices.csv` (12 rows: Nadu and Samba, six ISO weeks) and
> `guaranteed.csv` are written for training. They are not real prices. Every tool reply says so in `data_source`.

## Tools

| Tool | Input | Returns |
| --- | --- | --- |
| `get_market_price` | `variety`, `week` (an ISO week, `latest` or `previous`; default `latest`) | `variety`, `week`, `price_lkr_per_kg`, `unit`, `data_source` |
| `get_guaranteed_price` | `variety` | `variety`, `price_lkr_per_kg`, `unit`, `data_source` |

`latest` is the newest week in the data (this week) and `previous` the one before it (last week). An unknown
variety or week is an error that lists the valid ones. The server never estimates a price.

## Run

```bash
uv sync
uv run python -m market_mcp --transport http --port 8002     # http://127.0.0.1:8002/mcp
uv run uvicorn market_mcp.asgi:app --port 8002               # the way the container runs it
```

## Test

```bash
uv run pytest
uvx ruff check src tests scripts
uv run python scripts/smoke_mcp.py        # starts the server over HTTP and calls it through a real client
```
