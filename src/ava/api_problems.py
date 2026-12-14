"""A holding change Yosan won't keep, answered over HTTP for every route at once.

Registered in api.py (`create_app`), so the holding, draft and kind routes raise the
domain's own errors and FastAPI answers them; no route maps them itself:

- `ChangeProblemError`: a 422 naming the reason (`{"detail": reason}`); the 21st own kind
  (`too_many_kinds`) is a 409, as the limit on holdings is.
- `NoSuchHoldingError`, `NoSuchKindError`: a 404, for an unknown id or another person's.

Raised inside a route's transaction, the error rolls the transaction back on its way out.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ava.custom_holding_kinds import NoSuchKindError
from ava.holding_edits import NoSuchHoldingError
from ava.holding_problems import ChangeProblemError

NOT_FOUND = 404
CONFLICT = 409
UNPROCESSABLE = 422
CONFLICTS = frozenset({"too_many_kinds"})  # a limit reached, not a bad value
NO_SUCH_HOLDING = "no such holding of this person's"
NO_SUCH_KIND = "no such asset kind of this person's"


async def _change_problem(_request: Request, error: Exception) -> JSONResponse:
    reason = error.reason if isinstance(error, ChangeProblemError) else str(error)
    status = CONFLICT if reason in CONFLICTS else UNPROCESSABLE
    return JSONResponse({"detail": reason}, status_code=status)


async def _no_such_holding(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse({"detail": NO_SUCH_HOLDING}, status_code=NOT_FOUND)


async def _no_such_kind(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse({"detail": NO_SUCH_KIND}, status_code=NOT_FOUND)


def answer_problems(app: FastAPI) -> None:
    app.add_exception_handler(ChangeProblemError, _change_problem)
    app.add_exception_handler(NoSuchHoldingError, _no_such_holding)
    app.add_exception_handler(NoSuchKindError, _no_such_kind)
