"""The admin's Telegram alert for each new report (D98), through the shared alert sender
(`pipeline/alerts.py`), so it goes where every other alert goes and is only logged while
the bot token or the admin's id is missing.

It names the kind, the channel, the report's reference and how many wait, never the text: the text
stays in Yosan's database, where the inbox shows it. The route sends it as a background
task, after the answer has left, so a slow Telegram never holds the person's report up; a
send that fails is logged and dropped.
"""

import logging
from dataclasses import dataclass

from aiogram.exceptions import TelegramAPIError

from ava.reports.vocabulary import ReportChannel, ReportKind
from pipeline.alerts import Alerts

logger = logging.getLogger(__name__)

KIND_WORDS: dict[ReportKind, str] = {
    ReportKind.BUG: "bug report",
    ReportKind.IDEA: "idea",
    ReportKind.CODE: "sign-in code report (codes to that inbox are paused for a day)",
}
CHANNEL_WORDS: dict[ReportChannel, str] = {
    ReportChannel.WEB: "on the web",
    ReportChannel.TELEGRAM: "on Telegram",
    ReportChannel.WHATSAPP: "on WhatsApp",
    ReportChannel.EMAIL: "from a code email",
}


@dataclass(frozen=True)
class ReportAlert:
    """What the admin is told about one new report."""

    reference: str  # the report's own code, as the inbox and the person see it
    kind: ReportKind
    channel: ReportChannel
    waiting: int  # new reports in the inbox, this one included


def alert_text(alert: ReportAlert) -> str:
    """Plain text: nothing in it can turn into markup."""
    return (
        f"📝 New {KIND_WORDS[alert.kind]} {CHANNEL_WORDS[alert.channel]} (#{alert.reference}). "
        f"{alert.waiting} new in Admin → Reports."
    )


def tell_admin(alerts: Alerts, alert: ReportAlert) -> None:
    """Sends the alert; a failure is logged with its type only, as alerts' errors can carry
    addresses."""
    try:
        alerts.send(alert_text(alert))
    except (TelegramAPIError, OSError, TimeoutError) as error:
        logger.warning("report_alert_failed error_type=%s", type(error).__name__)
