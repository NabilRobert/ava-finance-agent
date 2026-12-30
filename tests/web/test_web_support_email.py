"""The page learns the support email from /api/me, signed in or not, so someone who can't get in
finds it too. It is the agreement's contact (AVA_OPERATOR_CONTACT), and only an address."""

from pathlib import Path

import pytest

from ..conftest import Databases
from ..support.ava_client import SUPPORT_EMAIL
from ..support.web_harness import ava_http, web_for, web_settings

PERSON_ID = 5151


async def test_the_page_gets_the_support_email_before_and_after_signing_in(
    databases: Databases, tmp_path: Path
) -> None:
    async with (
        ava_http(databases, tmp_path) as ava,
        web_for(ava, support_email=SUPPORT_EMAIL) as web,
    ):
        before = (await web.browser.get("/api/me")).json()
        await web.sign_in(PERSON_ID)
        after = (await web.browser.get("/api/me")).json()
    assert (before["signed_in"], before["support_email"]) == (False, SUPPORT_EMAIL)
    assert (after["signed_in"], after["support_email"]) == (True, SUPPORT_EMAIL)


@pytest.mark.parametrize("contact", [None, "CHANGE_ME", "0812 0000 0000"])
def test_a_contact_that_is_no_email_is_never_offered(contact: str | None) -> None:
    assert web_settings(support_email=contact).support_email is None
