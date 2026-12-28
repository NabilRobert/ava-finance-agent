"""Signing up and leaving in the WhatsApp chat, end to end (D89): a stranger accepts the
agreement there and starts at once, the admin hears of it with Block, a phone already on an
account is sent to connect, and deleting, undoing, the summary switch and the admin's fixes
all work without the web or Telegram, and changed terms come with the next reply."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Row, select, update

from ava.agreement import CURRENT_VERSION
from ava.agreement.acceptance import record_acceptance
from ava.agreement.chat_notice import TERMS_PATH, TOLD_VERSION, notice_text
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.deletion.owners import purge_due_deletions
from ava.entries.file_store import FileStore
from ava.metadata.vocabulary import AgreementChannel
from ava.whatsapp import signup as whatsapp_signup
from bot import replies
from bot.fix_notice import fix_notice
from whatsapp.first_setup import STEP_COUNT
from whatsapp.help_lines import ID as HELP_ID
from whatsapp.lines import ID as OWN_ID
from whatsapp.setup_lines import EN as SETUP_EN
from whatsapp.setup_lines import ID as SETUP_ID
from whatsapp.sign_up_lines import EN, ID
from whatsapp.words import Word

from ..conftest import Databases
from ..support.agreement_versions import REQUIRED_BEFORE_V11, asked_before_v11
from ..support.ava_client import admin_headers, headers
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connect_directly, ready_person
from ..support.whatsapp_talk import Talk, is_agreement, talk

BOT_ID = replies.LINES["id"]
PHONE = "628123456789"
GRACE_DAYS_AND_ONE = 4  # deletion waits 3 days


async def _signed_up(chat: Talk, lid: str) -> str:
    """A stranger who said hello, was shown the agreement and accepted it: their user id."""
    await chat.say(lid, "halo")
    await chat.say(lid, "setuju")
    [user_id] = chat.newcomers.told
    return user_id


async def _person(databases: Databases, user_id: str) -> Row[*tuple[object, ...]]:
    """Their users row: every column, read by name."""
    async with databases.owner.connect() as connection:
        query = select(users).where(users.c.user_id == uuid.UUID(user_id))
        return (await connection.execute(query)).one()


async def test_a_stranger_accepts_with_setuju_and_starts_at_once(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        shown = await chat.say(lid, "halo")
        accepted = await chat.say(lid, "setuju")
        entry = await chat.say(lid, "kopi 35rb")
    assert is_agreement(shown)
    # One message: accepted, and the first setup's first question (D43).
    [accepted_and_asked] = accepted
    assert accepted_and_asked.startswith(f"{ID.accepted.format(version=CURRENT_VERSION)}\n\n")
    assert SETUP_ID.language_question.format(count=STEP_COUNT) in accepted_and_asked
    [user_id] = chat.newcomers.told  # the admin hears of it, with Block
    person = await _person(databases, user_id)
    assert (person.approval_status, person.telegram_user_id) == ("approved", None)
    assert len(entry) == 1 and "Rp35.000" in entry[0]  # a draft, as for anyone let in


async def test_ya_right_after_the_agreement_accepts_it_too(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "help")
        accepted = await chat.say(lid, "yes")
    [accepted_and_asked] = accepted
    assert accepted_and_asked.startswith(f"{EN.accepted.format(version=CURRENT_VERSION)}\n\n")
    assert SETUP_EN.language_question.format(count=STEP_COUNT) in accepted_and_asked
    assert len(chat.newcomers.told) == 1


async def test_setuju_from_a_chat_not_shown_the_agreement_keeps_nothing(
    databases: Databases,
) -> None:
    """After a restart the service has forgotten what it showed: nobody accepts a text they
    weren't shown, so it shows the agreement again."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, "setuju")
    assert is_agreement(heard)
    assert chat.newcomers.told == []
    async with databases.owner.connect() as connection:
        assert (await connection.execute(select(users))).first() is None


async def test_an_agreement_changed_since_it_was_shown_is_shown_again(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        monkeypatch.setattr(whatsapp_signup, "CURRENT_VERSION", CURRENT_VERSION + 1)
        heard = await chat.say(lid, "setuju")
    assert is_agreement(heard)
    assert chat.newcomers.told == []


async def test_a_phone_already_on_an_account_is_sent_to_connect(databases: Databases) -> None:
    someone, lid = await ready_person(databases.app), new_lid()
    await connect_directly(databases.app, someone, new_lid(), phone=PHONE)
    async with talk(databases.app) as chat:
        chat.waha.pair(lid, PHONE)
        await chat.say(lid, "halo")
        heard = await chat.say(lid, "setuju")
    assert heard == [ID.taken.format(connect="HUBUNGKAN")]
    assert chat.newcomers.told == []


async def test_a_pending_connect_code_wins_over_signing_up(databases: Databases) -> None:
    """A stranger who sent a code, then something else (and so saw the agreement), then
    "ya", connects the account they have rather than opening a second one."""
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "halo")
        heard = await chat.say(lid, "ya")
    assert heard == [OWN_ID.connected]
    assert chat.newcomers.told == []


