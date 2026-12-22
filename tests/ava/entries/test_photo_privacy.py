"""A photo reaches only its owner (real-data gate, line 2; docs/real-data-gate.md).

The model answering a question gets a photo's id at most, never the image; the admin's
console never lists or opens anyone's photo. Storage and the pipeline's side are covered
in tests/ava/entries/test_attach.py.
"""

import json
import uuid
from collections.abc import AsyncGenerator, AsyncIterator
from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelMessagesTypeAdapter
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

from tests.conftest import Databases
from tests.support.ava_client import add_person, attach_form, ava_client, headers, jpeg
from tests.support.scripted_model import services_with, tool_results
from tests.support.web_harness import (
    ADMIN_TELEGRAM_ID,
    Web,
    ava_http,
    save_by_form,
    sign_in_approved,
    web_for,
)

PERSON_ID = 4242
NOT_FOUND = 404
# How image bytes begin once base64-encoded: JPEG (FF D8 FF) and RIFF, which WebP is.
IMAGE_STARTS = ("/9j/", "UklGR")
# How pydantic-ai names the parts that carry media to a model.
MEDIA_KINDS = ('"kind":"binary"', '"kind":"image-url"', '"kind":"document-url"')


def _photo_asking_model(entry_id: str, seen: list[ModelMessage]) -> FunctionModel:
    """Finds December's entries, asks for their photos, then answers; keeps what it was sent."""

    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        seen[:] = messages
        results = tool_results(messages)
        if not results:
            arguments = {"date_from": "2026-12-01", "date_to": "2026-12-31"}
            yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps(arguments))}
        elif len(results) == 1:
            arguments = {"entry_ids": [entry_id]}
            yield {0: DeltaToolCall(name="list_photos", json_args=json.dumps(arguments))}
        else:
            yield f"Groceries, 125,000 IDR [entry:{entry_id}]"

    return FunctionModel(stream_function=stream)


async def test_the_model_gets_a_photos_id_never_the_image(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await add_person(databases.app)
    form = attach_form(user_id)
    seen: list[ModelMessage] = []
    services = services_with(_photo_asking_model(form["entry_id"], seen))
    async with ava_client(databases.app, services, files_dir=tmp_path) as client:
        attached = await client.post(
            "/v1/attachments",
            data=form,
            files={"file": ("receipt.jpg", jpeg(), "image/jpeg")},
            headers=headers(),
        )
        question = {"user_id": str(user_id), "question": "What did I buy on 1 December?"}
        await client.post("/v1/questions", json=question, headers=headers())
    sent = ModelMessagesTypeAdapter.dump_json(seen).decode()
    assert attached.json()["attachment_id"] in sent  # the photo was there, by its id
    assert not [kind for kind in MEDIA_KINDS if kind in sent]
    assert not [start for start in IMAGE_STARTS if start in sent]


@pytest.fixture
async def web(databases: Databases, tmp_path: Path) -> AsyncGenerator[Web]:
    async with ava_http(databases, tmp_path) as ava, web_for(ava) as harness:
        yield harness


@pytest.fixture
async def admin(web: Web) -> AsyncGenerator[Web]:
    async with web_for(web.ava) as console:
        await console.sign_in(ADMIN_TELEGRAM_ID)
        yield console


async def _attach_a_receipt(web: Web) -> str:
    entry = await save_by_form(web)
    await web.browser.post(
        "/api/attachments",
        data={"entry": json.dumps(entry)},
        files={"file": ("receipt.jpg", jpeg(800, 600), "image/jpeg")},
        headers=web.change_headers(),
    )
    listed = (await web.browser.get("/api/entries")).json()
    return str(listed["entries"][0]["receipts"][0]["attachment_id"])


async def test_the_admin_console_never_lists_or_opens_a_persons_photo(web: Web, admin: Web) -> None:
    await sign_in_approved(web, admin, PERSON_ID)
    attachment_id = await _attach_a_receipt(web)
    assert uuid.UUID(attachment_id)  # the person's own receipt list shows it
    for path in ("/api/admin/activity", "/api/admin/people", "/api/admin/approvals"):
        console = await admin.browser.get(path)
        assert console.status_code == 200, path
        assert attachment_id not in console.text, path
    opened = await admin.browser.get(f"/api/attachments/{attachment_id}")
    assert opened.status_code == NOT_FOUND
