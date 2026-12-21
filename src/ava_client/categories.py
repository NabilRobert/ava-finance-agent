"""People's own categories through Yosan's API (D60), for the bot's 🏷️ buttons and its
"➕ Kategori baru". Kept apart from AvaClient, which is at its size limit; it uses the
client's own `call`, so the caller key and a fresh idempotency key go with every request.

The TypedDicts mirror the Pydantic models of the same name in src/ava/api/ledger_models.py.
"""

from typing import Literal, TypedDict

from ava_client import AvaClient


class CustomCategoryResponse(TypedDict):
    """One of the owner's own categories."""

    category_id: str
    name: str
    direction: Literal["spending", "income"]  # Ava's EntryDirection values
    colour: str
    icon: str


class CategoriesResponse(TypedDict):
    """Every category an entry may go in, and the looks a new one may take."""

    built_in: dict[str, list[str]]  # by direction: "spending", "income"
    custom: list[CustomCategoryResponse]
    colours: list[str]
    icons: list[str]
    max_custom: int


class CategoryAddedResponse(TypedDict):
    """A new category, its name capitalised and its look picked."""

    status: Literal["added"]
    category: CustomCategoryResponse


class CategoryRefusal(TypedDict):
    """Why a category wasn't added."""

    # A reason word such as "name_taken" (src/ava/api/problems.py), or FastAPI's list of
    # field errors for a request that didn't fit; the caller reads it as text either way.
    detail: object


class Categories:
    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def own_names(self, user_id: str, direction: str) -> list[str]:
        """The person's own categories for this direction, in Yosan's order."""
        response = await self._client.call("GET", "/v1/categories", params={"user_id": user_id})
        categories: CategoriesResponse = response.json()
        custom = categories.get("custom", [])
        return [each["name"] for each in custom if each["direction"] == direction]

    async def add(
        self, user_id: str, name: str, direction: str
    ) -> CategoryAddedResponse | CategoryRefusal:
        """The category made, or why not. Yosan picks the look: the next colour in turn and
        the tag icon."""
        body = {"user_id": user_id, "name": name, "direction": direction}
        response = await self._client.call("POST", "/v1/categories", body=body)
        return response.json()
