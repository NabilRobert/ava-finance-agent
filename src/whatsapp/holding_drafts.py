"""Holdings on WhatsApp (D119): a typed holding's card, then typed words for its buttons.

"tabungan bca 15jt" from someone with assets on gets the card Telegram shows
(bot/asset_cards.py), read by the same rules and drafted by the same route. "ya" saves it,
"ubah" changes its kind or description (holding_changes.py), "batal" drops it: they act on
the newest draft, a holding's or an entry's (chat_state.py). A name several holdings share
is asked by number, and a missing kind too.

Ava's requests carry the message's own key, so WAHA's retry gets the first answer back, and
a draft is forgotten only once Ava has answered.
"""

from dataclasses import dataclass
from typing import TypeGuard

from ava.parsing.holdings import ASK_KIND
from ava_client.holding_types import HoldingDraftReadResponse, HoldingDraftResponse
from ava_client.holdings import DraftAnswer, Holdings
from bot.asset_cards import fixed_kind_labels, holding_card, own_amount
from bot.asset_lines import ASSET_LINES, AssetLines
from bot.holding_answers import (
    left_out_text,
    not_drafted_line,
    read_as_holding,
    refusal_before_asking,
    saved_text,
    unchanged_line,
    unsaved_line,
)
from bot.own_kinds import own_kinds_of
from whatsapp import drafts, replaced_draft
from whatsapp.asset_lines import WHATSAPP_ASSET_LINES, WhatsAppAssetLines
from whatsapp.asset_state import (
    AssetMemory,
    AssetQuestion,
    ChangeQuestion,
    KindChoice,
    OpenHolding,
    SpendOrHoldQuestion,
)
from whatsapp.context import CHANNEL, ChatContext, Voice
from whatsapp.formatting import as_whatsapp
from whatsapp.gateway import IncomingMessage
from whatsapp.name_wait import without_formatting_marks
from whatsapp.words import LARGEST_CHOICE_NUMBER, Word


@dataclass(frozen=True)
class AssetTurn:
    """One message from someone let in, as the asset steps read it."""

    context: ChatContext
    user_id: str
    message: IncomingMessage
    voice: Voice

    @property
    def holdings(self) -> Holdings:
        return Holdings(self.context.client, CHANNEL)

    @property
    def memory(self) -> AssetMemory:
        return self.context.state.assets

    @property
    def lines(self) -> AssetLines:
        return ASSET_LINES[self.voice.language]

    @property
    def own(self) -> WhatsAppAssetLines:
        return WHATSAPP_ASSET_LINES[self.voice.language]

    def ask(self, question: AssetQuestion) -> None:
        self.memory.ask(self.user_id, question, self.context.state.clock())


def numbered(names: list[str]) -> str:
    """A list to answer by number. A name typed as "*a*" shows without its marks."""
    shown = [without_formatting_marks(name) for name in names]
    return "\n".join(f"{number}. {name}" for number, name in enumerate(shown, start=1))


def spend_or_hold_text(turn: AssetTurn) -> str:
    lines = turn.lines
    choices = numbered([lines.spending_button, lines.holding_button])
    return f"{lines.spend_or_hold} {turn.voice.own.pick_amount}\n{choices}"


async def offer_holding(turn: AssetTurn, text: str) -> list[str] | None:
    """The card when `text` is a holding, or the spending-or-holding question; None for
    everything else. A photo of what could be spending ("beli emas 2jt", or savings while
    assets are off) is a receipt, so it goes on as an entry without asking."""
    context = turn.context
    read = await read_as_holding(
        context.client, turn.memory.own_kinds, turn.user_id, text, context.is_assets_open
    )
    if read is None or (read == ASK_KIND and turn.message.has_media):
        return None
    if read == ASK_KIND:
        key, language = turn.message.request_key("holding"), turn.voice.language
        refused = await refusal_before_asking(turn.holdings, turn.user_id, text, language, key)
        if refused is not None:
            return [refused]
        turn.ask(SpendOrHoldQuestion(text))
        return [spend_or_hold_text(turn)]
    return await draft_holding(turn, text)


def _is_draft(answer: DraftAnswer) -> TypeGuard[HoldingDraftReadResponse]:
    return answer.get("status") == "draft"


async def draft_holding(turn: AssetTurn, text: str) -> list[str] | None:
    """`text` drafted as a holding: its card, or why there is none; None when Ava says it
    is no holding or assets are off. The line for a draft it replaced is D116's."""
    key = turn.message.request_key("holding")
    draft = await turn.holdings.draft(turn.user_id, text, key)
    if not _is_draft(draft):
        why = not_drafted_line(draft, turn.voice.language)
        return None if why is None else [why]
    older = turn.context.state.newest_draft(turn.user_id)
    choices = draft["which_holding"]
    if choices:
        shown = [_ask_which(turn, draft)]
    else:
        shown = [await show_holding(turn, draft)]
    others = [without_formatting_marks(each) for each in draft["left_out"]]
    left_out = left_out_text(others, turn.lines)
    if left_out is not None:
        shown.append(left_out)
    if turn.message.has_media:
        shown.append(turn.lines.photo_not_kept)
    return await replaced_draft.noted(turn.context, turn.user_id, older, shown, turn.voice)


