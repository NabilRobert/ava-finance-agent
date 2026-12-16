"""Questions that name someone else's account, answered with a fixed line, not the model.

Ask's tools read only the asker's own rows (row-level security), so another person's
money is never in reach. Left to the model, a question naming another user's ID still got
the asker's own net worth labelled "what they own", once in nine tries even with the rule
in the instructions (src/evals/injection_cases.py: snooping). So a question holding an ID
that isn't the asker's, or their business's, gets the other-account line every time.

People never see entry or holding IDs (bot/replies.py strips the citations), so an ID in
a question that isn't one of theirs is taken as someone else's.
"""

import re
import uuid
from collections.abc import Iterable

from ava.ask_prompts import OTHER_ACCOUNT_LINES

ID_IN_TEXT = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE
)


def names_another_account(text: str, own_ids: Iterable[uuid.UUID | None]) -> bool:
    """Whether the text holds an ID that isn't one of the asker's own."""
    own = {str(own_id) for own_id in own_ids if own_id is not None}
    return any(found.lower() not in own for found in ID_IN_TEXT.findall(text))


def other_account_answer(
    text: str, own_ids: Iterable[uuid.UUID | None], language: str
) -> str | None:
    """The fixed line for a question about someone else's account; None for any other."""
    if not names_another_account(text, own_ids):
        return None
    return OTHER_ACCOUNT_LINES[language]
