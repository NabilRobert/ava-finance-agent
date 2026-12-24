"""Telling people once in chat that the terms changed (D106), through Yosan's API.

`ava-bot tell-terms` (bot/tell_terms.py) is the only caller. Yosan decides who is owed the
notice and writes its text (ava/agreement/chat_notice.py); these calls fetch that and say
who was told. Each raises httpx.HTTPStatusError when Yosan refuses, so a run run by hand
stops loudly instead of telling people with a half-read list.
"""

from typing import Literal, TypedDict

from ava_client import AvaClient

type NoticeLanguage = Literal["id", "en", "ja"]
"""The languages Yosan writes the notice in (ava.agreement.Language)."""


class LanguageCountsJson(TypedDict):
    id: int
    en: int
    ja: int


class TermsNoticeCountsJson(TypedDict):
    version: int  # the agreement version a run tells people about
    telegram: LanguageCountsJson
    whatsapp: LanguageCountsJson  # WhatsApp-only people, told with their next reply


class WhatsAppQueuedJson(TypedDict):
    queued: int  # newly queued; 0 when an earlier run queued them already


class DueTermsNoticeJson(TypedDict):
    user_id: str
    telegram_user_id: int
    language: NoticeLanguage
    text: str  # the whole message, the /terms link in it


class DueTermsNoticesJson(TypedDict):
    people: list[DueTermsNoticeJson]  # empty once everyone owed it is told


async def terms_notice_counts(client: AvaClient) -> TermsNoticeCountsJson:
    """How many are owed the notice, by chat and language (the dry run's answer)."""
    response = await client.call("GET", "/v1/terms-notice/counts")
    response.raise_for_status()
    counts: TermsNoticeCountsJson = response.json()
    return counts


async def queue_whatsapp_terms(client: AvaClient) -> int:
    """Keeps the notice for every WhatsApp-only person owed it; how many were newly queued."""
    response = await client.call("POST", "/v1/terms-notice/whatsapp-queue")
    response.raise_for_status()
    answer: WhatsAppQueuedJson = response.json()
    return answer["queued"]


async def due_terms_notices(client: AvaClient) -> list[DueTermsNoticeJson]:
    """One page of Telegram people owed it, in the same order each time, until marked told."""
    response = await client.call("GET", "/v1/terms-notice/due")
    response.raise_for_status()
    answer: DueTermsNoticesJson = response.json()
    return answer["people"]


async def terms_told(client: AvaClient, user_id: str) -> None:
    """Never tell this person again: they were told, or Telegram can't reach them for good."""
    response = await client.call("POST", f"/v1/people/{user_id}/terms-notice/told")
    response.raise_for_status()
