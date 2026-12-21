"""The Telegram line a person gets when the admin fixed one of their saved entries (D33
addendum, agreement v4, which promises it): the entry's name, then each change.

    🛠 Admin memperbaiki catatan Anda "kopi susu":
    kategori: Makan → Hiburan
    jumlah: Rp25.000 → Rp30.000
"""

from collections.abc import Mapping

from bot.lines import Lines
from bot.replies import money

# One fixed field as Ava's FieldChangeResponse sends it (ava/api/ledger_models.py):
# {"before": "Makan", "after": "Hiburan"}. Read as a plain mapping, so the web's answer,
# WhatsApp's FieldChangeJson and a plain dict all fit; an amount is a number on both sides,
# and any other value is shown as it is.
type FieldChange = Mapping[str, object]


def fix_notice(lines: Lines, name: str, changes: Mapping[str, FieldChange], currency: str) -> str:
    labels = dict(lines.fix_fields)
    rows = [lines.fix_heading.format(name=name)]
    for field, change in changes.items():
        before, after = change["before"], change["after"]
        # An amount is always a number on both sides (entries/fixes.py: _json_ready).
        if field == "amount_minor" and isinstance(before, int) and isinstance(after, int):
            before, after = money(before, currency), money(after, currency)
        rows.append(f"{labels.get(field, field)}: {before} → {after}")
    return "\n".join(rows)
