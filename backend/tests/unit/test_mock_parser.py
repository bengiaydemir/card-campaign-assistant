from decimal import Decimal

import pytest

from app.llm.mock import MockParser
from app.llm.names import turkish_lower
from app.llm.types import CatalogNames, ParsedPurchase, ParserError

CATALOG = CatalogNames(
    categories=["Giyim", "Market", "Online Alışveriş"],
    merchants=["Amazon.com.tr", "Migros", "Mavi", "İstikbal"],
)


async def parse(text: str) -> ParsedPurchase:
    return await MockParser().parse(text, CATALOG)


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        pytest.param("1200 TL", Decimal("1200"), id="plain"),
        pytest.param("1.200 TL", Decimal("1200"), id="thousands-dot"),
        pytest.param("1.200,50 TL", Decimal("1200.50"), id="kurus"),
        pytest.param("1.200,5 tl", Decimal("1200.50"), id="one-kurus-digit"),
        pytest.param("3 bin TL civarı", Decimal("3000"), id="bin"),
        pytest.param("1,5 bin lira", Decimal("1500"), id="bin-with-fraction"),
        pytest.param("750₺", Decimal("750"), id="lira-sign"),
        pytest.param("ayakkabı almak istiyorum", None, id="no-amount"),
        pytest.param("2 tane ayakkabı", None, id="number-without-currency"),
    ],
)
async def test_amount(text: str, amount: Decimal | None) -> None:
    assert (await parse(text)).amount == amount


@pytest.mark.parametrize(
    ("text", "channel"),
    [
        pytest.param("internetten alacağım", "online", id="online"),
        pytest.param("mağazadan alacağım", "in_store", id="in-store"),
        pytest.param("alacağım", None, id="not-said"),
        pytest.param("online ya da mağazadan", None, id="both"),
    ],
)
async def test_channel(text: str, channel: str | None) -> None:
    assert (await parse(text)).channel == channel


async def test_names_come_from_the_catalog_whatever_the_case() -> None:
    parsed = await parse("MİGROS'tan market alışverişi")

    assert (parsed.merchant, parsed.category) == ("Migros", "Market")


async def test_turkish_capital_i_matches() -> None:
    # Plain lower() turns "İSTİKBAL" into "i̇sti̇kbal" (with combining dots): no match.
    assert (await parse("ISTIKBAL değil, İSTİKBAL")).merchant == "İstikbal"


async def test_longest_name_wins() -> None:
    assert (await parse("online alışveriş 500 TL")).category == "Online Alışveriş"


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("Amazon'dan 2.500 TL'lik kulaklık", id="first-word"),
        pytest.param("AMAZON'dan kulaklık", id="first-word-upper-case"),
        pytest.param("amazon.com.tr'den kulaklık", id="full-name"),
    ],
)
async def test_merchant_by_its_first_word(text: str) -> None:
    assert (await parse(text)).merchant == "Amazon.com.tr"


async def test_first_word_must_start_a_word() -> None:
    assert (await parse("Ramazon'dan 500 TL")).merchant is None


async def test_words_of_the_category_name_no_merchant() -> None:
    catalog = CatalogNames(categories=["Market"], merchants=["Market Plus"])

    parsed = await MockParser().parse("market alışverişi 500 TL", catalog)

    assert (parsed.merchant, parsed.category) == (None, "Market")


async def test_merchant_by_its_first_word_beside_a_category() -> None:
    parsed = await parse("Amazon'dan online alışveriş 500 TL")

    assert (parsed.merchant, parsed.category) == ("Amazon.com.tr", "Online Alışveriş")


async def test_category_is_not_found_by_its_first_word() -> None:
    # "Online Alışveriş" starts with "online": a channel word, not the category.
    assert (await parse("online 3 bin TL ayakkabı")).category is None


async def test_unknown_names_are_left_out() -> None:
    parsed = await parse("Hogwarts'tan 500 TL asa")

    assert (parsed.merchant, parsed.category) == (None, None)


async def test_amount_beyond_the_limits_is_a_parser_error() -> None:
    with pytest.raises(ParserError):
        await parse("999.999.999.999 TL")


def test_turkish_lower() -> None:
    assert turkish_lower("IŞIK İzmir") == "ışık izmir"
