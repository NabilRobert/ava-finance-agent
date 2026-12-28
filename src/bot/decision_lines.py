"""What a business's owner is told about a joiner (2.2), in English, Indonesian and Japanese.

The owner, not the admin, now decides who joins their business (D79). One record per
language, every field filled, so a line missing from one fails the type check. A native
Japanese reader should check the ja lines, as with D41. The admin's own notices stay in
English, like the rest of the admin's messages (bot/replies.py).
"""

from dataclasses import dataclass

from aiogram.types import User

from bot.language import language_of


@dataclass(frozen=True)
class DecisionLines:
    join_notice: str  # {name} {business}
    let_in: str  # the Approve button
    turn_down: str  # the Decline button
    let_in_done: str  # under the notice once approved
    turned_down_done: str  # under the notice once declined
    already_decided: str  # a second tap, or someone else decided first
    not_owner: str  # someone who no longer owns the business tapped
    joining_closed: str  # a business made since plans started can't let anyone in (D131)


EN = DecisionLines(
    join_notice="{name} asked to join {business}. Let them in?",
    let_in="✅ Let in",
    turn_down="❌ Decline",
    let_in_done="Let in.",
    turned_down_done="Declined.",
    already_decided="That request was already decided.",
    not_owner="Only the business's owner can decide that.",
    joining_closed="This business can't take new people yet. You can still decline.",
)

ID = DecisionLines(
    join_notice="{name} minta bergabung ke {business}. Izinkan?",
    let_in="✅ Izinkan",
    turn_down="❌ Tolak",
    let_in_done="Diizinkan.",
    turned_down_done="Ditolak.",
    already_decided="Permintaan itu sudah diputuskan.",
    not_owner="Hanya pemilik usaha yang bisa memutuskan itu.",
    joining_closed="Usaha ini belum bisa menerima anggota baru. Kamu tetap bisa menolak.",
)

JA = DecisionLines(
    join_notice="{name} さんが {business} への参加を申し込みました。承認しますか？",
    let_in="✅ 承認",
    turn_down="❌ 却下",
    let_in_done="承認しました。",
    turned_down_done="却下しました。",
    already_decided="その申し込みはすでに決定済みです。",
    not_owner="事業のオーナーだけが決められます。",
    joining_closed="この事業はまだ新しいメンバーを受け付けていません。却下はできます。",
)

DECISION_LINES = {"en": EN, "id": ID, "ja": JA}


def decision_lines_in(language: str | None) -> DecisionLines:
    """English for a language Ava didn't keep or doesn't know."""
    return DECISION_LINES.get(language or "", EN)


def decision_lines_for(who: User | None) -> DecisionLines:
    return DECISION_LINES[language_of(who)]
