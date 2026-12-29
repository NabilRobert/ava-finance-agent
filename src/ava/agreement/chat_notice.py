"""Telling people once in chat that the agreement changed (D106).

A version that needs no fresh acceptance is announced instead (D49). What's new on the web
does that only for people who open the web, so a person who uses only Telegram or WhatsApp
hears it in chat, once, in their language: what changed in one line each, the /terms link,
and that nothing needs doing. No button accepts anything.

Nothing goes out on its own. `ava-bot tell-terms`, run by hand after a deploy, does it:
1. it queues the notice for every WhatsApp-only person owed it (`queue_whatsapp`), since
   Yosan never writes first there (D89); their next reply carries it (`owed_whatsapp_notice`);
2. it pages through the Telegram people owed it (`telegram_due`), sends each, and marks
   them told (`mark_told`), so a second run tells nobody twice. One run at a time
   (agreement/notice_runs.py).
`--dry-run` reads `counts` only.

Owed means: approved, not frozen, not in the deletion grace period, accepted the agreement
they must have, and never told this version nor accepted it (whoever accepted it has read
it). Someone with both chats hears on Telegram.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import ColumnElement, and_, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import REQUIRED_VERSION, VERSIONS, Language, told_version
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.notices import read_notice
from ava.offered_languages import offered_or_fallback
from ava.people.freezing import not_frozen
from ava.request.gates import not_pending

# The version a run tells people about. While a later one needs acceptance (v11), a run finds
# nobody: whoever hasn't accepted it reads the new text when asked.
TOLD_VERSION = told_version(VERSIONS)
NOTICE = "terms_changed"  # its texts: notices/texts/terms_changed/v<version>.<language>.md
TERMS_URL_SLOT = "{terms_url}"
TERMS_PATH = "/terms"
DUE_PER_REQUEST = 50  # Telegram people per page, as the bot sends them one a second
LANGUAGES: tuple[Language, ...] = ("id", "en", "ja")
FALLBACK_LANGUAGE: Language = "en"  # as the bot's replies.lines_in, for a language Ava lacks

Channel = Literal["telegram", "whatsapp"]


@dataclass(frozen=True)
class TelegramDue:
    """A Telegram person owed the notice."""

    user_id: uuid.UUID
    telegram_user_id: int
    language: Language


type LanguageCounts = dict[Language, int]


def language_of(stored: str | None) -> Language:
    """The person's language as Ava keeps it; English for none, or one Yosan doesn't speak
    or no longer offers (D154). LANGUAGES stays all three: the counts keep a key for each."""
    return offered_or_fallback(stored)


def notice_text(language: Language, web_url: str, version: int = TOLD_VERSION) -> str:
    """The message about `version`, with the link to the web's /terms page filled in."""
    template = read_notice(NOTICE, version, language).strip()
    return template.replace(TERMS_URL_SLOT, f"{web_url.rstrip('/')}{TERMS_PATH}")


def _accepted(version: int) -> ColumnElement[bool]:
    return exists(
        select(agreement_acceptances.c.user_id).where(
            agreement_acceptances.c.user_id == users.c.user_id,
            agreement_acceptances.c.version >= version,
        )
    )


def _below(column: ColumnElement[int | None]) -> ColumnElement[bool]:
    """The column is None (never) or an older version than the one being told."""
    return func.coalesce(column, 0) < TOLD_VERSION


def _is_owed() -> ColumnElement[bool]:
    return and_(
        users.c.approval_status == ApprovalStatus.APPROVED,
        _accepted(REQUIRED_VERSION),  # one owing the agreement reads the new text there
        ~_accepted(TOLD_VERSION),
        _below(users.c.terms_told_version),
        not_pending(OwnerKind.USER, users.c.user_id),
        not_frozen(users.c.user_id),
    )


