"""The free, keyless price sources (D53), each read into exact decimals.

- Frankfurter (MIT): the ECB's daily rates. It has no riyal (SAR).
- fawazahmed0's exchange-api (CC0): every listed currency, gold and silver; the backup.
- goldprice.dev: gold and silver spot in USD per troy ounce, 15 minutes behind; its
  visible link goes wherever its prices show.

Rates come back as units of a currency per one US dollar, metals as US dollars per troy
ounce. JSON numbers are parsed as Decimal, never float (AS10). A request names only
currencies and metals, never anything about a person (AS9). Any failure (no answer, a bad
status, a missing field) is a SourceError; src/ava/holdings/price_fetch.py then tries the backup.
"""

import json
from decimal import Decimal
from typing import cast

import httpx

from ava.holdings.asset_units import GOLD, METALS, SILVER

FRANKFURTER_URL = "https://api.frankfurter.dev/v1/latest"
FAWAZAHMED0_URL = (
    "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.json"
)
GOLDPRICE_URL = "https://api.goldprice.dev/v1/prices"
TIMEOUT_SECONDS = 20
GOLDPRICE_SYMBOLS = {GOLD: "XAU-USD-SPOT", SILVER: "XAG-USD-SPOT"}


class SourceError(Exception):
    pass


async def _json(
    client: httpx.AsyncClient, url: str, params: dict[str, str] | None = None
) -> object:
    try:
        response = await client.get(url, params=params, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        return json.loads(response.text, parse_float=Decimal, parse_int=Decimal)
    except (httpx.HTTPError, ValueError) as error:
        raise SourceError(f"{url}: {error}") from error


def _table(value: object, what: str) -> dict[str, object]:
    """A JSON object, or a SourceError naming what was missing."""
    if not isinstance(value, dict):
        raise SourceError(f"{what} is missing")
    return cast(dict[str, object], value)


# The biggest quote believed: real ones are near 16,000 (rupiah per dollar) and 4,000
# (dollars per ounce of gold), or their inverses. Past it, the prices worked out from it no
# longer fit the price column (Numeric(30, 12), 18 whole digits), and the fetch would fail,
# taking the good half of the quotes with it, instead of falling back to the other source.
MAX_QUOTE = Decimal(10) ** 9
MIN_QUOTE = 1 / MAX_QUOTE


def _positive(value: object, what: str) -> Decimal:
    """A believable quote: finite, and within MIN_QUOTE and MAX_QUOTE. "Infinity", "NaN"
    and "1e25" all pass as Decimals, then break every sum after them."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise SourceError(f"{what} is missing or not a number: {value!r}")
    if not MIN_QUOTE <= value <= MAX_QUOTE:
        raise SourceError(f"{what} is out of any believable range: {value!r}")
    return value


async def frankfurter_rates(client: httpx.AsyncClient, currencies: list[str]) -> dict[str, Decimal]:
    """Each currency the ECB lists, per US dollar; those it doesn't are left out."""
    wanted = [currency for currency in currencies if currency != "USD"]
    body = await _json(client, FRANKFURTER_URL, {"base": "USD", "symbols": ",".join(wanted)})
    rates = _table(_table(body, "Frankfurter's answer").get("rates"), "Frankfurter's rates")
    found = {
        code: _positive(rates[code], f"Frankfurter's {code}") for code in wanted if code in rates
    }
    return {"USD": Decimal(1), **found}


async def _fawazahmed0_usd(client: httpx.AsyncClient) -> dict[str, object]:
    body = await _json(client, FAWAZAHMED0_URL)
    return _table(_table(body, "exchange-api's answer").get("usd"), "exchange-api's usd table")


async def fawazahmed0_rates(client: httpx.AsyncClient, currencies: list[str]) -> dict[str, Decimal]:
    """Each wanted currency, per US dollar; one it lacks is left out."""
    usd = await _fawazahmed0_usd(client)
    rates = {"USD": Decimal(1)}
    for code in currencies:
        if code != "USD" and code.lower() in usd:
            rates[code] = _positive(usd[code.lower()], f"exchange-api's {code}")
    return rates


async def fawazahmed0_ounces(client: httpx.AsyncClient) -> dict[str, Decimal]:
    """Gold and silver in US dollars per troy ounce. The source gives ounces per dollar."""
    usd = await _fawazahmed0_usd(client)
    return {
        metal: 1 / _positive(usd.get(metal.lower()), f"exchange-api's {metal}") for metal in METALS
    }


def _first_quote(body: object, metal: str) -> dict[str, object]:
    symbols = _table(body, "goldprice.dev's answer").get("symbols")
    if not isinstance(symbols, list) or not symbols:
        raise SourceError(f"goldprice.dev's answer has no {metal} price")
    return _table(cast(list[object], symbols)[0], f"goldprice.dev's {metal} price")


async def goldprice_ounce(client: httpx.AsyncClient, metal: str) -> Decimal:
    """One metal's spot price, in US dollars per troy ounce. The price arrives as a string."""
    quote = _first_quote(
        await _json(client, GOLDPRICE_URL, {"symbol": GOLDPRICE_SYMBOLS[metal]}), metal
    )
    if quote.get("quote_currency") != "USD" or quote.get("unit") != "troy_ounce":
        raise SourceError(f"goldprice.dev's {metal} price isn't USD per troy ounce")
    try:
        return _positive(Decimal(str(quote.get("price"))), f"goldprice.dev's {metal}")
    except ArithmeticError as error:
        raise SourceError(f"goldprice.dev's {metal} price isn't a number") from error
