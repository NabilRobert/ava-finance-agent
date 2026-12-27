"""How assets look on Telegram (D58): `/aset`'s total and lines, the notice, and a holding
draft's card with its buttons, the person's own kinds among them (D61). The numbers come
worked out from Yosan (the worth function, D54); nothing here adds anything up.
"""

import uuid
from decimal import Decimal

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.formatting import Bold, Italic, Pre, Text

from ava.holdings.asset_units import CURRENCY_DIGITS, METALS, MILLIGRAMS_PER_GRAM
from ava.holdings.kind_names import fixed_kinds_for
from ava.metadata.vocabulary import HoldingSide
from ava_client.holding_types import HoldingDraftResponse, WorthLineResponse, WorthResponse
from bot.asset_button_data import (
    DescribeHolding,
    DropHolding,
    NewKind,
    PickHolding,
    PickKind,
    PickOwnKind,
    SaveHolding,
    ShowKinds,
    SpendOrHold,
    SwitchAssets,
    SwitchForHolding,
)
from bot.asset_lines import AssetLines
from bot.cell import box
from bot.figures import laid_out
from bot.message_size import most_that_fit
from bot.replies import money

KINDS_PER_ROW = 2
BASIS_POINTS_PER_PERCENT = 100


def own_amount(amount_minor: int, unit: str) -> str:
    """A holding's own amount: "10 g", "USD 500.50", "Rp300.000.000"."""
    if unit in METALS:
        grams = (Decimal(amount_minor) / MILLIGRAMS_PER_GRAM).normalize()
        return f"{grams:f} g"
    if CURRENCY_DIGITS.get(unit, 0) == 0:
        return money(amount_minor, unit)
    return f"{unit} {Decimal(amount_minor).scaleb(-CURRENCY_DIGITS[unit]):,.2f}"


def _line_marks(line: WorthLineResponse, lines: AssetLines) -> str:
    marks: list[str] = []
    if line["value"] is None:
        marks.append(lines.no_price)
    if line["is_estimate"] and line["yearly_rate_bps"] is not None:
        rate = Decimal(line["yearly_rate_bps"]) / BASIS_POINTS_PER_PERCENT
        marks.append(lines.estimate.format(rate=f"{rate:+g}"))
    if line["is_stale"] and line["price_at"]:
        marks.append(lines.stale.format(days="3+"))
    return f" ({'; '.join(marks)})" if marks else ""


def worth_message(worth: WorthResponse, lines: AssetLines) -> Text:
    """The totals and a line per holding. With more holdings than one message takes, the
    last ones are left out and counted, and the web shows them all."""
    holding_lines = worth["lines"]
    if not holding_lines:
        return Text(lines.nothing_yet)

    def with_first(shown: int) -> Text:
        return _worth_text(worth, holding_lines[:shown], len(holding_lines) - shown, lines)

    return most_that_fit(with_first, len(holding_lines))


def _worth_text(
    worth: WorthResponse, shown: list[WorthLineResponse], left_out: int, lines: AssetLines
) -> Text:
    home = str(worth["home_currency"])
    totals = [
        [lines.owned, money(int(worth["owned"]), home)],
        [lines.owed, money(int(worth["owed"]), home)],
        [lines.net, money(int(worth["net"]), home)],
    ]
    rows = [
        [str(line["name"]), own_amount(int(line["amount_minor"]), str(line["unit"])),
         money(int(line["value"]), home) if line["value"] is not None else "—"]
        for line in shown
    ]  # fmt: skip
    marked = [
        f"{line['name']}{_line_marks(line, lines)}" for line in shown if _line_marks(line, lines)
    ]
    parts: list[Text | str] = [Bold(lines.title), "\n", Pre(box([laid_out(totals, None)])), "\n"]
    if rows:
        parts += [Pre(box([laid_out(rows, None)]))]
    if marked:
        parts += ["\n", Italic("\n".join(marked))]
    if left_out:
        parts += ["\n", lines.more_holdings.format(count=left_out)]
    if worth["excluded"]:
        parts += ["\n", lines.excluded.format(count=worth["excluded"])]
    return Text(*parts, "\n", lines.price_credit)


def notice_message(markdown: str) -> Text:
    """The notice's Markdown as Telegram text: headings bold, paragraphs as written."""
    parts: list[Text | str] = []
    for paragraph in markdown.strip().split("\n\n"):
        heading = paragraph.lstrip("#").strip()
        parts += [Bold(heading) if paragraph.startswith("#") else paragraph, "\n\n"]
    return Text(*parts[:-1])


