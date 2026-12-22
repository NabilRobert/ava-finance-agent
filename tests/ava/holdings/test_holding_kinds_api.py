"""A person's own asset kinds over Yosan's API (D61): capitalised names, compared ignoring
case, never a fixed kind's in any language; at most 20; a look from the web's set; only with
assets on; and one person's never reach another."""

from ava.holdings.custom_holding_kinds import MAX_CUSTOM_KINDS
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import add_kind, kinds_path, person_with_assets


async def test_a_new_kind_is_capitalised_and_listed_with_the_fixed_kinds_and_the_choices(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        added = await add_kind(client, user_id)
        listed = (await client.get(kinds_path(user_id), headers=headers())).json()
    assert added.status_code == 201
    assert added.json()["kind"]["name"] == "Saham Indonesia"
    assert [(each["name"], each["holding_count"]) for each in listed["custom"]] == [
        ("Saham Indonesia", 0)
    ]
    assert listed["fixed"]["owed"] == ["loan", "other"]
    assert "loan" not in listed["fixed"]["owned"] and "gold" in listed["fixed"]["owned"]
    assert "trending-up" in listed["icons"] and "teal" in listed["colours"]
    assert listed["max_custom"] == MAX_CUSTOM_KINDS


async def test_a_kind_made_without_a_look_takes_the_next_colour_and_the_tag(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        body = {"name": "kripto", "side": "owned"}
        added = await client.post(kinds_path(user_id), json=body, headers=headers())
    kind = added.json()["kind"]
    assert (kind["colour"], kind["icon"]) == ("gold", "tag")


async def test_a_name_is_taken_whatever_its_case(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await add_kind(client, user_id)
        again = await add_kind(client, user_id, name="SAHAM indonesia", side="owed")
    assert (again.status_code, again.json()["detail"]) == (409, "name_taken")


async def test_a_fixed_kinds_name_in_any_language_or_on_the_web_is_refused(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        refused = [
            await add_kind(client, user_id, name=name) for name in ("emas", "GOLD", "現金", "tunai")
        ]
    assert {(each.status_code, each.json()["detail"]) for each in refused} == {
        (409, "name_is_fixed")
    }


async def test_a_name_with_a_card_number_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        refused = await add_kind(client, user_id, name="kartu 4111111111111111")
    assert (refused.status_code, refused.json()["detail"]) == (422, "sensitive_number")


async def test_a_look_outside_the_set_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        colour = await add_kind(client, user_id, colour="#ff0000")
        icon = await add_kind(client, user_id, icon="skull")
    assert (colour.status_code, colour.json()["detail"]) == (422, "unknown_colour")
    assert (icon.status_code, icon.json()["detail"]) == (422, "unknown_icon")


async def test_the_twenty_first_kind_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        for number in range(MAX_CUSTOM_KINDS):
            assert (await add_kind(client, user_id, name=f"saham {number}")).status_code == 201
        one_more = await add_kind(client, user_id, name="satu lagi")
    assert (one_more.status_code, one_more.json()["detail"]) == (409, "too_many")


async def test_a_change_is_capitalised_keeps_the_side_and_the_rule_on_taken_names(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        saham = (await add_kind(client, user_id)).json()["kind"]
        await add_kind(client, user_id, name="kripto")
        path = kinds_path(user_id, f"/{saham['kind_id']}")
        changed = await client.patch(
            path, json={"name": "saham BEI", "icon": "landmark"}, headers=headers()
        )
        clash = await client.patch(path, json={"name": "KRIPTO"}, headers=headers())
    kind = changed.json()["kind"]
    assert (kind["name"], kind["side"], kind["icon"], kind["colour"]) == (
        "Saham Bei",
        "owned",
        "landmark",
        "teal",
    )
    assert (clash.status_code, clash.json()["detail"]) == (409, "name_taken")


async def test_kinds_need_assets_switched_on(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client, is_on=False)
        listed = await client.get(kinds_path(user_id), headers=headers())
        added = await add_kind(client, user_id)
    assert (listed.status_code, listed.json()["reason"]) == (403, "assets_off")
    assert (added.status_code, added.json()["reason"]) == (403, "assets_off")


async def test_another_persons_kind_is_not_found_nor_listed(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        owner = await person_with_assets(databases, client)
        someone_else = await person_with_assets(databases, client)
        kind_id = (await add_kind(client, owner)).json()["kind"]["kind_id"]
        path = kinds_path(someone_else, f"/{kind_id}")
        changed = await client.patch(path, json={"name": "punyaku"}, headers=headers())
        deleted = await client.delete(path, params={"move_to": "other"}, headers=headers())
        listed = (await client.get(kinds_path(someone_else), headers=headers())).json()
    assert (changed.status_code, deleted.status_code) == (404, 404)
    assert listed["custom"] == []


async def test_a_name_postgres_lowers_alike_is_taken_not_a_crash(databases: Databases) -> None:
    # Python lowers "İ" (capital dotted I) to "i" plus a combining dot; Postgres, whose
    # unique index decides, lowers it to a plain "i".
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await add_kind(client, user_id, name="istanbul")
        again = await add_kind(client, user_id, name="İstanbul")
    assert (again.status_code, again.json()["detail"]) == (409, "name_taken")


async def test_a_name_with_hidden_or_wide_letters_is_read_as_it_looks(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        hidden_fixed = await add_kind(client, user_id, name="tabungan\u200b")
        wide_fixed = await add_kind(client, user_id, name="\uff25\uff4d\uff41\uff53")
        only_hidden = await add_kind(client, user_id, name="\u200b")
        await add_kind(client, user_id, name="kripto")
        hidden_twin = await add_kind(client, user_id, name="kripto\u2060")
    answers = [
        (each.status_code, each.json().get("detail"))
        for each in (hidden_fixed, wide_fixed, only_hidden, hidden_twin)
    ]
    assert answers == [
        (409, "name_is_fixed"),
        (409, "name_is_fixed"),
        (422, "bad_name"),
        (409, "name_taken"),
    ]


async def test_a_kind_renamed_to_a_form_postgres_lowers_alike_is_not_taken_by_itself(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind = (await add_kind(client, user_id, name="istanbul")).json()["kind"]
        path = kinds_path(user_id, f"/{kind['kind_id']}")
        renamed = await client.patch(path, json={"name": "İstanbul"}, headers=headers())
    assert (renamed.status_code, renamed.json()["kind"]["name"]) == (200, "İstanbul")


# A zero-width joiner glues an emoji sequence into one picture; between letters it is hidden.
FAMILY = "\U0001f468‍\U0001f469‍\U0001f467"  # 👨‍👩‍👧, one family
RAINBOW_FLAG = "\U0001f3f3️‍\U0001f308"  # 🏳️‍🌈, one flag


async def test_a_name_with_a_joined_emoji_keeps_it_as_typed(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        family = await add_kind(client, user_id, name=f"keluarga {FAMILY}")
        flag = await add_kind(client, user_id, name=f"pride {RAINBOW_FLAG}")
        await add_kind(client, user_id, name="kripto")
        joined_letters = await add_kind(client, user_id, name="krip‍to")
    names = [each.json()["kind"]["name"] for each in (family, flag)]
    assert (names, joined_letters.json().get("detail")) == (
        [f"Keluarga {FAMILY}", f"Pride {RAINBOW_FLAG}"],
        "name_taken",
    )
