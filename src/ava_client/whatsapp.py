"""WhatsApp through Yosan's API (D69-D71): connect codes for the bot and the web, and the chat
side for the WhatsApp service.

Kept apart from AvaClient, like Sheet; it uses the client's own `call`, so the caller key and
a fresh idempotency key go with every request. Answers come back as they are, with the
HTTP status beside them, so callers read `status` and `http_status`.
"""

from collections.abc import Mapping, Sequence
from typing import Literal, NotRequired, Protocol, TypedDict, TypeGuard

from ava_client import AvaClient
from ava_client.email import PersonStatus
from ava_client.people import DaySummaryJson
from ava_client.whatsapp_notices import ToldNoticesJson, WhatsAppNoticesJson


class NumberRowsJson(TypedDict):
    phones: list[str]


# Ava's RekeyOutcome, by name.
RekeyOutcomeName = Literal["rekeyed", "no_lid", "taken", "shared_lid", "lookup_failed"]
ClaimStatusName = Literal["ask", "unknown", "taken", "no_lid", "moved", "blocked"]
SignUpStatusName = Literal["joined", "known", "taken", "no_lid", "blocked"]


class FlaggedRowJson(TypedDict):
    """A number-keyed row left in place: its number's LID or phone is another account's."""

    user_id: str  # the row's account
    blocking_user_id: str  # the account holding its number's LID or phone


class RekeyJson(TypedDict):
    counts: dict[RekeyOutcomeName, int]
    flagged: list[FlaggedRowJson]  # rows the admin hasn't been told of before


class AnsweredJson(TypedDict):
    """An answer the service reads with its HTTP status beside it. The fields of the
    TypedDicts built on this one are there only when `http_status` is 200: a refusal
    carries Ava's `detail` instead."""

    http_status: int


class ConnectCodeJson(AnsweredJson):
    """A connect code and how to send it (Ava's ConnectCodeResponse)."""

    code: str
    message: str  # what the person sends: "HUBUNGKAN <code>"
    expires_at: str  # ISO time
    minutes: int
    number: str  # Yosan's WhatsApp number
    link: str  # a wa.me link with the message typed in


class WhatsAppConnectionJson(TypedDict):
    """Whether Yosan has a WhatsApp number, the link that opens its chat, and when this person
    connected theirs (Ava's WhatsAppConnectionResponse)."""

    is_on: bool
    chat_link: str | None  # wa.me/<number> with nothing typed; None while WhatsApp is off
    connected_at: str | None  # ISO time; None while no WhatsApp is connected
    is_only_way_in: bool  # connected, with no Telegram and no email: can't be disconnected
    is_only_chat: bool  # connected, with no Telegram: it only moves, never disconnects (bug 138)
    is_move_waiting: bool  # a new chat said YA: the WhatsApp connected now has to send the code
    operator_contact: str | None  # whom to ask after losing the old number; None: not set


class ClaimJson(AnsweredJson):
    """Whose account a "HUBUNGKAN <code>" connects (Ava's ClaimResponse)."""

    status: ClaimStatusName
    account: str | None  # the masked account when status is ask; None otherwise


class OwnerTelegramJson(TypedDict):
    """Where the owner is told that this WhatsApp joined (Ava's OwnerTelegramResponse)."""

    telegram_user_id: int
    language: str | None  # None: the person never chose one
    connection_mark: int  # this connection, for the notice's "Not me" button (bug 138d)


class ConfirmationJson(AnsweredJson):
    """The chat is connected to the account that made the code (Ava's ConfirmationResponse)."""

    # move_held: the account's WhatsApp has to send the same code first (bug 138)
    status: Literal["connected", "move_held"]
    user_id: str
    operator_contact: str | None  # move_held only: whom to ask after losing the old number
    is_newcomer: bool  # this "YA" let a waiting web sign-up in (D87): the admin is told
    owner_telegram: OwnerTelegramJson | None  # told there at once; None: held, or none


class UnconnectedChatJson(TypedDict):
    """A chat no account has connected (Ava's UnconnectedChatResponse or BlockedChatResponse)."""

    user_id: None
    status: NotRequired[Literal["declined"]]  # only for a deleted blocked person's chat (D91)


