"""The fixed holding kinds' names in Indonesian, English and Japanese (AS2), and which side
each is for, shared by Yosan and the bot.

The bot's 🏷️ buttons and card read `FIXED_KIND_NAMES` (src/bot/asset_lines.py). They are
the web's labels word for word (web/src/i18n/*/assets.ts, `assets.kinds`;
tests/ava/holdings/test_holding_kind_names.py holds them together). A person's own kind (D61) can't
take a fixed kind's name in any language (`TAKEN_KIND_NAMES`), so a custom "Emas" never
sits beside the real gold.
"""

from typing import Final

from ava.holdings.asset_units import is_priced
from ava.metadata.vocabulary import HoldingKind, HoldingSide

# Keyed by HoldingKind, a str, so the bot looks a kind up by its value.
FIXED_KIND_NAMES: Final[dict[str, dict[str, str]]] = {
    "en": {
        HoldingKind.CASH: "Cash",
        HoldingKind.SAVINGS: "Savings",
        HoldingKind.BONDS: "Bonds",
        HoldingKind.E_WALLET: "E-wallet",
        HoldingKind.FOREIGN_CURRENCY: "Foreign currency",
        HoldingKind.GOLD: "Gold",
        HoldingKind.SILVER: "Silver",
        HoldingKind.PROPERTY: "Property",
        HoldingKind.VEHICLE: "Vehicle",
        HoldingKind.OWED_TO_ME: "Owed to me",
        HoldingKind.LOAN: "Loans & debts",
        HoldingKind.OTHER: "Other",
    },
    "id": {
        HoldingKind.CASH: "Tunai",
        HoldingKind.SAVINGS: "Tabungan",
        HoldingKind.BONDS: "Obligasi",
        HoldingKind.E_WALLET: "Dompet digital",
        HoldingKind.FOREIGN_CURRENCY: "Valuta asing",
        HoldingKind.GOLD: "Emas",
        HoldingKind.SILVER: "Perak",
        HoldingKind.PROPERTY: "Properti",
        HoldingKind.VEHICLE: "Kendaraan",
        HoldingKind.OWED_TO_ME: "Piutang",
        HoldingKind.LOAN: "Pinjaman & utang",
        HoldingKind.OTHER: "Lainnya",
    },
    "ja": {
        HoldingKind.CASH: "現金",
        HoldingKind.SAVINGS: "預金",
        HoldingKind.BONDS: "債券",
        HoldingKind.E_WALLET: "電子マネー",
        HoldingKind.FOREIGN_CURRENCY: "外貨",
        HoldingKind.GOLD: "金",
        HoldingKind.SILVER: "銀",
        HoldingKind.PROPERTY: "不動産",
        HoldingKind.VEHICLE: "乗り物",
        HoldingKind.OWED_TO_ME: "貸したお金",
        HoldingKind.LOAN: "ローン・借入",
        HoldingKind.OTHER: "その他",
    },
}
TAKEN_KIND_NAMES: Final = frozenset(
    name.casefold()
    for name in (
        *(name for names in FIXED_KIND_NAMES.values() for name in names.values()),
        *(kind.value for kind in HoldingKind),
    )
)

# What may be owed (a loan) and what may be owned (the rest); `other` fits either, as the
# web's Add form offers them (web/src/lib/holdingKinds.ts).
OWED_KINDS: Final = (HoldingKind.LOAN, HoldingKind.OTHER)
OWNED_KINDS: Final = tuple(kind for kind in HoldingKind if kind != HoldingKind.LOAN)


def fixed_kinds_for(side: HoldingSide) -> tuple[HoldingKind, ...]:
    return OWED_KINDS if side == HoldingSide.OWED else OWNED_KINDS


def unpriced_kinds_for(side: HoldingSide) -> tuple[HoldingKind, ...]:
    """Where a deleted custom kind's holdings may go: valued by hand, like the custom kind."""
    return tuple(kind for kind in fixed_kinds_for(side) if not is_priced(kind))
