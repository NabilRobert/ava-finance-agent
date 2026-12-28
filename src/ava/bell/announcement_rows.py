"""An announcement as Ava keeps it, read into types (D142), and the state it's in at a time."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Row

from ava.bell.vocabulary import AnnouncementKind, AnnouncementState, TextLanguage


@dataclass(frozen=True)
class AnnouncementText:
    """One language's title and body."""

    title: str
    body: str


@dataclass(frozen=True)
class AnnouncementTexts:
    """Indonesian always; English and Japanese only when written (None: left out)."""

    id: AnnouncementText
    en: AnnouncementText | None
    ja: AnnouncementText | None

    def written(self) -> set[TextLanguage]:
        languages: set[TextLanguage] = {"id"}
        if self.en is not None:
            languages.add("en")
        if self.ja is not None:
            languages.add("ja")
        return languages

    def in_language(self, language: TextLanguage) -> AnnouncementText:
        """The text of a language that was written; Indonesian for one that wasn't."""
        chosen = {"en": self.en, "ja": self.ja}.get(language)
        return chosen if chosen is not None else self.id

    def columns(self) -> dict[str, str | None]:
        return {
            "title_id": self.id.title,
            "body_id": self.id.body,
            "title_en": None if self.en is None else self.en.title,
            "body_en": None if self.en is None else self.en.body,
            "title_ja": None if self.ja is None else self.ja.title,
            "body_ja": None if self.ja is None else self.ja.body,
        }


@dataclass(frozen=True)
class Announcement:
    """One announcement, a draft or published."""

    announcement_id: uuid.UUID
    kind: AnnouncementKind
    texts: AnnouncementTexts
    ends_at: datetime | None  # maintenance only
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None  # None: a draft
    taken_down_at: datetime | None  # None: not taken down

    def state_at(self, now: datetime) -> AnnouncementState:
        if self.published_at is None:
            return AnnouncementState.DRAFT
        if self.taken_down_at is not None:
            return AnnouncementState.TAKEN_DOWN
        if self.ends_at is not None and self.ends_at <= now:
            return AnnouncementState.ENDED
        return AnnouncementState.LIVE


def _text(title: str | None, body: str | None) -> AnnouncementText | None:
    if title is None or body is None:
        return None
    return AnnouncementText(title, body)


def texts_from(row: Row[tuple[object, ...]]) -> AnnouncementTexts:
    """The texts of a row that selected the announcement's title and body columns."""
    return AnnouncementTexts(
        id=AnnouncementText(row.title_id, row.body_id),
        en=_text(row.title_en, row.body_en),
        ja=_text(row.title_ja, row.body_ja),
    )


def announcement_from(row: Row[tuple[object, ...]]) -> Announcement:
    return Announcement(
        announcement_id=row.announcement_id,
        kind=AnnouncementKind(row.kind),
        texts=texts_from(row),
        ends_at=row.ends_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
        published_at=row.published_at,
        taken_down_at=row.taken_down_at,
    )
