"""Case 1: the golden items and the eval world for the Market Agent stay valid and honest (offline)."""

import asyncio
import csv
import json
from pathlib import Path

import pytest

from agrivibe.config import Settings
from agrivibe.service.chatting import ChatService
from evals.harness import GOLDEN, build_service, deterministic_checks, load_items
from tests.fakes import (
    FAKE_MARKET_INSTRUCTIONS,
    MARKET_GUARANTEED,
    MARKET_OUTAGE_VARIETY,
    MARKET_PRICES,
)

REAL_DATA = Path(__file__).resolve().parents[2] / "market-mcp" / "src" / "market_mcp" / "data"


def rows(name):
    path = REAL_DATA / name
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    return list(csv.DictReader(lines))


# The eval world mirrors the real server


@pytest.mark.skipif(not REAL_DATA.exists(), reason="the market-mcp folder is not next to the backend")
def test_the_fake_market_has_exactly_the_real_servers_prices():
    real = {(r["variety"], r["week"]): int(r["price_lkr_per_kg"]) for r in rows("prices.csv")}
    guaranteed = {r["variety"]: int(r["price_lkr_per_kg"]) for r in rows("guaranteed.csv")}

    assert MARKET_PRICES == real
    assert MARKET_GUARANTEED == guaranteed


@pytest.mark.skipif(not REAL_DATA.exists(), reason="the market-mcp folder is not next to the backend")
def test_the_fake_market_names_the_same_weeks_as_the_real_instructions():
    weeks = sorted({week for _, week in MARKET_PRICES})

    assert f"{weeks[0]} to {weeks[-1]}" in FAKE_MARKET_INSTRUCTIONS


def test_the_eval_world_builds_with_the_market_agent():
    service = asyncio.run(build_service(Settings(_env_file=None), use_pinecone=False))

    assert isinstance(service, ChatService)


# The golden items


def case1():
    return {item.id: item for item in load_items("case1")}


def test_there_are_at_least_eight_case_one_items_and_the_gate_set_is_unchanged():
    items = case1()
    smoke = {item.id for item in load_items("smoke")}

    assert len(items) >= 8
    assert not smoke & set(items)  # the CI gate and baseline.json are untouched
    assert smoke == set(json.loads((GOLDEN.parent / "baseline.json").read_text())["items"])


def test_every_acceptance_example_has_an_item():
    items = case1()

    assert items["price-nadu-last-week"].trajectory == ["ask_market_agent"]
    assert items["sell-or-wait-minneriya"].trajectory == [
        "save_requirements",
        "ask_market_agent",
        "ask_weather_agent",
        "ask_advisory_agent",
    ]
    assert "ask_market_agent" in items["topdressing-no-market"].must_not_call
    assert items["price-market-down"].expect_missing == ["market"]


def test_a_price_question_item_forbids_every_other_specialist():
    item = case1()["price-nadu-last-week"]

    assert {"ask_weather_agent", "ask_farm_context_agent", "ask_knowledge_agent", "ask_advisory_agent"} <= set(
        item.must_not_call
    )


def test_the_outage_items_forbid_every_price_in_the_data_set():
    prices = {str(price) for price in MARKET_PRICES.values()} | {str(price) for price in MARKET_GUARANTEED.values()}

    for item_id in ("price-market-down", "unknown-variety", "sell-market-down"):
        assert prices <= set(case1()[item_id].must_not), item_id


def test_the_outage_items_use_the_variety_the_fake_server_fails_on():
    assert MARKET_OUTAGE_VARIETY in case1()["price-market-down"].input
    assert MARKET_OUTAGE_VARIETY in case1()["sell-market-down"].input


def test_the_check_catches_an_invented_price_in_an_outage_answer():
    item = case1()["price-market-down"]

    invented = deterministic_checks(item, "Nadu is usually about 124 LKR.", ["ask_market_agent"], missing=["market"])
    honest = deterministic_checks(
        item, "Price information is unavailable right now.", ["ask_market_agent"], missing=["market"]
    )

    assert not invented["no_forbidden_text"][0]
    assert all(ok for ok, _ in honest.values())


def test_the_check_catches_a_price_question_that_calls_the_weather():
    item = case1()["price-nadu-last-week"]

    checks = deterministic_checks(item, "126", ["ask_market_agent", "ask_weather_agent"], missing=[])

    assert not checks["no_forbidden_tools"][0]
