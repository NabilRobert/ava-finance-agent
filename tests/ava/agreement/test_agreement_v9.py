"""Agreement v9 (D121, bug 137): v8 corrected. v1 to v8 said a deletion makes the copies in
backups unreadable; a backup keeps them, key included, until it expires. v9 also says how long
drafts are kept, that the deleted account's random id stays, and what assets store. Only new
people accept v9; nobody already in is asked again, and `tell-terms` tells them once."""

import difflib
from datetime import UTC, datetime, timedelta
from typing import Literal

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
# What else v9 says (D121): entry drafts go after 7 days and asset drafts stay; the assets
# item, own kinds included; and the deleted account's random id and time, kept on purpose.
NEW_PASSAGES: dict[Language, tuple[str, ...]] = {
    "id": (
        "Draf transaksi yang tidak Anda simpan atau batalkan dihapus otomatis setelah 7 hari.",
        "Draf aset disimpan sampai Anda menyimpan atau membatalkannya.",
        "**Aset, jika Anda menyalakannya:**",
        "termasuk jenis yang Anda buat sendiri",
        "Yosan tetap menyimpan ID acak akun Anda dan waktu penghapusannya",
    ),
    "en": (
        "Entry drafts you don't save or drop are deleted automatically after 7 days.",
        "Asset drafts are kept until you save or drop them.",
        "**Assets, if you switch them on:**",
        "including kinds you create yourself",
        "Yosan still keeps your account's random ID and when it was deleted",
    ),
    "ja": (
        "保存も取り消しもしなかった記録の下書きは、7日後に自動で削除されます。",
        "資産の下書きは、保存するか取り消すまで保管されます。",
        "**資産（オンにした場合）**",
        "自分で作った種類を含む",
        "アカウントのランダムな ID と削除した日時",
    ),
}
# The assets notice's claim that the operator never sees them, which bug 142 found untrue:
# an Ask exchange about assets shows on the admin page. v9 mustn't repeat it.
OPERATOR_NEVER_SEES: dict[Language, str] = {
    "id": "tidak pernah nama, nilai atau jumlah asetmu",
    "en": "never the names, values",
    "ja": "名前、金額、件数は見えません",
}
EditKind = Literal["replace", "insert after"]
# The only edits v9 makes to v8: what, from and to which of v8's 1-based lines, and how many
# lines v9 has there. The version line, the drafts sentence, the assets item after "Your
# businesses", and the deletion item's sentences.
V8_EDITS: dict[Language, list[tuple[EditKind, int, int, int]]] = {
    "id": [
        ("replace", 3, 3, 1),
        ("replace", 94, 95, 3),
        ("insert after", 107, 107, 3),
        ("replace", 209, 211, 6),
    ],
    "en": [
        ("replace", 3, 3, 1),
        ("replace", 91, 93, 4),
        ("insert after", 103, 103, 3),
        ("replace", 197, 199, 6),
    ],
    "ja": [
        ("replace", 3, 3, 1),
        ("replace", 51, 51, 1),
        ("insert after", 54, 54, 1),
        ("replace", 90, 90, 1),
    ],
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
def test_v9_says_how_long_drafts_stay_what_assets_store_and_which_id_is_kept(
    language: Language,
) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [phrase for phrase in NEW_PASSAGES[language] if phrase not in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_never_says_the_operator_cannot_see_assets(language: Language) -> None:
    assert OPERATOR_NEVER_SEES[language] not in _flat(_text(PUBLISHED, language))


@pytest.mark.parametrize("language", LANGUAGES)
def test_v9_makes_only_the_intended_edits_to_v8(language: Language) -> None:
    v8_lines = _text(8, language).splitlines()
    v9_lines = _text(PUBLISHED, language).splitlines()
    matcher = difflib.SequenceMatcher(a=v8_lines, b=v9_lines, autojunk=False)
    edits: list[tuple[EditKind, int, int, int]] = []
    for tag, v8_start, v8_end, v9_start, v9_end in matcher.get_opcodes():
        v9_count = v9_end - v9_start
        if tag == "insert":
            edits.append(("insert after", v8_start, v8_start, v9_count))
        elif tag != "equal":  # a deleted line is a "replace" with no v9 lines here
            edits.append(("replace", v8_start + 1, v8_end, v9_count))
    assert edits == V8_EDITS[language]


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
