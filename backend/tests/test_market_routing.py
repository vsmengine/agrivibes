"""Case 1: price questions go to the Market Agent only, "sell or wait" goes to Market and Weather and then
Advisory, everything else routes as before, and with the market server off no price is ever made up."""

import asyncio
import logging

from fastapi import FastAPI
from langchain_core.messages import AIMessage

from agrivibe.agents.orchestrator.prompts import SYSTEM_PROMPT as ORCHESTRATOR_PROMPT
from agrivibe.config import Settings
from agrivibe.dependencies import build_market
from tests.fakes import MARKET_OUTAGE_VARIETY, ScriptedChatModel, load_fake_fieldsat, load_fake_market
from tests.test_chat import MINNERIYA, REQUIREMENTS, calls, chat, use_orchestrator
from tests.test_timeouts import TIMEOUT_S, stall_every_specialist

UNAVAILABLE = "Price information is unavailable right now. No price can be given."
OTHERS = ("weather", "farm_context", "knowledge", "advisory")


def lookup(variety="Nadu", week="previous", answer="Nadu was 126 LKR per kg in 2026-W49 (sample data)."):
    """The Market Agent calls get_market_price once and writes its summary."""
    return [calls(("get_market_price", {"variety": variety, "week": week})), AIMessage(content=answer)]


def sell_or_wait(**options):
    """Save the field, ask Market and Weather together, then Advisory on its own."""
    return {
        "orchestrator": [
            calls(("save_requirements", {**REQUIREMENTS, "problem": "sell or wait"})),
            calls(
                ("ask_market_agent", {"task": "Nadu price this week"}),
                ("ask_weather_agent", {"task": "Rain in the next 48 hours"}),
            ),
            calls(("ask_advisory_agent", {"decision": "Should the farmer sell now or wait two weeks?"})),
        ],
        "market": lookup(week="latest", answer="Nadu is 124 LKR per kg in 2026-W50 (sample data)."),
        "weather": [
            calls(("get_weather_context", {"field_id": MINNERIYA})),
            AIMessage(content="46 mm of rain expected in 48 hours."),
        ],
        "advisory": [AIMessage(content="Wait: heavy rain is coming (weather) and Nadu is 124 LKR per kg (market).")],
        **options,
    }


# The four acceptance examples


def test_a_price_question_goes_to_the_market_agent_only(client, vector_store):
    market_calls = []
    _, models = use_orchestrator(
        vector_store,
        with_market=True,
        market_calls=market_calls,
        orchestrator=[
            calls(("ask_market_agent", {"task": "Market price of Nadu last week"})),
            AIMessage(content="Nadu was 126 LKR per kg in 2026-W49 (sample data)."),
        ],
        market=lookup(),
    )

    body = chat(client, "What was the price of Nadu rice last week?")

    # No field is asked for or saved, and no other specialist is called.
    assert body["tools_called"] == ["ask_market_agent"]
    assert not body["requirements"]
    assert body["findings"]["market"]["data"]["results"] == [
        {
            "variety": "Nadu",
            "week": "2026-W49",
            "price_lkr_per_kg": 126,
            "unit": "LKR/kg",
            "data_source": "made-up training data, not real market prices",
        }
    ]
    assert list(body["findings"]) == ["market"]
    assert body["missing"] == []
    assert market_calls == [("get_market_price", "Nadu")]
    assert [models[name].calls for name in OTHERS] == [0, 0, 0, 0]


def test_sell_or_wait_calls_market_and_weather_then_advisory(client, vector_store):
    _, models = use_orchestrator(vector_store, with_market=True, **sell_or_wait())

    body = chat(client, "Should I sell my harvest now or wait two weeks? My field is Minneriya.")

    assert body["tools_called"] == [
        "save_requirements",
        "ask_market_agent",
        "ask_weather_agent",
        "ask_advisory_agent",
    ]
    assert body["answer"].startswith("Wait: heavy rain is coming")
    assert set(body["findings"]) == {"market", "weather"}
    assert body["missing"] == []
    # The Advisory Agent was given the market evidence as the server sent it, not the model's own words.
    evidence = models["advisory"].received[0][-1].content
    assert "market:" in evidence
    assert '"price_lkr_per_kg": 124' in evidence
    assert "weather:" in evidence
    assert models["knowledge"].calls == models["farm_context"].calls == 0


