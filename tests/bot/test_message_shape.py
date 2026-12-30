"""Every message Yosan sends on Telegram has the same shape, and the gate makes sure of it.

The shape (bot/cell.py): each box line is exactly BLOCK_WIDTH wide, with Japanese counted
in groups of three, so every message is the same width and wrapped text starts under its
own column. These tests run every kind of message, in every language, through the same
check the bot runs before sending; and show that a message failing it is laid out again.
"""

import random

import pytest
from aiogram.utils.formatting import Bold, Pre, Text

from bot import layout
from bot.cell import BLOCK_WIDTH, WIDE_SPACE, SendArguments, box_problems, sendable, width
from bot.formatting import answer_text
from bot.frozen import InChat
from bot.lines import Lines
from bot.lines_en import EN
from bot.lines_id import ID
from bot.lines_ja import JA

LANGUAGES = [EN, ID, JA]
LONG_NAME = "Makan siang di restoran padang sederhana dekat kantor bersama tim"
JAPANESE_NAME = "新宿駅前のラーメン屋さんで夜ご飯を食べた後のデザート"
DRAFT: dict[str, object] = {
    "draft_id": "d1",
    "transaction_name": "kopi",
    "amount_minor": 35000,
    "currency": "IDR",  # Ava always sends one; cards never guess it
    "direction": "spending",
    "category": "Makan",
    "occurred_on": "2026-12-07",
}
ANSWERS = [
    "**Rp105.000** on kopi this week.\n\n- Fore | 3 Dec | Rp38.000\n- Kenangan | 5 Dec | Rp32.000",
    f"**Rp50.000** yesterday.\n\n- {LONG_NAME} | 6 Dec 2025 | Rp1.250.000\n- kopi | 5 Dec | Rp35",
    f"食費は**¥3,050**です。\n\n- {JAPANESE_NAME} | 28 Nov | ¥1,200\n- コンビニ | 28 Nov | ¥450",
    "By category:\n\n- Makan: Rp185.000\n- Belanja: Rp1.250.000\n- Transport: Rp7.500",
    "Two things:\n\n- Makan is your biggest category this month, well ahead of transport.\n- 寿司",
    "## This month\n\nFirst paragraph.\n\nSecond paragraph, long enough to wrap in the box.",
    "| Entry | Total |\n|---|---|\n| ラーメン | ¥900 |\n| kopi | ¥450 |",
    "```\nsome code the model wrote, far longer than the box is wide on a phone\n```",
]


def _cards(lines: Lines) -> list[Text]:
    saved = {**DRAFT, "saved_at": "2026-12-07T14:32:05+07:00"}
    return [
        layout.draft_card(DRAFT, lines),
        layout.draft_card({**DRAFT, "transaction_name": LONG_NAME}, lines),
        layout.draft_card({**DRAFT, "transaction_name": JAPANESE_NAME, "currency": "JPY"}, lines),
        layout.draft_card({**DRAFT, "confirm_currency": True}, lines),
        layout.draft_card({**DRAFT, "amount_minor": None}, lines),
        layout.saved_card(saved, has_photo=False, lines=lines),
        layout.saved_card(
            {**saved, "transaction_name": JAPANESE_NAME}, has_photo=True, lines=lines
        ),
        layout.gone_card({"outcome": "saved", "entry": DRAFT}, lines, InChat("en", "telegram")),
        layout.gone_card({"outcome": "discarded"}, lines, InChat("en", "telegram")),
        layout.not_saved_card("kopi · Rp35.000\nSpent", lines),
        layout.welcome(lines),
        layout.help_message(lines),
        layout.delete_question(lines, keeps_payments=True),
        layout.deletion_pending("2026-12-09T10:00:00+00:00", lines),
    ]


@pytest.mark.parametrize("lines", LANGUAGES, ids=["en", "id", "ja"])
def test_every_card_and_notice_passes_the_check_in_every_language(lines: Lines) -> None:
    for card in _cards(lines):
        assert box_problems(card) == [], card.as_kwargs()["text"]


