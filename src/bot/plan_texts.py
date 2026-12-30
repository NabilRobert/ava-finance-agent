"""The fixed answers to plan questions (D147), loaded from bot/plan_answer_texts/<language>.toml.

The wording lives in those files, one table per topic and one per case
(`[price.cases.discount]`), so a reviewed change of wording is a change of data, never of
code. This module only loads them and picks the line that fits: the most specific variant
first, Telegram's and the person's state, then the case's own `text`. bot/plan_answers.py
fills the placeholders.
"""

import tomllib
from importlib.resources import files
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, RootModel, TypeAdapter, model_validator

from bot.language import Language

# The person's state, as the variants are named: their request's state while one is open,
# else why they are on their plan (src/ava/plans/plan_on.py: PlanReason).
type PlanState = Literal[
    "paid", "free_month", "grace", "unpaid", "test_user",
    "waiting_payment", "proof_sent", "rejected", "approved",
]  # fmt: skip
type Channel = Literal["telegram", "whatsapp"]

# Stopgap (D160): the texts still name the old Gratis state's lines "gratis"; someone unpaid
# reads those until the texts are rewritten, then this goes.
_FORMER_STATE_NAMES: Final[dict[str, str]] = {"unpaid": "gratis"}

TEXTS: Final = files("bot.plan_answer_texts")
TELEGRAM_PREFIX: Final = "telegram_"


class _Texts(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CaseTexts(RootModel[dict[str, str]]):
    """A case's lines: "text", "telegram", a state, "telegram_<state>" or a sub-variant."""

    def line(self, states: tuple[PlanState, ...], channel: Channel, subs: tuple[str, ...]) -> str:
        """The most specific line. On Telegram its own lines come first (each sub-variant's,
        each state's, then "telegram"), so a sub-variant naming a price, such as
        price/per_length's with_length, never reaches it (D140). Then the sub-variants asked
        for, each state's line, and the case's text. `states` runs from the most specific:
        an open request's state, then the plan's."""
        names = [_FORMER_STATE_NAMES.get(state, state) for state in states]
        wanted: list[str] = []
        if channel == "telegram":
            wanted += [f"{TELEGRAM_PREFIX}{sub}" for sub in subs]
            wanted += [f"{TELEGRAM_PREFIX}{name}" for name in names]
            wanted.append("telegram")
        wanted += [*subs, *names, "text"]
        for name in wanted:
            found = self.root.get(name)
            if found is not None:
                return found
        raise KeyError(f"no line for {states} on {channel}: give the case a 'text'")


class TopicTexts(_Texts):
    general: str  # the case whose line is the topic's general answer
    more: str  # the one pointer sent after the general answer's line
    cases: dict[str, CaseTexts]

    @model_validator(mode="after")
    def _general_is_a_case(self) -> "TopicTexts":
        if self.general not in self.cases:
            raise ValueError(f"general = {self.general!r} is not one of its cases")
        return self


class MenuItem(_Texts):
    topic: str
    label: str


class MenuTexts(_Texts):
    intro: str
    items: tuple[MenuItem, ...]
    outro: str


class ChatTexts(_Texts):
    thanks: str


class FormatTexts(_Texts):
    """How the language joins what code puts together: "1, 3, 6 atau 12", "1-2"."""

    list_comma: str
    list_or: str
    range: str


class PlanTexts(_Texts):
    topics: dict[str, TopicTexts]
    menu: MenuTexts
    chat: ChatTexts
    format: FormatTexts
    # The web's page and button names the lines name ("Paket"), as the web's i18n has them;
    # tests/bot/test_plan_texts.py checks each against its key there.
    names: dict[str, str]


_TOPICS: Final = TypeAdapter(dict[str, TopicTexts])
_NAMES: Final = TypeAdapter(dict[str, str])


def load_texts(language: Language) -> PlanTexts:
    """A file's tables: one per topic, then [menu], [chat], [format] and [names]."""
    read = tomllib.loads(TEXTS.joinpath(f"{language}.toml").read_text())
    menu, chat, names = read.pop("menu"), read.pop("chat"), read.pop("names")
    shape = read.pop("format")
    return PlanTexts(
        topics=_TOPICS.validate_python(read),
        menu=MenuTexts.model_validate(menu),
        chat=ChatTexts.model_validate(chat),
        format=FormatTexts.model_validate(shape),
        names=_NAMES.validate_python(names),
    )
