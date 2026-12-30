"""What both chats say when a plan is ending, starting or open again (D138, D160), in
Indonesian, English and Japanese.

Telegram sends it at once (bot/ending_reminders.py); WhatsApp with the next reply. Until the
deletion, each says the day the account freezes and the day it is deleted, then the way to go
on: in the chat on WhatsApp, on the web's Paket page on Telegram (D140). Never a price or the
bank details. {first_day}, {ends_on}, {grace_end}, {frozen_on} and {deleted_on} are days written
out; {account_page} and {export_button} are the web's own names (bot/plan_answer_texts, [names]).
"""

from datetime import date, timedelta
from typing import Final

from ava.plans.unpaid import GRACE_DAYS
from ava_client.plan_reminders import PlanReminderJson, ReminderKindName
from bot.language import Language
from bot.plan_chat import SignUpHere
from bot.plan_lines import PLAN_LINES, written_day
from bot.plan_texts import Channel, load_texts

# These say the plan runs, so there is nothing to go on with.
NOTHING_TO_DO: Final[frozenset[ReminderKindName]] = frozenset({"plan_started", "active_again"})
# What goes between two sentences: a space, or none in Japanese.
BETWEEN: Final[dict[Language, str]] = {"id": " ", "en": " ", "ja": ""}

# Inside the last warning: until the deletion, paying opens the account again. Telegram takes
# no payments (D140), so it says "renew", as its other reminders do.
OPEN_AGAIN: Final[dict[Language, dict[Channel, str]]] = {
    "id": {
        "whatsapp": "Bayar sebelum {deleted_on} untuk membukanya lagi.",
        "telegram": "Perpanjang sebelum {deleted_on} untuk membukanya lagi.",
    },
    "en": {
        "whatsapp": "Pay before {deleted_on} to open it again.",
        "telegram": "Renew before {deleted_on} to open it again.",
    },
    "ja": {
        "whatsapp": "{deleted_on}より前にお支払いいただくと、また使えるようになります。",
        "telegram": "{deleted_on}より前に延長すると、また使えるようになります。",
    },
}
FROZEN_ID: Final = (
    "Akunmu dibekukan karena masa pakainya habis. Akun dan semua datanya akan dihapus "
    "{deleted_on} dan tidak bisa dikembalikan. {open_again} Untuk menyimpan salinannya, "
    "buka {account_page} di web, lalu {export_button}."
)
FROZEN_EN: Final = (
    "Your account is frozen because its time ended. The account and all its data will be "
    "deleted on {deleted_on} and can't be brought back. {open_again} To keep a copy, "
    "open {account_page} on the web, then {export_button}."
)
FROZEN_JA: Final = (
    "利用期間が終わったため、アカウントは凍結されています。アカウントとすべてのデータは"
    "{deleted_on}に削除され、元に戻せません。{open_again}"
    "コピーを残すには、ウェブの{account_page}を開き、{export_button}を選んでください。"
)
ENDING_LINES: Final[dict[Language, dict[ReminderKindName, str]]] = {
    "id": {
        "ends_soon": "Masa pakai Yosan-mu berakhir {ends_on}. Kalau tidak diperpanjang, akunmu "
        "dibekukan mulai {frozen_on}, lalu akun dan semua datanya dihapus {deleted_on}.",
        "last_day": "Hari ini hari terakhir masa pakai Yosan-mu, lalu ada {grace_days} hari "
        "tambahan. Kalau tidak diperpanjang, akunmu dibekukan mulai {frozen_on}, lalu akun dan "
        "semua datanya dihapus {deleted_on}.",
        "extra_day": "Kamu sedang memakai hari tambahan, sampai {grace_end}. Kalau tidak "
        "diperpanjang, akunmu dibekukan mulai {frozen_on}, lalu akun dan semua datanya dihapus "
        "{deleted_on}.",
        "last_extra_day": "Hari ini hari tambahan terakhirmu. Kalau tidak diperpanjang, mulai "
        "{frozen_on} akunmu dibekukan: Yosan tidak mencatat atau menjawab. Akun dan semua "
        "datanya dihapus {deleted_on}.",
        "before_deletion": FROZEN_ID,
        "plan_started": "Paket Pribadimu aktif sampai {ends_on}. Terima kasih!",
        "active_again": PLAN_LINES["id"].active_again,
    },
    "en": {
        "ends_soon": "Your time with Yosan ends on {ends_on}. If it isn't renewed, your account "
        "is frozen from {frozen_on}, then the account and all its data are deleted on "
        "{deleted_on}.",
        "last_day": "Today is the last day of your time with Yosan, then there are {grace_days} "
        "extra days. If it isn't renewed, your account is frozen from {frozen_on}, then the "
        "account and all its data are deleted on {deleted_on}.",
        "extra_day": "You're using your extra days, until {grace_end}. If it isn't renewed, your "
        "account is frozen from {frozen_on}, then the account and all its data are deleted on "
        "{deleted_on}.",
        "last_extra_day": "Today is your last extra day. If it isn't renewed, your account is "
        "frozen from {frozen_on}: Yosan won't record or answer. The account and all its data are "
        "deleted on {deleted_on}.",
        "before_deletion": FROZEN_EN,
        "plan_started": "Your Pribadi plan is active until {ends_on}. Thank you!",
        "active_again": PLAN_LINES["en"].active_again,
    },
    "ja": {
        "ends_soon": "Yosan の利用期間は{ends_on}に終わります。延長しない場合、アカウントは"
        "{frozen_on}から凍結され、{deleted_on}にすべてのデータとともに削除されます。",
        "last_day": "今日は Yosan の利用期間の最終日で、その後に追加の{grace_days}日があります。"
        "延長しない場合、アカウントは{frozen_on}から凍結され、{deleted_on}にすべてのデータとともに"
        "削除されます。",
        "extra_day": "追加の日を利用中です（{grace_end}まで）。延長しない場合、アカウントは"
        "{frozen_on}から凍結され、{deleted_on}にすべてのデータとともに削除されます。",
        "last_extra_day": "今日は追加の日の最終日です。延長しない場合、{frozen_on}からアカウントが"
        "凍結され、Yosan は記録も回答もしません。アカウントとすべてのデータは{deleted_on}に"
        "削除されます。",
        "before_deletion": FROZEN_JA,
        "plan_started": "Pribadi プランは{ends_on}まで有効です。ありがとうございます！",
        "active_again": PLAN_LINES["ja"].active_again,
    },
}

