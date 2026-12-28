"""What the payment routes need from the server's settings (D133)."""

from dataclasses import dataclass
from datetime import date

from ava.payments.bank import BankAccount, bank_account
from ava.settings import AvaSettings


@dataclass(frozen=True)
class PaymentsSetup:
    starts_on: date | None = None  # PLANS_START_ON; None: plans are off, so nobody can sign up
    account: BankAccount | None = None  # None: not filled in, so paying isn't available yet


def payments_setup(settings: AvaSettings) -> PaymentsSetup:
    return PaymentsSetup(settings.plans_start_on, bank_account(settings))
