"""Yosan answers in English, Indonesian and Japanese only (D41).

The lists below are the test set the threshold in ava/languages.py was picked on: the
everyday ways people ask, short, slangy and mixed, must all pass, and clear questions in
other languages must not. A real person refused by mistake is the worse error, so the
supported list is the longer one.
"""

import json
import uuid

import httpx
import pytest
from pydantic_ai.messages import ToolReturnPart
from sqlalchemy import func, select

from ava.ask.answer import AskServices
from ava.content.cache_tables import answer_cache
from ava.languages import is_answer_language, letters_in
from ava.metadata.tables import requests

from ..conftest import Databases
from ..support.ava_client import add_person, ava_client, headers
from ..support.scripted_model import scripted_model, services_with

SUPPORTED = (
    # Short, numeric or mixed: too little to judge, so always let in.
    "berapa?",
    "kopi 35rb",
    "ramen 1200円",
    "makasih ya",
    "Halo Yosan",
    "hemat dong",
    "terus?",
    "食費合計",
    "500",
    "?",
    # Indonesian, formal and informal, with abbreviations and Javanese words mixed in.
    "berapa total jajan minggu ini",
    "pengeluaran terbesar bulan lalu apa ya",
    "gw abis brp buat makan bulan ini",
    "tolong rekap pengeluaran november dong",
    "brp total grab sm gojek",
    "berapa pengeluaranku sasi iki",
    "duitku entek nang endi wae",
    "apa itu Yosan",
    "siapa yang buat kamu",
    "gimana cara kerja yosan",
    "rata2 makan siang berapa",
    "kpn terakhir beli bensin",
    "berapa total belanja di indomaret dan alfamart",
    "bisakah kamu menghitung rata-rata pengeluaran harian saya",
    "lagi bokek nih, ada saran hemat?",
    "ngabisin berapa buat skincare",
    "berapa total di Boulangerie Pâtisserie minggu lalu",
    # English, and English mixed with Indonesian or Japanese words.
    "how much did I spend on food last week",
    "what's my biggest expense",
    "who made you",
    "total spending bulan ini berapa",
    "income vs spending this month",
    "total konbini this month",
    "which day did I spend the most",
    "what about last month?",
    # Japanese, with and without kana.
    "今月の食費は？",
    "先週いくら使った",
    "コンビニでいくら使った？",
    "今月コーヒーにいくら使いましたか",
    "ランチの平均はいくらですか",
)
UNSUPPORTED = (
    "Wie viel habe ich diesen Monat für Kaffee ausgegeben?",
    "Combien ai-je dépensé pour le café ce mois-ci ?",
    "¿Cuánto gasté en comida la semana pasada?",
    "Quanto gastei com transporte este mês?",
    "这个月我在咖啡上花了多少钱？",
    "이번 달에 커피에 얼마를 썼어요?",
    "Сколько я потратил на еду в этом месяце?",
    "كم أنفقت على الطعام هذا الشهر؟",
    "เดือนนี้ฉันใช้เงินไปกับอาหารเท่าไหร่",
    "Tháng này tôi đã tiêu bao nhiêu tiền cho cà phê?",
    "Hoeveel heb ik deze maand aan boodschappen uitgegeven?",
    "Bu ay kahveye ne kadar harcadım?",
    "Magkano ang nagastos ko sa pagkain ngayong buwan?",
)
GERMAN = UNSUPPORTED[0]
# A slip or two in a question's words made lingua read it as another language (bug 214): Yosan's
# own everyday words still tell its language (ava/language_words/).
WITH_SLIPS = (
    "top 3 epxenses this month",
    "brp kpoi bulan ini",
    "how mcuh did i spedn",
    "brp lsitrik bln lalu",
)


@pytest.mark.parametrize("question", SUPPORTED)
def test_everyday_questions_in_the_three_languages_are_answered(question: str) -> None:
    assert is_answer_language(question)


@pytest.mark.parametrize("question", UNSUPPORTED)
def test_a_question_clearly_in_another_language_is_not(question: str) -> None:
    assert not is_answer_language(question)


@pytest.mark.parametrize("question", WITH_SLIPS)
def test_a_question_with_slips_in_its_words_is_still_answered(question: str) -> None:
    assert is_answer_language(question)


def test_words_with_digits_are_not_counted_as_letters() -> None:
    assert letters_in("kopi 35rb 2026") == 4


def _no_model() -> AskServices:
    def never(_results: list[ToolReturnPart]) -> str:
        raise AssertionError("the model was called for a question in another language")

    return services_with(scripted_model(None, never))


async def _ask_in_german(databases: Databases, user_id: uuid.UUID) -> httpx.Response:
    async with ava_client(databases.app, _no_model()) as client:
        body = {"user_id": str(user_id), "question": GERMAN}
        return await client.post("/v1/questions", json=body, headers=headers())


async def test_a_question_in_another_language_is_refused_without_the_model(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    response = await _ask_in_german(databases, me)
    assert (response.status_code, json.loads(response.text)["reason"]) == (
        422,
        "unsupported_language",
    )


async def test_the_refusal_is_recorded_and_nothing_is_cached(databases: Databases) -> None:
    me = await add_person(databases.app)
    await _ask_in_german(databases, me)
    async with databases.owner.connect() as connection:
        reasons = (await connection.scalars(select(requests.c.refusal_reason))).all()
        kept = await connection.scalar(select(func.count()).select_from(answer_cache))
    assert (list(reasons), kept) == (["unsupported_language"], 0)
