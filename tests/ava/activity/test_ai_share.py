"""How many questions needed the AI, and which (D150): the groups, the window's counts on
Yosan at work, the drafts' line, the label on each question and the filter to the AI's.

Every row here is made up for the test.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TypedDict

import httpx

from ava.activity.ai_groups import ROUTE_GROUPS, AiGroup, group_of
from ava.metadata.tables import request_channels, request_routes, requests, steps
from ava.metadata.vocabulary import RequestStatus, Route

from ...conftest import Databases
from ...support.activity_json import ActivityJson, AiShareJson
from ...support.ava_client import add_person, admin_headers, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

DASHBOARD = "/v1/admin/activity"
HISTORY = "/v1/admin/activity/history"
NOW = datetime.now(UTC)
SOMEONE = uuid.uuid4()
SOMEONE_ELSE = uuid.uuid4()
MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


class ListedJson(TypedDict):
    """A listed request as these tests read it: its details are null unless they may show."""

    request_id: str
    kind: str
    ai_group: str | None
    details: dict[str, object] | None


class HistoryJson(TypedDict):
    requests: list[ListedJson]


@dataclass(frozen=True)
class Ran:
    """One made-up request: what Ava would have stored about it."""

    kind: str = "ask"
    route: Route | None = None
    cache_hit: bool | None = False
    status: str = "succeeded"
    step: str | None = None  # the one step it ran, if any
    user_id: uuid.UUID = SOMEONE
    channel: str | None = "telegram"


async def _stored(databases: Databases, ran: Ran) -> uuid.UUID:
    request_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            requests.insert().values(
                request_id=request_id, user_id=ran.user_id, kind=ran.kind, status=ran.status,
                cache_hit=ran.cache_hit, started_at=NOW, finished_at=NOW, schema_version=1,
                updated_at=NOW,
            )
        )  # fmt: skip
        if ran.route is not None:
            await connection.execute(
                request_routes.insert().values(request_id=request_id, route=ran.route)
            )
        if ran.channel is not None:
            row = {"request_id": request_id, "channel": ran.channel}
            await connection.execute(request_channels.insert().values(row))
        if ran.step is not None:
            await connection.execute(
                steps.insert().values(
                    step_id=uuid.uuid4(), request_id=request_id, attempt=1, step_kind=ran.step,
                    status="succeeded", latency_ms=1, input_tokens=0, output_tokens=0,
                    estimated_cost_microusd=0, started_at=NOW, schema_version=1, updated_at=NOW,
                )
            )  # fmt: skip
    return request_id


async def _share(client: httpx.AsyncClient, **params: str) -> AiShareJson:
    response = await client.get(DASHBOARD, params=params, headers=admin_headers())
    assert response.status_code == 200, response.text
    page: ActivityJson = response.json()
    return page["ai_share"]


async def _history(client: httpx.AsyncClient, **params: str) -> HistoryJson:
    response = await client.get(HISTORY, params=params, headers=admin_headers())
    assert response.status_code == 200, response.text
    return response.json()


def _counts(share: AiShareJson) -> dict[str, int]:
    return {row["group"]: row["count"] for row in share["groups"]}


def test_every_route_belongs_to_one_group() -> None:
    assert set(ROUTE_GROUPS) == set(Route)


def test_a_cached_answer_did_not_use_the_ai() -> None:
    assert group_of(Route.AGENT, True, RequestStatus.SUCCEEDED, False) is AiGroup.CACHE


def test_a_question_stopped_before_the_model_did_not_use_it() -> None:
    assert group_of(Route.AGENT, False, RequestStatus.REFUSED, False) is AiGroup.REFUSED


def test_a_refused_question_is_refused_on_every_route_but_small_talk() -> None:
    for route in (Route.PLAIN_QUESTION, Route.ABOUT_HOW, Route.HOLDING_VALUE):
        assert group_of(route, False, RequestStatus.REFUSED, False) is AiGroup.REFUSED
    assert group_of(Route.GREETING, False, RequestStatus.REFUSED, False) is AiGroup.SMALL_TALK


def test_a_question_the_model_tried_and_failed_used_it() -> None:
    assert group_of(Route.AGENT, False, RequestStatus.FAILED, True) is AiGroup.AI


def test_a_fixed_line_is_without_ai_though_it_has_a_generate_step() -> None:
    assert group_of(Route.HELP_DELETE, False, RequestStatus.SUCCEEDED, True) is AiGroup.FIXED


def test_a_holdings_answer_used_the_ai_since_a_model_writes_its_sentence() -> None:
    assert group_of(Route.HOLDINGS_LIST, False, RequestStatus.SUCCEEDED, True) is AiGroup.AI


def test_a_question_with_no_route_is_unknown() -> None:
    assert group_of(None, False, RequestStatus.SUCCEEDED, True) is AiGroup.UNKNOWN


async def test_the_window_counts_each_group_and_keeps_small_talk_out(databases: Databases) -> None:
    for ran in (
        Ran(route=Route.AGENT, step="generate"),
        Ran(route=Route.AGENT, cache_hit=True),
        Ran(route=Route.PLAIN_QUESTION),
        Ran(route=Route.GREETING),
        Ran(route=Route.ABOUT_WHAT, step="generate"),
        Ran(route=Route.SECRETS),
        Ran(),
    ):
        await _stored(databases, ran)
    async with ava_client(databases.app) as client:
        share = await _share(client)
    expected = {
        "ai": 1,
        "cache": 1,
        "plain": 1,
        "small_talk": 1,
        "fixed": 1,
        "refused": 1,
        "unknown": 1,
    }
    assert _counts(share) == expected
    outside = {row["group"] for row in share["groups"] if not row["in_share"]}
    assert outside == {"small_talk", "unknown"}


async def test_the_drafts_line_counts_those_whose_category_a_model_chose(
    databases: Databases,
) -> None:
    await _stored(databases, Ran(kind="draft", cache_hit=None, step="categorise"))
    await _stored(databases, Ran(kind="draft", cache_hit=None, step="parse"))
    async with ava_client(databases.app) as client:
        share = await _share(client)
    assert (share["drafts"], share["drafts_with_ai"]) == (2, 1)


async def test_an_empty_window_counts_nothing(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        share = await _share(client)
    assert set(_counts(share).values()) == {0}


async def test_the_share_follows_the_person_and_the_channel(databases: Databases) -> None:
    await _stored(databases, Ran(route=Route.AGENT, step="generate"))
    await _stored(databases, Ran(route=Route.AGENT, step="generate", user_id=SOMEONE_ELSE))
    await _stored(databases, Ran(route=Route.AGENT, step="generate", channel="whatsapp"))
    async with ava_client(databases.app) as client:
        mine = await _share(client, user_id=str(SOMEONE))
        whatsapp = await _share(client, channel="whatsapp")
    assert (_counts(mine)["ai"], _counts(whatsapp)["ai"]) == (2, 1)


async def test_only_ai_lists_only_the_questions_a_model_answered(databases: Databases) -> None:
    by_model = await _stored(databases, Ran(route=Route.AGENT, step="generate"))
    await _stored(databases, Ran(route=Route.AGENT, cache_hit=True, step="generate"))
    await _stored(databases, Ran(route=Route.HELP_RECEIPT, step="generate"))
    await _stored(databases, Ran(kind="draft", cache_hit=None, step="categorise"))
    async with ava_client(databases.app) as client:
        listed = (await _history(client, only_ai="true"))["requests"]
    assert [(row["request_id"], row["ai_group"]) for row in listed] == [(str(by_model), "ai")]


async def test_the_label_shows_without_the_text_of_someone_elses_question(
    databases: Databases,
) -> None:
    await _stored(databases, Ran(route=Route.HELP_DELETE, step="generate"))
    await _stored(databases, Ran(kind="draft", cache_hit=None, step="parse"))
    async with ava_client(databases.app) as client:
        listed = (await _history(client, viewer_user_id=str(uuid.uuid4())))["requests"]
    labels = {(row["kind"], row["ai_group"], row["details"] is None) for row in listed}
    assert labels == {("ask", "fixed", True), ("draft", None, True)}


async def test_a_question_asked_for_real_is_labelled_by_how_it_was_answered(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    answering = services_with(scripted_model(MARCH, lambda _results: "Toko Kenanga: Rp350.000."))
    async with ava_client(databases.app, answering) as client:
        for question in ("halo", "Berapa ke Toko Kenanga bulan Maret?"):
            body = {"user_id": str(user_id), "question": question}
            response = await client.post("/v1/questions", json=body, headers=headers())
            assert response.status_code == 200, response.text
        listed = (await _history(client))["requests"]
    assert [row["ai_group"] for row in listed] == ["ai", "small_talk"]  # newest first


async def test_the_share_is_refused_without_the_admin_key(databases: Databases) -> None:
    await _stored(databases, Ran(route=Route.AGENT, step="generate"))
    async with ava_client(databases.app) as client:
        response = await client.get(DASHBOARD, headers=admin_headers(admin_key=None))
    assert response.status_code == 401
    assert "ai_share" not in response.text
