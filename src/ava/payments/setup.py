"""What the payment routes need from the server's settings (D133, D141)."""

from dataclasses import dataclass
from datetime import date

from ava.payments.bank import BankAccount, bank_account
from ava.settings import AvaSettings
from pipeline.alerts import Alerts, telegram_alerts
from pipeline.settings import Settings as PipelineSettings


@dataclass(frozen=True)
class PaymentsSetup:
    starts_on: date | None = None  # PLANS_START_ON; None: plans are off, so nobody can sign up
    account: BankAccount | None = None  # None: not filled in, so paying isn't available yet
    alerts: Alerts | None = None  # the admin's Telegram; None: no bot token or admin id
    admin_telegram_id: int | None = None  # whose bell rings for a proof; None: nobody's


def payments_setup(settings: AvaSettings) -> PaymentsSetup:
    admin = PipelineSettings()  # the bot token and the admin's id, as every other alert's
    return PaymentsSetup(
        settings.plans_start_on,
        bank_account(settings),
        telegram_alerts(admin),
        admin.admin_telegram_id,
    )
