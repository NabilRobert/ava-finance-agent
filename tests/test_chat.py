"""The Ask thread (D37): what is kept, who sees it, and when it goes."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TypedDict

import httpx
from sqlalchemy import func, select

from ava.ask.answer import AskServices
from ava.ask.chat import (
    Exchange,
    Thread,
    forget_old_messages,
    keep_exchange,
)
from ava.ask.chat_read import MAX_LISTED_MESSAGES, read_thread
from ava.content.chat_tables import ChatChannel, ChatKind, chat_messages
from ava.content.tables import memberships
from ava.deletion.owners import GRACE_PERIOD, purge_due_deletions
from ava.entries.file_store import FileStore
from ava.metadata.vocabulary import OwnerKind
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.entry_json import EntryDraftJson
from tests.support.scripted_model import scripted_model, services_with

QUESTION = "berapa pengeluaran kopi bulan ini?"
ANSWER = "Belum ada catatan kopi bulan ini."


class ChatMessageJson(TypedDict):
    """One exchange of the thread (ChatMessageResponse), as these tests read it. `text`,
    `answer` and `reply` come from its sealed body; each test reads the ones its kind has."""

    message_id: str
    kind: str  # question, entry or topic
    channel: str
    created_at: str
    outcome: str | None  # what became of the draft; None while nothing has
    entry_id: str | None
    text: str
    answer: str
    reply: dict[str, object]  # the draft card the entry message showed


def _answers_plainly() -> AskServices:
    return services_with(scripted_model(None, lambda _results: ANSWER))


def _owned(user_id: uuid.UUID, business_id: uuid.UUID | None, **fields: str) -> dict[str, str]:
    body = {"user_id": str(user_id), **fields}
    if business_id is not None:
        body["business_id"] = str(business_id)
    return body


async def _ask(
    client: httpx.AsyncClient,
    user_id: uuid.UUID,
    business_id: uuid.UUID | None = None,
    channel: str | None = "web",
) -> None:
    body = _owned(user_id, business_id, question=QUESTION)
    if channel is not None:
        body["channel"] = channel
    response = await client.post("/v1/questions", json=body, headers=headers())
    assert response.status_code == 200


async def _thread(
    client: httpx.AsyncClient,
    user_id: uuid.UUID,
    business_id: uuid.UUID | None = None,
    **query: str,
) -> httpx.Response:
    params = _owned(user_id, business_id, **query)
    return await client.get("/v1/chat", params=params, headers=headers())


async def _messages(
    client: httpx.AsyncClient, user_id: uuid.UUID, business_id: uuid.UUID | None = None
) -> list[ChatMessageJson]:
    response = await _thread(client, user_id, business_id)
    assert response.status_code == 200
    return response.json()["messages"]


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, key: str = ""
) -> EntryDraftJson:
    body = _owned(user_id, None, text=text, channel="telegram")
    response = await client.post("/v1/entries/drafts", json=body, headers=headers(key or None))
    return response.json()


async def test_an_answered_question_with_a_channel_is_kept_in_the_thread(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _answers_plainly()) as client:
        await _ask(client, user_id)
        messages = await _messages(client, user_id)
    assert [(m["kind"], m["channel"], m["text"], m["answer"]) for m in messages] == [
        ("question", "web", QUESTION, ANSWER)
    ]


async def test_a_question_without_a_channel_stays_one_shot_and_is_not_kept(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _answers_plainly()) as client:
        await _ask(client, user_id, channel=None)
        assert await _messages(client, user_id) == []


async def test_the_kept_text_is_sealed_in_the_database(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, _answers_plainly()) as client:
        await _ask(client, user_id)
    async with databases.owner.connect() as connection:
        stored = await connection.scalar(select(chat_messages.c.sealed_body))
    assert stored is not None
    assert b"kopi" not in stored


async def test_a_member_never_sees_another_members_business_thread(databases: Databases) -> None:
    business_id = uuid.uuid4()
    asker = await add_person(databases.app, business_id)
    other = await add_person(databases.app)
    await _join(databases, other, business_id)
    async with ava_client(databases.app, _answers_plainly()) as client:
        await _ask(client, asker, business_id)
        assert len(await _messages(client, asker, business_id)) == 1
        assert await _messages(client, other, business_id) == []
        assert await _messages(client, asker) == []  # the personal thread is apart


async def _join(databases: Databases, user_id: uuid.UUID, business_id: uuid.UUID) -> None:
    async with databases.app.begin() as connection:
        await connection.execute(
            memberships.insert().values(user_id=user_id, business_id=business_id, role="member")
        )


async def test_a_non_member_cannot_read_a_business_thread(databases: Databases) -> None:
    business_id = uuid.uuid4()
    await add_person(databases.app, business_id)
    stranger = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        response = await _thread(client, stranger, business_id)
    assert response.status_code == 403


async def test_an_entry_message_is_kept_with_its_draft_until_it_is_saved(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "kopi 25rb")
        pending = (await _messages(client, user_id))[0]
        path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
        saved = await client.post(path, json={"user_id": str(user_id)}, headers=headers())
        kept = (await _messages(client, user_id))[0]
    assert (pending["kind"], pending["outcome"], pending["reply"]["status"]) == (
        "entry",
        "pending",
        "draft",
    )
    assert (kept["outcome"], kept["entry_id"]) == ("saved", saved.json()["entry_id"])


async def test_a_turned_down_draft_is_kept_as_discarded(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, user_id, "kopi 25rb")
        await client.delete(
            f"/v1/entries/drafts/{draft['draft_id']}",
            params={"user_id": str(user_id)},
            headers=headers(),
        )
        assert (await _messages(client, user_id))[0]["outcome"] == "discarded"


async def test_a_message_that_is_not_an_entry_is_not_kept_as_one(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        assert (await _draft(client, user_id, QUESTION))["status"] == "not_an_entry"
        assert await _messages(client, user_id) == []


async def test_a_repeated_request_keeps_one_exchange(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "kopi 25rb", key="same-key")
        await _draft(client, user_id, "kopi 25rb", key="same-key")
        assert len(await _messages(client, user_id)) == 1


async def test_after_returns_only_the_newer_exchanges(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "kopi 25rb")
        first = (await _messages(client, user_id))[0]["message_id"]
        await _draft(client, user_id, "teh 10rb")
        newer = (await _thread(client, user_id, after=first)).json()["messages"]
    assert [message["reply"]["transaction_name"] for message in newer] == ["teh"]


async def test_exchanges_older_than_90_days_are_forgotten(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    now = datetime.now(UTC)
    thread = Thread(user_id, None)
    marker = Exchange(ChatKind.TOPIC, ChatChannel.WEB)
    async with databases.app.begin() as connection:
        await keep_exchange(connection, b"k" * 32, thread, marker, now - timedelta(days=91))
        await keep_exchange(connection, b"k" * 32, thread, marker, now - timedelta(days=89))
        assert await forget_old_messages(connection, now) == 1


async def test_a_deleted_persons_threads_are_gone_with_them(
    databases: Databases, tmp_path: Path
) -> None:
    business_id = uuid.uuid4()
    user_id = await add_person(databases.app, business_id)
    async with ava_client(databases.app, _answers_plainly()) as client:
        await _ask(client, user_id)
        await _ask(client, user_id, business_id)
        await client.post(
            "/v1/deletions",
            json={"owner_kind": OwnerKind.USER.value, "owner_id": str(user_id)},
            headers=headers(),
        )
    after_grace = datetime.now(UTC) + GRACE_PERIOD + timedelta(minutes=1)
    await purge_due_deletions(databases.owner, after_grace, FileStore(tmp_path))
    async with databases.owner.connect() as connection:
        left = await connection.scalar(select(func.count()).select_from(chat_messages))
    assert left == 0


async def test_after_returns_the_next_exchanges_in_order_however_many_came_in(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    thread, start = Thread(user_id, None), datetime.now(UTC)
    async with databases.app.begin() as connection:
        for minute in range(MAX_LISTED_MESSAGES + 5):
            exchange = Exchange(ChatKind.TOPIC, ChatChannel.WEB)
            await keep_exchange(
                connection, b"k" * 32, thread, exchange, start + timedelta(minutes=minute)
            )
        first = await connection.scalar(
            select(chat_messages.c.message_id).where(chat_messages.c.created_at == start)
        )
        newer = await read_thread(connection, b"k" * 32, thread, first)
    times = [message["created_at"] for message in newer]
    assert len(newer) == MAX_LISTED_MESSAGES
    assert times[0] == (start + timedelta(minutes=1)).isoformat()


async def _confirm(client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str) -> httpx.Response:
    path = f"/v1/entries/drafts/{draft_id}/confirm"
    return await client.post(path, json={"user_id": str(user_id)}, headers=headers())


async def test_a_draft_saved_already_says_so_when_saved_or_dropped_again(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = (await _draft(client, user_id, "kopi 25rb"))["draft_id"]
        await _confirm(client, user_id, draft_id)
        again = await _confirm(client, user_id, draft_id)
        params = {"user_id": str(user_id)}
        dropped = await client.delete(
            f"/v1/entries/drafts/{draft_id}", params=params, headers=headers()
        )
    saved = {"transaction_name": "kopi", "amount_minor": 25000, "currency": "IDR"}
    assert (again.status_code, again.json()["outcome"], again.json()["entry"]) == (
        404,
        "saved",
        saved,
    )
    assert (dropped.status_code, dropped.json()["outcome"]) == (404, "saved")


async def test_a_turned_down_draft_says_so_when_saved_later(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = (await _draft(client, user_id, "kopi 25rb"))["draft_id"]
        params = {"user_id": str(user_id)}
        await client.delete(f"/v1/entries/drafts/{draft_id}", params=params, headers=headers())
        late = await _confirm(client, user_id, draft_id)
    assert (late.status_code, late.json()["outcome"]) == (404, "discarded")


async def test_a_draft_the_thread_never_saw_is_simply_gone(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        unknown = await _confirm(client, user_id, str(uuid.uuid4()))
    assert unknown.json() == {
        "request_id": unknown.json()["request_id"],
        "status": "draft_not_found",
    }
