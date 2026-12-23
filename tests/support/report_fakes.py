"""Reports switched on for a test (D98): Ava's setup with alerts kept in a list."""

from ava.api.shared import ReportsSetup

TEST_VERSION = "139d43a"


class RecordedAlerts:
    """Alerts kept in a list instead of sent."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> None:
        self.sent.append(text)


def reports_on(alerts: RecordedAlerts | None = None) -> ReportsSetup:
    return ReportsSetup(TEST_VERSION, alerts or RecordedAlerts())
