"""The line Tanya answers a plan question with (D147), in each language Yosan answers in (D41).

One line whatever the topic: the Paket page holds every answer (the plan, the prices, how
to pay, the person's payments and the refund line, D135, D146), so the line points there
rather than repeating a price that could drift from plans/catalog.py. The web names its
page as its menu shows it (web/src/i18n/*/app.ts: nav.plan); the chats name the word that
brings the plan there, `{word}` (parsing/plan_words.py: PLAN_WORDS); a call from no known
channel hears both.
"""

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class PlanPointer:
    web: str
    chats: str  # {word}: the chats' plan word in this language
    anywhere: str  # {word}, as for chats


PLAN_POINTERS: Final[dict[str, PlanPointer]] = {
    "id": PlanPointer(
        web="Semua tentang paket ada di halaman Paket: paketmu, harga tiap paket, cara bayar, "
        "dan pembayaranmu. Buka Paket dari menu.",
        chats="Kirim “{word}” di sini untuk melihat paketmu dan langkah berikutnya. Harga dan "
        "cara bayarnya ada di halaman Paket aplikasi web.",
        anywhere="Semua tentang paket ada di halaman Paket aplikasi web: paketmu, harga tiap "
        "paket, dan cara bayarnya. Di Telegram atau WhatsApp, kirim “{word}”.",
    ),
    "en": PlanPointer(
        web="Everything about plans is on the Plan page: your plan, each plan's price, how to "
        "pay, and your payments. Open Plan from the menu.",
        chats="Send “{word}” here to see your plan and what to do next. Prices and how to pay "
        "are on the web app's Plan page.",
        anywhere="Everything about plans is on the web app's Plan page: your plan, each plan's "
        "price, and how to pay. On Telegram or WhatsApp, send “{word}”.",
    ),
    "ja": PlanPointer(
        web="プランのことはすべてプランのページにあります。いまのプラン、各プランの料金、"
        "支払い方法、支払いの記録です。メニューからプランを開いてください。",
        chats="ここで「{word}」と送ると、いまのプランと次にすることを確認できます。"
        "料金と支払い方法はウェブアプリのプランのページにあります。",
        anywhere="プランのことはすべてウェブアプリのプランのページにあります。いまのプラン、"
        "各プランの料金、支払い方法です。TelegramやWhatsAppでは「{word}」と送ってください。",
    ),
}
