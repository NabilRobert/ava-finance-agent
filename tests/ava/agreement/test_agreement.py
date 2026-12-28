"""People accept Ava's agreement before anything of theirs is kept (D35).

A big change to it asks them again; a correction doesn't.
"""

import re
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import Table, func, select

import ava.agreement.acceptance
import ava.agreement.registration
from ava.agreement import CURRENT_VERSION, TEXTS_DIR, AgreementVersion, required_version
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.people.approvals import TelegramPerson, register_telegram_user

from ...conftest import Databases
from ...support.ava_client import (
    OPERATOR_CONTACT,
    OPERATOR_NAME,
    add_person,
    ava_client,
    headers,
)
from ...support.scripted_model import scripted_model, services_with
from ...support.whatsapp_people import ready_person

TELEGRAM_ID = 515151
PERSON = {"telegram_user_id": TELEGRAM_ID, "display_name": "Test Person", "username": "test_person"}


async def _person(client: httpx.AsyncClient, **acceptance: object) -> httpx.Response:
    return await client.post(
        "/v1/people/telegram", json={**PERSON, **acceptance}, headers=headers()
    )


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(table)) or 0)


async def _ask_refusal(databases: Databases, user_id: str) -> str | None:
    """The refusal reason for a question, or None when the gates let it through."""
    services = services_with(scripted_model(None, lambda _results: "Hello."))
    async with ava_client(databases.app, services) as client:
        response = await client.post(
            "/v1/questions", json={"user_id": user_id, "question": "Hi?"}, headers=headers()
        )
    if not response.headers["content-type"].startswith("application/json"):
        return None
    reason: str | None = response.json().get("reason")
    return reason


async def _approved_person_from_before(databases: Databases) -> uuid.UUID:
    """Someone who joined before the agreement existed: registered and approved, no acceptance."""
    async with databases.app.begin() as connection:
        person = TelegramPerson(TELEGRAM_ID, "Test Person", "test_person")
        registration = await register_telegram_user(connection, person, datetime.now(UTC))
    return registration.user_id


