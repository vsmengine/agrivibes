"""Case 1: the market server is optional, and the Market Agent reports only what its tools returned."""

import asyncio
import logging

from langchain_core.messages import AIMessage

from agrivibe.agents.market import build_market_agent
from agrivibe.core.cache import ToolCache
from agrivibe.core.guardrails import ToolErrorCounter
from agrivibe.core.mcp import load_market
from tests.fakes import (
    FAKE_MARKET_INSTRUCTIONS,
    MARKET_DATA_SOURCE,
    ScriptedChatModel,
    fake_market,
    load_fake_market,
)
from tests.test_chat import calls


def report(replies, guardrails=(), market_calls=None):
    """Runs the Market Agent with scripted replies and returns its MarketReport."""
    market = asyncio.run(load_fake_market(market_calls))
    agent = build_market_agent(ScriptedChatModel(replies=replies), market, guardrails)
    result = asyncio.run(agent.ainvoke({"messages": [{"role": "user", "content": "Price?"}]}))
    return result["structured_response"]


# Loading the server


def test_the_market_tools_and_instructions_are_loaded():
    market = asyncio.run(load_fake_market())

    assert [tool.name for tool in market.tools] == ["get_market_price", "get_guaranteed_price"]
    assert market.instructions == FAKE_MARKET_INSTRUCTIONS


def test_the_servers_instructions_end_the_agents_prompt():
    market = asyncio.run(load_fake_market())

    prompt = market.prompt("You are the Market Agent.")

    assert prompt.startswith("You are the Market Agent.")
    assert prompt.endswith(FAKE_MARKET_INSTRUCTIONS)


def test_a_server_that_cannot_be_reached_gives_none_and_does_not_raise(caplog):
    # Port 9 is the discard port: nothing listens, so the connection is refused at once.
    with caplog.at_level(logging.WARNING):
        market = asyncio.run(load_market("http://127.0.0.1:9/mcp"))

    assert market is None
    assert "Could not reach the market MCP server" in caplog.text
    assert "python -m market_mcp" in caplog.text  # the log says how to start it


# The report


def test_the_report_is_the_summary_plus_the_servers_own_numbers():
    market = report([
        calls(("get_market_price", {"variety": "Nadu", "week": "previous"})),
        AIMessage(content="Nadu was 126 LKR per kg in 2026-W49 (sample data)."),
    ])

    assert market.summary == "Nadu was 126 LKR per kg in 2026-W49 (sample data)."
    assert market.data == {
        "results": [
            {
                "variety": "Nadu",
                "week": "2026-W49",
                "price_lkr_per_kg": 126,
                "unit": "LKR/kg",
                "data_source": MARKET_DATA_SOURCE,
            }
        ]
    }


def test_a_question_that_calls_both_tools_keeps_both_replies():
    market = report([
        calls(("get_market_price", {"variety": "Samba"}), ("get_guaranteed_price", {"variety": "Samba"})),
        AIMessage(content="Samba is 139 against a guaranteed 125."),
    ])

    prices = [reply["price_lkr_per_kg"] for reply in market.data["results"]]
    assert sorted(prices) == [125, 139]


def test_the_model_cannot_change_a_number():
    # The summary says 999, but the report's data is what the server sent.
    market = report([
        calls(("get_market_price", {"variety": "Nadu", "week": "latest"})),
        AIMessage(content="Nadu is 999 LKR per kg."),
    ])

    assert market.data["results"][0]["price_lkr_per_kg"] == 124


def test_a_failed_lookup_has_no_data():
    market = report([
        calls(("get_market_price", {"variety": "Suwandel"})),
        AIMessage(content="The price source is unavailable, so there is no price."),
    ])

    assert market.data is None
    assert "unavailable" in market.summary


def test_an_unknown_variety_has_no_data():
    market = report([
        calls(("get_market_price", {"variety": "Basmati"})),
        AIMessage(content="There is no price for Basmati. I have Nadu and Samba."),
    ])

    assert market.data is None


def test_one_failed_lookup_does_not_remove_the_successful_one():
    market = report([
        calls(("get_market_price", {"variety": "Nadu"}), ("get_guaranteed_price", {"variety": "Basmati"})),
        AIMessage(content="Nadu is 124. There is no guaranteed price for Basmati."),
    ])

    assert [reply["price_lkr_per_kg"] for reply in market.data["results"]] == [124]


# The guardrails and the cache work around the market, with no field to pin


def test_the_error_counter_wraps_the_market_calls():
    market = report(
        [
            calls(("get_market_price", {"variety": "Suwandel"})),
            AIMessage(content="Unavailable."),
        ],
        guardrails=[ToolErrorCounter()],
    )

    assert market.data is None


def test_a_cache_around_the_market_serves_the_second_identical_lookup():
    seen = []
    cache = ToolCache(60)
    lookup = [calls(("get_market_price", {"variety": "Nadu", "week": "latest"})), AIMessage(content="124.")]

    first = report(lookup, guardrails=[cache], market_calls=seen)
    # A second agent run over the same cache and a fresh fake server: the server must not be asked again.
    second_seen = []
    second = report(lookup, guardrails=[cache], market_calls=second_seen)

    assert seen == [("get_market_price", "Nadu")]
    assert second_seen == []
    assert second.data == first.data


def test_the_cache_does_not_mix_up_two_varieties():
    cache = ToolCache(60)
    seen = []

    nadu = report(
        [calls(("get_market_price", {"variety": "Nadu"})), AIMessage(content="x")], [cache], seen
    )
    samba = report(
        [calls(("get_market_price", {"variety": "Samba"})), AIMessage(content="x")], [cache], seen
    )

    assert [nadu.data["results"][0]["price_lkr_per_kg"], samba.data["results"][0]["price_lkr_per_kg"]] == [
        124,
        139,
    ]
    assert len(seen) == 2


def test_an_agent_cannot_be_built_without_the_two_tools():
    market = asyncio.run(load_fake_market())
    market.tools = market.tools[:1]  # a server that dropped get_guaranteed_price

    try:
        build_market_agent(ScriptedChatModel(replies=[]), market)
    except KeyError as error:
        assert "get_guaranteed_price" in str(error)
    else:
        raise AssertionError("expected a KeyError")


def test_the_fake_server_is_built_per_call_so_tests_do_not_share_state():
    assert fake_market() is not fake_market()