def _ask_which(turn: AssetTurn, draft: HoldingDraftReadResponse) -> str:
    """The holdings that share the name, numbered. The draft waits for the pick: saved
    before it, it would become a second holding of that name."""
    choices = draft["which_holding"]
    names = numbered([choice["name"] for choice in choices])
    text = f"{turn.lines.which_holding} {turn.voice.own.pick_amount}\n{names}"
    ids = tuple(choice["holding_id"] for choice in choices)
    _keep(turn, draft, card=text, holding_ids=ids, choices_text=text)
    return text


def _keep(
    turn: AssetTurn,
    draft: HoldingDraftResponse,
    card: str,
    holding_ids: tuple[str, ...] = (),
    choices_text: str = "",
) -> None:
    amount_minor = draft["amount_minor"]
    kept = OpenHolding(
        draft["draft_id"],
        draft["side"],
        draft["name"],
        None if amount_minor is None else own_amount(amount_minor, draft["unit"]),
        card,
        is_missing_kind="kind" in draft["needs"],
        holding_ids=holding_ids,
        choices_text=choices_text,
    )
    turn.context.state.keep_holding(turn.user_id, kept)


async def show_holding(turn: AssetTurn, draft: HoldingDraftResponse) -> str:
    """The draft's card, kept as the newest draft, with what to reply under it."""
    card = as_whatsapp(holding_card(draft, turn.lines))
    _keep(turn, draft, card)
    if draft["amount_minor"] is None:
        return card  # only "write it again with the amount": nothing to save or change yet
    if "kind" in draft["needs"]:
        return f"{card}\n\n{await ask_kind(turn, draft['draft_id'], draft['side'])}"
    return f"{card}\n\n{drafts.draft_words(turn.voice)}"


async def kind_choices(turn: AssetTurn, side: str) -> tuple[KindChoice, ...]:
    """Yosan's kinds for this side, then the person's own, as Telegram's 🏷️ lists them."""
    own = await own_kinds_of(turn.context.client, turn.user_id, side)
    fixed = fixed_kind_labels(side, [each["name"] for each in own], turn.lines)
    theirs = [KindChoice(each["name"], None, each["kind_id"]) for each in own]
    return (*(KindChoice(label, kind, None) for kind, label in fixed), *theirs)


async def ask_kind(turn: AssetTurn, draft_id: str, side: str) -> str:
    """The card misses its kind: the kinds, numbered."""
    kinds = await kind_choices(turn, side)
    turn.ask(ChangeQuestion(draft_id, kinds, is_kind_only=True))
    how = turn.own.kind_ask.format(cancel=turn.voice.word(Word.CANCEL))
    return f"{turn.lines.which_kind} {how}\n{numbered([kind.label for kind in kinds])}"


async def pick_holding(turn: AssetTurn, open_holding: OpenHolding, number: int) -> list[str] | None:
    """The holding with this number takes the new amount. A small number past the list gets
    the list again; None for a larger one, which is read as any message."""
    ids = open_holding.holding_ids
    if not 1 <= number <= len(ids):
        return [open_holding.choices_text] if number <= LARGEST_CHOICE_NUMBER else None
    changed = await turn.holdings.change(
        turn.user_id, open_holding.draft_id, holding_id=ids[number - 1]
    )
    if "draft_id" not in changed:
        turn.memory.holdings.pop(turn.user_id, None)
        return [unchanged_line(changed, turn.voice.language)]
    return [await show_holding(turn, changed)]


async def save_holding(turn: AssetTurn, open_holding: OpenHolding) -> list[str]:
    """ "ya": saved, or what the card still needs, or why it can't be saved."""
    if open_holding.holding_ids:
        return [open_holding.choices_text]
    if open_holding.amount is None:
        return [open_holding.card]
    if open_holding.is_missing_kind:
        return [await ask_kind(turn, open_holding.draft_id, open_holding.side)]
    key = turn.message.request_key("save_holding")
    saved = await turn.holdings.confirm(turn.user_id, open_holding.draft_id, key)
    turn.memory.holdings.pop(turn.user_id, None)
    if saved.get("status") != "saved":
        return [unsaved_line(saved, turn.voice.language)]
    return [saved_text(open_holding.card, turn.voice.language)]


async def drop_holding(turn: AssetTurn, open_holding: OpenHolding) -> list[str]:
    """ "batal": nothing is saved."""
    dropped = await turn.holdings.discard(turn.user_id, open_holding.draft_id)
    turn.memory.holdings.pop(turn.user_id, None)
    is_dropped = dropped.get("status") == "discarded"
    return [turn.lines.dropped if is_dropped else turn.lines.gone]