type CurrencyName = Literal["IDR", "JPY"]  # Ava's Currency
type TimeZoneName = Literal["WIB", "WITA", "WIT", "JST"]  # Ava's TimeZoneCode (people/setup.py)
type DraftOutcome = Literal["saved", "discarded"]  # Ava's DraftOutcome, past waiting


class DraftOutcomeJson(TypedDict):
    """GET /v1/chat/drafts/{draft_id}."""

    outcome: DraftOutcome | None  # None: still waiting, ran out, or not this person's


class ChatPersonJson(TypedDict):
    """The connected person behind a chat (Ava's WhatsAppPersonResponse)."""

    user_id: str
    status: PersonStatus
    needs_agreement: bool  # a newer agreement is owed: shown and accepted in the chat
    needs_terms: bool  # only WhatsApp's clauses are owed (D90)
    language: str | None  # the one they chose, else Telegram's; None when unknown
    has_telegram: bool  # their notices go there at once, so none wait for WhatsApp (D118)
    is_deleting: bool  # their deletion waits out its grace period
    home_currency: CurrencyName  # shown by the settings word (D113)
    time_zone: TimeZoneName | None  # its setup code; None for a zone the setup doesn't offer
    today: str  # the date where they are ("2026-12-27"), as their entries are dated (D128)


def is_connected(person: UnconnectedChatJson | ChatPersonJson) -> TypeGuard[ChatPersonJson]:
    """Whether an account has connected the chat, which `user_id` says."""
    return person["user_id"] is not None


class SignUpJson(AnsweredJson):
    """What a "setuju" did (Ava's SignUpResponse)."""

    status: SignUpStatusName
    user_id: str | None  # None when taken or blocked


class SignUpShown(Protocol):
    """What a chat was shown before "setuju": the agreement's version, the version of
    WhatsApp's clauses in the same summary (D90), and the summary's language."""

    @property
    def version(self) -> int: ...
    @property
    def terms_version(self) -> int: ...
    @property
    def language(self) -> str: ...
    @property
    def is_terms_only(self) -> bool: ...


