"""The one reply while an account is frozen (bot/frozen.py): for not paying, with its days, in
each chat's own words (D160); paused at the person's request, as before (D102)."""

import re

import httpx
import pytest

from ava.request.json_types import JsonObject
from ava_client import AvaClient
from ava_client.sheet import Sheet
from bot.answers import refusal_line
from bot.frozen import MAX_ALERT_CHARS, Frozen, InChat, read_frozen, read_frozen_response
from bot.frozen_lines import UNPAID_LINES
from bot.holding_answers import not_drafted_line, unchanged_line, unsaved_line
from bot.language import Language
from bot.layout import gone_card
from bot.own_categories import made_or_existing
from bot.own_kinds import kind_refusal_line, made_or_existing_kind
from bot.plan_texts import Channel
from bot.replies import LINES
from bot.sheet_answers import refresh_reply
from bot.sheet_lines import SHEET_LINES

from ..support.unpaid_refusal import NAMED_DAY, UNPAID_REFUSAL

UNPAID = UNPAID_REFUSAL
FROZEN = Frozen("2027-03-08", "2027-04-07", NAMED_DAY)
WHATSAPP, TELEGRAM = InChat("id", "whatsapp"), InChat("id", "telegram")


@pytest.mark.parametrize("chat", [WHATSAPP, TELEGRAM])
def test_an_unpaid_refusal_says_since_when_and_when_it_is_deleted(chat: InChat) -> None:
    frozen = read_frozen(UNPAID)
    assert frozen == FROZEN
    said = FROZEN.line(chat)
    assert "dibekukan sejak 8 Maret 2027" in said
    assert "dihapus 7 April 2027" in said


@pytest.mark.parametrize("channel", ["telegram", "whatsapp"])
@pytest.mark.parametrize(
    ("language", "without_a_day"),
    [("id", "akun dan semua datanya dihapus."), ("en", "all its data are deleted.")],
)
def test_without_a_day_to_name_it_still_says_the_account_is_deleted(
    language: Language, without_a_day: str, channel: Channel
) -> None:
    frozen = read_frozen({**UNPAID, "deleted_on": None})
    assert frozen is not None and frozen == Frozen("2027-03-08")
    assert without_a_day in frozen.line(InChat(language, channel))


def test_whatsapp_says_how_to_pay_and_how_to_download() -> None:
    said = FROZEN.line(WHATSAPP)
    assert "kirim “perpanjang”" in said
    assert "buka “Akun” dan “Ekspor data”" in said


def test_telegram_only_points_to_the_web() -> None:
    said = FROZEN.line(TELEGRAM)
    assert "/web" in said
    assert not re.search(r"Rp|bayar|perpanjang|transfer|kode", said)  # D140


@pytest.mark.parametrize("language", list(UNPAID_LINES))
@pytest.mark.parametrize("channel", ["telegram", "whatsapp"])
def test_no_placeholder_is_left_in_any_language(language: Language, channel: Channel) -> None:
    said = FROZEN.line(InChat(language, channel))
    assert "{" not in said


def test_an_account_paused_at_their_request_keeps_its_own_line() -> None:
    frozen = read_frozen({"status": "refused", "reason": "frozen"})
    assert frozen is not None
    assert frozen.line(WHATSAPP) == frozen.line(TELEGRAM) == LINES["id"].frozen


@pytest.mark.parametrize(
    "answer", [{"status": "refused", "reason": "rate_limited"}, {"status": "draft"}]
)
def test_any_other_answer_is_no_freeze(answer: JsonObject) -> None:
    assert read_frozen(answer) is None


def test_a_raw_refusal_is_read_the_same_and_an_error_page_is_none() -> None:
    assert read_frozen_response(httpx.Response(403, json=UNPAID)) == FROZEN
    assert read_frozen_response(httpx.Response(403, text="<html>")) is None
    assert read_frozen_response(httpx.Response(200, json=UNPAID)) is None


def _refusing_ava() -> AvaClient:
    transport = httpx.MockTransport(lambda _request: httpx.Response(403, json=UNPAID))
    return AvaClient(
        httpx.AsyncClient(transport=transport, base_url="http://ava"), "key", "whatsapp"
    )


def test_a_card_a_question_and_a_holding_each_say_the_same_line() -> None:
    line = FROZEN.line(WHATSAPP)
    assert gone_card(UNPAID, LINES["id"], WHATSAPP).as_kwargs()["text"] == line
    assert refusal_line(UNPAID, LINES["id"], WHATSAPP) == line
    assert not_drafted_line(UNPAID, WHATSAPP) == line
    assert unsaved_line(UNPAID, WHATSAPP) == line
    assert unchanged_line(UNPAID, WHATSAPP) == line


async def test_a_new_category_or_kind_keeps_the_days_for_the_line() -> None:
    assert await made_or_existing(_refusing_ava(), "person", "Kopi", "spending") == FROZEN
    kind = await made_or_existing_kind(_refusing_ava(), {}, "person", "Emas", "asset")
    assert kind == FROZEN
    assert kind_refusal_line(FROZEN, WHATSAPP) == FROZEN.line(WHATSAPP)


async def test_the_sheet_says_the_line_too() -> None:
    sheet, lines = Sheet(_refusing_ava()), SHEET_LINES["id"]
    assert await refresh_reply(sheet, "person", lines, WHATSAPP) == FROZEN.line(WHATSAPP)


def test_the_unpaid_line_is_too_long_for_a_telegram_alert() -> None:
    """Why bot/frozen.py: alert sends it as a message instead."""
    assert len(FROZEN.line(TELEGRAM)) > MAX_ALERT_CHARS
