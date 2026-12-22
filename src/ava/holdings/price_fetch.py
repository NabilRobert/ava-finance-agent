"""`ava fetch-prices` (D53): the listed currencies, gold and silver, priced in rupiah and
yen, about every 6 hours from the server's cron.

Each half (currencies, metals) tries its main source, then the backup. Currencies go one
by one: any the main source lacks (Frankfurter has no riyal) come from the backup. Metals
per gram are worked out exactly: US dollars per troy ounce, divided by 31.1034768, times
the dollar's rate. When fresh dollar rates are missing, the last stored ones are used, and the row
names their source.

Every fetch adds rows; none are overwritten, so a failed fetch leaves the last prices
standing (AS11). Each half writes one price_fetches row. When a half fails and the one
before it worked, the admin gets one alert; while the failure continues, no more.
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import PRICE_DIGITS, prices
from ava.database.engines import make_engine
from ava.holdings.asset_units import CURRENCY_DIGITS, GRAMS_PER_TROY_OUNCE, HOME_CURRENCIES, METALS
from ava.holdings.price_sources import (
    SourceError,
    fawazahmed0_ounces,
    fawazahmed0_rates,
    frankfurter_rates,
    goldprice_ounce,
)
from ava.metadata.tables import SCHEMA_VERSION, price_fetches
from ava.metadata.vocabulary import PriceGroup, PriceSource
from ava.settings import AvaSettings
from ava.sheet.queue import queue_refresh
from pipeline.alerts import Alerts, alerts_from
from pipeline.settings import Settings as PipelineSettings

LISTED = list(CURRENCY_DIGITS)
# unit, home currency, price per whole unit, the unit's source, the home rate's source
type PriceRow = tuple[str, str, Decimal, PriceSource, PriceSource]
PRICE_STEP = Decimal(1).scaleb(-PRICE_DIGITS)


@dataclass(frozen=True)
class Quotes:
    """One half's numbers, each with the source it came from."""

    values: dict[str, Decimal]  # per US dollar (currencies) or USD per troy ounce (metals)
    sources: dict[str, PriceSource]
    used_backup: bool


async def _currency_quotes(client: httpx.AsyncClient) -> Quotes | None:
    values: dict[str, Decimal] = {}
    sources: dict[str, PriceSource] = {}
    main_failed = False
    for source, read in (
        (PriceSource.FRANKFURTER, frankfurter_rates),
        (PriceSource.FAWAZAHMED0, fawazahmed0_rates),
    ):
        missing = [code for code in LISTED if code not in values]
        if not missing:
            break
        try:
            read_now = await read(client, missing)
        except SourceError:
            main_failed = main_failed or source == PriceSource.FRANKFURTER
            continue
        # Only what's missing: the backup never replaces a rate the main source gave.
        found = {code: rate for code, rate in read_now.items() if code in missing}
        values |= found
        sources |= dict.fromkeys(found, source)
    if not all(home in values for home in HOME_CURRENCIES):
        return None  # without rupiah and yen nothing can be priced
    # The backup counts as used only when the main source failed: the riyal, which
    # Frankfurter never has, comes from it on every fetch.
    return Quotes(values, sources, used_backup=main_failed)


async def _goldprice_ounces(client: httpx.AsyncClient) -> dict[str, Decimal]:
    return {metal: await goldprice_ounce(client, metal) for metal in METALS}


async def _metal_quotes(client: httpx.AsyncClient) -> Quotes | None:
    tries: list[
        tuple[PriceSource, Callable[[httpx.AsyncClient], Awaitable[dict[str, Decimal]]]]
    ] = [
        (PriceSource.GOLDPRICE_DEV, _goldprice_ounces),
        (PriceSource.FAWAZAHMED0, fawazahmed0_ounces),
    ]
    for attempt, (source, read) in enumerate(tries):
        try:
            values = await read(client)
        except SourceError:
            continue
        return Quotes(values, dict.fromkeys(values, source), used_backup=attempt > 0)
    return None


def _exact(price: Decimal) -> Decimal:
    return price.quantize(PRICE_STEP, rounding=ROUND_HALF_UP)


def currency_prices(quotes: Quotes) -> list[PriceRow]:
    """Each listed currency in each home currency."""
    rows: list[PriceRow] = []
    for home in HOME_CURRENCIES:
        for unit, per_usd in quotes.values.items():
            if unit != home:
                price = _exact(quotes.values[home] / per_usd)
                rows.append((unit, home, price, quotes.sources[unit], quotes.sources[home]))
    return rows


def metal_prices(
    ounces: Quotes, dollar_in: dict[str, tuple[Decimal, PriceSource]]
) -> list[PriceRow]:
    """Per gram, in each home currency: USD per ounce, divided by grams per ounce, times the
    dollar's rate."""
    rows: list[PriceRow] = []
    for home, (dollar, rate_source) in dollar_in.items():
        for metal, usd_per_ounce in ounces.values.items():
            price = _exact(usd_per_ounce / GRAMS_PER_TROY_OUNCE * dollar)
            rows.append((metal, home, price, ounces.sources[metal], rate_source))
    return rows


