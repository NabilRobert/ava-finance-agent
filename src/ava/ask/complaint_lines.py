"""The fixed line a complaint about Yosan gets (D158), and the route it takes in Ask.

ask/complaints.py reads the complaint; this file answers it. The line points to a report the
way the person's own channel makes one, and nothing is sent for them. The texts are in
complaint_words/lines.toml.
"""

import tomllib
from collections.abc import Collection
from importlib.resources import files
from typing import Final

from pydantic import BaseModel, ConfigDict

from ava.ask.complaints import ComplaintKind, complaint_to_answer
from ava.ask.router import Routed
from ava.metadata.code_rules import CodeRule
from ava.metadata.vocabulary import ChatChannel, Route

LINES_FILE: Final = files("ava.ask.complaint_words").joinpath("lines.toml")
LANGUAGES: Final = ("id", "en")
END_OF_SENTENCE: Final = ". "


class ByChannel(BaseModel):
    """One piece of a line, as each channel says it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    whatsapp: str
    telegram: str
    web: str
    anywhere: str  # the call named no channel (an MCP client)

    def on(self, channel: ChatChannel | None) -> str:
        match channel:
            case ChatChannel.WHATSAPP:
                return self.whatsapp
            case ChatChannel.TELEGRAM:
                return self.telegram
            case ChatChannel.WEB:
                return self.web
            case None:
                return self.anywhere


class ComplaintTexts(BaseModel):
    """One language's texts, as lines.toml writes them."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    broken: str
    wrong: str
    unhappy: str
    reads_it: str
    report: ByChannel
    fix_it: ByChannel

    def line(self, kind: ComplaintKind) -> str:
        match kind:
            case "broken":
                return self.broken
            case "wrong":
                return self.wrong
            case "unhappy":
                return self.unhappy


def _texts() -> dict[str, ComplaintTexts]:
    read = tomllib.loads(LINES_FILE.read_text())
    texts = {language: ComplaintTexts.model_validate(read[language]) for language in LANGUAGES}
    return {**texts, "ja": texts["en"]}  # Japanese is off (D154): its askers read English


TEXTS: Final = _texts()


def complaint_line(kind: ComplaintKind, language: str, channel: ChatChannel | None) -> str:
    texts = TEXTS[language]
    line = texts.line(kind)
    report = texts.report.on(channel)
    before, _, _ = line.partition("{report}")
    if before.endswith(END_OF_SENTENCE):
        report = report[0].upper() + report[1:]
    return line.format(report=report, fix_it=texts.fix_it.on(channel), reads_it=texts.reads_it)


def route_complaint(
    text: str, routed: Routed, *, is_reports_on: bool, rules_off: Collection[CodeRule]
) -> Routed:
    """The complaint's route when `text` is one; else `routed` as it came. While the rule is
    off (D157) the message goes on as it did before D158."""
    kind = complaint_to_answer(text, is_reports_on=is_reports_on, rules_off=rules_off)
    if kind is None:
        return routed
    return Routed(Route.COMPLAINT, complaint=kind, rule=CodeRule.COMPLAINT)
