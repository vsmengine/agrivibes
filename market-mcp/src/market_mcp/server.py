"""Build the MCP server: one FastMCP object with two read-only price tools."""

from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from market_mcp import __version__
from market_mcp.pricebook import DATA_SOURCE, UNIT, PriceBook, load_price_book

# Hints for the client and the model. They describe the tool; they enforce nothing.
READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)

Variety = Annotated[
    str, Field(min_length=1, max_length=40, description="Rice variety: Nadu or Samba")
]


class MarketPrice(BaseModel):
    variety: str
    week: str = Field(description="ISO week the price is for, for example 2026-W49")
    price_lkr_per_kg: int
    unit: str = UNIT
    data_source: str = DATA_SOURCE


class GuaranteedPrice(BaseModel):
    variety: str
    price_lkr_per_kg: int
    unit: str = UNIT
    data_source: str = DATA_SOURCE


def instructions(book: PriceBook) -> str:
    """Built from the data, so the weeks it names can never drift from the files."""
    return (
        f"Read-only paddy and rice prices for Sri Lanka, in {UNIT}. "
        f"This is {DATA_SOURCE}: say so when you quote a price. "
        f"Varieties: {', '.join(book.varieties)}. "
        f"Weeks are ISO weeks and the data covers {book.weeks[0]} to {book.weeks[-1]}. "
        f"'latest' is {book.weeks[-1]} (this week in the data) and 'previous' is {book.weeks[-2]} "
        "(last week). A price the tools do not return does not exist: never estimate, recall or "
        "interpolate one."
    )


def create_server(book: PriceBook | None = None) -> FastMCP:
    book = book or load_price_book()
    mcp = FastMCP(
        name="AgriVibe Market MCP (made-up data)",
        instructions=instructions(book),
        version=__version__,
        # Unexpected exceptions reach the client as a generic message, not a stack trace.
        # ToolError messages are always sent in full, so every expected failure raises one.
        mask_error_details=True,
    )

    @mcp.tool(name="get_market_price", title="Get market price", annotations=READ_ONLY)
    def get_market_price(
        variety: Variety,
        week: Annotated[
            str,
            Field(
                max_length=20,
                description=(
                    "An ISO week such as 2026-W49, or 'latest' (this week), 'previous' (last week)"
                ),
            ),
        ] = "latest",
    ) -> MarketPrice:
        """Weekly market price of one rice variety in LKR per kg. The data is made up."""
        try:
            name, iso_week, price = book.price(variety, week)
        except LookupError as error:
            raise ToolError(str(error)) from error
        return MarketPrice(variety=name, week=iso_week, price_lkr_per_kg=price)

    @mcp.tool(name="get_guaranteed_price", title="Get guaranteed price", annotations=READ_ONLY)
    def get_guaranteed_price(variety: Variety) -> GuaranteedPrice:
        """Government guaranteed price of one rice variety in LKR per kg. The data is made up."""
        try:
            name, price = book.guaranteed_price(variety)
        except LookupError as error:
            raise ToolError(str(error)) from error
        return GuaranteedPrice(variety=name, price_lkr_per_kg=price)

    return mcp
