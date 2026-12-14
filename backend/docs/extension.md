# Extension design note: Case 1, The Fifth Specialist

## Problem

A farmer asks "Should I sell my rice now or wait?" and no agent can see market prices. Before this change the system
either could not answer or, worse, a model could answer from memory with a plausible price.

## Design

A new MCP server, `market-mcp`, serves two read-only tools over made-up data: `get_market_price(variety, week)` and
`get_guaranteed_price(variety)`. A new Market Agent calls them. The orchestrator gets a tool, `ask_market_agent`, and
routing rules:

| Question | Specialists |
| --- | --- |
| A price ("What was the price of Nadu rice last week?") | Market only. No field is asked for or saved. |
| Sell or wait | `save_requirements`, then Market and Weather together, then Advisory |
| Anything else | Unchanged. Market is not called. |

```mermaid
flowchart TB
    F([Farmer]) --> UI[Gradio frontend]
    UI -->|HTTP /chat| ORC[Orchestrator agent]
    ORC <--> MEM[(Central memory)]
    ORC -->|ask_weather_agent| WX[Weather Agent]
    ORC -->|ask_farm_context_agent| FC[Farm Context Agent]
    ORC -->|ask_knowledge_agent| KN[Agri Knowledge Agent]
    ORC -->|ask_market_agent| MK[Market Agent]
    ORC -->|ask_advisory_agent| ADV[Advisory Agent]
    WX -->|MCP| FS[FieldSat MCP server]
    FC -->|MCP| FS
    MK -->|MCP| MM[market-mcp<br/>made-up prices]
    KN --> PC[(Pinecone)]
    FS --> EXT[Open-Meteo, Copernicus]
```

## Where it plugs in

| Piece | Where |
| --- | --- |
| The server | `market-mcp/` (own folder, Dockerfile, CI workflow, port 8002, no published port) |
| Loading it | `backend/src/agrivibe/core/mcp.py`: `load_market`, which never raises |
| The agent | `backend/src/agrivibe/agents/market/` (own report, because prices have no field) |
| The tool and routing | `agents/orchestrator/tools.py`, `prompts.py` |
| Advisory | `agents/advisory/prompts.py` names market prices as evidence |
| Startup | `main.py` loads the market; `dependencies.py` builds the agent or `None` |
| Compose | `compose.yaml`: the `market-mcp` service and `MARKET_URL`, `depends_on` with `required: false` |
| UI | `frontend/contracts/evidence.py` names and counts the Market agent |

The Market Agent inherits what Case 2 added around every specialist: the time limit, the tool cache (its tools are
read-only, so they are cacheable) and the `missing` list.

## Decisions and alternatives

| Decision | Why | Rejected |
| --- | --- | --- |
| A separate MCP service | The spec requires it. It keeps the rule that the backend reaches tools only over MCP, and it fails on its own. | Plain LangChain tools inside the backend (no MCP boundary). Adding tools to FieldSat (a different data domain). |
| `week` accepts an ISO week, `latest` or `previous`; the server builds its instructions from the data | The orchestrator's prompt has no date, so a model cannot turn "last week" into a week id. The server owns that meaning, and its instructions cannot drift from its files. | Putting today's date in the baseline prompt (touches baseline behaviour, makes tests date-dependent). A `weeks_ago` integer. |
| The "made up" label is in the data files and in every tool reply, and the agent says "sample data" | A label in a README never reaches the farmer. | Hiding it. |
| Unknown variety or week raises `ToolError` listing the valid ones | "Never make up a price" starts at the source. The model can recover from the message. | Nearest match or interpolation. |
| The market is optional; `ask_market_agent` always exists and returns fixed text when there is no agent | Without the tool a model would answer from memory. Fixed text makes "no invented price" true by construction. | Hiding the tool when the server is down. Crashing at startup. |
| The Market Agent has its own report middleware | `FieldSatReport` pins a `field_id`, and keeps only the last reply, which would drop one of two lookups. | Generalising `FieldSatReport` (risk to the working baseline). |
| `depends_on: ... required: false` | Waits for the market so its tools load, but a broken market container cannot block the backend. It needs Docker Compose 2.20 or newer. | A hard dependency. None (a startup race loads zero tools). |

## Trade-offs

- Routing is prompt-driven, so it is checked by golden items with `must_not_call`, not guaranteed by code.
- The prompt fixes the order "market, then weather" so the golden trajectory (an in-order subsequence) is stable.
- `data.results` is a list, so the UI's evidence line shows the summary but not the numbers.

## Known limitation

The market tools are loaded once, at startup. If the market server is down at that moment, the backend has no market
tools and keeps answering "unavailable" until it is restarted, even after the server returns. A server that stops
*after* startup recovers on its own, because each call opens a fresh session. A lazy reload on first use would fix it.

## Deployment

Nothing new is public. `market-mcp` has no `ports:` entry and holds no secrets, so the security group is unchanged:
the frontend port, and SSH from your own IP. After `docker compose up -d --build`, confirm that `http://<server>:8002`
is **not** reachable from outside, and that `docker compose ps` shows `market-mcp` healthy.
