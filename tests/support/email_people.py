"""Existing accounts with an email (D92): a Telegram person adds one the way the Account page
does, with the email clause accepted, its code and Ava's routes."""

import uuid

import httpx

from ava.signin.email_sender import FakeEmailSender
from ava.signin.email_terms import NOTICE_VERSION
from tests.support.ava_client import headers


async def ask_add_code(
    client: httpx.AsyncClient, user_id: uuid.UUID, email: str, version: int = NOTICE_VERSION
) -> httpx.Response:
    body = {"email": email, "accepted_notice_version": version}
    return await client.post(f"/v1/people/{user_id}/email-code", json=body, headers=headers())


async def add_email_by_code(
    client: httpx.AsyncClient,
    sender: FakeEmailSender,
    user_id: uuid.UUID,
    email: str,
    version: int = NOTICE_VERSION,
) -> httpx.Response:
    """Asks for the code, then types it back: the email is added, or the refusal comes back."""
    await ask_add_code(client, user_id, email, version)
    body = {"email": email, "code": sender.last_code_to(email), "accepted_notice_version": version}
    return await client.post(f"/v1/people/{user_id}/email", json=body, headers=headers())
