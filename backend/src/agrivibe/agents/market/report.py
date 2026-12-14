"""The report the Market Agent returns: its summary, plus the market server's own numbers.

Like the FieldSat agents, the model never copies a number. It writes the summary; the prices in `data`
are the tools' replies exactly as the server sent them. Unlike them, the market has no field, and a
question may call both tools, so `data` keeps every reply, not only the last.
"""

from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState
from langchain_core.messages import ToolMessage
from langgraph.runtime import Runtime
from pydantic import BaseModel


class MarketReport(BaseModel):
    """The Market Agent's answer, found under `structured_response`."""

    summary: str  # the agent's last message, in its own words
    # {"results": [one reply per successful tool call, in order]}. None if no call succeeded.
    data: dict[str, Any] | None


class MarketReportMiddleware(AgentMiddleware[AgentState]):
    """Builds the MarketReport once the agent has finished."""

    def after_agent(self, state: AgentState, runtime: Runtime) -> dict:
        replies = [m for m in state["messages"] if isinstance(m, ToolMessage) and m.artifact]
        report = MarketReport(
            summary=state["messages"][-1].text,
            data={"results": [m.artifact["structured_content"] for m in replies]} if replies else None,
        )
        return {"structured_response": report}
