"""Agreement v10 (D126): two sentences of v9 change. Asset drafts nobody saves or drops now go
after 7 days, like entry drafts (D127), and what Yosan learns from a name saved with the
model's category is kept, like the words a person teaches (D123). Only new people accept v10;
nobody already in is asked again, and `tell-terms` tells them once."""

import difflib
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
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

PUBLISHED = 10
REQUIRED_SINCE_V5 = 5  # v6 to v10 each asked nobody already in to accept again
LANGUAGES: list[Language] = ["id", "en", "ja"]
# v9's promise that asset drafts stay, untrue once the daily purge deletes them (D127).
ASSET_DRAFTS_STAY: dict[Language, str] = {
    "id": "Draf aset disimpan sampai Anda menyimpan atau membatalkannya.",
    "en": "Asset drafts are kept until you save or drop them.",
    "ja": "資産の下書きは、保存するか取り消すまで保管されます。",
}
# What v10 says instead, and what it adds about a kept guess.
NEW_SENTENCES: dict[Language, tuple[str, ...]] = {
    "id": (
        "Draf transaksi dan draf aset yang tidak Anda simpan atau batalkan dihapus otomatis"
        " setelah 7 hari.",
        "begitu pula apa yang dipelajari Yosan dari nama transaksi saat Anda menyimpannya"
        " dengan kategori tebakan Yosan.",
    ),
    "en": (
        "Entry and asset drafts you don't save or drop are deleted automatically after 7 days.",
        "and so is what Yosan learns from an entry's name when you save it with the category"
        " Yosan guessed.",
    ),
    "ja": (
        "保存も取り消しもしなかった記録と資産の下書きは、7日後に自動で削除されます。",
        "Yosan が推測したカテゴリーのまま記録を保存したときに、記録の名前から Yosan"
        " が学んだことも保管されます。",
    ),
}
# v10's effective date in each language's version line; provisional until 1.2's release day
# is fixed (D126), and then it changes in all three and in What's new together.
EFFECTIVE_DATE: dict[Language, re.Pattern[str]] = {
    "id": re.compile(r"berlaku sejak (\d+) (\w+) (\d{4})\."),
    "en": re.compile(r"in effect from (\d+) (\w+) (\d{4})\."),
    "ja": re.compile(r"(\d{4})年(\d+)月(\d+)日から有効"),
}
MONTHS: dict[Language, tuple[str, ...]] = {
    "id": (
        "Januari",
        "Februari",
        "Maret",
        "April",
        "Mei",
        "Juni",
        "Juli",
        "Agustus",
        "September",
        "Oktober",
        "November",
        "Desember",
    ),
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
}
WHATS_NEW = Path(__file__).parents[3] / "web" / "src" / "lib" / "whatsNew.ts"
FIRST_RELEASE_ID = re.compile(r"RELEASES: Release\[\] = \[\s*\{\s*id: '(\d{4}-\d{2}-\d{2})")
EditKind = Literal["replace", "insert after"]
# The only edits v10 makes to v9: the version line and the entries item's sentences.
V9_EDITS: dict[Language, list[tuple[EditKind, int, int, int]]] = {
    "id": [("replace", 3, 3, 1), ("replace", 94, 96, 4)],
    "en": [("replace", 3, 3, 1), ("replace", 91, 94, 4)],
    "ja": [("replace", 3, 3, 1), ("replace", 51, 51, 1)],
}


def _text(version: int, language: Language) -> str:
    return (TEXTS_DIR / f"v{version}.{language}.md").read_text()


def _flat(text: str) -> str:
    return " ".join(text.split())  # a phrase may wrap across lines


def _effective_date(language: Language) -> date:
    found = EFFECTIVE_DATE[language].search(_text(PUBLISHED, language))
    assert found is not None, f"v10.{language}.md has no effective date in its version line"
    if language == "ja":
        year, month, day = (int(part) for part in found.groups())
        return date(year, month, day)
    day, month_name, year = found.groups()
    return date(int(year), MONTHS[language].index(month_name) + 1, int(day))


def test_v10s_date_is_the_same_in_every_language_and_in_whats_new() -> None:
    """The date is provisional (D126): changing it in one place only would show a reader one
    day in the terms and another in What's new."""
    release = FIRST_RELEASE_ID.search(WHATS_NEW.read_text())
    assert release is not None, "web/src/lib/whatsNew.ts: no newest release id found"
    dates = {language: _effective_date(language) for language in LANGUAGES}
    assert dates == dict.fromkeys(LANGUAGES, date.fromisoformat(release.group(1)))


def test_the_published_version_is_10_and_asks_nobody_again() -> None:
    assert (CURRENT_VERSION, REQUIRED_VERSION) == (PUBLISHED, REQUIRED_SINCE_V5)


@pytest.mark.parametrize("language", LANGUAGES)
def test_v10_no_longer_says_asset_drafts_stay(language: Language) -> None:
    assert ASSET_DRAFTS_STAY[language] not in _flat(_text(PUBLISHED, language))


@pytest.mark.parametrize("language", LANGUAGES)
def test_v10_says_drafts_go_after_7_days_and_kept_guesses_are_learned(language: Language) -> None:
    text = _flat(_text(PUBLISHED, language))
    assert [sentence for sentence in NEW_SENTENCES[language] if sentence not in text] == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_v10_makes_only_the_intended_edits_to_v9(language: Language) -> None:
    v9_lines = _text(9, language).splitlines()
    v10_lines = _text(PUBLISHED, language).splitlines()
    matcher = difflib.SequenceMatcher(a=v9_lines, b=v10_lines, autojunk=False)
    edits: list[tuple[EditKind, int, int, int]] = []
    for tag, v9_start, v9_end, v10_start, v10_end in matcher.get_opcodes():
        v10_count = v10_end - v10_start
        if tag == "insert":
            edits.append(("insert after", v9_start, v9_start, v10_count))
        elif tag != "equal":  # a deleted line is a "replace" with no v10 lines here
            edits.append(("replace", v9_start + 1, v9_end, v10_count))
    assert edits == V9_EDITS[language]


@pytest.mark.parametrize("version", range(REQUIRED_SINCE_V5, PUBLISHED))
async def test_someone_on_v5_to_v9_is_not_asked_again(databases: Databases, version: int) -> None:
    """Telegram and the web both ask this route whether the agreement is owed."""
    user_id = await ready_person(databases.app, has_accepted=False)
    async with databases.app.begin() as connection:
        before = datetime.now(UTC) - timedelta(days=1)
        await record_acceptance(connection, user_id, version, AgreementChannel.BOT, before)
    async with ava_client(databases.app) as client:
        found = await client.get(f"/v1/people/telegram/{TELEGRAM_ID}", headers=headers())
    assert found.json()["needs_agreement"] is False


async def test_a_newcomer_on_telegram_or_the_web_is_shown_v10_and_must_accept_it(
    databases: Databases,
) -> None:
    """The bot and the web both show /v1/agreement's version and send it back on Accept."""
    person = {"telegram_user_id": 616161, "display_name": "New Person", "username": "new_person"}
    async with ava_client(databases.app) as client:
        shown = (await client.get("/v1/agreement", headers=headers())).json()
        on_v9 = await client.post(
            "/v1/people/telegram", json={**person, "accepted_version": 9}, headers=headers()
        )
        on_v10 = await client.post(
            "/v1/people/telegram",
            json={**person, "accepted_version": PUBLISHED, "channel": "web"},
            headers=headers(),
        )
    assert (shown["version"], shown["text"].count("Versi 10,")) == (PUBLISHED, 1)
    assert (on_v9.status_code, on_v10.json()["needs_agreement"]) == (409, False)


async def test_a_whatsapp_starter_is_shown_v10_and_accepts_it(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        [summary] = await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
    async with databases.owner.connect() as connection:
        accepted = await connection.scalar(select(agreement_acceptances.c.version))
    assert f"versi {PUBLISHED}" in summary and ID.whatsapp_terms in summary
    assert accepted == PUBLISHED


async def test_the_tell_terms_dry_run_counts_who_is_owed_v10(databases: Databases) -> None:
    """`ava-bot tell-terms --dry-run` prints `counts_lines` of this route and sends nothing."""
    user_id = await ready_person(databases.app, has_accepted=False)
    async with databases.app.begin() as connection:
        await record_acceptance(connection, user_id, 9, AgreementChannel.BOT, datetime.now(UTC))
    async with ava_client(databases.app) as client:
        counts = (await client.get("/v1/terms-notice/counts", headers=headers())).json()
    assert counts_lines(counts) == [
        "agreement v10, owed the notice:",
        "telegram: id 1, en 0, ja 0",
        "whatsapp (with their next reply): id 0, en 0, ja 0",
    ]