# "extra_day" for someone whose Telegram, number or email had its free month before, so they
# begin in the extra days (D160). Telegram takes no payments (D140), so it says "renew".
USED_FREE_MONTH: Final[dict[Language, dict[Channel, str]]] = {
    "id": {
        "whatsapp": "Bulan gratis sudah pernah dipakai dengan Telegram, nomor atau email ini, "
        "jadi kamu punya waktu sampai {grace_end} untuk membayar. Kalau tidak dibayar, akunmu "
        "dibekukan mulai {frozen_on}, lalu akun dan semua datanya dihapus {deleted_on}.",
        "telegram": "Bulan gratis sudah pernah dipakai dengan Telegram, nomor atau email ini, "
        "jadi kamu punya waktu sampai {grace_end}. Kalau tidak diperpanjang, akunmu dibekukan "
        "mulai {frozen_on}, lalu akun dan semua datanya dihapus {deleted_on}.",
    },
    "en": {
        "whatsapp": "The free month was already used with this Telegram, number or email, so you "
        "have until {grace_end} to pay. If it isn't paid, your account is frozen from "
        "{frozen_on}, then the account and all its data are deleted on {deleted_on}.",
        "telegram": "The free month was already used with this Telegram, number or email, so you "
        "have until {grace_end}. If it isn't renewed, your account is frozen from {frozen_on}, "
        "then the account and all its data are deleted on {deleted_on}.",
    },
    "ja": {
        "whatsapp": "この Telegram、電話番号またはメールアドレスでは無料の一か月がすでに"
        "使われているため、お支払いの期限は{grace_end}です。お支払いがない場合、アカウントは{frozen_on}から"
        "凍結され、{deleted_on}にすべてのデータとともに削除されます。",
        "telegram": "この Telegram、電話番号またはメールアドレスでは無料の一か月がすでに"
        "使われているため、利用できるのは{grace_end}までです。延長しない場合、アカウントは{frozen_on}から"
        "凍結され、{deleted_on}にすべてのデータとともに削除されます。",
    },
}


def kept_language(language: str | None) -> Language:
    """The person's kept language as one the chats speak; English when it is none of them."""
    if language == "id" or language == "ja":
        return language
    return "en"


def ending_text(
    reminder: PlanReminderJson,
    language: Language,
    web: str,
    here: SignUpHere | None = None,
) -> str:
    """One reminder in a message: what is happening, then the way to go on: in the chat itself
    (`here`, WhatsApp's), or on the web when that is None. Days are ISO dates."""
    kind = reminder["kind"]
    is_used = reminder["is_free_month_used"] and kind == "extra_day"
    channel: Channel = "telegram" if here is None else "whatsapp"
    line = USED_FREE_MONTH[language][channel] if is_used else ENDING_LINES[language][kind]
    open_again = OPEN_AGAIN[language][channel]
    deleted_on = written_day(reminder["deleted_on"], language)
    said = line.format(
        open_again=open_again.format(deleted_on=deleted_on),
        # Only a plan start's words name it; Ava has none for a free month.
        first_day=written_day(reminder["first_day"], language),
        ends_on=written_day(reminder["ends_on"], language),
        grace_end=written_day(_day_before(reminder["frozen_on"]), language),
        frozen_on=written_day(reminder["frozen_on"], language),
        deleted_on=deleted_on,
        grace_days=GRACE_DAYS,
        **load_texts(language).names,
    )
    if kind in NOTHING_TO_DO:
        return said
    way_on = (here or PLAN_LINES[language]).to_go_on.format(web=web)
    return f"{said}{BETWEEN[language]}{way_on}"


def _day_before(iso_day: str) -> str:
    """The last extra day is the one before the first frozen day."""
    return (date.fromisoformat(iso_day) - timedelta(days=1)).isoformat()
