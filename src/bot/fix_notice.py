"""The Telegram line a person gets when the admin fixed one of their saved entries (D33
addendum, agreement v4, which promises it): the entry's name, then each change.

    🛠 Admin memperbaiki catatan Anda "kopi susu":
    kategori: Makan → Hiburan
    jumlah: Rp25.000 → Rp30.000
"""

from typing import Any

from bot.lines import Lines
from bot.replies import money


def fix_notice(lines: Lines, name: str, changes: dict[str, Any], currency: str) -> str:
    labels = dict(lines.fix_fields)
    rows = [lines.fix_heading.format(name=name)]
    for field, change in changes.items():
        before, after = change["before"], change["after"]
        if field == "amount_minor":
            before, after = money(before, currency), money(after, currency)
        rows.append(f"{labels.get(field, field)}: {before} → {after}")
    return "\n".join(rows)
