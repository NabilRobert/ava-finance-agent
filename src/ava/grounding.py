"""Citations and the grounding check (A5, phase 4: citations).

The model cites each entry it used as [entry:<id>], and each holding as
[holding:<id>] (A4). An answer is grounded when everything it cites was actually
retrieved, and an answer built on retrieved entries or holdings cites at least one
of them. Help-only answers need no citation.
"""

import re
import uuid
from dataclasses import dataclass

from ava.languages import message_language

CITATION = re.compile(r"\[(?:entry|holding):(?P<cited_id>[0-9a-fA-F-]{36})\]")
# Added under an answer that fails the check, in the answer's own language (D41).
UNGROUNDED_WARNINGS = {
    "en": "\n\n⚠️ Yosan couldn't tie this answer to your entries. "
    "Check the numbers before relying on them.",
    "id": "\n\n⚠️ Yosan tidak bisa mengaitkan jawaban ini dengan catatanmu. "
    "Cek lagi angkanya sebelum memakainya.",
    "ja": "\n\n⚠️ Yosan はこの回答をあなたの記録に結びつけられませんでした。"
    "数字を確かめてからお使いください。",
}


def ungrounded_warning(answer: str) -> str:
    return UNGROUNDED_WARNINGS[message_language(answer)]


@dataclass(frozen=True)
class Grounding:
    cited: list[uuid.UUID]
    is_grounded: bool


def check_grounding(answer: str, retrieved: set[uuid.UUID]) -> Grounding:
    cited = list(dict.fromkeys(uuid.UUID(match["cited_id"]) for match in CITATION.finditer(answer)))
    cites_only_retrieved = all(entry_id in retrieved for entry_id in cited)
    cites_when_it_should = bool(cited) or not retrieved
    return Grounding(cited=cited, is_grounded=cites_only_retrieved and cites_when_it_should)
