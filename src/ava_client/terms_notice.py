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


class TermsRunJson(TypedDict):
    run_id: str


RUN_IN_PROGRESS = 409  # Yosan's answer while another run holds the lock


class AnotherRunInProgress(Exception):
    """Another `ava-bot tell-terms` run holds the lock, or took it over from this one."""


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


async def start_terms_run(client: AvaClient) -> str:
    """Takes the one-run-at-a-time lock; the run's id. AnotherRunInProgress if it's held."""
    response = await client.call("POST", "/v1/terms-notice/runs")
    if response.status_code == RUN_IN_PROGRESS:
        raise AnotherRunInProgress
    response.raise_for_status()
    answer: TermsRunJson = response.json()
    return answer["run_id"]


async def renew_terms_run(client: AvaClient, run_id: str) -> None:
    """Renews the run's lock; AnotherRunInProgress once another run took it over."""
    response = await client.call("PUT", f"/v1/terms-notice/runs/{run_id}")
    if response.status_code == RUN_IN_PROGRESS:
        raise AnotherRunInProgress
    response.raise_for_status()


async def end_terms_run(client: AvaClient, run_id: str) -> None:
    response = await client.call("DELETE", f"/v1/terms-notice/runs/{run_id}")
    response.raise_for_status()


async def due_terms_notices(
    client: AvaClient, run_id: str, after: str | None
) -> list[DueTermsNoticeJson]:
    """The next page of Telegram people owed it, by user id after `after` (None: the first
    page). AnotherRunInProgress once this run no longer holds the lock."""
    params = {"run_id": run_id} if after is None else {"run_id": run_id, "after": after}
    response = await client.call("GET", "/v1/terms-notice/due", params=params)
    if response.status_code == RUN_IN_PROGRESS:
        raise AnotherRunInProgress
    response.raise_for_status()
    answer: DueTermsNoticesJson = response.json()
    return answer["people"]


async def terms_told(client: AvaClient, user_id: str) -> None:
    """Never tell this person again: they were told, or Telegram can't reach them for good."""
    response = await client.call("POST", f"/v1/people/{user_id}/terms-notice/told")
    response.raise_for_status()
