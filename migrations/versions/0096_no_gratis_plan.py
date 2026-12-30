"""No Gratis plan (D160): the stored plan names allow only 'pribadi'.

The three plan CHECKs (`paid_periods.plan`, `payment_requests.plan`, `kept_payments.plan`)
allowed 'gratis' since 0078, 0079 and 0083, though the API never let anyone sign up for it
(api/payments_models.py: SignUpBody takes Pribadi only). A row that still says 'gratis' was
made by hand, so the upgrade copes with it rather than failing on the new CHECK:

- a paid period for Gratis granted nothing (plan_on reads Pribadi's only): deleted, and a
  request that pointed at it keeps no period, as its foreign key says;
- a request for Gratis had nothing to pay: deleted, with its proofs (their foreign key
  cascades);
- a kept payment for Gratis is a record of money only if it holds some. One with an amount
  stops the upgrade, with what to do, as the books must not lose it; one of 0 is deleted.

The downgrade allows 'gratis' again; the rows the upgrade deleted don't come back.

Written by hand.

Revision ID: 0096
Revises: 0095
"""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0096"
down_revision: str | None = "0095"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, CHECK name), as 0078, 0079 and 0083 made them.
PLAN_CHECKS = (
    ("paid_periods", "paid_plan"),
    ("payment_requests", "payment_plan"),
    ("kept_payments", "kept_payment_plan"),
)
KEPT_MONEY_FOR_GRATIS = (
    "kept payments for the Gratis plan hold money, so 0096 stops rather than delete them: "
    "check them (SELECT * FROM kept_payments WHERE plan = 'gratis' AND amount_minor > 0), "
    "change their plan to 'pribadi' if they were Pribadi's, then upgrade again"
)


def _replace_checks(allowed: str) -> None:
    for table, name in PLAN_CHECKS:
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"plan IN ({allowed})")


def upgrade() -> None:
    with_money = op.get_bind().scalar(
        text("SELECT count(*) FROM kept_payments WHERE plan = 'gratis' AND amount_minor > 0")
    )
    if with_money:
        raise RuntimeError(KEPT_MONEY_FOR_GRATIS)
    op.execute("DELETE FROM kept_payments WHERE plan = 'gratis'")
    op.execute("DELETE FROM paid_periods WHERE plan = 'gratis'")
    op.execute("DELETE FROM payment_requests WHERE plan = 'gratis'")
    _replace_checks("'pribadi'")


def downgrade() -> None:
    _replace_checks("'gratis', 'pribadi'")
