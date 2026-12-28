"""The admin's income from the plans (D143). The work is in ava/payments/income.py.

GET /v1/admin/payments/income       per month: how many payments and their sum
GET /v1/admin/payments/income.csv   one line per payment, to download

Both keys, as on every admin route, and never cached: the file holds names. No chat command
reads either.
"""

from datetime import date
from typing import Final

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict

from ava.api.payments import NO_STORE
from ava.api.people import admin_only
from ava.api.shared import state_of
from ava.payments.income import INCOME_FILE, income_by_month, income_csv, income_lines

router = APIRouter(prefix="/v1/admin/payments", dependencies=[Depends(admin_only)])
# utf-8-sig's mark tells Excel the file is UTF-8, so a name keeps its accents.
CSV_ENCODING: Final = "utf-8-sig"


class MonthIncomeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    first_day: date  # of the month, on the admin's calendar (WIB)
    currency: str
    payments: int  # approved in that month, less the undone and the returned
    amount_minor: int  # whole rupiah
    returned_payments: int  # approved in that month and sent back, in neither number above
    returned_minor: int


class IncomeResponse(BaseModel):
    months: list[MonthIncomeResponse]  # newest first; a month with no approval is left out


@router.get("/income", response_model=IncomeResponse)
async def income(request: Request, response: Response) -> IncomeResponse:
    response.headers.update(NO_STORE)
    async with state_of(request).engine.connect() as connection:
        months = income_by_month(await income_lines(connection))
    return IncomeResponse(months=[MonthIncomeResponse.model_validate(each) for each in months])


@router.get("/income.csv")
async def income_file(request: Request) -> Response:
    async with state_of(request).engine.connect() as connection:
        content = income_csv(await income_lines(connection))
    disposition = {"Content-Disposition": f'attachment; filename="{INCOME_FILE}"'}
    return Response(content.encode(CSV_ENCODING), 200, NO_STORE | disposition, "text/csv")
