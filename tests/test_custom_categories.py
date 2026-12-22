"""People's own categories over Yosan's API (D60): capitalised names, compared ignoring
case, never a built-in's; at most 20; colours and icons from the web's set; and one
person's never reach another."""

import uuid

import httpx

from ava.entries.custom_categories import MAX_CUSTOM_CATEGORIES
from ava_client.categories import CategoriesResponse
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers

KOPI = {"name": "kopi  SUSU", "direction": "spending", "colour": "gold", "icon": "coffee"}


async def add(client: httpx.AsyncClient, user_id: uuid.UUID, **fields: str) -> httpx.Response:
    body = {"user_id": str(user_id), **KOPI, **fields}
    return await client.post("/v1/categories", json=body, headers=headers())


async def listed(client: httpx.AsyncClient, user_id: uuid.UUID) -> CategoriesResponse:
    params = {"user_id": str(user_id)}
    return (await client.get("/v1/categories", params=params, headers=headers())).json()


async def test_a_new_category_is_capitalised_and_listed_with_the_choices(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        added = (await add(client, user_id)).json()
        shown = await listed(client, user_id)
    assert added["category"]["name"] == "Kopi Susu"
    assert [each["name"] for each in shown["custom"]] == ["Kopi Susu"]
    assert shown["built_in"]["spending"][-1] == "Lainnya"
    assert "gold" in shown["colours"] and "coffee" in shown["icons"]


async def test_a_name_is_taken_whatever_its_case_and_built_ins_are_kept(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await add(client, user_id)
        again = await add(client, user_id, name="KOPI susu")
        built_in = await add(client, user_id, name="makan")
    assert (again.status_code, again.json()["detail"]) == (409, "name_taken")
    assert (built_in.status_code, built_in.json()["detail"]) == (409, "name_is_fixed")


async def test_a_name_with_a_card_number_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        refused = await add(client, user_id, name="kartu 4111111111111111")
    assert (refused.status_code, refused.json()["detail"]) == (422, "sensitive_number")


async def test_a_look_outside_the_set_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        colour = await add(client, user_id, colour="#ff0000")
        icon = await add(client, user_id, icon="skull")
    assert (colour.status_code, colour.json()["detail"]) == (422, "unknown_colour")
    assert (icon.status_code, icon.json()["detail"]) == (422, "unknown_icon")


async def test_the_twenty_first_category_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        for number in range(MAX_CUSTOM_CATEGORIES):
            assert (await add(client, user_id, name=f"tabungan {number}")).status_code == 200
        one_more = await add(client, user_id, name="satu lagi")
    assert (one_more.status_code, one_more.json()["detail"]) == (409, "too_many")


async def test_a_rename_is_capitalised_and_keeps_the_rule_on_taken_names(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        kopi = (await add(client, user_id)).json()["category"]
        await add(client, user_id, name="teh")
        url = f"/v1/categories/{kopi['category_id']}"
        renamed = await client.patch(
            url, json={"user_id": str(user_id), "name": "ngopi"}, headers=headers()
        )
        clash = await client.patch(
            url, json={"user_id": str(user_id), "name": "TEH"}, headers=headers()
        )
    assert renamed.json()["category"]["name"] == "Ngopi"
    assert (clash.status_code, clash.json()["detail"]) == (409, "name_taken")


async def test_one_person_s_categories_never_reach_another(databases: Databases) -> None:
    owner, stranger = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        kopi = (await add(client, owner)).json()["category"]
        theirs = await listed(client, stranger)
        url = f"/v1/categories/{kopi['category_id']}"
        changed = await client.patch(
            url, json={"user_id": str(stranger), "name": "x"}, headers=headers()
        )
        params = {"user_id": str(stranger), "move_to": "Lainnya"}
        deleted = await client.delete(url, params=params, headers=headers())
    assert theirs["custom"] == []
    assert (changed.status_code, deleted.status_code) == (404, 404)


async def test_one_added_without_a_look_takes_the_next_colour_and_the_tag(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    body = {"user_id": str(user_id), "direction": "spending"}
    async with ava_client(databases.app) as client:
        first = await client.post(
            "/v1/categories", json={**body, "name": "satu"}, headers=headers()
        )
        second = await client.post(
            "/v1/categories", json={**body, "name": "dua"}, headers=headers()
        )
    looks = [
        (made.json()["category"]["colour"], made.json()["category"]["icon"])
        for made in (first, second)
    ]
    assert looks == [("gold", "tag"), ("teal", "tag")]


async def test_a_name_postgres_lowers_alike_is_taken_not_a_crash(databases: Databases) -> None:
    # Python lowers "İ" (capital dotted I) to "i" plus a combining dot; Postgres, whose
    # unique index decides, lowers it to a plain "i".
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await add(client, user_id, name="istanbul")
        again = await add(client, user_id, name="İstanbul")
    assert (again.status_code, again.json()["detail"]) == (409, "name_taken")


async def test_a_name_with_hidden_or_wide_letters_is_read_as_it_looks(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        hidden_built_in = await add(client, user_id, name="makan\u200b")
        wide_built_in = await add(client, user_id, name="\uff2d\uff41\uff4b\uff41\uff4e")
        only_hidden = await add(client, user_id, name="\u200b")
    answers = [
        (each.status_code, each.json().get("detail"))
        for each in (hidden_built_in, wide_built_in, only_hidden)
    ]
    assert answers == [(409, "name_is_fixed"), (409, "name_is_fixed"), (422, "bad_name")]


async def test_a_category_renamed_to_a_form_postgres_lowers_alike_is_not_taken_by_itself(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        category = (await add(client, user_id, name="istanbul")).json()["category"]
        url = f"/v1/categories/{category['category_id']}"
        body = {"user_id": str(user_id), "name": "İstanbul"}
        renamed = await client.patch(url, json=body, headers=headers())
    assert (renamed.status_code, renamed.json()["category"]["name"]) == (200, "İstanbul")


async def test_a_name_with_a_joined_emoji_keeps_it_as_typed(databases: Databases) -> None:
    family = "\U0001f468‍\U0001f469‍\U0001f467"  # 👨‍👩‍👧, one family
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        added = await add(client, user_id, name=f"jajan {family}")
    assert added.json()["category"]["name"] == f"Jajan {family}"
