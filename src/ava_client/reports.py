"""Reports and ideas through Yosan's API (D98), for the bot and the WhatsApp service.

The web back end forwards its report routes with `AvaClient.call`, so this module serves
the chats: sending one report, and naming what came back. The words people read live in
each channel's lines; this module only says which outcome it was.
"""

from typing import Final, Literal

from ava_client import AvaClient, json_object

ReportKindName = Literal["bug", "idea"]
"""A bug report or a feature idea: the kinds a person sends from a chat."""
RepliedKindName = Literal["bug", "idea", "code"]
"""Any report a reply can answer (Ava's ReportKind), a sign-in code report (D97) included."""
ChatChannel = Literal["telegram", "whatsapp"]
"""The chats a report can come from; the web sends its own."""
ReportOutcome = Literal["sent", "sensitive_number", "daily_limit", "off", "refused"]
"""Kept; refused for a card number; the sixth today; REPORTS_ON is off; or turned away by
the gates (pending, blocked, or owing the newest agreement)."""
FixedReplyName = Literal[
    "fixed",
    "already_known",
    "works_as_intended",
    "planned",
    "not_planned",
    "need_detail",
    "approved",
    "rejected",
]
"""A reply with fixed words in every language."""
ReplyKeyName = Literal[FixedReplyName, "custom"]
"""Any reply (Ava's ReplyKey): a fixed one, or the admin's own words (D159)."""

CREATED: Final = 201
OUTCOME_OF_STATUS: Final[dict[int, ReportOutcome]] = {201: "sent", 404: "off", 429: "daily_limit"}


async def send_report(
    client: AvaClient, user_id: str, kind: ReportKindName, text: str, channel: ChatChannel
) -> ReportOutcome:
    """Sends the report and says how it went; a chat sends no page."""
    body = {"kind": kind, "text": text, "channel": channel}
    response = await client.call("POST", f"/v1/people/{user_id}/reports", body=body)
    if response.status_code == 422 and _detail(response.json()) == "sensitive_number":
        return "sensitive_number"
    return OUTCOME_OF_STATUS.get(response.status_code, "refused")


def _detail(answer: object) -> object:
    """Ava's `detail`, or None when the answer has none."""
    try:
        return json_object(answer).get("detail")
    except TypeError:  # not an object at all
        return None
