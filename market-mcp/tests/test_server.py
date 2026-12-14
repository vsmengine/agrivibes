"""The MCP surface: names, schemas, replies and errors the server sends."""

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from market_mcp.asgi import app
from market_mcp.server import create_server

mcp = create_server()


async def test_the_server_advertises_two_read_only_tools() -> None:
    async with Client(mcp) as client:
        tools = await client.list_tools()

    assert [tool.name for tool in tools] == ["get_market_price", "get_guaranteed_price"]
    assert all(tool.annotations is not None and tool.annotations.read_only_hint for tool in tools)


async def test_the_input_schema_describes_the_week() -> None:
    async with Client(mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}

    week = tools["get_market_price"].input_schema["properties"]["week"]
    assert "ISO week" in week["description"]
    assert week["default"] == "latest"
    assert tools["get_market_price"].input_schema["required"] == ["variety"]


async def test_a_price_carries_its_unit_week_and_label() -> None:
    async with Client(mcp) as client:
        result = await client.call_tool("get_market_price", {"variety": "Nadu", "week": "previous"})

    assert result.structured_content == {
        "variety": "Nadu",
        "week": "2026-W49",
        "price_lkr_per_kg": 126,
        "unit": "LKR/kg",
        "data_source": "made-up training data, not real market prices",
    }


async def test_the_week_defaults_to_the_latest() -> None:
    async with Client(mcp) as client:
        result = await client.call_tool("get_market_price", {"variety": "Samba"})

    assert result.structured_content is not None
    assert result.structured_content["week"] == "2026-W50"
    assert result.structured_content["price_lkr_per_kg"] == 139


async def test_the_guaranteed_price_carries_its_unit_and_label() -> None:
    async with Client(mcp) as client:
        result = await client.call_tool("get_guaranteed_price", {"variety": "samba"})

    assert result.structured_content == {
        "variety": "Samba",
        "price_lkr_per_kg": 125,
        "unit": "LKR/kg",
        "data_source": "made-up training data, not real market prices",
    }


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        ("get_market_price", {"variety": "Basmati"}, "Known varieties: Nadu, Samba"),
        ("get_market_price", {"variety": "Nadu", "week": "2026-W01"}, "Weeks with data: 2026-W45"),
        ("get_guaranteed_price", {"variety": "Basmati"}, "Known varieties: Nadu, Samba"),
    ],
)
async def test_an_unknown_input_is_an_error_that_names_the_valid_ones(
    tool: str, arguments: dict[str, str], expected: str
) -> None:
    async with Client(mcp) as client:
        with pytest.raises(ToolError, match=expected):
            await client.call_tool(tool, arguments)


async def test_an_empty_variety_is_refused_by_the_schema() -> None:
    async with Client(mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool("get_market_price", {"variety": ""})


async def test_the_instructions_name_the_weeks_the_data_covers_and_forbid_guessing() -> None:
    async with Client(mcp) as client:
        text = client.instructions or ""

    assert "made-up training data" in text
    assert "2026-W45 to 2026-W50" in text
    assert "'latest' is 2026-W50" in text
    assert "'previous' is 2026-W49" in text
    assert "never estimate" in text


def test_the_asgi_app_is_built() -> None:
    assert app is not None
