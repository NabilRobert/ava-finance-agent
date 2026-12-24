"""Agreement v7 (D90, D91): announced without asking anyone on Telegram or the web to accept
again; and WhatsApp's clauses, still shown to someone starting on WhatsApp."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION, TEXTS_DIR, VERSIONS, AgreementVersion, Language
from ava.agreement.acceptance import record_acceptance
from ava.content.agreement_tables import agreement_acceptances
from ava.content.asset_tables import feature_choices
from ava.metadata.vocabulary import AgreementChannel
from whatsapp.sign_up_lines import ID

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.whatsapp_fixtures import new_lid
from ...support.whatsapp_people import TELEGRAM_ID, ready_person
from ...support.whatsapp_talk import talk

PUBLISHED = 7
LAST_ACCEPTED_BEFORE = 6
# Words each language's v7 must carry: WhatsApp, its delete command, the blocked list's
# fingerprints with the lost /undo, and Resend, which sends the email sign-in codes.
V7_WORDS: dict[Language, tuple[str, ...]] = {
    "id": ("WhatsApp", "HAPUS DATA", "sidik jari terkunci", "/undo tidak berlaku", "**Resend**"),
    "en": ("WhatsApp", "HAPUS DATA", "keyed fingerprint", "/undo\n  doesn't work", "**Resend**"),
    "ja": ("WhatsApp", "HAPUS DATA", "鍵付き指紋", "/undo は使えません", "**Resend**"),
}


def test_v7_asked_nobody_again() -> None:
    assert AgreementVersion(PUBLISHED, needs_acceptance=False) in VERSIONS


# v6's promise of no email at all, which email on existing accounts (D92) breaks.
NO_EMAIL_KEPT: dict[Language, str] = {
    "id": "menyimpan alamat email",
    "en": "keep your email address",
    "ja": "メールアドレスやパスワードを求めたり",
}


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_v7_no_longer_promises_no_email(language: Language) -> None:
    assert NO_EMAIL_KEPT[language] not in (TEXTS_DIR / f"v7.{language}.md").read_text()


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_v7_names_whatsapp_and_the_blocked_list(language: Language) -> None:
    text = (TEXTS_DIR / f"v{PUBLISHED}.{language}.md").read_text()
    missing = [word for word in V7_WORDS[language] if word not in text]
    assert missing == []


async def test_someone_who_accepted_v6_is_not_asked_again(databases: Databases) -> None:
    """Telegram and the web both ask this route whether the agreement is owed."""
    user_id = await ready_person(databases.app, has_accepted=False)
    async with databases.app.begin() as connection:
        before = datetime.now(UTC) - timedelta(days=1)
        await record_acceptance(
            connection, user_id, LAST_ACCEPTED_BEFORE, AgreementChannel.BOT, before
        )
    async with ava_client(databases.app) as client:
        found = await client.get(f"/v1/people/telegram/{TELEGRAM_ID}", headers=headers())
    assert found.json()["needs_agreement"] is False


async def test_a_whatsapp_starter_sees_the_current_version_with_its_clauses(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        [summary] = await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
    async with databases.owner.connect() as connection:
        accepted = await connection.scalar(select(agreement_acceptances.c.version))
        clauses = await connection.scalar(
            select(feature_choices.c.is_on).where(feature_choices.c.feature == "whatsapp")
        )
    assert f"versi {CURRENT_VERSION}" in summary and ID.whatsapp_terms in summary
    assert (accepted, clauses) == (CURRENT_VERSION, True)
