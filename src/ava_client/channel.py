"""Which front end calls Ava: each AvaClient names its channel on every call, and Ava
writes it on the requests the call starts (src/ava/request/channel.py), for the channel
tag on Yosan at work."""

from typing import Final, Literal

CallerChannel = Literal["telegram", "web", "whatsapp"]
"""Ava's ChatChannel values: tests/ava_client/test_client_channel.py keeps them the same."""
CHANNEL_HEADER: Final = "X-Ava-Channel"  # Ava's CHANNEL_HEADER, kept the same by that test
