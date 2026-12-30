"""What the draft route adds to its answer because of the message's words: the kind line
beside a draft (D156, kind_line_note.py), or, on "not_an_entry", that Ask answers it as a
complaint about Yosan (D158).

The chats ask their plan reader before Ask, so they must know whose message it is. Only Ava
knows whether the complaint rule is switched off (D157), so Ava says it here, by the same
check Ask makes.
"""

import uuid

from ava.api.kind_line_note import with_kind_line
from ava.api.shared import AvaState
from ava.ask.complaints import complaint_to_answer


async def with_notes(
    state: AvaState, asker: uuid.UUID, text: str, result: dict[str, object]
) -> dict[str, object]:
    """The draft route's answer to `text` from `asker`, with what its words call for."""
    if result.get("status") != "not_an_entry":
        return await with_kind_line(state.engine, asker, text, result)
    services = state.services
    rules_off = await services.rule_switches.rules_off(state.engine)
    if complaint_to_answer(text, is_reports_on=services.reports_on, rules_off=rules_off) is None:
        return result
    return {**result, "is_complaint": True}
