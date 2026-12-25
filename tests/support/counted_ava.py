"""Ava behind an AvaClient, with a fake model and categoriser that count their calls: for the
tests that check a repeated request (the same idempotency key) costs no second call."""

from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace

from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy.ext.asyncio import AsyncEngine

from ava_client import AvaClient

from .ava_client import CALLER_KEY, ava_client
from .category_client import FakeCategoriser
from .scripted_model import services_with

ANSWER = "Pengeluaranmu bulan ini belum ada."  # the fake model's whole answer


@dataclass
class CountedAva:
    client: AvaClient
    categoriser: FakeCategoriser
    model_calls: list[str] = field(default_factory=list[str])  # one per model request


@asynccontextmanager
async def counted_ava(engine: AsyncEngine) -> AsyncGenerator[CountedAva]:
    categoriser = FakeCategoriser()
    model_calls: list[str] = []

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        model_calls.append("answer")
        yield ANSWER

    services = replace(
        services_with(FunctionModel(stream_function=stream)), categoriser=categoriser
    )
    async with ava_client(engine, services) as http:
        yield CountedAva(AvaClient(http, CALLER_KEY, "whatsapp"), categoriser, model_calls)