class WhatsApp:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def draft_outcome(self, user_id: str, draft_id: str) -> DraftOutcome | None:
        """Whether the draft was saved or turned down on any channel; None while it waits or
        after it ran out (D116). A read. Raises on an error answer."""
        path = f"/v1/chat/drafts/{draft_id}"
        response = await self._client.call("GET", path, params={"user_id": user_id})
        response.raise_for_status()
        answer: DraftOutcomeJson = response.json()
        return answer["outcome"]

    async def new_code(self, user_id: str) -> ConnectCodeJson:
        """A connect code (6 digits, 5 minutes), Yosan's number and the wa.me link that sends
        the code; 404 while WhatsApp is off."""
        response = await self._client.call("POST", f"/v1/people/{user_id}/whatsapp/codes")
        made: ConnectCodeJson = response.json()
        made["http_status"] = response.status_code
        return made

    async def connection(self, user_id: str) -> WhatsAppConnectionJson:
        """`is_on`: Yosan has a WhatsApp number; `chat_link`: its chat, empty; `connected_at`:
        when this person connected."""
        response = await self._client.call("GET", f"/v1/people/{user_id}/whatsapp")
        response.raise_for_status()
        connection: WhatsAppConnectionJson = response.json()
        return connection

    async def claim(self, code: str, whatsapp_id: str, phone: str | None) -> ClaimJson:
        body = {"code": code, "whatsapp_id": whatsapp_id, "phone": phone}
        response = await self._client.call("POST", "/v1/whatsapp/claims", body=body)
        claimed: ClaimJson = response.json()
        claimed["http_status"] = response.status_code
        return claimed

    async def confirm(self, whatsapp_id: str, phone: str | None) -> ConfirmationJson:
        """ "ya": connects the chat and accepts WhatsApp's clauses; the phone is kept now."""
        body = {"whatsapp_id": whatsapp_id, "phone": phone}
        response = await self._client.call("POST", "/v1/whatsapp/confirmations", body=body)
        confirmed: ConfirmationJson = response.json()
        confirmed["http_status"] = response.status_code
        return confirmed

    async def person(
        self, whatsapp_id: str, phone: str | None
    ) -> UnconnectedChatJson | ChatPersonJson:
        """The person behind the chat; `user_id` is None when no account connected it."""
        body = {"whatsapp_id": whatsapp_id, "phone": phone}
        response = await self._client.call("POST", "/v1/whatsapp/people", body=body)
        response.raise_for_status()  # an outage raises, so WAHA sends the message again
        person: UnconnectedChatJson | ChatPersonJson = response.json()
        return person

    async def first_summary(self, user_id: str) -> DaySummaryJson | None:
        """Yesterday's summary for a WhatsApp-only person, once a day; None otherwise (W6).
        It has the shape of the bot's daily summaries (bot/daily_summary.py)."""
        response = await self._client.call("GET", f"/v1/people/{user_id}/whatsapp/summary")
        response.raise_for_status()
        summary: DaySummaryJson | None = response.json()["summary"]
        return summary

    async def sign_up(self, chat: tuple[str, str | None], shown: SignUpShown) -> SignUpJson:
        """A "setuju" (D89) from (whatsapp id, phone): `status` joined, known, taken or no_lid
        (WAHA knows no LID for the chat yet); 409 when the agreement or WhatsApp's clauses
        shown are old."""
        whatsapp_id, phone = chat
        body = {
            "whatsapp_id": whatsapp_id,
            "phone": phone,
            "accepted_version": shown.version,
            "terms_version": shown.terms_version,
            "language": shown.language,
            "is_terms_only": shown.is_terms_only,
        }
        response = await self._client.call("POST", "/v1/whatsapp/sign-ups", body=body)
        signed: SignUpJson = response.json()
        signed["http_status"] = response.status_code
        return signed

    async def number_phones(self) -> list[str]:
        """The numbers of the rows still keyed by one, for the startup re-key to ask WAHA."""
        response = await self._client.call("GET", "/v1/whatsapp/number-rows")
        response.raise_for_status()
        rows: NumberRowsJson = response.json()
        return rows["phones"]

    async def rekey_numbers(
        self, lids: Mapping[str, str | None], failed: Sequence[str]
    ) -> RekeyJson:
        """What WAHA answered (phone to LID, or None for none) and the phones it failed on:
        how many rows each outcome had, and the rows the admin is to be told of."""
        body = {"lids": dict(lids), "failed": list(failed)}
        response = await self._client.call("POST", "/v1/whatsapp/number-rows/rekeys", body=body)
        response.raise_for_status()
        rekeyed: RekeyJson = response.json()
        return rekeyed

    async def notices(self, user_id: str) -> WhatsAppNoticesJson:
        """What is owed to a WhatsApp-only person, not yet marked told (bug 139)."""
        response = await self._client.call("GET", f"/v1/people/{user_id}/whatsapp/notices")
        response.raise_for_status()
        due: WhatsAppNoticesJson = response.json()
        return due

    async def notices_told(self, user_id: str, told: ToldNoticesJson) -> None:
        """Every message of the reply that carried these notices was sent."""
        path = f"/v1/people/{user_id}/whatsapp/notices/told"
        response = await self._client.call("POST", path, body=told)
        response.raise_for_status()

    async def end_sessions_after_not_me(self, user_id: str) -> None:
        """ "Not me" to a sign-in notice (D117): every web session ends."""
        response = await self._client.call("POST", f"/v1/people/{user_id}/sessions/end")
        response.raise_for_status()

    async def remove_password_after_not_me(self, user_id: str) -> None:
        """ "Not me" to a password notice (D92): every web session ends and the password is
        removed; the email stays."""
        response = await self._client.call("POST", f"/v1/people/{user_id}/password/not-me")
        response.raise_for_status()

    async def remove_email_after_not_me(self, user_id: str) -> None:
        """ "Not me" to an email notice (bug 138b): the email and its password are removed
        and every web session ends."""
        response = await self._client.call("POST", f"/v1/people/{user_id}/email/not-me")
        response.raise_for_status()
