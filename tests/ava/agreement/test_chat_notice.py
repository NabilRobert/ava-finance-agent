"""Telling people once in chat that the agreement changed (D106, agreement/chat_notice.py).

Who is owed it: approved people with a chat who accepted the agreement they must have, never
told this version and never accepted it, and not frozen or in the deletion grace period.
The tests run as while v10 was the newest: since v11 needs acceptance, a run finds nobody.
Telegram people get it from `ava-bot tell-terms`; WhatsApp-only people are queued for their
next reply. Nobody hears it twice.
"""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.agreement import AgreementVersion, Language, told_version
from ava.agreement.acceptance import record_acceptance
from ava.agreement.chat_notice import (
    LANGUAGES,
    TOLD_VERSION,
    mark_whatsapp_notice_told,
    notice_text,
    owed_whatsapp_notice,
    queue_whatsapp,
    telegram_due,
)
from ava.content.tables import pending_deletions, users
from ava.metadata.vocabulary import AgreementChannel, ApprovalStatus, OwnerKind
from ava.settings import DEFAULT_WEB_URL

from ...conftest import Databases
from ...support.agreement_versions import REQUIRED_BEFORE_V11, asked_before_v11
from ...support.ava_client import ava_client, headers
from ...support.whatsapp_people import connect_directly, ready_person, set_status

TERMS_LINK = f"{DEFAULT_WEB_URL}/terms"


@pytest.fixture(autouse=True)
def _v10_is_the_newest(monkeypatch: pytest.MonkeyPatch) -> None:
    asked_before_v11(monkeypatch)


async def _owed_person(
    engine: AsyncEngine, telegram_user_id: int | None, language: str | None = "id"
) -> uuid.UUID:
    """Let in before the version told: accepted the version they must have, not the newest."""
    user_id = await ready_person(
        engine, telegram_user_id=telegram_user_id, language=language, has_accepted=False
    )
    async with engine.begin() as connection:
        await record_acceptance(
            connection, user_id, REQUIRED_BEFORE_V11, AgreementChannel.BOT, datetime.now(UTC)
        )
    return user_id


async def _whatsapp_only(engine: AsyncEngine, language: str | None = "id") -> uuid.UUID:
    user_id = await _owed_person(engine, telegram_user_id=None, language=language)
    await connect_directly(engine, user_id, f"62812{uuid.uuid4().int % 10**7:07d}@c.us")
    return user_id


async def _change(engine: AsyncEngine, user_id: uuid.UUID, values: dict[str, object]) -> None:
    async with engine.begin() as connection:
        await connection.execute(update(users).where(users.c.user_id == user_id).values(values))


@pytest.fixture
async def client(databases: Databases) -> AsyncGenerator[httpx.AsyncClient]:
    async with ava_client(databases.app) as ava:
        yield ava


async def _due_page(client: httpx.AsyncClient) -> httpx.Response:
    """The first page, asked for inside a run, as `ava-bot tell-terms` does."""
    started = await client.post("/v1/terms-notice/runs", headers=headers())
    run_id = started.json()["run_id"]
    answer = await client.get("/v1/terms-notice/due", params={"run_id": run_id}, headers=headers())
    await client.delete(f"/v1/terms-notice/runs/{run_id}", headers=headers())
    return answer


async def _due_ids(client: httpx.AsyncClient) -> set[str]:
    answer = await _due_page(client)
    assert answer.status_code == 200
    return {person["user_id"] for person in answer.json()["people"]}


def test_the_version_told_is_the_newest_that_needs_no_acceptance() -> None:
    versions = (AgreementVersion(1, True), AgreementVersion(2, False), AgreementVersion(3, True))
    assert told_version(versions) == 2  # 3 is asked, not told
    assert TOLD_VERSION == 10


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_language_names_the_changes_and_links_the_terms(language: Language) -> None:
    text = notice_text(language, DEFAULT_WEB_URL + "/")  # a trailing / makes no //
    assert text.endswith(TERMS_LINK)
    assert "{" not in text  # every slot filled
    bullet = "・" if language == "ja" else "•"  # ja also uses ・ inside a line
    changes = [line for line in text.splitlines() if line.startswith(bullet)]
    # v8's four, never sent (D106), v9's backups and the assets notice (D121), then v10's
    # asset drafts and kept guesses (D126): someone never told v9 hears it all here
    assert len(changes) == 8


# The words of the bullet v9 adds (D121): backups may keep a copy for up to 7 days.
BACKUP_BULLET: dict[Language, str] = {
    "id": "cadangan terenkripsi mungkin masih menyimpan salinannya paling lama 7 hari",
    "en": "encrypted backups may keep a copy for up to 7 days",
    "ja": "暗号化されたバックアップに最長7日間、写しが残ることがあります",
}


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_language_tells_of_the_backup_correction(language: Language) -> None:
    assert BACKUP_BULLET[language] in notice_text(language, DEFAULT_WEB_URL)


