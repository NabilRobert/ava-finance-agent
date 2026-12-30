"""The shapes of the Ask routes' answers: the thread, a new topic, and a thumb on an answer.

The answer itself streams as JSON lines (POST /v1/questions); its events are typed where
they are made (ask/record.py: AnswerEvent). Each model here is its route's
`response_model`, so FastAPI documents it; ava_client mirrors the ones the front ends read
(ava_client/questions.py).
"""

from typing import Literal

from pydantic import ConfigDict

from ava.api.draft_models import ResponseModel


class ChatMessageResponse(ResponseModel):
    """One exchange of the thread, oldest first. Its sealed body's fields (`text`, `answer`,
    `reply`) are extra fields: a body kept by an older version may hold others, and each
    goes out as it was kept."""

    model_config = ConfigDict(extra="allow")

    message_id: str
    kind: str  # question, entry or topic
    channel: str  # telegram, web or whatsapp
    created_at: str
    request_id: str | None  # None for a topic marker
    draft_id: str | None  # set when the exchange showed a draft
    outcome: str | None  # what became of that draft; None while nothing has
    entry_id: str | None  # the entry a saved draft became
    receipts: list[dict[str, object]]  # that entry's receipts: what they are, not what they say
    rating: str | None  # the person's thumb on an answer, if any
    is_kind_text: bool  # the answer is the kind text, by its words (D156): shown unrated


class ChatResponse(ResponseModel):
    """A person's thread in one scope: the newest exchanges, or those after a given one."""

    messages: list[ChatMessageResponse]


class TopicResponse(ResponseModel):
    """Ava's memory of the thread starts afresh from here."""

    status: Literal["started"]


class FeedbackResponse(ResponseModel):
    """The thumb is kept; the newest one counts."""

    status: Literal["rated"]
    rating: str  # up or down
