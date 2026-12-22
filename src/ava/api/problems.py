"""A change Yosan won't keep, answered over HTTP for every route at once.

Registered in api/app.py (`create_app`), so the holding, draft, kind and category routes raise
the domain's own errors and FastAPI answers them; no route maps them itself:

- `ChangeProblemError`: `{"detail": reason}`, a 409 when it clashes with what is already
  there (a name taken or fixed, the list full), else a 422. Both own lists, categories and
  asset kinds, use the same reasons, so the web and the bot read them one way.
- `NoSuchHoldingError`, `NoSuchKindError`, `NoSuchCategoryError`: a 404, for an unknown id
  or another person's.

Raised inside a route's transaction, the error rolls the transaction back on its way out.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ava.entries.custom_categories import NoSuchCategoryError
from ava.holdings.custom_holding_kinds import NoSuchKindError
from ava.holdings.edits import NoSuchHoldingError
from ava.lists.change_problems import ChangeProblemError

NOT_FOUND = 404
CONFLICT = 409
UNPROCESSABLE = 422
CONFLICTS = frozenset({"name_taken", "name_is_fixed", "too_many"})  # not a bad value
NO_SUCH_HOLDING = "no such holding of this person's"
NO_SUCH_KIND = "no such asset kind of this person's"
NO_SUCH_CATEGORY = "no such category of this owner's"


async def _change_problem(_request: Request, error: Exception) -> JSONResponse:
    reason = error.reason if isinstance(error, ChangeProblemError) else str(error)
    status = CONFLICT if reason in CONFLICTS else UNPROCESSABLE
    return JSONResponse({"detail": reason}, status_code=status)


async def _no_such_holding(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse({"detail": NO_SUCH_HOLDING}, status_code=NOT_FOUND)


async def _no_such_kind(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse({"detail": NO_SUCH_KIND}, status_code=NOT_FOUND)


async def _no_such_category(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse({"detail": NO_SUCH_CATEGORY}, status_code=NOT_FOUND)


def answer_problems(app: FastAPI) -> None:
    app.add_exception_handler(ChangeProblemError, _change_problem)
    app.add_exception_handler(NoSuchHoldingError, _no_such_holding)
    app.add_exception_handler(NoSuchKindError, _no_such_kind)
    app.add_exception_handler(NoSuchCategoryError, _no_such_category)
