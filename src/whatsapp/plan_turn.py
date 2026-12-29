"""One message about signing up for a plan (D148), and the question its reply leaves open:
shared by the steps in plan_sign_up.py and plan_number_step.py."""

from dataclasses import dataclass, replace

from ava_client.payments import PlanChoiceJson
from bot.plan_chat import PlanChat
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage
from whatsapp.plan_sign_up_lines import PLAN_SIGN_UP_LINES, PlanSignUpLines
from whatsapp.plan_state import SignUpQuestion, SignUpStep


@dataclass(frozen=True)
class PlanTurn:
    """One message from someone let in, as the plan's steps read it."""

    context: ChatContext
    chat: PlanChat
    message: IncomingMessage
    voice: Voice

    @property
    def lines(self) -> PlanSignUpLines:
        return PLAN_SIGN_UP_LINES[self.voice.language]

    def ask(self, step: SignUpStep, told: PlanChoiceJson | None = None) -> None:
        """Opens the question; `told` is the length and price just said, None for none."""
        months = None if told is None else told["months"]
        amount = None if told is None else told["amount_minor"]
        currency = None if told is None else told["currency"]
        question = SignUpQuestion(step, self.context.state.clock(), months, amount, currency)
        self.context.state.sign_ups.ask(self.message.chat_id, question)

    def ask_number(self, question: SignUpQuestion, offered: str | None) -> None:
        """Opens the question for the contact number, keeping the length and price that "ya"
        already answered. `offered` None: there is no number to say "ya" to yet."""
        asked = replace(
            question,
            step=SignUpStep.NUMBER,
            asked_at=self.context.state.clock(),
            offered_number=offered,
        )
        self.context.state.sign_ups.ask(self.message.chat_id, asked)
