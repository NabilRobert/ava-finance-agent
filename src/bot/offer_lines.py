"""What Yosan costs, said to a newcomer before they agree (D160), in each chat.

The price and the days come from Ava's catalogue, never typed here. WhatsApp names the price;
Telegram may not (D140), so it links to the web's public About page, which shows it. Said
only once plans have a start day (PLANS_START_ON), as on the web: until then nothing is
promised. Formal "Anda", like the agreement under it.
"""

from typing import Final

from ava.plans.catalog import PLANS, PlanName
from ava.plans.unpaid import GRACE_DAYS
from ava.signin.email_words import ABOUT_PATH
from bot.language import Language
from bot.plan_texts import Channel
from bot.replies import money

ENGLISH: Final[dict[Channel, str]] = {
    "whatsapp": "The first month is free, once per person. If it has been used before, you have "
    "{days} days to pay. The price is {price} a month, and nothing renews automatically.",
    "telegram": "The first month is free, once per person. If it has been used before, you have "
    "{days} days to pay. The price is at {about}.",
}
OFFER_LINES: Final[dict[Language, dict[Channel, str]]] = {
    "id": {
        "whatsapp": "Bulan pertama gratis, satu kali untuk setiap orang. Kalau sudah pernah "
        "dipakai, Anda punya {days} hari untuk membayar. Harganya {price} sebulan, dan tidak "
        "diperpanjang otomatis.",
        "telegram": "Bulan pertama gratis, satu kali untuk setiap orang. Kalau sudah pernah "
        "dipakai, Anda punya {days} hari untuk membayar. Harganya ada di {about}.",
    },
    "en": ENGLISH,
    # Japanese is off (D154): the English words until it is offered again.
    "ja": ENGLISH,
}


def whatsapp_offer(language: Language) -> str:
    plan = PLANS[PlanName.PRIBADI]
    price = money(plan.price_minor, plan.currency)
    return OFFER_LINES[language]["whatsapp"].format(days=GRACE_DAYS, price=price)


def telegram_offer(language: Language, web_url: str) -> str:
    about = f"{web_url.rstrip('/')}{ABOUT_PATH}"
    return OFFER_LINES[language]["telegram"].format(days=GRACE_DAYS, about=about)
