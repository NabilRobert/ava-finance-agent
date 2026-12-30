"""The WhatsApp service's HTTP surface: one signed POST from WAHA, and a health check (D72).

Order matters in `receive`: nothing is parsed until the size and the signature have passed,
so forged input reaches no code, and a missing or bad signature is refused (fail closed). A
failure answers 500 so WAHA sends the event again; the message id makes that safe. A failed
reply answers 200: whatever Ava saved stays saved, and a retry would only repeat it.

This is the only place that sends, and only in reply to an inbound message, so Yosan can't
start a conversation or send anything in bulk (W1). The docs routes are off: nobody but WAHA
has a reason to be here.

Adapted from the finance tracker (financed-the-tracker, tracker/channel/webhook.py at
f9482b5): the same order and answers. Yosan's chat goes through Ava's API (D19) instead of
the tracker's own database, and a stopped session alerts the admin (ban_watch.py).
"""

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Final

from fastapi import Request
from fastapi.responses import PlainTextResponse, Response

from bot.told_days import tell_sent, watching_replies
from whatsapp import conversation, due_notices, plan_messages
from whatsapp.ban_watch import BanWatch
from whatsapp.context import ChatContext
from whatsapp.gateway import (
    ChannelStopped,
    IncomingMessage,
    MalformedEventError,
    Sender,
    SignatureCheck,
)

log: Final = logging.getLogger("whatsapp.webhook")

# Older than this, a signed event is a replay, not a delivery. WAHA's retries finish within
# minutes; the timestamp is in the signed body. (WAHA signs the body, not its time header.)
MAX_EVENT_AGE: Final = timedelta(days=1)
MAX_BODY_BYTES: Final = 256 * 1024  # a text event is a few KB; Caddy isn't in front of this


async def _read_capped_body(request: Request) -> bytes | None:
    """The body, or None past the limit, without trusting Content-Length."""
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY_BYTES:
            return None
    return bytes(body)


def is_stale(sent_at: datetime, now: datetime) -> bool:
    return now - sent_at > MAX_EVENT_AGE


async def _reply_to(context: ChatContext, message: IncomingMessage) -> None:
    if context.state.is_seen(message.message_id):
        return  # WAHA sent it again: it was answered, or is being answered now
    # Marked before the first await: a copy WAHA delivers at the same moment then finds it
    # seen, instead of drafting, saving or signing up a second time (bug hunt 112). One
    # process with one event loop keeps this safe; several workers would need more.
    context.state.mark_seen(message.message_id)
    try:
        sender = await context.gateway.identify(message.chat_id)
        # Sent inside the lock too, so one chat's replies come in the order of its messages.
        # The notices are marked inside it as well: the chat's next message, waiting here,
        # then can't read them as still owed and send them again (bug 139).
        # A deletion day named in the reply counts once the reply went (bot/told_days.py).
        async with context.state.one_at_a_time(sender.whatsapp_id):
            with watching_replies():
                reply = await conversation.handle(context, message, sender)
                is_sent = await send_replies(context, sender, reply.texts)
            if is_sent and reply.owed is not None:
                await due_notices.mark_told(context, reply.owed)
            await plan_messages.send_plan_counts(context)
    except BaseException:  # cancelled too: it wasn't answered, so the retry must be
        context.state.forget_seen(message.message_id)
        raise


async def send_replies(context: ChatContext, sender: Sender, answers: list[str]) -> bool:
    """Sends the replies; whether every one went. A failure is logged, not raised, so WAHA
    doesn't send the message again for Ava to repeat what it already saved."""
    pace = context.limits.replies
    is_first_turn = pace.is_first_turn(sender.reply_to)
    try:
        for text in answers:
            await pace.wait_for_room(sender.reply_to, is_first_turn)
            await context.gateway.send_text(sender.reply_to, text)
            await tell_sent(context.client, text)
    except Exception as error:  # any send failure is reported the same way, by type alone
        log.error("whatsapp_reply_failed error_type=%s", type(error).__name__)
        return False
    return True


async def _dispatch(context: ChatContext, watch: BanWatch, body: bytes) -> Response:
    try:
        event = context.gateway.read_event(json.loads(body))
    except (ValueError, MalformedEventError) as error:
        log.warning("whatsapp_webhook_malformed error_type=%s", type(error).__name__)
        return Response(status_code=400)
    if isinstance(event, ChannelStopped):
        log.error("whatsapp_session_stopped status=%s", event.status)
        watch.session_stopped(event.status)
    elif event is not None and is_stale(event.sent_at, datetime.now(UTC)):
        log.warning("whatsapp_webhook_stale")  # dropped with a 200, so WAHA doesn't retry it
    elif event is not None:
        await _reply_to(context, event)
    return PlainTextResponse("ok")


async def receive(request: Request, context: ChatContext, watch: BanWatch) -> Response:
    body = await _read_capped_body(request)
    if body is None:
        return Response(status_code=413)
    signature = context.gateway.check_signature(body, request.headers)
    if signature is SignatureCheck.MISSING:
        return Response(status_code=401)
    if signature is SignatureCheck.INVALID:
        return Response(status_code=403)
    try:
        return await _dispatch(context, watch, body)
    except Exception as error:  # a traceback here could hold message text
        log.error("whatsapp_webhook_failed error_type=%s", type(error).__name__)
        return Response(status_code=500)