async def _stored_dollar(connection: AsyncConnection) -> dict[str, tuple[Decimal, PriceSource]]:
    """The last stored price of a dollar in each home currency, for when fresh rates failed."""
    found: dict[str, tuple[Decimal, PriceSource]] = {}
    for home in HOME_CURRENCIES:
        row = (
            await connection.execute(
                select(prices.c.price, prices.c.source)
                .where(prices.c.unit == "USD", prices.c.currency == home)
                .order_by(prices.c.fetched_at.desc())
                .limit(1)
            )
        ).first()
        if row is not None:
            found[home] = (row.price, PriceSource(row.source))
    return found


def _fresh_dollar(quotes: Quotes) -> dict[str, tuple[Decimal, PriceSource]]:
    return {home: (quotes.values[home], quotes.sources[home]) for home in HOME_CURRENCIES}


async def _store(
    connection: AsyncConnection,
    rows: list[PriceRow],
    now: datetime,
) -> None:
    if not rows:
        return
    await connection.execute(
        prices.insert(),
        [
            {
                "price_id": uuid.uuid4(),
                "unit": unit,
                "currency": home,
                "price": price,
                "source": source,
                "rate_source": rate_source,
                "fetched_at": now,
            }
            for unit, home, price, source, rate_source in rows
        ],
    )


async def _last_worked(connection: AsyncConnection, group: PriceGroup) -> bool | None:
    """Whether this half's previous fetch worked; None before the first one."""
    return await connection.scalar(
        select(price_fetches.c.worked)
        .where(price_fetches.c.price_group == group)
        .order_by(price_fetches.c.fetched_at.desc())
        .limit(1)
    )


async def _log(
    connection: AsyncConnection, group: PriceGroup, quotes: Quotes | None, now: datetime
) -> bool:
    """Writes the half's fetch row; True when it just started failing, so worth one alert."""
    was_working = await _last_worked(connection, group)
    main = PriceSource.FRANKFURTER if group == PriceGroup.CURRENCIES else PriceSource.GOLDPRICE_DEV
    backup = PriceSource.FAWAZAHMED0
    await connection.execute(
        price_fetches.insert().values(
            fetch_id=uuid.uuid4(),
            price_group=group,
            source=None if quotes is None else (backup if quotes.used_backup else main),
            used_backup=quotes is not None and quotes.used_backup,
            worked=quotes is not None,
            fetched_at=now,
            schema_version=SCHEMA_VERSION,
            updated_at=now,
        )
    )
    return quotes is None and was_working is not False


def failure_alert(group: PriceGroup) -> str:
    what = "currency rates" if group == PriceGroup.CURRENCIES else "gold and silver prices"
    return (
        f"Yosan couldn't fetch {what} from either source. The last prices stay, and any "
        "over 3 days old show as stale. No more alerts until a fetch works again."
    )


@dataclass(frozen=True)
class FetchRun:
    stored: int  # price rows added
    failed: list[PriceGroup]  # halves where both sources failed
    alerted: list[PriceGroup]  # halves whose failure the admin was told about now


async def fetch_prices(
    connection: AsyncConnection, client: httpx.AsyncClient, now: datetime
) -> FetchRun:
    """One fetch: both halves, stored and logged in the caller's transaction."""
    currencies = await _currency_quotes(client)
    metals = await _metal_quotes(client)
    rows = currency_prices(currencies) if currencies is not None else []
    if metals is not None:
        dollar = _fresh_dollar(currencies) if currencies else await _stored_dollar(connection)
        metal_rows = metal_prices(metals, dollar)
        if not metal_rows:
            # Quoted in dollars with no dollar rate yet (a first fetch with both currency
            # sources down): nothing was stored, so the half failed, and the admin hears of it.
            metals = None
        rows += metal_rows
    await _store(connection, rows, now)
    halves = {PriceGroup.CURRENCIES: currencies, PriceGroup.METALS: metals}
    alerted = [
        group for group, quotes in halves.items() if await _log(connection, group, quotes, now)
    ]
    failed = [group for group, quotes in halves.items() if quotes is None]
    return FetchRun(len(rows), failed, alerted)


async def run_fetch_prices(
    settings: AvaSettings,
    alerts: Alerts | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FetchRun:
    """`ava fetch-prices`: one fetch on Yosan's own login, then the alerts, once it's saved.
    Tests pass a transport that fakes the sources."""
    sender = alerts or alerts_from(PipelineSettings())
    engine = make_engine(settings.require(settings.app_database_url, "AVA_APP_DATABASE_URL"))
    try:
        async with httpx.AsyncClient(transport=transport) as client, engine.begin() as connection:
            run = await fetch_prices(connection, client, datetime.now(UTC))
        if run.stored:  # new prices: every connected sheet is redrawn (design, section 3)
            async with engine.begin() as connection:
                await queue_refresh(connection, datetime.now(UTC))
    finally:
        await engine.dispose()
    for group in run.alerted:
        sender.send(failure_alert(group))
    return run
