"""The web's quick-question chips ask what the bots' buttons and words ask (D125).

The web can't import Python, so its i18n files hold their own copy of each question
(web/src/i18n/<language>/pages.ts: ask.quickQuestions). This keeps the copies in step with
ask/quick_questions.py, so every channel asks a question code reads plainly.
"""

import re
from pathlib import Path

import pytest

from ava.ask.quick_questions import QUICK_QUESTIONS, QuickKind
from ava.parsing.typed_words import WordLanguage

WEB_I18N = Path(__file__).resolve().parents[2] / "web" / "src" / "i18n"
WEB_KEYS: dict[QuickKind, str] = {
    "this_month": "thisMonth",
    "left": "left",
    "by_category": "byCategory",
}
QUICK_BLOCK = re.compile(r"quickQuestions: \{(?P<body>[^}]*)\}")
ENTRY = re.compile(r"(?P<key>\w+): (?P<quote>['\"])(?P<text>.*?)(?P=quote),")


def _web_quick_questions(language: str) -> dict[str, str]:
    source = (WEB_I18N / language / "pages.ts").read_text(encoding="utf-8")
    block = QUICK_BLOCK.search(source)
    assert block is not None, f"no ask.quickQuestions in the web's {language} pages.ts"
    return {match["key"]: match["text"] for match in ENTRY.finditer(block["body"])}


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_the_webs_quick_questions_are_the_bots(language: WordLanguage) -> None:
    web = _web_quick_questions(language)
    for kind, key in WEB_KEYS.items():
        assert web[key] == QUICK_QUESTIONS[kind][language].question
