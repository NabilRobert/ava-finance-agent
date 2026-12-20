"""The units a holding is counted in (AS4, AS5, D52): the listed currencies and two metals.

A holding's `amount_minor` is a whole number in the unit's smallest step: cents for a
currency that has them (USD 12.50 is 1250), whole rupiah and whole yen (IDR 15,000 is
15000, as everywhere else in Yosan), and milligrams of a metal (2.5 g of gold is 2500).
CURRENCY_DIGITS below says how many digits each currency has. Prices are per
one whole unit: per dollar, per gram. Everything here is exact: no float ever holds a
price or a rate (AS10).
"""

from decimal import Decimal

from ava.metadata.vocabulary import HoldingKind

# The listed currencies and their minor digits. Rupiah and yen are whole, as Yosan stores
# every other amount (D39). More are added when asked (D52).
CURRENCY_DIGITS: dict[str, int] = {
    "IDR": 0,
    "JPY": 0,
    "USD": 2,
    "SGD": 2,
    "EUR": 2,
    "AUD": 2,
    "CNY": 2,
    "MYR": 2,
    "SAR": 2,
}
HOME_CURRENCIES = ("IDR", "JPY")  # a person's home currency is one of these (D39)
# The home currencies' symbols, as the web shows them (web/src/lib/money.ts, SYMBOLS).
CURRENCY_SYMBOLS: dict[str, str] = {"IDR": "Rp", "JPY": "¥"}
GOLD, SILVER = "XAU", "XAG"
METALS = (GOLD, SILVER)
UNITS = (*CURRENCY_DIGITS, *METALS)
MILLIGRAMS_PER_GRAM = 1000
GRAMS_PER_TROY_OUNCE = Decimal("31.1034768")  # by definition, exactly

# The kinds counted in a unit and valued at the day's price (AS4); every other kind is a
# typed value in a listed currency (AS5).
PRICED_KINDS = {HoldingKind.FOREIGN_CURRENCY, HoldingKind.GOLD, HoldingKind.SILVER}


# Gold and silver are counted in grams of their metal (AS4).
METAL_OF_KIND = {HoldingKind.GOLD: GOLD, HoldingKind.SILVER: SILVER}


def is_priced(kind: HoldingKind) -> bool:
    return kind in PRICED_KINDS


def unit_fits(kind: HoldingKind, unit: str, home: str) -> bool:
    """Gold and silver in grams of their metal, foreign currency in a listed one other than
    home, and every other kind a typed value in a listed currency (AS4, AS5)."""
    metal = METAL_OF_KIND.get(kind)
    if metal is not None:
        return unit == metal
    if kind == HoldingKind.FOREIGN_CURRENCY:
        return unit in CURRENCY_DIGITS and unit != home
    return unit in CURRENCY_DIGITS


def whole_units(amount_minor: int, unit: str) -> Decimal:
    """A stored amount in whole units: 1050 cents is 10.50 dollars, 2500 mg is 2.5 grams."""
    if unit in METALS:
        return Decimal(amount_minor) / MILLIGRAMS_PER_GRAM
    return Decimal(amount_minor).scaleb(-CURRENCY_DIGITS[unit])
