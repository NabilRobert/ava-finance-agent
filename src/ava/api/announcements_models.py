"""The bodies and answers of the admin's Pengumuman routes (D142), mirrored in
web/src/lib/announcements.ts. The contract is yosan-announcements-contract.md in the notes."""

import uuid
from datetime import datetime

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from ava.api.bell import AnnouncementTextsResponse, texts_shown
from ava.bell.announcement_rows import Announcement, AnnouncementText, AnnouncementTexts
from ava.bell.deliveries import ToldCounts
from ava.bell.drafts import DraftChoice
from ava.bell.publishing import Preview
from ava.bell.vocabulary import (
    MAX_BODY_CHARS,
    MAX_TITLE_CHARS,
    AnnouncementKind,
    AnnouncementState,
    TextLanguage,
)


class TextBody(BaseModel):
    title: str = Field(min_length=1, max_length=MAX_TITLE_CHARS)
    body: str = Field(min_length=1, max_length=MAX_BODY_CHARS)

    @field_validator("title", "body")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("write some words, not only spaces")
        return stripped

    @field_validator("title")
    @classmethod
    def _one_line(cls, value: str) -> str:
        if "\n" in value:
            raise ValueError("a title is one line")
        return value

    def text(self) -> AnnouncementText:
        return AnnouncementText(self.title, self.body)


class TextsBody(BaseModel):
    """Indonesian is required; English and Japanese None when not written."""

    id: TextBody
    en: TextBody | None = None
    ja: TextBody | None = None

    def texts(self) -> AnnouncementTexts:
        return AnnouncementTexts(
            id=self.id.text(),
            en=None if self.en is None else self.en.text(),
            ja=None if self.ja is None else self.ja.text(),
        )


class AnnouncementBody(BaseModel):
    kind: AnnouncementKind
    texts: TextsBody
    ends_at: AwareDatetime | None = None  # maintenance only

    def choice(self) -> DraftChoice:
        return DraftChoice(kind=self.kind, texts=self.texts.texts(), ends_at=self.ends_at)


class NewAnnouncementBody(AnnouncementBody):
    admin_user_id: uuid.UUID  # the admin who wrote it, sent by the web


class PublishBody(BaseModel):
    """The draft's `updated_at` as the preview showed it."""

    updated_at: AwareDatetime


class TelegramToldResponse(BaseModel):
    sent: int
    gone: int  # blocked the bot: never tried again
    waiting: int


class WhatsAppToldResponse(BaseModel):
    sent: int
    waiting: int  # until they next write to Yosan


class ToldResponse(BaseModel):
    telegram: TelegramToldResponse
    whatsapp: WhatsAppToldResponse


class AnnouncementResponse(BaseModel):
    announcement_id: uuid.UUID
    kind: AnnouncementKind
    texts: AnnouncementTextsResponse
    ends_at: datetime | None
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None
    taken_down_at: datetime | None
    state: AnnouncementState
    told: ToldResponse


class AnnouncementListResponse(BaseModel):
    items: list[AnnouncementResponse]  # newest first


class ReachResponse(BaseModel):
    telegram: int  # people it would send to now; 0 for a small one
    whatsapp: int  # people told with their next reply


class LanguageReachResponse(BaseModel):
    language: TextLanguage  # the readers' own language
    shown_in: TextLanguage  # the text they get
    people: int


class PreviewResponse(BaseModel):
    announcement: AnnouncementResponse
    reach: ReachResponse
    languages: list[LanguageReachResponse]


def told_shown(counts: ToldCounts) -> ToldResponse:
    return ToldResponse(
        telegram=TelegramToldResponse(
            sent=counts.telegram_sent, gone=counts.telegram_gone, waiting=counts.telegram_waiting
        ),
        whatsapp=WhatsAppToldResponse(sent=counts.whatsapp_sent, waiting=counts.whatsapp_waiting),
    )


def announcement_shown(
    announcement: Announcement, counts: ToldCounts, now: datetime
) -> AnnouncementResponse:
    return AnnouncementResponse(
        announcement_id=announcement.announcement_id,
        kind=announcement.kind,
        texts=texts_shown(announcement.texts),
        ends_at=announcement.ends_at,
        created_at=announcement.created_at,
        updated_at=announcement.updated_at,
        published_at=announcement.published_at,
        taken_down_at=announcement.taken_down_at,
        state=announcement.state_at(now),
        told=told_shown(counts),
    )


def preview_shown(preview: Preview, counts: ToldCounts, now: datetime) -> PreviewResponse:
    return PreviewResponse(
        announcement=announcement_shown(preview.announcement, counts, now),
        reach=ReachResponse(telegram=preview.telegram, whatsapp=preview.whatsapp),
        languages=[
            LanguageReachResponse(
                language=reach.language, shown_in=reach.shown_in, people=reach.people
            )
            for reach in preview.languages
        ],
    )
