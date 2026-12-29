"""Questions read from two parts said in any order (D147). "admin" (who) with "beneran"
(doubt) asks whether the account writing is Yosan's own; "nomorku" (the number) with "buat
apa" (why) or "disebar" (shared) asks why the number is needed, who sees it, or whether it
is shared. Each pair
names one case, so a new word in parts.txt reaches every sentence its part is in.

A part alone is a small word ("pulsa admin 2rb" stays an entry), and a doubt beside a plan
word or one of Yosan's things asks about safety in general ("paket ini asli?").
"""

from typing import Final, Literal

from ava.ask.plain_tokens import Token
from ava.parsing.plan_question_lexicon import PARTS, Part, PlanPhrase, PlanTopic

# A plan word or one of Yosan's things, which pairs like a part.
type Said = Part | Literal["own"]
OWN_ROLES: Final = frozenset({"plan_word", "plan_thing"})
PART_NAMED: Final[dict[str, Part]] = {part: part for part in PARTS}
PAIRS: Final[dict[frozenset[Said], tuple[PlanTopic, str | None]]] = {
    frozenset({"who", "doubt"}): (PlanTopic.SAFETY, "real_account"),
    frozenset({"number", "doubt"}): (PlanTopic.SAFETY, "real_account"),
    frozenset({"own", "doubt"}): (PlanTopic.SAFETY, None),
    frozenset({"number", "why"}): (PlanTopic.SIGN_UP, "why_email"),
    frozenset({"number", "shared"}): (PlanTopic.SIGN_UP, "why_email"),
}
# "kenapa", "buat apa" and "who sees" ask, as the fillers they were; "disebar" does not.
ASKING_PARTS: Final[frozenset[Part]] = frozenset({"why"})


def paired_phrases(tokens: list[Token]) -> list[PlanPhrase]:
    """The case each pair said asks, as a phrase that stands on its own."""
    said = _parts_said(tokens)
    return [
        PlanPhrase(topic, detail, False, False, False, names_the_plan=False)
        for pair, (topic, detail) in PAIRS.items()
        if pair <= said
    ]


def asks_by_its_part(token: Token) -> bool:
    """Whether `token` is a part that asks: "kenapa", "buat apa"."""
    return token.role == "plan_part" and PART_NAMED[str(token.value)] in ASKING_PARTS


def _parts_said(tokens: list[Token]) -> set[Said]:
    said: set[Said] = set()
    for token in tokens:
        if token.role == "plan_part":
            said.add(PART_NAMED[str(token.value)])
        elif token.role in OWN_ROLES:
            said.add("own")
    return said