def switch_buttons(
    notice_version: int, lines: AssetLines, token: str | None = None
) -> InlineKeyboardMarkup:
    """Switch on, or not now. `token` is the message to go on with once on; None: none."""

    def pressed(is_on: bool) -> str:
        if token is None:
            return SwitchAssets(is_on=is_on, notice_version=notice_version).pack()
        return SwitchForHolding(is_on=is_on, notice_version=notice_version, token=token).pack()

    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text=lines.switch_on, callback_data=pressed(is_on=True)),
            InlineKeyboardButton(text=lines.not_now, callback_data=pressed(is_on=False)),
        ]]
    )  # fmt: skip


def holding_card(draft: HoldingDraftResponse, lines: AssetLines) -> Text:
    """The draft as it would be saved: an update shows old → new, and a description (A6)
    sits under the box, as it can be long."""
    amount_minor = draft["amount_minor"]
    if "amount_minor" in draft["needs"] or amount_minor is None:  # Yosan lists a missing one
        return Text(lines.needs_amount)
    unit = str(draft["unit"])
    amount = own_amount(int(amount_minor), unit)
    previous = draft.get("previous_amount_minor")
    if previous is not None:
        amount = f"{own_amount(int(previous), unit)} → {amount}"
        question = lines.update_question.format(name=draft["name"])
    else:
        question = lines.save_question
    fixed = lines.kinds.get(str(draft["kind"]), "?") if draft["kind"] else "?"
    kind = draft.get("custom_kind_name") or fixed  # one of the person's own (D61)
    row = [[str(draft["name"]), amount]]
    card = Text(Bold(question), "\n", Pre(box([[*laid_out(row, None), kind]])))
    description = draft.get("description")
    return Text(card, "\n", Italic(description)) if description else card


def card_buttons(draft: HoldingDraftResponse, lines: AssetLines) -> InlineKeyboardMarkup:
    draft_id = uuid.UUID(str(draft["draft_id"]))
    row = [
        InlineKeyboardButton(
            text=lines.kind_button,
            callback_data=ShowKinds(draft_id=draft_id, side=str(draft["side"])).pack(),
        )
    ]
    if not draft["needs"]:
        row.insert(
            0,
            InlineKeyboardButton(
                text=lines.save_button, callback_data=SaveHolding(draft_id=draft_id).pack()
            ),
        )
    row.append(
        InlineKeyboardButton(
            text=lines.drop_button, callback_data=DropHolding(draft_id=draft_id).pack()
        )
    )
    describe = InlineKeyboardButton(
        text=lines.describe_button, callback_data=DescribeHolding(draft_id=draft_id).pack()
    )
    return InlineKeyboardMarkup(inline_keyboard=[row, [describe]])


def fixed_kind_labels(side: str, own: list[str], lines: AssetLines) -> list[tuple[str, str]]:
    """Yosan's kinds for this side (no loan on what is owned), each with its name. One that
    a kind of the person's own shares a name with ("Obligasi", made before D103) is marked
    as Yosan's."""
    kinds = fixed_kinds_for(HoldingSide.OWED if side == HoldingSide.OWED else HoldingSide.OWNED)
    own_names = {name.strip().casefold() for name in own}
    return [
        (kind, lines.kind_twin.format(name=label) if label.casefold() in own_names else label)
        for kind, label in lines.kinds.items()
        if kind in kinds
    ]


def kind_buttons(
    shown: ShowKinds, own: list[str], lines: AssetLines, new_button: str
) -> InlineKeyboardMarkup:
    """The fixed kinds of the draft's side, then the person's own of that side (D61), each
    by its place in `own`, then "➕ Jenis baru"."""
    draft_id = shown.draft_id
    fixed = [
        InlineKeyboardButton(
            text=label, callback_data=PickKind(draft_id=draft_id, kind=kind).pack()
        )
        for kind, label in fixed_kind_labels(shown.side, own, lines)
    ]
    theirs = [
        InlineKeyboardButton(
            text=name, callback_data=PickOwnKind(draft_id=draft_id, index=index).pack()
        )
        for index, name in enumerate(own)
    ]
    buttons = [*fixed, *theirs]
    rows = [
        buttons[start : start + KINDS_PER_ROW] for start in range(0, len(buttons), KINDS_PER_ROW)
    ]
    new = NewKind(draft_id=draft_id, side=shown.side).pack()
    return InlineKeyboardMarkup(
        inline_keyboard=[*rows, [InlineKeyboardButton(text=new_button, callback_data=new)]]
    )


def which_buttons(draft_id: uuid.UUID, names: list[str]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=name, callback_data=PickHolding(draft_id=draft_id, index=index).pack()
            )
        ]  # type: ignore[arg-type]
        for index, name in enumerate(names)
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def spend_or_hold_buttons(token: str, lines: AssetLines) -> InlineKeyboardMarkup:
    spend = SpendOrHold(token=token, is_holding=False).pack()
    hold = SpendOrHold(token=token, is_holding=True).pack()
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text=lines.spending_button, callback_data=spend),
            InlineKeyboardButton(text=lines.holding_button, callback_data=hold),
        ]]
    )  # fmt: skip