async def test_deleting_and_undoing_work_in_the_chat(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _signed_up(chat, lid)
        [asked] = await chat.say(lid, "hapus data")
        [deleting] = await chat.say(lid, "ya")
        waiting = await chat.say(lid, "kopi 35rb")
        undone = await chat.say(lid, "urungkan")
        after = await chat.say(lid, "kopi 35rb")
    assert asked.startswith(BOT_ID.delete_question)
    assert deleting.startswith(ID.deletion_pending.split("{")[0])
    assert "*urungkan*" in deleting
    assert waiting == [ID.deleting_waits.format(undo="urungkan")]
    assert undone == [BOT_ID.undone]
    assert len(after) == 1 and "Rp35.000" in after[0]


async def test_a_message_after_the_delete_question_closes_it(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _signed_up(chat, lid)
        await chat.say(lid, "hapus data")
        await chat.say(lid, "kopi 35rb")
        saved = await chat.say(lid, "ya")  # saves the draft; deletes nothing
        undo = await chat.say(lid, "urungkan")
    assert BOT_ID.saved_heading in saved[0]
    assert undo == [BOT_ID.nothing_to_undo]


async def test_batal_after_the_delete_question_deletes_nothing(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _signed_up(chat, lid)
        await chat.say(lid, "hapus data")
        heard = await chat.say(lid, "batal")
    assert heard == [BOT_ID.delete_not_done]


async def test_a_deletion_that_runs_leaves_the_chat_a_stranger_again(
    databases: Databases, tmp_path: Path
) -> None:
    """The daily purge deletes a chat sign-up like anyone, WhatsApp included."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _signed_up(chat, lid)
        await chat.say(lid, "hapus data")
        await chat.say(lid, "ya")
        after_grace = datetime.now(UTC) + timedelta(days=GRACE_DAYS_AND_ONE)
        run = await purge_due_deletions(databases.owner, after_grace, FileStore(tmp_path))
        heard = await chat.say(lid, "halo")
    assert [str(owner.owner_id) for owner in run.deleted] == [user_id]
    assert is_agreement(heard)
    async with databases.owner.connect() as connection:
        assert (await connection.execute(select(whatsapp_accounts))).first() is None


async def test_the_summary_switches_off_and_on_in_the_chat(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _signed_up(chat, lid)
        off = await chat.say(lid, "ringkasan mati")
        is_on_after_off = (await _person(databases, user_id)).summary_enabled
        on = await chat.say(lid, "ringkasan nyala")
    assert off == [ID.summary_off.format(summary_on="ringkasan nyala")]
    assert is_on_after_off is False
    assert on == [ID.summary_on]
    assert (await _person(databases, user_id)).summary_enabled is True


async def test_help_offers_the_web_link_and_how_to_leave(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _signed_up(chat, lid)
        [help_text] = await chat.say(lid, "bantuan")
    assert HELP_ID.describe[Word.WEB] in help_text
    assert "*hapus data*" in help_text


async def _admin_fixes_an_entry(chat: Talk, user_id: str) -> None:
    body = {"user_id": user_id, "text": "kopi 25rb", "channel": "whatsapp"}
    draft = (await chat.ava.post("/v1/entries/drafts", json=body, headers=headers())).json()
    path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
    saved = (await chat.ava.post(path, json={"user_id": user_id}, headers=headers())).json()
    fix = {"admin_user_id": str(uuid.uuid4()), "request_id": draft["request_id"]}
    response = await chat.ava.patch(
        f"/v1/admin/entries/{saved['entry_id']}",
        json={**fix, "category": "Hiburan"},
        headers=admin_headers(),
    )
    assert response.status_code == 200, response.text


async def test_the_admins_fix_comes_with_the_next_reply_once(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _signed_up(chat, lid)
        await _admin_fixes_an_entry(chat, user_id)
        first = await chat.say(lid, "bantuan")
        second = await chat.say(lid, "bantuan")
    changes = {"category": {"before": "Makan", "after": "Hiburan"}}
    assert first[0] == fix_notice(BOT_ID, "kopi", changes, "IDR")
    assert len(first) == 2 and len(second) == 1  # told once, then only the help


async def test_the_changed_terms_come_after_the_other_notices_once(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked_before_v11(monkeypatch)
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _signed_up(chat, lid)
        await _admin_fixes_an_entry(chat, user_id)
        async with databases.owner.begin() as connection:  # as `ava-bot tell-terms` queues it
            await connection.execute(
                update(users)
                .where(users.c.user_id == uuid.UUID(user_id))
                .values(terms_notice_queued_version=TOLD_VERSION)
            )
            # Let in before v8: whoever accepted v8 has read it, so is owed nothing.
            await connection.execute(
                update(agreement_acceptances)
                .where(agreement_acceptances.c.user_id == uuid.UUID(user_id))
                .values(version=REQUIRED_BEFORE_V11)
            )
        fix, terms, _help = await chat.say(lid, "bantuan")
        second = await chat.say(lid, "bantuan")
    changes = {"category": {"before": "Makan", "after": "Hiburan"}}
    assert fix == fix_notice(BOT_ID, "kopi", changes, "IDR")
    web_url = terms.rsplit(" ", 1)[-1].removesuffix(TERMS_PATH)
    assert terms == notice_text("id", web_url)  # Ava's text as it is, not reformatted
    assert len(second) == 1  # told once, then only the help


async def test_a_stranger_who_connects_instead_is_not_signed_up_by_a_later_ya(
    databases: Databases,
) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")  # shown the agreement
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "ya")  # connected
        heard = await chat.say(lid, "ya")
    assert heard == [OWN_ID.nothing_open]  # a plain "ya" with no draft, not an acceptance


async def test_after_accepting_elsewhere_ya_saves_the_draft(databases: Databases) -> None:
    """Shown a newer agreement here, accepted on Telegram instead: the next "ya" is a draft's."""
    someone, lid = await ready_person(databases.app, has_accepted=False), new_lid()
    await connect_directly(databases.app, someone, lid)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")  # shown the newer agreement
        async with databases.app.begin() as connection:
            await record_acceptance(
                connection, someone, CURRENT_VERSION, AgreementChannel.BOT, datetime.now(UTC)
            )
        await chat.say(lid, "kopi 35rb")
        saved = await chat.say(lid, "ya")
    assert BOT_ID.saved_heading in saved[0]
