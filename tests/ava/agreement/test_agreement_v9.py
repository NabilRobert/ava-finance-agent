"""Agreement v9 (D121, bug 137): one sentence corrected. v1 to v8 said a deletion makes the
copies in backups unreadable; a backup keeps them, key included, until it expires. Only new
people accept v9; nobody already in is asked again, and `tell-terms` tells them once."""

import difflib
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION, REQUIRED_VERSION, TEXTS_DIR, Language
from ava.agreement.acceptance import record_acceptance
from ava.content.agreement_tables import agreement_acceptances
from ava.metadata.vocabulary import AgreementChannel
from bot.tell_terms import counts_lines
from whatsapp.sign_up_lines import ID

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.whatsapp_fixtures import new_lid
from ...support.whatsapp_people import TELEGRAM_ID, ready_person
from ...support.whatsapp_talk import talk

PUBLISHED = 9
REQUIRED_SINCE_V5 = 5  # v6 to v9 each asked nobody already in to accept again
LANGUAGES: list[Language] = ["id", "en", "ja"]
# v8's false claim, in each language: the destroyed key makes the backups' copies unreadable.
FALSE_CLAIM: dict[Language, tuple[str, ...]] = {
    "id": ("kunci enkripsi Anda dimusnahkan", "salinan di cadangan tidak bisa dibaca"),
    "en": ("encryption key is destroyed", "copies in backups can't be read"),
    "ja": ("暗号化の鍵も破棄", "バックアップに残った写しは読めなくなります"),
}
# What v9 says instead: only the operator can open a backup, and a restore deletes again.
CORRECTION: dict[Language, tuple[str, ...]] = {
    "id": ("hanya pengelola yang bisa membukanya", "data Anda dihapus lagi"),
    "en": ("only the operator can open them", "your data is deleted again"),
    "ja": ("開けるのは運営者だけ", "あなたのデータはもう一度削除されます"),
}
# The only v8 lines v9 may change (1-based): the version line, then the backup sentence.
CHANGED_V8_LINES: dict[Language, list[int]] = {
    "id": [3, 209, 210, 211],
    "en": [3, 197, 198, 199],
    "ja": [3, 90],
}


def _text(version: int, language: Language) -> str:
    return (TEXTS_DIR / f"v{version}.{language}.md").read_text()


def _flat(text: str) -> str:
    return " ".join(text.split())  # a phrase may wrap across lines


def test_the_published_version_is_9_and_asks_nobody_again() -> None:
    assert (CURRENT_VERSION, REQUIRED_VERSION) == (PUBLISHED, REQUIRED_SINCE_V5)


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_drops_the_claim_that_backups_cannot_be_read(language: Language) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [phrase for phrase in FALSE_CLAIM[language] if phrase in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_says_who_can_open_a_backup_and_that_a_restore_deletes_again(
    language: Language,
) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [phrase for phrase in CORRECTION[language] if phrase not in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_changes_only_the_version_line_and_the_backup_sentence(language: Language) -> None:
    v8_lines = _text(8, language).splitlines()
    v9_lines = _text(PUBLISHED, language).splitlines()
    matcher = difflib.SequenceMatcher(a=v8_lines, b=v9_lines, autojunk=False)
    changed: list[int] = []
    for tag, v8_start, v8_end, _v9_start, _v9_end in matcher.get_opcodes():
        if tag != "equal":
            changed.extend(range(v8_start + 1, v8_end + 1))
    assert changed == CHANGED_V8_LINES[language]


@pytest.mark.parametrize("version", range(REQUIRED_SINCE_V5, PUBLISHED))
async def test_someone_on_v5_to_v8_is_not_asked_again(databases: Databases, version: int) -> None:
    """Telegram and the web both ask this route whether the agreement is owed."""
    user_id = await ready_person(databases.app, has_accepted=False)
    async with databases.app.begin() as connection:
        before = datetime.now(UTC) - timedelta(days=1)
        await record_acceptance(connection, user_id, version, AgreementChannel.BOT, before)
    async with ava_client(databases.app) as client:
        found = await client.get(f"/v1/people/telegram/{TELEGRAM_ID}", headers=headers())
    assert found.json()["needs_agreement"] is False


async def test_a_newcomer_on_telegram_or_the_web_is_shown_v9_and_must_accept_it(
    databases: Databases,
) -> None:
    """The bot and the web both show /v1/agreement's version and send it back on Accept."""
    person = {"telegram_user_id": 616161, "display_name": "New Person", "username": "new_person"}
    async with ava_client(databases.app) as client:
        shown = (await client.get("/v1/agreement", headers=headers())).json()
        on_v8 = await client.post(
            "/v1/people/telegram", json={**person, "accepted_version": 8}, headers=headers()
        )
        on_v9 = await client.post(
            "/v1/people/telegram",
            json={**person, "accepted_version": PUBLISHED, "channel": "web"},
            headers=headers(),
        )
    assert (shown["version"], shown["text"].count("Versi 9,")) == (PUBLISHED, 1)
    assert (on_v8.status_code, on_v9.json()["needs_agreement"]) == (409, False)


async def test_a_whatsapp_starter_is_shown_v9_and_accepts_it(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        [summary] = await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
    async with databases.owner.connect() as connection:
        accepted = await connection.scalar(select(agreement_acceptances.c.version))
    assert f"versi {PUBLISHED}" in summary and ID.whatsapp_terms in summary
    assert accepted == PUBLISHED


async def test_the_tell_terms_dry_run_counts_who_is_owed_v9(databases: Databases) -> None:
    """`ava-bot tell-terms --dry-run` prints `counts_lines` of this route and sends nothing."""
    user_id = await ready_person(databases.app, has_accepted=False)
    async with databases.app.begin() as connection:
        await record_acceptance(connection, user_id, 8, AgreementChannel.BOT, datetime.now(UTC))
    async with ava_client(databases.app) as client:
        counts = (await client.get("/v1/terms-notice/counts", headers=headers())).json()
    assert counts_lines(counts) == [
        "agreement v9, owed the notice:",
        "telegram: id 1, en 0, ja 0",
        "whatsapp (with their next reply): id 0, en 0, ja 0",
    ]
