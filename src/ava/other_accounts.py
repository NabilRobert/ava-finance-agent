"""Questions that name someone else's account by an id, answered with a fixed line, not
the model. The router checks this first (ask_router.py, D64); the line is in ask_prompts.py.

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

ID_IN_TEXT = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE
)


def names_another_account(text: str, own_ids: Iterable[uuid.UUID | None]) -> bool:
    """Whether the text holds an ID that isn't one of the asker's own."""
    own = {str(own_id) for own_id in own_ids if own_id is not None}
    return any(found.lower() not in own for found in ID_IN_TEXT.findall(text))
