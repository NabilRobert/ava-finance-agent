"""The optional password (D74): set by a signed-in person, at least 10 characters, Argon2id;
a wrong one reads like an unknown email, and five in 15 minutes pause it until a code.
"""

from collections.abc import AsyncGenerator

import httpx
import pytest
from sqlalchemy import select

from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.signin.email_address import checked_email, email_key, masked_email
from ava.signin.email_sender import FakeEmailSender
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.email_people import add_email_by_code
from tests.support.whatsapp_people import ready_person

RINA = "rina@example.com"
PASSWORD = "kopi susu tiap pagi"  # noqa: S105 (a test password)
WRONG = "teh manis tiap sore"


SENDER = FakeEmailSender()


async def _redeem_a_code(client: httpx.AsyncClient) -> httpx.Response:
    await client.post("/v1/email-codes", json={"email": RINA}, headers=headers())
    body = {"email": RINA, "code": SENDER.last_code_to(RINA)}
    return await client.post("/v1/email-codes/redeem", json=body, headers=headers())


@pytest.fixture
async def signed_up(databases: Databases) -> AsyncGenerator[tuple[httpx.AsyncClient, str]]:
    """Rina's client, and her Telegram account with an email added and a password set."""
    async with ava_client(databases.app, email_sender=SENDER) as client:
        person = await ready_person(databases.app)
        await add_email_by_code(client, SENDER, person, RINA)
        user_id = str(person)
        await client.put(
            f"/v1/people/{user_id}/password", json={"password": PASSWORD}, headers=headers()
        )
        yield client, user_id


async def _sign_in(client: httpx.AsyncClient, password: str, email: str = RINA) -> httpx.Response:
    body = {"email": email, "password": password}
    return await client.post("/v1/password-signin", json=body, headers=headers())


async def test_the_right_password_signs_in(signed_up: tuple[httpx.AsyncClient, str]) -> None:
    client, user_id = signed_up
    answer = await _sign_in(client, PASSWORD)
    assert answer.status_code == 200
    assert answer.json()["user_id"] == user_id


@pytest.mark.usefixtures("signed_up")
async def test_the_password_is_kept_as_an_argon2id_hash(databases: Databases) -> None:
    async with databases.app.connect() as connection:
        stored = await connection.scalar(select(account_emails.c.password_hash))
    assert stored is not None
    assert stored.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert PASSWORD not in stored


async def test_a_wrong_password_reads_like_an_unknown_email(
    signed_up: tuple[httpx.AsyncClient, str],
) -> None:
    client, _ = signed_up
    wrong = await _sign_in(client, WRONG)
    unknown = await _sign_in(client, PASSWORD, "nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_five_wrong_passwords_pause_even_the_right_one(
    signed_up: tuple[httpx.AsyncClient, str],
) -> None:
    client, _ = signed_up
    for _ in range(5):
        await _sign_in(client, WRONG)
    paused = await _sign_in(client, PASSWORD)
    assert paused.status_code == 401
    assert "email code" in paused.json()["detail"]


async def test_six_tries_do_not_tell_a_known_email_from_an_unknown_one(
    signed_up: tuple[httpx.AsyncClient, str],
) -> None:
    client, _ = signed_up
    known = [await _sign_in(client, WRONG) for _ in range(6)]
    unknown = [await _sign_in(client, WRONG, "nobody@example.com") for _ in range(6)]
    assert [answer.status_code for answer in known] == [answer.status_code for answer in unknown]
    assert known[-1].json() == unknown[-1].json()


async def test_a_right_code_lifts_the_pause(signed_up: tuple[httpx.AsyncClient, str]) -> None:
    client, _ = signed_up
    for _ in range(5):
        await _sign_in(client, WRONG)
    await _redeem_a_code(client)
    assert (await _sign_in(client, PASSWORD)).status_code == 200


async def test_a_short_password_is_refused(signed_up: tuple[httpx.AsyncClient, str]) -> None:
    client, user_id = signed_up
    answer = await client.put(
        f"/v1/people/{user_id}/password", json={"password": "123456789"}, headers=headers()
    )
    assert answer.status_code == 422


@pytest.mark.usefixtures("signed_up")
async def test_setting_a_password_ends_every_web_session(databases: Databases) -> None:
    async with databases.app.connect() as connection:
        ended = await connection.scalar(select(users.c.sessions_valid_after))
    assert ended is not None


def test_an_address_is_checked_and_its_domain_lower_cased() -> None:
    assert checked_email("  Rina.W@Example.COM ") == "Rina.W@example.com"
    assert checked_email("rina at example") is None


def test_gmail_dots_and_plus_tags_fold_but_other_providers_keep_them() -> None:
    assert email_key("R.ina+yosan@GoogleMail.com") == "rina@gmail.com"
    assert email_key("rina+yosan@example.com") == "rina+yosan@example.com"


def test_a_masked_email_keeps_the_first_letter_and_the_domain() -> None:
    assert masked_email("rina@gmail.com") == "r***@gmail.com"
