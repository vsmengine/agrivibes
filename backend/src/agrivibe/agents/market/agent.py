from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel

from agrivibe.agents.market.prompts import SYSTEM_PROMPT
from agrivibe.agents.market.report import MarketReportMiddleware
from agrivibe.core.mcp import Market, pick_tools


def build_market_agent(model: BaseChatModel, market: Market, guardrails=()):
    """Builds the Market Agent: rice prices by variety and week, from the market server.

    Args:
        model: The chat model that reads the prices and writes the summary.
        market: The market server's tools and instructions. This agent keeps both price tools,
            and its prompt ends with the server's instructions.
        guardrails: Middleware around the market calls, the same ones the FieldSat agents get.

    Returns:
        A compiled agent graph. Run it with `ainvoke`; MCP tools are async, so `invoke` cannot call
        them. The result holds a `MarketReport` under `structured_response`.

    Raises:
        KeyError: If the server does not offer one of the two tools.
    """
    return create_agent(
        model,
        tools=pick_tools(market.tools, "get_market_price", "get_guaranteed_price"),
        system_prompt=market.prompt(SYSTEM_PROMPT),
        middleware=[*guardrails, MarketReportMiddleware()],
        name="market_agent",
    )
