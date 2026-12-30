"""Writes a holdings answer from holdings_worth's result (D155): no model.

Pure: the result comes in, the sentence goes out. Every figure is one the result already
holds (a line's value, the owned, owed and net totals), so the numbers grader and the
citation check read it as they read the model's. Each holding shown is cited as the model
cites it ([holding:<id>]), with its own amount, its price's day and its marks ("no price
yet", "an estimate"), in the words holdings_for_model already gives them. A total lists the
holdings it counts; one with no price yet is shown, and said to be left out.
"""

from collections.abc import Sequence
from datetime import date

from ava.ask.answer_tables import money
from ava.ask.holdings import HoldingLine, HoldingsWorth
from ava.ask.holdings_lines import LINES, HoldingsLines
from ava.ask.holdings_reader import HoldingsAsked, held_lines
from ava.ask.plain_periods import Period
from ava.ask.plain_replies import period_text
from ava.metadata.vocabulary import HoldingSide


def _day_text(day: str, language: str) -> str:
    on = date.fromisoformat(day)
    return period_text(Period(on, on), language)


def _line_text(line: HoldingLine, home: str, lines: HoldingsLines, language: str) -> str:
    """ "- Emas Antam (10 gram): Rp25.000.000, harga 29 Desember 2026 [holding:…]" """
    notes = list(line["marks"])
    if line["value"] is not None and line["price_time"] is not None:
        notes.insert(0, lines.price_on.format(day=_day_text(line["price_time"][:10], language)))
    shown = "" if line["value"] is None else money(line["value"], home)
    # Its own amount only when it says more than its value: "10 gram", "USD 500", not "IDR …".
    is_home = line["own_amount"].startswith(f"{home} ")
    text = f"- {line['name']}" if is_home else f"- {line['name']} ({line['own_amount']})"
    text += f": {shown}" if shown else ""
    text += f", {'; '.join(notes)}" if notes else ""
    return f"{text} [holding:{line['holding_id']}]"


def _with_lines(
    heading: str, shown: Sequence[HoldingLine], worth: HoldingsWorth, language: str
) -> str:
    """The heading, a line per holding, and how many were left out with no price yet."""
    lines = LINES[language]
    rows = [heading]
    for line in shown:
        row = _line_text(line, worth["home_currency"], lines, language)
        if line["side"] == HoldingSide.OWED and len({each["side"] for each in shown}) > 1:
            row = row.replace(" [holding:", f" ({lines.owed_mark}) [holding:", 1)
        rows.append(row)
    unpriced = sum(1 for line in shown if line["value"] is None)
    if unpriced:
        rows.append(lines.left_out.format(count=unpriced))
    return "\n".join(rows)


def _value(asked: HoldingsAsked, worth: HoldingsWorth, language: str) -> str | None:
    """None when none of the person's holdings is the one named: the model can tell
    whether "stocks" means their "Saham"."""
    lines, day = LINES[language], _day_text(worth["day"], language)
    word = asked.holding.word if asked.holding else ""
    shown = held_lines(asked.holding, worth["lines"]) if asked.holding else []
    if not shown:
        return None
    heading = lines.value.format(word=word, day=day)
    heading = heading[:1].upper() + heading[1:]  # "Emas kamu", "Your gold"
    text = _with_lines(heading, shown, worth, language)
    valued = [line["value"] for line in shown if line["value"] is not None]
    if len(shown) > 1 and valued:
        total = money(sum(valued), worth["home_currency"])
        text += "\n" + lines.value_total.format(amount=total)
    return text


def _side(worth: HoldingsWorth, side: HoldingSide) -> list[HoldingLine]:
    return [line for line in worth["lines"] if line["side"] == side]


def _totals(shape: str, worth: HoldingsWorth, language: str) -> str:
    """The owned, owed or net total, and the holdings it is made of."""
    lines, day, home = LINES[language], _day_text(worth["day"], language), worth["home_currency"]
    owned, owed = money(worth["owned"], home), money(worth["owed"], home)
    if shape == "owed":
        shown = _side(worth, HoldingSide.OWED)
        if not shown:
            return lines.nothing_owed.format(day=day)
        return _with_lines(lines.owed.format(day=day, amount=owed), shown, worth, language)
    if shape == "owned":
        line = lines.owned if _side(worth, HoldingSide.OWED) else lines.owned_alone
        heading = line.format(day=day, amount=owned, owed=owed)
        return _with_lines(heading, _side(worth, HoldingSide.OWNED), worth, language)
    net = worth["net_worth"]
    line = lines.net_worth if net >= 0 else lines.net_worth_below_zero
    heading = line.format(day=day, amount=money(abs(net), home), owned=owned, owed=owed)
    return _with_lines(heading, worth["lines"], worth, language)


def _list(worth: HoldingsWorth, language: str) -> str:
    lines, day, home = LINES[language], _day_text(worth["day"], language), worth["home_currency"]
    if not worth["lines"]:
        return lines.nothing_held.format(day=day)
    text = _with_lines(lines.listed.format(day=day), worth["lines"], worth, language)
    owned, owed = money(worth["owned"], home), money(worth["owed"], home)
    return f"{text}\n{lines.list_totals.format(owned=owned, owed=owed)}"


def _biggest(worth: HoldingsWorth, language: str) -> str:
    lines, day = LINES[language], _day_text(worth["day"], language)
    biggest = worth["biggest_owned_holding_id"]
    shown = [line for line in worth["lines"] if line["holding_id"] == biggest]
    if not shown:
        return lines.nothing_valued.format(day=day)
    text = _with_lines(lines.biggest.format(day=day), shown, worth, language)
    unpriced = sum(1 for line in _side(worth, HoldingSide.OWNED) if line["value"] is None)
    if unpriced:
        text += "\n" + lines.left_out.format(count=unpriced)
    return text


def write_holdings(asked: HoldingsAsked, worth: HoldingsWorth, language: str) -> str | None:
    """The answer, in the question's language (Indonesian or English); None when code
    can't tell which holding was meant."""
    match asked.shape:
        case "value":
            return _value(asked, worth, language)
        case "list":
            return _list(worth, language)
        case "biggest":
            return _biggest(worth, language)
        case "owed" | "owned" | "net_worth":
            return _totals(asked.shape, worth, language)
