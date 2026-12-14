"""The fixed holding kinds' names in Indonesian, English and Japanese (AS2), and which side
each is for, shared by Yosan and the bot.

The bot's 🏷️ buttons and card read `FIXED_KIND_NAMES` (src/bot/asset_lines.py). A
person's own kind (D61) can't take a fixed kind's name in any language, the web's labels
included (web/src/i18n/*/assets.ts, `assets.kinds`): `TAKEN_KIND_NAMES` holds both, so a
custom "Emas" never sits beside the real gold.
"""

from typing import Final

from ava.asset_units import is_priced
from ava.metadata.vocabulary import HoldingKind, HoldingSide

# Keyed by HoldingKind, a str, so the bot looks a kind up by its value.
FIXED_KIND_NAMES: Final[dict[str, dict[str, str]]] = {
    "en": {
        HoldingKind.CASH: "Cash",
        HoldingKind.SAVINGS: "Savings",
        HoldingKind.E_WALLET: "E-wallet",
        HoldingKind.FOREIGN_CURRENCY: "Foreign currency",
        HoldingKind.GOLD: "Gold",
        HoldingKind.SILVER: "Silver",
        HoldingKind.PROPERTY: "Property",
        HoldingKind.VEHICLE: "Vehicle",
        HoldingKind.OWED_TO_ME: "Owed to me",
        HoldingKind.LOAN: "Loan or debt",
        HoldingKind.OTHER: "Other",
    },
    "id": {
        HoldingKind.CASH: "Uang tunai",
        HoldingKind.SAVINGS: "Tabungan",
        HoldingKind.E_WALLET: "Dompet digital",
        HoldingKind.FOREIGN_CURRENCY: "Mata uang asing",
        HoldingKind.GOLD: "Emas",
        HoldingKind.SILVER: "Perak",
        HoldingKind.PROPERTY: "Properti",
        HoldingKind.VEHICLE: "Kendaraan",
        HoldingKind.OWED_TO_ME: "Piutang",
        HoldingKind.LOAN: "Utang",
        HoldingKind.OTHER: "Lainnya",
    },
    "ja": {
        HoldingKind.CASH: "現金",
        HoldingKind.SAVINGS: "預貯金",
        HoldingKind.E_WALLET: "電子マネー",
        HoldingKind.FOREIGN_CURRENCY: "外貨",
        HoldingKind.GOLD: "金",
        HoldingKind.SILVER: "銀",
        HoldingKind.PROPERTY: "不動産",
        HoldingKind.VEHICLE: "乗り物",
        HoldingKind.OWED_TO_ME: "貸したお金",
        HoldingKind.LOAN: "借金",
        HoldingKind.OTHER: "その他",
    },
}
# The web's labels where they differ from the bot's (web/src/i18n/*/assets.ts).
WEB_ONLY_KIND_NAMES: Final = (
    "Loans & debts", "Tunai", "Valuta asing", "Pinjaman & utang", "預金", "ローン・借入",
)  # fmt: skip
TAKEN_KIND_NAMES: Final = frozenset(
    name.casefold()
    for name in (
        *(name for names in FIXED_KIND_NAMES.values() for name in names.values()),
        *WEB_ONLY_KIND_NAMES,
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
