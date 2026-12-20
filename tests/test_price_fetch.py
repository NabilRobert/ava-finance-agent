"""The price fetch (D53, AS9-AS11): main sources, then the backup, exact decimals, the old
prices kept and one alert when both fail, and nothing about anyone in a request.

The three sources are faked with httpx.MockTransport, answering as their real APIs do
(checked 2026-12-13); nothing leaves the machine.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, select

from ava.content.asset_tables import prices
from ava.holdings.asset_units import CURRENCY_DIGITS, GRAMS_PER_TROY_OUNCE
from ava.holdings.price_fetch import FetchRun, failure_alert, fetch_prices, run_fetch_prices
from ava.holdings.price_sources import SourceError, frankfurter_rates, goldprice_ounce
from ava.metadata.tables import price_fetches
from ava.metadata.vocabulary import PriceGroup
from ava.settings import AvaSettings
from tests.conftest import Databases

NOW = datetime(2026, 12, 13, 6, tzinfo=UTC)
# Frankfurter serves the ECB's list: no riyal. Rates are per US dollar, as JSON numbers.
FRANKFURTER = {
    "IDR": 16000.5,
    "JPY": 150.25,
    "SGD": 1.35,
    "EUR": 0.92,
    "AUD": 1.5,
    "CNY": 7.2,
    "MYR": 4.4,
}
FAWAZAHMED0 = {
    "idr": 16001, "jpy": 150.5, "sgd": 1.36, "eur": 0.93, "aud": 1.51, "cny": 7.21,
    "myr": 4.41, "sar": 3.75, "xau": 0.00025, "xag": 0.025,
}  # fmt: skip
# One troy ounce at exactly 3110.34768 dollars is 100 dollars a gram.
GOLDPRICE = {"XAU-USD-SPOT": "3110.34768", "XAG-USD-SPOT": "31.1034768"}
ALL_UP = {"frankfurter": True, "jsdelivr": True, "goldprice": True}


class FakeSources:
    """Answers like the three APIs; a source switched off answers 503."""

    def __init__(self, up: dict[str, bool]) -> None:
        self.up = up
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host = request.url.host
        name = next(key for key in self.up if key in host)
        if not self.up[name]:
            return httpx.Response(503)
        if name == "frankfurter":
            return httpx.Response(200, json={"amount": 1.0, "base": "USD", "rates": FRANKFURTER})
        if name == "jsdelivr":
            return httpx.Response(200, json={"date": "2026-12-13", "usd": FAWAZAHMED0})
        symbol = request.url.params["symbol"]
        quote = {"symbol": symbol[:3], "quote_currency": "USD", "unit": "troy_ounce",
                 "price": GOLDPRICE[symbol], "is_stale": False}  # fmt: skip
        return httpx.Response(200, json={"symbols": [quote], "delayed_minutes": 15})


async def _fetch(databases: Databases, up: dict[str, bool], now: datetime = NOW) -> FetchRun:
    fake = FakeSources(up)
    async with (
        httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client,
        databases.app.begin() as connection,
    ):
        return await fetch_prices(connection, client, now)


async def _price(databases: Databases, unit: str, home: str) -> tuple[Decimal, str, str | None]:
    async with databases.owner.connect() as connection:
        row = (
            await connection.execute(
                select(prices.c.price, prices.c.source, prices.c.rate_source)
                .where(prices.c.unit == unit, prices.c.currency == home)
                .order_by(prices.c.fetched_at.desc())
                .limit(1)
            )
        ).one()
    return row.price, row.source, row.rate_source


async def _count(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(prices)) or 0


async def test_every_listed_currency_is_priced_and_the_riyal_comes_from_the_backup(
    databases: Databases,
) -> None:
    run = await _fetch(databases, ALL_UP)
    usd = await _price(databases, "USD", "IDR")
    sar = await _price(databases, "SAR", "IDR")
    per_home = len(CURRENCY_DIGITS) - 1  # every listed currency but the home one, plus 2 metals
    assert run.stored == 2 * (per_home + 2)
    assert usd == (Decimal("16000.5"), "frankfurter", "frankfurter")
    assert sar[1:] == ("fawazahmed0", "frankfurter")
    assert sar[0] == (Decimal("16000.5") / Decimal("3.75")).quantize(Decimal("1e-12"))
    async with databases.owner.connect() as connection:
        logged = set(
            (
                await connection.execute(
                    select(price_fetches.c.source, price_fetches.c.used_backup)
                )
            ).all()
        )
    assert logged == {("frankfurter", False), ("goldprice_dev", False)}  # the riyal isn't a failure


async def test_a_gram_of_gold_or_silver_is_priced_exactly(databases: Databases) -> None:
    await _fetch(databases, ALL_UP)
    gold, gold_source, rate_source = await _price(databases, "XAU", "IDR")
    silver = await _price(databases, "XAG", "JPY")
    assert (gold, gold_source, rate_source) == (Decimal("1600050"), "goldprice_dev", "frankfurter")
    assert silver[0] == Decimal("150.25")


async def test_when_a_main_source_fails_the_backup_serves_and_the_log_says_so(
    databases: Databases,
) -> None:
    await _fetch(databases, {**ALL_UP, "frankfurter": False, "goldprice": False})
    gold, gold_source, _ = await _price(databases, "XAU", "IDR")
    async with databases.owner.connect() as connection:
        logged = set(
            (
                await connection.execute(
                    select(price_fetches.c.source, price_fetches.c.used_backup)
                )
            ).all()
        )
    expected_gold = (Decimal(1) / Decimal("0.00025") / GRAMS_PER_TROY_OUNCE * 16001).quantize(
        Decimal("1e-12")
    )
    assert (gold, gold_source) == (expected_gold, "fawazahmed0")
    assert logged == {("fawazahmed0", True)}


async def test_with_both_sources_down_the_old_prices_stay_and_the_admin_hears_once(
    databases: Databases,
) -> None:
    all_down = dict.fromkeys(ALL_UP, False)
    await _fetch(databases, ALL_UP)
    before = await _count(databases)
    first = await _fetch(databases, all_down, NOW + timedelta(hours=6))
    again = await _fetch(databases, all_down, NOW + timedelta(hours=12))
    await _fetch(databases, ALL_UP, NOW + timedelta(hours=18))
    after_recovery = await _fetch(databases, all_down, NOW + timedelta(hours=24))
    assert await _count(databases) == 2 * before  # only the two fetches that worked added rows
    assert first.alerted == [PriceGroup.CURRENCIES, PriceGroup.METALS]
    assert again.alerted == []  # still failing: no second alert
    assert after_recovery.alerted == [PriceGroup.CURRENCIES, PriceGroup.METALS]


async def test_with_currencies_down_metals_use_the_last_stored_dollar(databases: Databases) -> None:
    await _fetch(databases, ALL_UP)
    later = NOW + timedelta(hours=6)
    run = await _fetch(databases, {**ALL_UP, "frankfurter": False, "jsdelivr": False}, later)
    gold, _, rate_source = await _price(databases, "XAU", "IDR")
    assert run.failed == [PriceGroup.CURRENCIES]
    assert run.stored == 4  # gold and silver, in rupiah and yen
    assert (gold, rate_source) == (Decimal("1600050"), "frankfurter")


async def test_a_fetch_sends_nothing_about_anyone(databases: Databases) -> None:
    fake = FakeSources(ALL_UP)
    async with (
        httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client,
        databases.app.begin() as connection,
    ):
        await fetch_prices(connection, client, NOW)
    for request in fake.requests:
        assert request.method == "GET"
        assert set(request.url.params) <= {"base", "symbols", "symbol"}
        assert not request.content
        assert not {"authorization", "cookie"} & set(request.headers)


async def test_rates_are_read_as_decimals_never_floats() -> None:
    # Literal text: a Python float would already have lost the last digit.
    body = '{"base": "USD", "rates": {"IDR": 16000.123456789123}}'
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=body))
    async with httpx.AsyncClient(transport=transport) as client:
        rates = await frankfurter_rates(client, ["IDR"])
    assert rates["IDR"] == Decimal("16000.123456789123")  # every digit, as sent


@pytest.mark.parametrize("price", ["Infinity", "NaN", "-Infinity", "1e25", "1e-25", "0"])
async def test_a_gold_price_that_isnt_a_real_number_is_refused(price: str) -> None:
    """Refused as a source error, so the backup serves; it never reaches the sums."""
    quote = {"quote_currency": "USD", "unit": "troy_ounce", "price": price}
    answer = httpx.Response(200, json={"symbols": [quote]})
    transport = httpx.MockTransport(lambda _: answer)
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(SourceError):
            await goldprice_ounce(client, "XAU")


class CollectedAlerts:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> None:
        self.sent.append(text)


async def test_the_command_alerts_the_admin_after_saving_and_names_no_one(
    databases: Databases,
) -> None:
    app_url = databases.app.url.render_as_string(hide_password=False)
    alerts = CollectedAlerts()
    transport = httpx.MockTransport(FakeSources(dict.fromkeys(ALL_UP, False)))
    run = await run_fetch_prices(AvaSettings(app_database_url=app_url), alerts, transport)
    async with databases.owner.connect() as connection:
        logged = await connection.scalar(select(func.count()).select_from(price_fetches))
    assert run.failed == [PriceGroup.CURRENCIES, PriceGroup.METALS]
    assert logged == 2  # saved before the alerts went
    assert alerts.sent == [failure_alert(group) for group in run.failed]


async def test_metal_quotes_with_no_dollar_rate_yet_are_logged_as_failed(
    databases: Databases,
) -> None:
    # The first fetch ever, with both currency sources down: gold is quoted in dollars but
    # there's no rate to turn it into rupiah or yen, so no metal price is stored.
    run = await _fetch(databases, {"frankfurter": False, "jsdelivr": False, "goldprice": True})
    async with databases.owner.connect() as connection:
        metals_worked = await connection.scalar(
            select(price_fetches.c.worked).where(price_fetches.c.price_group == PriceGroup.METALS)
        )

    assert (run.stored, metals_worked) == (0, False)
    assert PriceGroup.METALS in run.failed