def test_a_top_dressing_question_does_not_call_the_market_agent(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        with_market=True,
        orchestrator=[
            calls(("ask_knowledge_agent", {"question": "When is the first top dressing due?"})),
            AIMessage(content="The documents do not cover that."),
        ],
        knowledge=[
            calls(("search_knowledge", {"query": "first top dressing"})),
            calls(("CitedAnswer", {"found": False, "sentences": []})),
        ],
    )

    body = chat(client, "When is the first top dressing due on the Minneriya field?")

    assert body["tools_called"] == ["ask_knowledge_agent"]
    assert "market" not in body["findings"]
    assert models["market"].calls == 0


def test_a_price_question_with_the_market_server_off_says_prices_are_unavailable(client, vector_store):
    _, models = use_orchestrator(  # no with_market: the server was down at startup, so there is no agent
        vector_store,
        orchestrator=[
            calls(("ask_market_agent", {"task": "Market price of Nadu last week"})),
            AIMessage(content="I cannot give a price: price information is unavailable right now."),
        ],
    )

    body = chat(client, "What was the price of Nadu rice last week?")

    # Fixed text from the tool, with no model behind it, so there is nothing that could invent a number.
    assert body["findings"]["market"] == {"summary": UNAVAILABLE, "data": {}}
    assert not any(character.isdigit() for character in body["findings"]["market"]["summary"])
    assert models["market"].calls == 0
    assert body["missing"] == ["market"]


# Other situations


def test_sell_or_wait_with_the_market_off_still_gets_a_cautious_recommendation(client, vector_store):
    _, models = use_orchestrator(vector_store, **sell_or_wait(market=[]))

    body = chat(client, "Should I sell my harvest now or wait two weeks? My field is Minneriya.")

    assert body["missing"] == ["market"]
    assert body["findings"]["weather"]["data"] != {}
    # Advisory is told the price is missing, in the same words the farmer is told.
    assert UNAVAILABLE in models["advisory"].received[0][-1].content
    assert models["market"].calls == 0


def test_a_lookup_that_fails_after_startup_has_no_data_and_is_reported(client, vector_store):
    use_orchestrator(
        vector_store,
        with_market=True,
        orchestrator=[
            calls(("ask_market_agent", {"task": f"Price of {MARKET_OUTAGE_VARIETY}"})),
            AIMessage(content="The price source is unavailable."),
        ],
        market=lookup(variety=MARKET_OUTAGE_VARIETY, answer="The price source is unavailable, so I have no price."),
    )

    body = chat(client, f"What is the price of {MARKET_OUTAGE_VARIETY} rice?")

    assert body["findings"]["market"]["data"] == {}
    assert "no price" in body["findings"]["market"]["summary"]
    assert body["missing"] == ["market"]


def test_an_unknown_variety_is_reported_not_guessed(client, vector_store):
    use_orchestrator(
        vector_store,
        with_market=True,
        orchestrator=[
            calls(("ask_market_agent", {"task": "Price of Basmati"})),
            AIMessage(content="I have no price for Basmati."),
        ],
        market=lookup(variety="Basmati", answer="There is no price for Basmati. I have Nadu and Samba."),
    )

    body = chat(client, "What is the price of Basmati?")

    assert body["findings"]["market"]["data"] == {}
    assert body["missing"] == ["market"]


def test_a_market_agent_that_raises_does_not_end_the_chat(client, vector_store):
    use_orchestrator(
        vector_store,
        with_market=True,
        orchestrator=[
            calls(("ask_market_agent", {"task": "Price of Nadu"})),
            AIMessage(content="Prices are unavailable."),
        ],
        market=[],  # the scripted model has no replies, so the Market Agent raises
    )

    body = chat(client, "What is the price of Nadu rice?")

    assert body["answer"] == "Prices are unavailable."
    assert body["findings"]["market"]["data"] == {}
    assert body["missing"] == ["market"]


