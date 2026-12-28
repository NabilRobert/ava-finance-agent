"""The web's "Chat on WhatsApp" greeting is the one the WhatsApp service reads (bug 169).

The web can't import Python, so its i18n files hold their own copy of the greeting
(web/src/i18n/<language>/whatsapp.ts: whatsapp.chat.greeting). This keeps the copies in step
with whatsapp/newcomer_guide.py: WEB_GREETINGS, so a newcomer from the English or Japanese
page gets the guide and the agreement in their language, not Indonesian.
"""

import re
from pathlib import Path

import pytest

from bot.language import Language
from whatsapp.newcomer_guide import WEB_GREETINGS, greeting_language

WEB_I18N = Path(__file__).resolve().parents[2] / "web" / "src" / "i18n"
GREETING = re.compile(r"greeting: (?P<quote>['\"])(?P<text>.*?)(?P=quote),")


def _web_greeting(language: str) -> str:
    source = (WEB_I18N / language / "whatsapp.ts").read_text(encoding="utf-8")
    found = GREETING.findall(source)
    assert len(found) == 1, f"one whatsapp.chat.greeting in the web's {language} whatsapp.ts"
    return found[0][1]


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_the_webs_greeting_is_the_one_whatsapp_reads(language: Language) -> None:
    web = _web_greeting(language)
    assert web == WEB_GREETINGS[language]
    assert greeting_language(web) == language
