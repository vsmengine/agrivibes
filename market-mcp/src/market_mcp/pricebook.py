"""The made-up price data: two small CSV files that ship inside the package.

Nothing here guesses. A variety or a week that is not in the files raises an error that
lists the ones that are.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
UNIT = "LKR/kg"
DATA_SOURCE = "made-up training data, not real market prices"


def read_rows(path: Path) -> list[dict[str, str]]:
    """Reads a CSV file, skipping the comment lines that start with #."""
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


@dataclass(frozen=True)
class PriceBook:
    """Weekly market prices and the guaranteed price, by variety."""

    varieties: tuple[str, ...]  # display names, in file order
    weeks: tuple[str, ...]  # ISO weeks, oldest first
    prices: dict[tuple[str, str], int]  # (variety, week) -> LKR per kg
    guaranteed: dict[str, int]  # variety -> LKR per kg

    def variety(self, name: str) -> str:
        """The variety as the files spell it. Case and surrounding spaces do not matter."""
        for known in self.varieties:
            if known.casefold() == name.strip().casefold():
                return known
        raise LookupError(
            f"Unknown variety '{name}'. Known varieties: {', '.join(self.varieties)}."
        )

    def week(self, week: str) -> str:
        """An ISO week from the data. 'latest' is the newest week, 'previous' the one before."""
        wanted = week.strip().casefold()
        if wanted == "latest":
            return self.weeks[-1]
        if wanted == "previous":
            return self.weeks[-2]
        for known in self.weeks:
            if known.casefold() == wanted:
                return known
        raise LookupError(
            f"No price for week '{week}'. Weeks with data: {', '.join(self.weeks)}. "
            "'latest' and 'previous' also work."
        )

    def price(self, variety: str, week: str) -> tuple[str, str, int]:
        """(variety, week, LKR per kg), with the names as the files spell them."""
        name, iso_week = self.variety(variety), self.week(week)
        return name, iso_week, self.prices[(name, iso_week)]

    def guaranteed_price(self, variety: str) -> tuple[str, int]:
        """(variety, LKR per kg)."""
        name = self.variety(variety)
        return name, self.guaranteed[name]


def load_price_book(directory: Path = DATA_DIR) -> PriceBook:
    """Reads prices.csv and guaranteed.csv. A gap in the grid is an error at startup."""
    rows = read_rows(directory / "prices.csv")
    prices = {(row["variety"], row["week"]): int(row["price_lkr_per_kg"]) for row in rows}
    varieties = tuple(dict.fromkeys(row["variety"] for row in rows))
    weeks = tuple(sorted({row["week"] for row in rows}))
    if len(weeks) < 2:
        raise ValueError("prices.csv needs at least two weeks, so 'previous' has a meaning.")
    missing = [(v, w) for v in varieties for w in weeks if (v, w) not in prices]
    if missing:
        raise ValueError(f"prices.csv has no price for: {missing}")
    guaranteed = {
        row["variety"]: int(row["price_lkr_per_kg"])
        for row in read_rows(directory / "guaranteed.csv")
    }
    if set(guaranteed) != set(varieties):
        raise ValueError("guaranteed.csv must list exactly the varieties in prices.csv.")
    return PriceBook(varieties, weeks, prices, guaranteed)
