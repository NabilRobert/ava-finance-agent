"""The model's own kind text (bug 251): when the answer holds a whole fixed kind text, Yosan
sends that text once, with no "check the numbers" warning, and marks the done event so the
chats and the web leave the thumbs off. Only the done event carries the mark: no row, cache
copy or log line shows that the text was sent (D156). Made-up people and words."""

import json
import logging

import pytest
from sqlalchemy import select, text

from ava.ask.kind_line import KindLine, is_kind_text, kind_text, whole_kind_text_in
from ava.content.cache_tables import answer_cache
from ava.content.tables import idempotency_keys

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.gold_person import grades_of, person_with_gold
from ...support.scripted_model import scripted_model, services_with

KINDS: list[KindLine] = ["plain", "about_debt"]
LANGUAGES = ["id", "en", "ja"]
QUESTION = "semuanya terasa berat, apa yang harus aku lakukan?"
PLAIN = kind_text("plain", "id")


async def _asked(
    databases: Databases, answer: str, *, has_gold: bool = False
) -> list[dict[str, object]]:
    """Every event of one question the model answers with `answer`; with `has_gold`, the
    model looks up holdings first, as code does for a holdings question."""
    user_id = await (person_with_gold(databases) if has_gold else add_person(databases.app))
    tool_args: dict[str, object] | None = {} if has_gold else None  # None: no lookup
    model = scripted_model(tool_args, lambda _results: answer, tool="holdings_worth")
    body = {"user_id": str(user_id), "question": QUESTION}
    async with ava_client(databases.app, services_with(model)) as client:
        response = await client.post("/v1/questions", json=body, headers=headers())
    return [json.loads(line) for line in response.text.splitlines()]


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("kind", KINDS)
def test_a_whole_kind_text_is_found_in_any_language_with_words_around_it(
    kind: KindLine, language: str
) -> None:
    fixed = kind_text(kind, language)
    assert whole_kind_text_in(f"Aku dengar kamu.\n\n{fixed}\n\n{fixed}") == fixed
    assert is_kind_text(fixed)


def test_an_answer_that_shares_only_a_line_with_it_holds_none() -> None:
    first_line, *_rest = PLAIN.splitlines()
    answer = f"{first_line}\nPengeluaranmu bulan ini Rp350.000."
    assert whole_kind_text_in(answer) is None
    assert not is_kind_text(f"{PLAIN}\nPengeluaranmu bulan ini Rp350.000.")


async def test_beside_a_holdings_lookup_it_is_sent_once_with_no_warning(
    databases: Databases,
) -> None:
    events = await _asked(databases, PLAIN, has_gold=True)
    *texts, done = events
    assert [event["text"] for event in texts] == [PLAIN]  # the warning line is gone
    assert (done["answer"], done["is_grounded"], done["is_kind_text"]) == (PLAIN, True, True)


async def test_written_twice_it_is_sent_once(databases: Databases) -> None:
    done = (await _asked(databases, f"{PLAIN}\n\n{PLAIN}"))[-1]
    assert (done["answer"], done.get("is_kind_text")) == (PLAIN, True)


async def test_an_ordinary_answer_carries_no_mark(databases: Databases) -> None:
    done = (await _asked(databases, "Belum ada catatan bulan ini."))[-1]
    assert "is_kind_text" not in done


async def test_its_done_event_keeps_every_field_an_ordinary_one_has(databases: Databases) -> None:
    """A page that doesn't read the mark still finds what it always read."""
    ordinary = (await _asked(databases, "Belum ada catatan bulan ini."))[-1]
    kind = (await _asked(databases, PLAIN))[-1]
    assert set(ordinary) <= set(kind)


async def test_it_keeps_no_cache_copy_and_no_repeat(databases: Databases) -> None:
    await _asked(databases, "Belum ada catatan bulan ini.")  # an ordinary answer is kept
    await _asked(databases, PLAIN)
    async with databases.owner.connect() as connection:
        cached = (await connection.execute(select(answer_cache.c.response))).scalars().all()
        repeats = (await connection.execute(select(idempotency_keys.c.response))).scalars().all()
    assert len(cached) == 1 and PLAIN not in json.dumps(cached)
    assert len(repeats) == 1 and PLAIN not in json.dumps(repeats)


async def test_no_stored_row_shows_the_mark_or_the_text(databases: Databases) -> None:
    await _asked(databases, PLAIN, has_gold=True)
    opening = PLAIN.splitlines()[0]
    async with databases.owner.connect() as connection:
        tables = await connection.scalars(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        stored: list[str] = []
        for table in tables.all():  # names from the catalogue, never from input
            rows = await connection.scalars(text(f'SELECT t::text FROM "{table}" t'))
            stored.extend(rows.all())
    whole = "\n".join(stored)
    assert "is_kind_text" not in whole
    assert opening not in whole


async def test_no_log_line_shows_the_mark_or_the_text(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    await _asked(databases, PLAIN, has_gold=True)
    assert "is_kind_text" not in caplog.text
    assert PLAIN.splitlines()[0] not in caplog.text


async def test_its_checks_all_pass_so_no_rule_counts_a_failed_one(databases: Databases) -> None:
    done = (await _asked(databases, PLAIN, has_gold=True))[-1]
    passed = await grades_of(databases, str(done["request_id"]))
    assert passed and all(passed.values())


async def _kept(databases: Databases, answer: str) -> dict[str, object]:
    """The thread's one exchange after a web question the model answers with `answer`."""
    user_id = await add_person(databases.app)
    model = scripted_model(None, lambda _results: answer)
    body = {"user_id": str(user_id), "question": QUESTION, "channel": "web"}
    async with ava_client(databases.app, services_with(model)) as client:
        await client.post("/v1/questions", json=body, headers=headers())
        thread = await client.get("/v1/chat", params={"user_id": str(user_id)}, headers=headers())
    [kept] = thread.json()["messages"]
    return kept


async def test_the_thread_keeps_it_once_and_reads_it_as_the_kind_text(databases: Databases) -> None:
    kept = await _kept(databases, f"{PLAIN}\n\n{PLAIN}")
    assert (kept["answer"], kept["is_kind_text"]) == (PLAIN, True)


async def test_the_thread_reads_an_ordinary_answer_as_no_kind_text(databases: Databases) -> None:
    kept = await _kept(databases, "Belum ada catatan bulan ini.")
    assert kept["is_kind_text"] is False
