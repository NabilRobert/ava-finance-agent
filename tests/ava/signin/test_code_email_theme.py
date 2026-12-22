"""Which theme a code email takes (D96): the one the page sent with its code request, for
signing in and for adding an email, and the web's default for a missing or unknown one."""

import pytest

from ava.content.sheet_tables import DEFAULT_THEME, SheetTheme
from ava.signin.email_sender import FakeEmailSender
from ava.signin.email_terms import NOTICE_VERSION
from ava.signin.email_themes import theme_named

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.whatsapp_people import add_email, ready_person

RINA = "rina@example.com"


@pytest.mark.parametrize(
    ("sent_style", "theme"),
    [("dun", SheetTheme.DUN), ("neon", DEFAULT_THEME), (None, DEFAULT_THEME)],
)
async def test_a_sign_in_code_email_takes_the_pages_theme(
    databases: Databases, sent_style: str | None, theme: SheetTheme
) -> None:
    await add_email(databases.app, await ready_person(databases.app), RINA)
    sender = FakeEmailSender()
    body = {"email": RINA} if sent_style is None else {"email": RINA, "style": sent_style}
    async with ava_client(databases.app, email_sender=sender) as client:
        asked = await client.post("/v1/email-codes", json=body, headers=headers())
    assert asked.status_code == 202
    assert sender.sent[-1].theme == theme


async def test_an_added_email_takes_the_pages_theme(databases: Databases) -> None:
    user_id = await ready_person(databases.app)
    sender = FakeEmailSender()
    body = {"email": RINA, "style": "ddo", "accepted_notice_version": NOTICE_VERSION}
    async with ava_client(databases.app, email_sender=sender) as client:
        path = f"/v1/people/{user_id}/email-code"
        asked = await client.post(path, json=body, headers=headers())
    assert asked.status_code == 202
    assert sender.sent[-1].theme == SheetTheme.DDO


def test_a_theme_name_ava_does_not_know_gets_the_default() -> None:
    assert theme_named("mot") == SheetTheme.MOT
    assert theme_named("") == DEFAULT_THEME
    assert theme_named("MOT") == DEFAULT_THEME  # names are lower case, as the web sends them
    assert DEFAULT_THEME == SheetTheme.FF4  # the web's DEFAULT_STYLE