async def test_a_newcomer_who_has_not_accepted_is_not_stored(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        answer = (await _person(client)).json()
    assert answer == {
        "user_id": None,
        "status": "unregistered",
        "is_new": False,
        "needs_agreement": True,
    }
    assert await _count(databases, users) == 0


async def test_accepting_registers_the_newcomer_and_records_the_version(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        answer = (await _person(client, accepted_version=CURRENT_VERSION, channel="web")).json()
    assert (answer["status"], answer["is_new"], answer["needs_agreement"]) == (
        "approved",
        True,
        False,
    )
    async with databases.owner.connect() as connection:
        row = (await connection.execute(select(agreement_acceptances))).one()
    assert (str(row.user_id), row.version, row.channel) == (
        answer["user_id"],
        CURRENT_VERSION,
        "web",
    )


async def test_accepting_a_version_other_than_the_current_one_is_refused(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ava.agreement.registration, "CURRENT_VERSION", CURRENT_VERSION + 1)
    async with ava_client(databases.app) as client:
        response = await _person(client, accepted_version=CURRENT_VERSION)
    assert response.status_code == 409
    assert await _count(databases, users) == 0


async def test_an_approved_person_who_has_not_accepted_is_refused(databases: Databases) -> None:
    user_id = await _approved_person_from_before(databases)
    assert await _ask_refusal(databases, str(user_id)) == "agreement_needed"
    async with ava_client(databases.app) as client:
        answer = (await _person(client, accepted_version=CURRENT_VERSION)).json()
    assert (answer["user_id"], answer["needs_agreement"]) == (str(user_id), False)
    assert await _ask_refusal(databases, str(user_id)) is None


async def test_a_new_version_that_needs_acceptance_asks_again(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id = await _approved_person_from_before(databases)
    async with ava_client(databases.app) as client:
        await _person(client, accepted_version=CURRENT_VERSION)
    monkeypatch.setattr(ava.agreement.acceptance, "REQUIRED_VERSION", CURRENT_VERSION + 1)
    assert await _ask_refusal(databases, str(user_id)) == "agreement_needed"


def test_a_correction_that_needs_no_acceptance_keeps_the_older_acceptance_enough() -> None:
    versions = (AgreementVersion(1, needs_acceptance=True), AgreementVersion(2, False))
    assert required_version(versions) == 1


async def test_owners_without_a_telegram_account_are_not_asked(databases: Databases) -> None:
    synthetic_owner = await add_person(databases.app)
    assert await _ask_refusal(databases, str(synthetic_owner)) is None


async def test_someone_without_telegram_owes_a_new_version_too(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Joined on the web or WhatsApp: an open tab can't record past a new agreement (D139)."""
    user_id = await ready_person(databases.app, telegram_user_id=None)
    assert await _ask_refusal(databases, str(user_id)) is None
    monkeypatch.setattr(ava.agreement.acceptance, "REQUIRED_VERSION", CURRENT_VERSION + 1)
    assert await _ask_refusal(databases, str(user_id)) == "agreement_needed"


async def test_looking_a_person_up_says_whether_they_owe_an_acceptance(
    databases: Databases,
) -> None:
    await _approved_person_from_before(databases)
    path = f"/v1/people/telegram/{TELEGRAM_ID}"
    async with ava_client(databases.app) as client:
        before = (await client.get(path, headers=headers())).json()
        await _person(client, accepted_version=CURRENT_VERSION)
        after = (await client.get(path, headers=headers())).json()
    assert (before["needs_agreement"], after["needs_agreement"]) == (True, False)


@pytest.mark.parametrize("language", ["id", "en", "ja"])
async def test_the_agreement_names_the_operator_from_the_settings(
    databases: Databases, language: str
) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/agreement", params={"language": language}, headers=headers()
        )
    body = response.json()
    assert (body["version"], body["language"]) == (CURRENT_VERSION, language)
    assert OPERATOR_NAME in body["text"] and OPERATOR_CONTACT in body["text"]
    assert "{operator" not in body["text"]


async def test_the_agreement_is_refused_while_the_operator_is_unset(
    databases: Databases,
) -> None:
    async with ava_client(databases.app, operator=(None, None)) as client:
        response = await client.get("/v1/agreement", headers=headers())
    assert response.status_code == 503
    assert "AVA_OPERATOR_NAME" in response.json()["detail"]


async def test_every_translation_has_the_same_sections(databases: Databases) -> None:
    """Every section of the binding Indonesian text has its English and Japanese translation."""
    headings: list[list[str]] = []
    async with ava_client(databases.app) as client:
        for language in ("id", "en", "ja"):
            params = {"language": language}
            response = await client.get("/v1/agreement", params=params, headers=headers())
            lines = response.json()["text"].splitlines()
            headings.append([line for line in lines if line.startswith("#")])
    assert len(headings[0]) == len(headings[1]) == len(headings[2])


async def test_someone_already_in_ava_accepts_by_user_id(databases: Databases) -> None:
    user_id = await _approved_person_from_before(databases)
    async with ava_client(databases.app) as client:
        stale = await client.post(
            f"/v1/people/{user_id}/agreement",
            json={"version": CURRENT_VERSION + 1},
            headers=headers(),
        )
        accepted = await client.post(
            f"/v1/people/{user_id}/agreement", json={"version": CURRENT_VERSION}, headers=headers()
        )
    assert stale.status_code == 409
    assert accepted.json() == {"user_id": str(user_id), "needs_agreement": False}
    assert await _ask_refusal(databases, str(user_id)) is None


async def test_accepting_for_an_unknown_user_id_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        response = await client.post(
            f"/v1/people/{uuid.uuid4()}/agreement",
            json={"version": CURRENT_VERSION},
            headers=headers(),
        )
    assert response.status_code == 404
    assert await _count(databases, agreement_acceptances) == 0


@pytest.mark.parametrize(
    ("language", "words"),
    [("id", ("PIN", "NIK", "OTP")), ("en", ("PIN", "NIK", "OTP")), ("ja", ("PIN", "NIK", "OTP"))],
)
async def test_the_agreement_says_what_not_to_send(
    databases: Databases, language: str, words: tuple[str, ...]
) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/agreement", params={"language": language}, headers=headers()
        )
    text = response.json()["text"]
    assert all(word in text for word in words)


@pytest.mark.parametrize(
    ("language", "binding"),
    [("en", "Indonesian text is the binding"), ("ja", "正本はインドネシア語版")],
)
async def test_a_translation_says_the_indonesian_text_is_binding(
    databases: Databases, language: str, binding: str
) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get(
            "/v1/agreement", params={"language": language}, headers=headers()
        )
    assert binding in response.json()["text"]


STATED_VERSION = re.compile(r"(?:Version|Versi|バージョン)\s*(\d+)")


def test_each_text_states_its_own_version() -> None:
    for text_file in sorted(TEXTS_DIR.glob("v*.md")):
        file_version = int(text_file.name[1:].split(".", 1)[0])
        stated = STATED_VERSION.search(text_file.read_text(encoding="utf-8"))
        assert stated is not None, text_file.name
        assert int(stated[1]) == file_version, text_file.name


# What v5 must say in every language (D49): the model's category guess, the switched-off
# optional features, and when people are asked to accept again.
STATED_IN_EACH_LANGUAGE = {
    "id": ("menebak kategorinya", "### Fitur pilihan", "Membaca struk", "Google Sheets"),
    "en": ("to guess it", "### Optional features", "Reading receipts", "Google Sheets"),
    "ja": (
        "カテゴリを推測する",
        "### オプション機能",
        "レシートの読み取り",
        "Google スプレッドシート",
    ),
}
# Each language's heading for the change rules, and a word only the new rules use.
CHANGE_RULES = {
    "id": ("### Perubahan perjanjian ini", "negara"),
    "en": ("### Changes to this agreement", "country"),
    "ja": ("### この規約の変更", "国"),
}


def test_the_agreement_states_the_category_guess_and_the_optional_features() -> None:
    for language, phrases in STATED_IN_EACH_LANGUAGE.items():
        text = (TEXTS_DIR / f"v{CURRENT_VERSION}.{language}.md").read_text(encoding="utf-8")
        missing = [phrase for phrase in phrases if phrase not in text]
        assert missing == [], f"v{CURRENT_VERSION}.{language}.md lacks {missing}"


def test_the_agreement_says_when_people_are_asked_to_accept_again() -> None:
    for language, (heading, word) in CHANGE_RULES.items():
        text = (TEXTS_DIR / f"v{CURRENT_VERSION}.{language}.md").read_text(encoding="utf-8")
        _before, _heading, after = text.partition(heading)
        section, _next, _rest = after.partition("###")
        assert word in section, language
