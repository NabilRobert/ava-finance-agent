"""The languages Yosan offers (D154), as Ava says through GET /v1/languages. Telegram, WhatsApp
and the web ask once when they start, so only Ava reads AVA_JAPANESE_ON.

The TypedDict mirrors LanguagesResponse in src/ava/api/languages.py.
"""

import logging
from typing import Literal, TypedDict

import httpx

from ava_client import AvaClient

log = logging.getLogger(__name__)

type LanguageCode = Literal["id", "en", "ja"]


class LanguagesJson(TypedDict):
    languages: list[LanguageCode]
    fallback_language: LanguageCode


async def offered_languages(client: AvaClient) -> LanguagesJson | None:
    """Ava's offered languages; None when Ava can't say, and the caller keeps its own
    (Indonesian and English, Japanese off) until its next start."""
    try:
        response = await client.call("GET", "/v1/languages")
        response.raise_for_status()
        answer: LanguagesJson = response.json()
    except (httpx.HTTPError, ValueError) as error:  # ValueError: not JSON
        log.warning("offered_languages_unknown error_type=%s", type(error).__name__)
        return None
    return answer