# Someone on assets who only uses Telegram never sees What's new, so the chat says it too.
ADMIN_PAGE_BULLET: dict[Language, str] = {
    "id": "pertanyaan dan jawabannya tampil di halaman admin",
    "en": "the question and its answer show on the admin page",
    "ja": "その質問と回答は管理画面に表示されます",
}


# v10's two bullets (D126): asset drafts now go after 7 days, older ones got 7 more from the
# update's day (past tense, since the notice may arrive days later), and kept guesses are kept.
V10_BULLETS: dict[Language, tuple[str, ...]] = {
    "id": (
        "Draf aset yang tidak kamu simpan atau batalkan sekarang dihapus setelah 7 hari.",
        "diberi 7 hari lagi sejak hari itu",
        "yang dipelajari Yosan dari namanya disimpan",
    ),
    "en": (
        "Asset drafts you don't save or drop are now deleted after 7 days.",
        "were given 7 more days from that day",
        "what Yosan learns from its name is kept",
    ),
    "ja": (
        "保存も取り消しもしなかった資産の下書きは、7日後に削除されるようになりました。",
        "その日から7日間の猶予を設けました",
        "その名前からYosanが学んだことを",
    ),
}


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_language_tells_of_asset_drafts_and_kept_guesses(language: Language) -> None:
    text = notice_text(language, DEFAULT_WEB_URL)
    assert [bullet for bullet in V10_BULLETS[language] if bullet not in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_language_tells_that_asset_questions_show_on_the_admin_page(
    language: Language,
) -> None:
    assert ADMIN_PAGE_BULLET[language] in notice_text(language, DEFAULT_WEB_URL)


@pytest.mark.usefixtures("japanese_on")
async def test_a_telegram_person_let_in_before_v10_is_owed_it_in_their_words(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    user_id = await _owed_person(databases.app, telegram_user_id=4242, language="ja")
    answer = await _due_page(client)
    [person] = answer.json()["people"]
    assert person["user_id"] == str(user_id)
    assert person["telegram_user_id"] == 4242
    assert person["language"] == "ja"
    assert person["text"] == notice_text("ja", DEFAULT_WEB_URL)


async def test_a_language_yosan_lacks_falls_back_to_english(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    await _owed_person(databases.app, telegram_user_id=4242, language=None)
    answer = await _due_page(client)
    assert answer.json()["people"][0]["language"] == "en"


async def test_once_told_nobody_is_owed_it_again(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    user_id = await _owed_person(databases.app, telegram_user_id=4242)
    told = await client.post(f"/v1/people/{user_id}/terms-notice/told", headers=headers())
    assert told.json() == {"status": "told"}
    assert await _due_ids(client) == set()


async def test_marking_an_unknown_person_answers_404(client: httpx.AsyncClient) -> None:
    told = await client.post(f"/v1/people/{uuid.uuid4()}/terms-notice/told", headers=headers())
    assert told.status_code == 404


async def test_whoever_accepted_v10_has_read_it(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    await ready_person(databases.app, telegram_user_id=4242)  # accepted the newest
    assert await _due_ids(client) == set()


async def test_someone_who_accepted_v9_is_owed_v10s_notice(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    user_id = await _owed_person(databases.app, telegram_user_id=4242)
    async with databases.app.begin() as connection:
        await record_acceptance(connection, user_id, 9, AgreementChannel.WEB, datetime.now(UTC))
    assert await _due_ids(client) == {str(user_id)}


async def test_someone_told_v9_is_owed_v10s_notice(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    user_id = await _owed_person(databases.app, telegram_user_id=4242)
    await _change(databases.owner, user_id, {"terms_told_version": 9})
    assert await _due_ids(client) == {str(user_id)}


async def test_someone_owing_the_agreement_reads_it_there_instead(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    await ready_person(databases.app, telegram_user_id=4242, has_accepted=False)
    assert await _due_ids(client) == set()


# Blocking a person starts their deletion (D91), which the grace-period test covers.
@pytest.mark.parametrize("status", [ApprovalStatus.PENDING, ApprovalStatus.DECLINED])
async def test_nobody_but_the_approved_is_owed_it(
    databases: Databases, client: httpx.AsyncClient, status: ApprovalStatus
) -> None:
    user_id = await _owed_person(databases.app, telegram_user_id=4242)
    await set_status(databases.owner, user_id, status)
    assert await _due_ids(client) == set()


async def test_a_frozen_person_is_left_out(databases: Databases, client: httpx.AsyncClient) -> None:
    user_id = await _owed_person(databases.app, telegram_user_id=4242)
    await _change(databases.owner, user_id, {"frozen_at": datetime.now(UTC)})
    assert await _due_ids(client) == set()


async def test_someone_waiting_to_be_deleted_is_left_out(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    user_id = await _owed_person(databases.app, telegram_user_id=4242)
    now = datetime.now(UTC)
    async with databases.owner.begin() as connection:
        await connection.execute(
            pending_deletions.insert().values(
                owner_kind=OwnerKind.USER,
                owner_id=user_id,
                requested_at=now,
                delete_after=now + timedelta(days=7),
            )
        )
    assert await _due_ids(client) == set()


@pytest.mark.usefixtures("japanese_on")
async def test_the_counts_split_the_chats_by_language(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    await _owed_person(databases.app, telegram_user_id=4242, language="id")
    await _owed_person(databases.app, telegram_user_id=4343, language="en")
    await _whatsapp_only(databases.app, language="ja")
    answer = await client.get("/v1/terms-notice/counts", headers=headers())
    assert answer.json() == {
        "version": TOLD_VERSION,
        "telegram": {"id": 1, "en": 1, "ja": 0},
        "whatsapp": {"id": 0, "en": 0, "ja": 1},
    }


async def test_a_whatsapp_only_person_is_queued_once_and_not_on_the_telegram_list(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    await _whatsapp_only(databases.app)
    first = await client.post("/v1/terms-notice/whatsapp-queue", headers=headers())
    again = await client.post("/v1/terms-notice/whatsapp-queue", headers=headers())
    assert first.json() == {"queued": 1}
    assert again.json() == {"queued": 0}
    assert await _due_ids(client) == set()


async def test_someone_with_both_chats_hears_on_telegram_only(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    user_id = await _owed_person(databases.app, telegram_user_id=4242)
    await connect_directly(databases.app, user_id, "6281200000009@c.us")
    queued = await client.post("/v1/terms-notice/whatsapp-queue", headers=headers())
    assert queued.json() == {"queued": 0}
    assert await _due_ids(client) == {str(user_id)}


async def test_the_queued_notice_is_told_once_it_was_sent(databases: Databases) -> None:
    user_id = await _whatsapp_only(databases.app, language="en")
    async with databases.app.begin() as connection:
        await queue_whatsapp(connection)
        first = await owed_whatsapp_notice(connection, user_id, DEFAULT_WEB_URL)
        unsent = await owed_whatsapp_notice(connection, user_id, DEFAULT_WEB_URL)
        assert first is not None
        await mark_whatsapp_notice_told(connection, user_id, first.version)
        sent = await owed_whatsapp_notice(connection, user_id, DEFAULT_WEB_URL)
        told = await connection.scalar(
            select(users.c.terms_told_version).where(users.c.user_id == user_id)
        )
    assert first == unsent  # reading alone marks nothing (bug 139)
    assert (first.text, sent, told) == (notice_text("en", DEFAULT_WEB_URL), None, TOLD_VERSION)


async def test_a_queued_notice_waits_while_they_are_frozen(databases: Databases) -> None:
    user_id = await _whatsapp_only(databases.app)
    async with databases.app.begin() as connection:
        await queue_whatsapp(connection)
    await _change(databases.owner, user_id, {"frozen_at": datetime.now(UTC)})
    async with databases.app.begin() as connection:
        assert await owed_whatsapp_notice(connection, user_id, DEFAULT_WEB_URL) is None
    await _change(databases.owner, user_id, {"frozen_at": None})
    async with databases.app.begin() as connection:
        assert await owed_whatsapp_notice(connection, user_id, DEFAULT_WEB_URL) is not None


async def test_nothing_waits_for_someone_never_queued(databases: Databases) -> None:
    user_id = await _whatsapp_only(databases.app)
    async with databases.app.begin() as connection:
        assert await owed_whatsapp_notice(connection, user_id, DEFAULT_WEB_URL) is None


async def test_told_on_telegram_drops_a_notice_queued_for_whatsapp(
    databases: Databases, client: httpx.AsyncClient
) -> None:
    """Queued as WhatsApp-only, then Telegram connected and the run told them there."""
    user_id = await _whatsapp_only(databases.app)
    await client.post("/v1/terms-notice/whatsapp-queue", headers=headers())
    await _change(databases.owner, user_id, {"telegram_user_id": 4242})
    await client.post(f"/v1/people/{user_id}/terms-notice/told", headers=headers())
    async with databases.app.begin() as connection:
        assert await owed_whatsapp_notice(connection, user_id, DEFAULT_WEB_URL) is None


async def test_a_page_after_a_user_id_starts_past_it(databases: Databases) -> None:
    # Bug 119: a run pages on past people Telegram said to try later, who stay owed.
    owed = sorted([await _owed_person(databases.app, 900 + chat) for chat in range(5)])
    async with databases.app.connect() as connection:
        first = await telegram_due(connection, None, limit=2)
        second = await telegram_due(connection, first[-1].user_id, limit=2)
        last = await telegram_due(connection, owed[-1], limit=2)
    assert [each.user_id for each in first] == owed[:2]
    assert [each.user_id for each in second] == owed[2:4]
    assert last == []
