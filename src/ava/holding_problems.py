"""The one error a holding change Yosan won't keep raises, from a draft, the web's forms or
a person's own kinds (D61). Its own module so the kinds code (src/ava/custom_holding_kinds.py)
and the holding code (src/ava/holding_confirm.py) can both raise it without importing each
other."""


class ChangeProblemError(Exception):
    """A change Yosan won't keep; `reason` tells the front end what to say."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason
