"""The made-up data: its shape, its label, and the errors that stop a guess."""

from pathlib import Path

import pytest

from market_mcp.pricebook import DATA_DIR, load_price_book

book = load_price_book()


def test_the_data_is_twelve_rows_two_varieties_six_weeks() -> None:
    assert book.varieties == ("Nadu", "Samba")
    assert book.weeks == (
        "2026-W45", "2026-W46", "2026-W47", "2026-W48", "2026-W49", "2026-W50",
    )  # fmt: skip
    assert len(book.prices) == 12


def test_both_data_files_say_they_are_made_up() -> None:
    for name in ("prices.csv", "guaranteed.csv"):
        first_line = (DATA_DIR / name).read_text(encoding="utf-8").splitlines()[0]
        assert first_line.startswith("# MADE-UP"), name


def test_latest_and_previous_are_the_newest_two_weeks() -> None:
    assert book.week("latest") == "2026-W50"
    assert book.week("previous") == "2026-W49"
    assert book.week(" LATEST ") == "2026-W50"


def test_a_week_is_matched_without_regard_to_case() -> None:
    assert book.week("2026-w47") == "2026-W47"


def test_a_variety_is_matched_without_regard_to_case_or_spaces() -> None:
    assert book.variety("  nadu ") == "Nadu"
    assert book.variety("SAMBA") == "Samba"


def test_a_price_is_read_from_the_file() -> None:
    assert book.price("Nadu", "2026-W49") == ("Nadu", "2026-W49", 126)
    assert book.price("samba", "latest") == ("Samba", "2026-W50", 139)
    assert book.guaranteed_price("Nadu") == ("Nadu", 120)


def test_an_unknown_variety_lists_the_known_ones() -> None:
    with pytest.raises(LookupError, match="Known varieties: Nadu, Samba"):
        book.variety("Basmati")


def test_an_unknown_week_lists_the_weeks_with_data() -> None:
    with pytest.raises(LookupError, match="2026-W45, 2026-W46"):
        book.week("2026-W01")


def test_a_gap_in_the_grid_is_an_error_at_startup(tmp_path: Path) -> None:
    (tmp_path / "prices.csv").write_text(
        "variety,week,price_lkr_per_kg\nNadu,2026-W49,126\nNadu,2026-W50,124\nSamba,2026-W50,139\n"
    )
    (tmp_path / "guaranteed.csv").write_text("variety,price_lkr_per_kg\nNadu,120\nSamba,125\n")

    with pytest.raises(ValueError, match="no price for"):
        load_price_book(tmp_path)


def test_a_variety_without_a_guaranteed_price_is_an_error_at_startup(tmp_path: Path) -> None:
    (tmp_path / "prices.csv").write_text(
        "variety,week,price_lkr_per_kg\nNadu,2026-W49,126\nNadu,2026-W50,124\n"
    )
    (tmp_path / "guaranteed.csv").write_text("variety,price_lkr_per_kg\nSamba,125\n")

    with pytest.raises(ValueError, match=r"guaranteed\.csv"):
        load_price_book(tmp_path)