def test_a_slow_market_agent_times_out_like_any_other_specialist(client, vector_store, monkeypatch):
    use_orchestrator(
        vector_store,
        with_market=True,
        timeout_s=TIMEOUT_S,
        orchestrator=[
            calls(("ask_market_agent", {"task": "Price of Nadu"})),
            AIMessage(content="Prices are unavailable."),
        ],
    )
    stall_every_specialist(monkeypatch)

    body = chat(client, "What is the price of Nadu rice?")

    assert "did not answer within 0.3 seconds" in body["findings"]["market"]["summary"]
    assert "specialist_timeout" in body["guardrails"]
    assert body["missing"] == ["market"]


def test_a_price_question_needs_no_saved_field(client, vector_store):
    # A first-time farmer with no saved field gets a price straight away: no "which field?" first.
    use_orchestrator(
        vector_store,
        with_market=True,
        orchestrator=[
            calls(("ask_market_agent", {"task": "Guaranteed price of Samba"})),
            AIMessage(content="The guaranteed price of Samba is 125 LKR per kg (sample data)."),
        ],
        market=[
            calls(("get_guaranteed_price", {"variety": "Samba"})),
            AIMessage(content="The guaranteed price of Samba is 125 LKR per kg (sample data)."),
        ],
    )

    body = chat(client, "What is the guaranteed price for Samba?", user_id="brand-new-farmer")

    assert body["tools_called"] == ["ask_market_agent"]
    assert body["findings"]["market"]["data"]["results"][0]["price_lkr_per_kg"] == 125


# The orchestrator's instructions


def test_the_orchestrator_prompt_routes_prices_and_sell_or_wait():
    assert "ask_market_agent only" in ORCHESTRATOR_PROMPT
    assert "do not call save_requirements" in ORCHESTRATOR_PROMPT
    assert "the market agent first" in ORCHESTRATOR_PROMPT  # a fixed order keeps the golden trajectory stable
    assert "except the market agent" in ORCHESTRATOR_PROMPT


# Starting the app


def test_build_market_gives_none_when_there_is_no_market_server():
    assert build_market(Settings(_env_file=None), ScriptedChatModel(replies=[]), None, []) is None


def test_build_market_builds_the_agent_when_the_server_is_there():
    market = asyncio.run(load_fake_market())

    agent = build_market(Settings(_env_file=None), ScriptedChatModel(replies=[]), market, [])

    assert agent is not None


def test_a_server_missing_a_price_tool_is_logged_and_treated_as_unavailable(caplog):
    market = asyncio.run(load_fake_market())
    market.tools = market.tools[:1]

    with caplog.at_level(logging.ERROR):
        agent = build_market(Settings(_env_file=None), ScriptedChatModel(replies=[]), market, [])

    assert agent is None
    assert "get_guaranteed_price" in caplog.text


def test_the_app_starts_when_the_market_server_is_down(monkeypatch):
    from agrivibe import main

    seen = {}

    async def fieldsat(url):
        return await load_fake_fieldsat()

    def build(settings, fieldsat, market=None):
        seen["market"] = market
        return "service"

    monkeypatch.setattr(main, "load_fieldsat", fieldsat)
    monkeypatch.setattr(main, "build_chat_service", build)
    # Port 9 is the discard port: nothing listens, so the market is unreachable. FieldSat is faked.
    monkeypatch.setattr(main, "get_settings", lambda: Settings(_env_file=None, market_url="http://127.0.0.1:9/mcp"))

    async def start():
        app = FastAPI()
        async with main.lifespan(app):
            return app.state.chat_service

    assert asyncio.run(start()) == "service"
    assert seen == {"market": None}


def test_the_app_hands_the_loaded_market_to_the_chat_service(monkeypatch):
    from agrivibe import main

    market = asyncio.run(load_fake_market())
    seen = {}

    async def fieldsat(url):
        return await load_fake_fieldsat()

    async def load(url):
        return market

    monkeypatch.setattr(main, "load_fieldsat", fieldsat)
    monkeypatch.setattr(main, "load_market", load)
    monkeypatch.setattr(main, "build_chat_service", lambda settings, fieldsat, market=None: seen.update(market=market))

    async def start():
        async with main.lifespan(FastAPI()):
            pass

    asyncio.run(start())

    assert seen["market"] is market
