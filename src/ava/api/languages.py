"""GET /v1/languages: the languages Yosan offers people (D154), for Telegram, WhatsApp and
the web, which ask once when they start. AVA_JAPANESE_ON is read by Ava alone, so the other
services need no setting of their own.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from ava.agreement import Language
from ava.offered_languages import FALLBACK_LANGUAGE, offered_languages

router = APIRouter()


class LanguagesResponse(BaseModel):
    languages: list[Language]  # offered, in Ava's order: id, en, then ja while it is on
    fallback_language: Language  # what someone in a language not offered reads instead


@router.get("/v1/languages")
async def languages() -> LanguagesResponse:
    return LanguagesResponse(
        languages=list(offered_languages()), fallback_language=FALLBACK_LANGUAGE
    )