def _is_whatsapp_only() -> ColumnElement[bool]:
    has_whatsapp = exists(
        select(whatsapp_accounts.c.user_id).where(whatsapp_accounts.c.user_id == users.c.user_id)
    )
    return and_(users.c.telegram_user_id.is_(None), has_whatsapp)


async def telegram_due(
    connection: AsyncConnection, after: uuid.UUID | None, limit: int = DUE_PER_REQUEST
) -> list[TelegramDue]:
    """Up to `limit` Telegram people owed the notice, by user id, after `after` (None: from
    the first). Paging past the last one asked for moves a run on past people Telegram
    told it to try later, who stay owed; without it they filled every page (bug 119)."""
    query = (
        select(users.c.user_id, users.c.telegram_user_id, users.c.language)
        .where(_is_owed(), users.c.telegram_user_id.is_not(None))
        .order_by(users.c.user_id)
        .limit(limit)
    )
    if after is not None:
        query = query.where(users.c.user_id > after)
    rows = await connection.execute(query)
    return [
        TelegramDue(row.user_id, row.telegram_user_id, language_of(row.language))
        for row in rows.all()
    ]


async def mark_told(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Told on Telegram, or out of reach for good; False when there is no such person. A
    notice still queued for WhatsApp (they connected Telegram since) is dropped with it."""
    marked = await connection.execute(
        update(users)
        .where(users.c.user_id == user_id)
        .values(terms_told_version=TOLD_VERSION, terms_notice_queued_version=None)
    )
    return marked.rowcount > 0


async def queue_whatsapp(connection: AsyncConnection) -> int:
    """Keeps the notice for every WhatsApp-only person owed it, for their next reply; how
    many. Queuing again changes nothing."""
    queued = await connection.execute(
        update(users)
        .where(_is_owed(), _is_whatsapp_only(), _below(users.c.terms_notice_queued_version))
        .values(terms_notice_queued_version=TOLD_VERSION)
    )
    return queued.rowcount


@dataclass(frozen=True)
class OwedTerms:
    """The changed-terms message owed, and the version it tells of, to mark it told."""

    version: int
    text: str


async def owed_whatsapp_notice(
    connection: AsyncConnection, user_id: uuid.UUID, web_url: str
) -> OwedTerms | None:
    """The notice queued for this person, in their language; None when none waits, or when
    they're no longer owed it (frozen, or accepted it, since the run). It's the queued
    version's text, even if a newer one has shipped since. Nothing is marked: the service
    says once the message went (mark_whatsapp_notice_told), so a failed send loses nothing."""
    row = (
        await connection.execute(
            select(users.c.terms_notice_queued_version, users.c.language).where(
                users.c.user_id == user_id, _is_owed()
            )
        )
    ).first()
    if row is None or row.terms_notice_queued_version is None:
        return None
    version: int = row.terms_notice_queued_version
    return OwedTerms(version, notice_text(language_of(row.language), web_url, version))


async def mark_whatsapp_notice_told(
    connection: AsyncConnection, user_id: uuid.UUID, version: int
) -> None:
    """The notice of `version` was sent. A newer one queued since stays queued."""
    await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.terms_notice_queued_version == version)
        .values(terms_told_version=version, terms_notice_queued_version=None)
    )


async def counts(connection: AsyncConnection) -> dict[Channel, LanguageCounts]:
    """How many are owed it on each chat, by language: the dry run's whole answer."""
    on_telegram = await _counted(connection, users.c.telegram_user_id.is_not(None))
    on_whatsapp = await _counted(connection, _is_whatsapp_only())
    return {"telegram": on_telegram, "whatsapp": on_whatsapp}


async def _counted(connection: AsyncConnection, chat: ColumnElement[bool]) -> LanguageCounts:
    rows = await connection.execute(
        select(users.c.language, func.count()).where(_is_owed(), chat).group_by(users.c.language)
    )
    counted: LanguageCounts = dict.fromkeys(LANGUAGES, 0)
    for stored, how_many in rows.all():
        counted[language_of(stored)] += how_many
    return counted
