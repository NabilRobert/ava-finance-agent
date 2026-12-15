"""The one error a change Yosan won't keep raises: to a holding, from a draft or the web's
forms, or to a person's own list, their categories (D60) or asset kinds (D61). Its own module
so the list and holding code can all raise it without importing each other; api_problems.py
answers it the same way for every route."""


class ChangeProblemError(Exception):
    """A change Yosan won't keep; `reason` tells the front end what to say."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason
