"""The assets notice, version 2 (D121, bug 142): v1 said the operator never sees an asset's
name or value, but an Ask exchange about assets shows on the admin page. v2 says so, and
names the note. Whoever switches on reads v2; whoever is on under v1 stays on, unasked."""

import difflib
from pathlib import Path

import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION, TEXTS_DIR, Language
from ava.content.asset_tables import feature_choices
from ava.notices import TEXTS_DIR as NOTICE_TEXTS_DIR
from ava.notices.assets import NOTICE_VERSION, notice_text

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY, add_person, ava_client
from ..support.holding_api import GOLD, add_holding
from ..support.holding_fixtures import switch_assets

CALLER = {"X-Caller-Key": CALLER_KEY}
LANGUAGES: list[Language] = ["id", "en", "ja"]
PUBLISHED = 2
# The two lines v2 changes in v1 (1-based): what's kept (the note) and who sees it.
CHANGED_V1_LINES = [7, 11]
# v2's admin-page sentence, in each language.
ADMIN_PAGE: dict[Language, str] = {
    "id": "tampil di halaman admin seperti obrolanmu yang lain",
    "en": "show on the admin page like the rest of your chat",
    "ja": "ほかのチャットと同じように管理画面に表示されます",
}
# The claim bug 142 found untrue, as v1 and the web's Assets page put it.
OPERATOR_NEVER_SEES: tuple[str, ...] = (
    "never the names, values",
    "Only you see your holdings",
    "Only you see it.",
    "tidak pernah nama, nilai atau jumlah asetmu",
    "Hanya kamu yang melihat asetmu",
    "Hanya kamu yang melihatnya",
    "名前、金額、件数は見えません",
    "見られるのはあなただけ",
)
WEB_I18N = Path(__file__).parents[2] / "web" / "src" / "i18n"


def _notice(version: int, language: Language) -> str:
    return (NOTICE_TEXTS_DIR / "assets" / f"v{version}.{language}.md").read_text(encoding="utf-8")


def _current_texts() -> list[str]:
    """What people read now: the agreement, the assets notice and the web's asset words."""
    texts: list[str] = []
    for language in LANGUAGES:
        texts.append((TEXTS_DIR / f"v{CURRENT_VERSION}.{language}.md").read_text(encoding="utf-8"))
        texts.append(notice_text(language))
        texts.append((WEB_I18N / language / "assets.ts").read_text(encoding="utf-8"))
    return texts


def test_the_current_assets_notice_is_v2() -> None:
    assert NOTICE_VERSION == PUBLISHED


@pytest.mark.parametrize("language", LANGUAGES)
def test_v2_says_an_ask_exchange_about_assets_shows_on_the_admin_page(language: Language) -> None:
    assert ADMIN_PAGE[language] in notice_text(language)


@pytest.mark.parametrize("language", LANGUAGES)
def test_v2_changes_only_what_is_kept_and_who_sees_it(language: Language) -> None:
    v1_lines = _notice(1, language).splitlines()
    v2_lines = _notice(PUBLISHED, language).splitlines()
    matcher = difflib.SequenceMatcher(a=v1_lines, b=v2_lines, autojunk=False)
    changed: list[int] = []
    for tag, v1_start, v1_end, v2_start, v2_end in matcher.get_opcodes():
        if tag != "equal":
            assert v2_end - v2_start == v1_end - v1_start  # a line for a line, none added
            changed.extend(range(v1_start + 1, v1_end + 1))
    assert changed == CHANGED_V1_LINES


def test_no_current_text_says_the_operator_never_sees_assets() -> None:
    found = [claim for text in _current_texts() for claim in OPERATOR_NEVER_SEES if claim in text]
    assert found == []


async def test_both_chats_are_shown_v2_and_switching_on_records_it(databases: Databases) -> None:
    """Telegram's /aset and the web's Assets page both show this route's notice."""
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        shown = (
            await client.get("/v1/assets/notice", params={"language": "en"}, headers=CALLER)
        ).json()
        on_v1 = await client.post(
            f"/v1/people/{user_id}/assets",
            json={"is_on": True, "notice_version": 1, "channel": "bot"},
            headers=CALLER,
        )
        on_v2 = await client.post(
            f"/v1/people/{user_id}/assets",
            json={"is_on": True, "notice_version": shown["version"], "channel": "web"},
            headers=CALLER,
        )
    async with databases.owner.connect() as connection:
        recorded = (await connection.execute(select(feature_choices.c.notice_version))).scalars()
    assert (shown["version"], on_v1.status_code, on_v2.status_code) == (PUBLISHED, 409, 200)
    assert list(recorded) == [PUBLISHED]


async def test_someone_on_v1_keeps_their_assets_without_being_asked(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await switch_assets(connection, user_id, is_on=True)  # recorded under v1
    async with ava_client(databases.app) as client:
        choice = (await client.get(f"/v1/people/{user_id}/assets", headers=CALLER)).json()
        added = await add_holding(client, user_id, GOLD)
    assert (choice["is_on"], added.status_code) == (True, 201)
