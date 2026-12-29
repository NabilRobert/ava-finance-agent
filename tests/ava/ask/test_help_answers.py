"""The fixed help answers (src/ava/ask/help_answers.py, D124): every route has an answer for
each context, channel and language, each points at buttons and words that exist, and a
how-to question is answered with them and no model."""

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select, update

from ava.ask.help_answers import HELP_ANSWERS, AskContext, help_answer
from ava.content.tables import users
from ava.metadata.tables import request_routes
from ava.metadata.vocabulary import HELP_ROUTES, ChatChannel, Route
from ava.request.channel import CHANNEL_HEADER
from bot.language import Language
from whatsapp.words import WORDS, Word

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with
from .test_ask_fixed_replies import counting_model

LANGUAGES: tuple[Language, ...] = ("id", "en", "ja")
CONTEXTS: tuple[AskContext, ...] = ("personal", "business")
CHANNELS = (*ChatChannel, None)
WEB_TEXT = Path(__file__).parents[3] / "web" / "src" / "i18n"
# The web app's labels the answers quote, as web/src/i18n shows them.
WEB_LABELS = {
    "en": ("Delete my data", "Undo deletion", "View receipt", "Account", "Entries"),
    "id": ("Hapus dataku", "Batalkan penghapusan", "Lihat struk", "Akun", "Catatan"),
    "ja": ("データを削除", "削除を取り消す", "レシートを見る", "アカウント", "記録"),
}


def _whatsapp_word(word: Word, language: Language) -> str:
    return WORDS[word][language][0]


def test_every_help_route_has_an_answer_for_each_context_channel_and_language() -> None:
    assert set(HELP_ANSWERS) == HELP_ROUTES
    for route in HELP_ROUTES:
        for context in CONTEXTS:
            for channel in CHANNELS:
                for language in LANGUAGES:
                    assert help_answer(route, context, channel, language)


def test_a_route_that_is_not_help_gets_no_help_answer() -> None:
    assert help_answer(Route.AGENT, "personal", None, "en") is None


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_web_labels_quoted_are_the_web_app_s_own(language: str) -> None:
    web_text = "".join(path.read_text() for path in (WEB_TEXT / language).glob("*.ts"))
    answers = " ".join(
        help_answer(route, "personal", ChatChannel.WEB, language) or "" for route in HELP_ROUTES
    )
    for label in WEB_LABELS[language]:
        assert f"'{label}'" in web_text
        assert label in answers


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_whatsapp_answers_name_the_words_whatsapp_reads(language: Language) -> None:
    delete = help_answer(Route.HELP_DELETE, "personal", ChatChannel.WHATSAPP, language) or ""
    currency = help_answer(Route.HELP_CURRENCY, "personal", ChatChannel.WHATSAPP, language) or ""
    for word in (Word.DELETE, Word.YES, Word.UNDO):
        assert _whatsapp_word(word, language) in delete
    assert _whatsapp_word(Word.SETTINGS, language) in currency


def test_telegram_is_told_its_commands_and_no_known_channel_hears_every_way() -> None:
    telegram = help_answer(Route.HELP_DELETE, "personal", ChatChannel.TELEGRAM, "en") or ""
    anywhere = help_answer(Route.HELP_DELETE, "personal", None, "en") or ""
    assert "/delete" in telegram and "/undo" in telegram
    assert "Delete my data" not in telegram
    for way in ("Delete my data", "/delete", _whatsapp_word(Word.DELETE, "en")):
        assert way in anywhere


def test_a_business_hears_the_business_rules_not_the_personal_ones() -> None:
    currency = help_answer(Route.HELP_CURRENCY, "business", ChatChannel.WEB, "en") or ""
    receipt = help_answer(Route.HELP_RECEIPT, "business", ChatChannel.TELEGRAM, "en") or ""
    delete = help_answer(Route.HELP_DELETE, "business", ChatChannel.WEB, "en") or ""
    assert "rupiah only" in currency and "home currency" not in currency
    assert "web app" in receipt and "caption" not in receipt  # a business attaches on the web
    assert "only the business owner" in delete


def test_an_unknown_language_is_refused_rather_than_answered_in_another() -> None:
    with pytest.raises(ValueError, match="not an answer language"):
        help_answer(Route.HELP_BUDGET, "personal", None, "de")


async def _ask(
    databases: Databases,
    question: str,
    language: str,
    channel: ChatChannel,
    business_id: uuid.UUID | None = None,
) -> tuple[str, list[str], set[str]]:
    """The answer, the model's calls and the routes recorded, for a question from a person
    whose saved language is `language`, sent over `channel`, for a business when given."""
    user_id = await add_person(databases.app, business_id)
    async with databases.owner.begin() as connection:
        saved = update(users).where(users.c.user_id == user_id).values(language=language)
        await connection.execute(saved)
    calls: list[str] = []
    services = services_with(counting_model(calls))
    async with ava_client(databases.app, services) as client:
        body = {"user_id": str(user_id), "question": question}
        if business_id is not None:
            body["business_id"] = str(business_id)
        sent_headers = {**headers(str(uuid.uuid4())), CHANNEL_HEADER: channel.value}
        response = await client.post("/v1/questions", json=body, headers=sent_headers)
    assert response.status_code == 200, response.text
    events = [json.loads(line) for line in response.text.splitlines()]
    answer = "".join(event.get("text", "") for event in events if event["type"] == "text")
    async with databases.owner.connect() as connection:
        routes = set((await connection.execute(select(request_routes.c.route))).scalars())
    return answer, calls, routes


@pytest.mark.usefixtures("japanese_on")
@pytest.mark.parametrize(
    ("question", "language", "channel", "route"),
    [
        ("How do I delete my data?", "en", ChatChannel.TELEGRAM, Route.HELP_DELETE),
        ("gmn cara lampirin struk?", "id", ChatChannel.WHATSAPP, Route.HELP_RECEIPT),
        ("円はどうやって記録できますか？", "ja", ChatChannel.WEB, Route.HELP_CURRENCY),
    ],
)
async def test_a_how_to_question_gets_the_fixed_answer_with_no_model(
    databases: Databases, question: str, language: str, channel: ChatChannel, route: Route
) -> None:
    answer, calls, routes = await _ask(databases, question, language, channel)
    assert answer == help_answer(route, "personal", channel, language)
    assert calls == []
    assert routes == {route.value}  # migration 0075 lets the route be stored


async def test_a_business_question_gets_the_business_answer(databases: Databases) -> None:
    question = "Can we record expenses in dollars?"
    answer, calls, _ = await _ask(databases, question, "en", ChatChannel.WEB, uuid.uuid4())
    assert answer == help_answer(Route.HELP_CURRENCY, "business", ChatChannel.WEB, "en")
    assert calls == []
