"""The contact number, when someone signs up in the chat without having given one (D153).

It comes after "ya" to the price and before the request is made. The number WhatsApp gave is
only offered: it, or one typed here, is saved once they say "ya" to it, so a slip of the
finger is seen first. A message that is only digits is always read as a number here, never as
an amount, a pick from a menu or an entry. Never log a number.
"""

import re
from typing import Final

from ava.people.phone_numbers import NumberProblem, is_only_digits, read_number
from ava_client.payments import Refused
from whatsapp.plan_sign_up_lines import PlanSignUpLines
from whatsapp.plan_state import SignUpQuestion
from whatsapp.plan_turn import PlanTurn
from whatsapp.words import Word

# Inside a sentence ("nomorku 0812-0000-0001") only what starts as a phone number does, with
# 0 or +: "beli rumah 625.000.000" stays an entry. With other digits beside it, as in
# "pulsa 0812-0000-0001 50rb", it is an entry too.
IN_A_SENTENCE: Final = re.compile(r"(?<![\w.,])[+0]\d[\d\s().\-]*\d(?![\w,])")

ANY_DIGIT: Final = re.compile(r"\d")


def ask(turn: PlanTurn, question: SignUpQuestion, offered: str | None) -> list[str]:
    """Asks for a number, or whether `offered` is the one to use."""
    turn.ask_number(question, offered)
    cancel = turn.voice.word(Word.CANCEL)
    if offered is None:
        return [turn.lines.which_number.format(cancel=cancel)]
    yes = turn.voice.word(Word.YES)
    return [turn.lines.check_number.format(number=offered, yes=yes, cancel=cancel)]


def read_typed(turn: PlanTurn, question: SignUpQuestion, is_old: bool) -> list[str] | None:
    """The reply to a number typed as the answer; None for a message that holds none, which
    is read as on any other day."""
    number, problem = _number_in(turn.message.text or "")
    if is_old:
        return None if number is None else [turn.lines.too_late]
    if number is not None:
        return ask(turn, question, number)
    if problem is None:
        return None
    turn.ask_number(question, question.offered_number)
    return [_problem_text(turn.lines, problem, turn.voice.word(Word.CANCEL))]


async def save(turn: PlanTurn, number: str) -> Refused | None:
    """None once it is kept."""
    saved = await turn.chat.payments.save_contact_number(turn.chat.user_id, number)
    return saved if isinstance(saved, Refused) else None


def _number_in(text: str) -> tuple[str | None, NumberProblem | None]:
    """Both None: the message is about something else."""
    if is_only_digits(text):
        return read_number(text)
    found = IN_A_SENTENCE.search(text)
    if found is None or ANY_DIGIT.search(text[: found.start()] + text[found.end() :]):
        return None, None
    return read_number(found.group())[0], None


def _problem_text(lines: PlanSignUpLines, problem: NumberProblem, cancel: str) -> str:
    return f"{lines.number_problems[problem]} {lines.number_again.format(cancel=cancel)}"