@pytest.mark.parametrize("lines", LANGUAGES, ids=["en", "id", "ja"])
@pytest.mark.parametrize("answer", ANSWERS)
def test_every_kind_of_answer_passes_the_check(answer: str, lines: Lines) -> None:
    assert box_problems(answer_text(answer, lines)) == []


def test_random_names_and_amounts_always_pass_the_check() -> None:
    pick = random.Random(7)  # seeded, so a failure repeats
    words = [
        "kopi",
        "Fore",
        "makan",
        "siang",
        "ラーメン",
        "寿司",
        "コンビニ",
        "Indomaret",
        "x" * 50,
    ]
    for _ in range(300):
        name = " ".join(pick.choices(words, k=pick.randint(1, 8)))
        amount = f"Rp{pick.randint(1, 99_999_999):,}".replace(",", ".")
        answer = f"Spent:\n\n- {name} | {pick.randint(1, 28)} Dec | {amount}\n- kopi | 5 Dec | Rp35"
        card = layout.saved_card({**DRAFT, "transaction_name": name}, False, EN)
        assert box_problems(answer_text(answer, JA)) == [], name
        assert box_problems(card) == [], name


def test_a_message_that_passes_is_sent_exactly_as_built() -> None:
    card = layout.draft_card(DRAFT, EN)
    assert sendable(card) == card.as_kwargs()


def _boxes(kwargs: SendArguments) -> list[str]:
    text, entities = kwargs["text"], kwargs["entities"]
    return [entity.extract_from(text) for entity in entities if entity.type == "pre"]


def test_a_box_line_too_wide_is_wrapped_under_its_own_indent_before_sending() -> None:
    too_wide = "• " + "word " * 15
    shown = sendable(Text("Heading\n", Pre(too_wide)))
    box_lines = _boxes(shown)[0].split("\n")
    assert {width(line) for line in box_lines} == {BLOCK_WIDTH}
    assert box_lines[1].startswith("  word")  # wraps under the text, not the bullet


def test_a_box_line_too_short_is_padded_before_sending() -> None:
    shown = sendable(Text("Heading\n", Pre("short\nlines")))
    assert {width(line) for line in _boxes(shown)[0].split("\n")} == {BLOCK_WIDTH}


def test_formatting_after_a_reworked_box_stays_on_its_own_words() -> None:
    message = Text("🍜 ", Bold("Rp35.000"), "\n", Pre("short"), Bold("Save it?"))
    shown = sendable(message)
    bold = [entity for entity in shown["entities"] if entity.type == "bold"]
    assert [entity.extract_from(shown["text"]) for entity in bold] == ["Rp35.000", "Save it?"]


def test_japanese_not_padded_to_threes_is_caught_and_fixed() -> None:
    uneven = "ラーメン" + " " * (BLOCK_WIDTH - width("ラーメン"))  # two short of a group
    assert box_problems(Text(Pre(uneven))) == ["box line 1 has Japanese characters not in threes"]
    fixed = _boxes(sendable(Text(Pre(uneven))))[0]
    assert fixed.startswith("ラーメン" + WIDE_SPACE * 2)


def test_the_gate_checks_what_telegram_would_receive_not_the_html() -> None:
    message = Text(Pre("<b>" + " " * (BLOCK_WIDTH - 3)))
    assert box_problems(message) == []  # three characters of text, not a tag


def test_a_short_box_line_is_padded_with_its_columns_kept() -> None:
    trimmed = "Entry      Date    Amount\nkopi       7 Dec   Rp35.000"  # Telegram trims the ends
    fixed = _boxes(sendable(Text(Pre(trimmed))))[0].split("\n")
    assert [line.rstrip() for line in fixed] == trimmed.split("\n")
    assert {width(line) for line in fixed} == {BLOCK_WIDTH}
