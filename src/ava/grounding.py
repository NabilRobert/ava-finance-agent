"""Citations and the grounding check (A5, phase 4: citations).

The model cites each entry it used as [entry:<id>]. An answer is grounded
when every cited entry was actually retrieved, and an answer built on
retrieved entries cites at least one of them. Help-only answers need no
citation.
"""

import re
import uuid
from dataclasses import dataclass

CITATION = re.compile(r"\[entry:(?P<entry_id>[0-9a-fA-F-]{36})\]")
UNGROUNDED_WARNING = (
    "\n\n⚠️ Ava couldn't tie this answer to your entries. Check the numbers before relying on them."
)


@dataclass(frozen=True)
class Grounding:
    cited: list[uuid.UUID]
    is_grounded: bool


def check_grounding(answer: str, retrieved: set[uuid.UUID]) -> Grounding:
    cited = list(dict.fromkeys(uuid.UUID(match["entry_id"]) for match in CITATION.finditer(answer)))
    cites_only_retrieved = all(entry_id in retrieved for entry_id in cited)
    cites_when_it_should = bool(cited) or not retrieved
    return Grounding(cited=cited, is_grounded=cites_only_retrieved and cites_when_it_should)
