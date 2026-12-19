"""WhatsApp's own pace (D70): replies wait under 20 a minute, everyone together, and strangers
get half of that, not the bot's Telegram numbers (D67)."""

import pytest

from whatsapp.limits import ALL_STRANGERS, REPLIES_PER_MINUTE, ChatLimits, ReplyPace


class Waited(Exception):
    """Stops the pace's wait, so the test sees how long it would have slept."""


async def test_replies_under_the_pace_go_at_once() -> None:
    pace = ReplyPace()
    for _ in range(REPLIES_PER_MINUTE):
        await pace.wait_for_room()


async def test_the_reply_past_the_pace_waits_for_the_minute_to_open() -> None:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        raise Waited

    pace = ReplyPace(sleep=sleep)
    for _ in range(REPLIES_PER_MINUTE):
        await pace.wait_for_room()
    with pytest.raises(Waited):
        await pace.wait_for_room()
    assert 55 < waits[0] <= 60


def test_strangers_together_get_half_of_whatsapps_pace() -> None:
    strangers = ChatLimits().strangers
    allowed = [
        strangers.may_reply(f"stranger-{number}@lid") for number in range(REPLIES_PER_MINUTE)
    ]
    assert strangers.all_newcomers == ALL_STRANGERS
    assert allowed.count(True) == REPLIES_PER_MINUTE // 2
