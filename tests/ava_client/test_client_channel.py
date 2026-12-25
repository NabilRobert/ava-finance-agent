"""Every call a front end makes names its channel (X-Ava-Channel), which Ava writes on the
requests the call starts (src/ava/request/channel.py, migration 0069)."""

from typing import get_args

import httpx

from ava.metadata.vocabulary import ChatChannel
from ava.request import channel as ava_channel
from ava_client import AvaClient
from ava_client.channel import CHANNEL_HEADER, CallerChannel


async def test_every_call_names_the_client_s_channel() -> None:
    seen: list[str | None] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get(CHANNEL_HEADER))
        return httpx.Response(200, json={})

    transport = httpx.MockTransport(answer)
    async with httpx.AsyncClient(transport=transport, base_url="http://ava") as http:
        client = AvaClient(http, "caller-key", "whatsapp")
        await client.call("GET", "/v1/anything")
        await client.call("POST", "/v1/anything", body={})
    assert seen == ["whatsapp", "whatsapp"]


def test_the_client_and_ava_name_the_same_header_and_channels() -> None:
    assert CHANNEL_HEADER == ava_channel.CHANNEL_HEADER
    assert set(get_args(CallerChannel)) == {channel.value for channel in ChatChannel}
