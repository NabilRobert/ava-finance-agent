"""How Yosan's answers look on Telegram: the model's markdown, rebuilt as Telegram formatting.

Checked through `as_html()`, the HTML Telegram would draw from the text and its entities.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import cast

import pytest
from aiogram import Bot
from aiogram.methods import EditMessageText
from aiogram.types import Chat, Message, User

from ava_client import AvaClient
from bot import answers, replies
from bot.cell import BLOCK_WIDTH, WIDE_SPACE, padded
from bot.formatting import answer_text
from bot.frozen import InChat
from bot.lines_en import EN
from bot.lines_ja import JA

from ..support.fake_telegram import FAKE_TOKEN, FakeSession

CITATION = "[entry:2f3a4b5c-0000-4000-8000-000000000001]"


def html(markdown: str, is_finished: bool = True) -> str:
    return answer_text(markdown, EN, is_finished).as_html()


def test_bold_italics_and_code_become_telegram_formatting() -> None:
    assert html("You spent **Rp35.000** on *kopi* on `4 Dec`.") == (
        "You spent <b>Rp35.000</b> on <i>kopi</i> on <code>4 Dec</code>."
    )


def total_line(name: str, amount: str) -> str:
    """A box line of a list of totals: the name on the left, the amount on the right edge."""
    return name + " " * (BLOCK_WIDTH - len(name) - len(amount)) + amount


def entry_line(name: str, day: str, amount: str, day_width: int, amount_width: int) -> str:
    """A box line of entries: the name, then the day and amount columns, two spaces apart,
    the amount on the right edge."""
    name_width = BLOCK_WIDTH - day_width - amount_width - 2 * len("  ")
    return name.ljust(name_width) + "  " + day.ljust(day_width) + "  " + amount.rjust(amount_width)


def box_lines(shown_html: str) -> list[str]:
    return shown_html.split("<pre>")[1].removesuffix("</pre>").split("\n")


def boxed(*lines: str) -> str:
    """The box as Telegram draws it: each line padded to the box's full width."""
    return "<pre>" + "\n".join(padded(line) for line in lines) + "</pre>"


def test_japanese_bold_works_without_spaces_around_the_marks() -> None:
    assert answer_text("食費は**¥3,050**です。", JA).as_html() == "食費は<b>¥3,050</b>です。"
    assert answer_text("これは**大事**です", JA).as_html() == "これは<b>大事</b>です"


def test_bold_beside_latin_words_follows_markdown_as_before() -> None:
    assert html("a**b**c and snake_case_name") == "a<b>b</b>c and snake_case_name"


def test_a_heading_stays_bold_and_the_rest_goes_in_the_box() -> None:
    assert html("## This week\n\nYou spent Rp35.000.") == (
        "<b>This week</b>\n" + boxed("You spent Rp35.000.")
    )


def test_the_first_paragraph_keeps_its_bold_and_a_list_after_it_goes_in_the_box() -> None:
    assert html("Spending:\n\n- kopi\n- **bensin**") == "Spending:\n" + boxed("• kopi", "• bensin")


def test_a_wrapped_list_line_starts_under_its_text_not_its_bullet() -> None:
    long_line = "Makan is your biggest category this month, well ahead of transport and bills."
    lines = box_lines(html(f"Spending:\n\n- {long_line}\n- Kopi is down."))
    assert lines[0].startswith("• Makan")
    assert lines[1].startswith("  ") and not lines[1].startswith("   ")
    assert " ".join(" ".join(lines[:-1]).replace("•", "").split()) == long_line
    assert lines[-1].startswith("• Kopi is down.")


def test_an_answer_that_starts_with_a_list_is_all_in_the_box() -> None:
    assert html("1. kopi\n2. bensin") == boxed("1. kopi", "2. bensin")


def test_a_nested_list_is_indented() -> None:
    assert html("- Makan\n  - kopi") == boxed("• Makan", "  • kopi")


def test_a_one_paragraph_answer_has_no_box() -> None:
    assert html("You spent **Rp35.000**.") == "You spent <b>Rp35.000</b>."


def test_paragraphs_after_the_first_are_one_blank_line_apart_in_the_box() -> None:
    assert html("First.\n\n\n\nSecond.\n\nThird.") == "First.\n" + boxed("Second.", "", "Third.")


def test_citations_are_taken_out() -> None:
    assert html(f"You bought kopi {CITATION}.") == "You bought kopi."


def test_text_that_looks_like_html_is_shown_as_written() -> None:
    assert answer_text("A&W <b>", EN).as_kwargs()["text"] == "A&W <b>"


def test_a_link_shows_its_words_but_never_its_address() -> None:
    assert html("See [your entries](https://evil.example/steal).") == "See your entries."


def test_a_list_of_amounts_is_laid_out_by_the_template() -> None:
    assert html("This week:\n\n- Makan: Rp185.000\n- **Transport**: Rp 7.500") == (
        "This week:\n" + boxed(total_line("Makan", "Rp185.000"), total_line("Transport", "Rp7.500"))
    )


def test_a_list_line_with_words_after_its_amount_keeps_the_list() -> None:
    assert html("- Fore: Rp38.000 on 3 Dec\n- Kenangan: Rp32.000") == (
        boxed("• Fore: Rp38.000 on 3 Dec", "• Kenangan: Rp32.000")
    )


def test_a_name_too_long_for_a_phone_wraps_under_its_own_column() -> None:
    long_name = " ".join(["makan siang di restoran padang sederhana"] * 2)
    lines = box_lines(html(f"- {long_name}: Rp50.000\n- kopi: Rp35.000"))
    assert lines[0].startswith("makan siang") and lines[0].endswith(" Rp50.000")
    assert not lines[1].startswith(" ")  # the rest of the name, under its column
    assert " ".join(" ".join(lines[:-1]).replace("Rp50.000", "").split()) == long_name
    assert lines[-1] == total_line("kopi", "Rp35.000")


def test_a_list_line_still_being_written_is_held_back_while_streaming() -> None:
    assert html("Spent:\n\n- Makan: Rp185.000\n- Transp", is_finished=False) == (
        "Spent:\n" + boxed(total_line("Makan", "Rp185.000"))
    )


def test_a_table_becomes_the_box_with_amounts_lined_up_on_the_right() -> None:
    table = "| Category | Total |\n|---|---|\n| Makan | Rp185.000 |\n| Transport | Rp7.500 |"
    assert html(table) == boxed(
        total_line("Category", "Total"),
        total_line("Makan", "Rp185.000"),
        total_line("Transport", "Rp7.500"),
    )


def test_entries_with_days_get_the_entry_date_amount_columns() -> None:
    shown = html("- Fore | 3 Dec | Rp38.000\n- Kopi Kenangan | 5 Dec | Rp32.000")
    assert shown == boxed(
        entry_line("Entry", "Date", "Amount", 5, 8),
        entry_line("Fore", "3 Dec", "Rp38.000", 5, 8),
        entry_line("Kopi Kenangan", "5 Dec", "Rp32.000", 5, 8),
    )


def test_an_entry_from_another_year_shows_its_year_in_the_date_column() -> None:
    shown = html("- Fore | 3 Dec 2025 | Rp38.000\n- Kopi Kenangan | 5 Dec | Rp32.000")
    assert entry_line("Fore", "3 Dec 2025", "Rp38.000", 10, 8) in shown
    assert entry_line("Kopi Kenangan", "5 Dec", "Rp32.000", 10, 8) in shown


def test_a_table_in_indonesian_months_is_read_back_into_the_persons_own() -> None:
    shown = html("- Fore | 3 Des | Rp38.000\n- Kopi Kenangan | 5 Agu 2025 | Rp32.000")
    assert entry_line("Fore", "3 Dec", "Rp38.000", 10, 8) in shown
    assert entry_line("Kopi Kenangan", "5 Aug 2025", "Rp32.000", 10, 8) in shown


def test_a_row_without_a_day_keeps_its_amount_in_the_amount_column() -> None:
    shown = html("- Fore | 3 Dec | Rp38.000\n- Total | Rp70.000")
    assert box_lines(shown)[-1] == entry_line("Total", "", "Rp70.000", 5, 8)


def test_every_box_line_is_exactly_as_wide_as_a_phone_shows() -> None:
    entries = (
        "- Makan siang di restoran padang sederhana | 6 Dec | Rp1.250.000\n- kopi | 5 Dec | Rp35"
    )
    block = answer_text(entries, EN).as_kwargs()["text"]
    assert {len(line) for line in block.split("\n")} == {BLOCK_WIDTH}
    assert "padang" in block  # wrapped, not cut


def test_japanese_dates_are_short_and_in_japanese_order() -> None:
    shown = answer_text("- コンビニ | 28 Nov | ¥450\n- Sushi | 29 Nov 2025 | ¥1,400", JA).as_html()
    assert "11/28" in shown
    assert "2025/11/29" in shown


def test_a_long_japanese_name_wraps_inside_its_column() -> None:
    name = "新宿駅前のラーメン屋さんで夜ご飯を食べた後のデザートとコーヒーとケーキ"
    shown = answer_text(f"- {name} | 28 Nov | ¥1,200\n- kopi | 28 Nov | ¥450", JA).as_html()
    lines = box_lines(shown)
    assert lines[1].startswith("新宿駅前") and lines[1].endswith("11/28  ¥1,200")
    name_parts = [lines[1].removesuffix("11/28  ¥1,200"), *lines[2:-1]]
    assert "".join(part.strip(" " + WIDE_SPACE) for part in name_parts) == name  # never cut


def test_japanese_is_padded_to_threes_so_the_next_column_lands_exactly() -> None:
    table = "| Entry | Total |\n|---|---|\n| ラーメン | ¥900 |\n| kopi | ¥450 |"
    # Four characters plus two Japanese spaces make six, which take ten columns; the
    # amount still ends on the box's right edge.
    ramen_line = box_lines(html(table))[1]
    assert ramen_line == f"ラーメン{WIDE_SPACE * 2}" + " " * (BLOCK_WIDTH - 10 - 4) + "¥900"


def test_a_half_written_citation_is_held_back_while_streaming() -> None:
    assert html("You bought kopi [entry:2f3a4b5c-00", is_finished=False) == "You bought kopi"


def test_holding_citations_are_taken_out_finished_or_half_written() -> None:
    holding = "[holding:2f3a4b5c-0000-4000-8000-000000000001]"
    assert html(f"Emas Rp15.000.004 {holding}") == "Emas Rp15.000.004"
    assert html("Emas Rp15.000.004 [holding:2f3a", is_finished=False) == "Emas Rp15.000.004"


def test_an_unclosed_bold_is_held_back_while_streaming() -> None:
    assert html("You spent **Rp41", is_finished=False) == "You spent Rp41"


def test_a_table_row_still_being_written_is_held_back_while_streaming() -> None:
    partial = "Totals:\n\n| Category | Total |\n|---|---|\n| Makan | Rp185.000 |\n| Trans"
    shown = html(partial, is_finished=False)
    assert "Makan" in shown
    assert "Trans" not in shown


def test_a_table_header_without_its_divider_is_held_back_while_streaming() -> None:
    assert html("Totals:\n\n| Category | Total |\n", is_finished=False) == "Totals:"


class _ScriptedClient:
    """Streams a fixed answer in small pieces, the way Yosan's ask endpoint does."""

    def __init__(self, answer: str) -> None:
        self.answer = answer

    async def ask(self, *_: object, **__: object) -> AsyncIterator[dict[str, object]]:
        for start in range(0, len(self.answer), 7):
            yield {"type": "text", "text": self.answer[start : start + 7]}
        yield {"type": "done"}


async def _edits_while_streaming(answer: str) -> list[EditMessageText]:
    session = FakeSession()
    bot = Bot(FAKE_TOKEN, session=session)
    question = Message(
        message_id=1,
        date=datetime.now(UTC),
        chat=Chat(id=7, type="private"),
        from_user=User(id=7, is_bot=False, first_name="Tester"),
        text="how much this week?",
    ).as_(bot)
    client = cast(AvaClient, _ScriptedClient(answer))
    await answers.stream_answer(question, client, "user-1", "how much this week?")
    return [method for method in session.sent if isinstance(method, EditMessageText)]


async def test_every_streamed_edit_is_formatted_and_free_of_markdown_symbols(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(answers, "EDIT_INTERVAL_SECONDS", 0)
    edits = await _edits_while_streaming(f"You spent **Rp412.500** {CITATION} this week.")
    assert len(edits) > 3
    for edit in edits:
        assert "**" not in str(edit.text)
        assert "[entry" not in str(edit.text)
        assert edit.parse_mode is None  # entities carry the formatting, so nothing is parsed
    assert edits[-1].text == "You spent Rp412.500 this week."
    assert [entity.type for entity in edits[-1].entities or []] == ["bold"]


def test_a_provider_limit_gets_the_resting_line_not_try_again() -> None:
    """D115: the provider's spend limit has its own words, in every language."""
    for language, lines in replies.LINES.items():
        refusal = {"reason": "provider_limit"}
        assert (
            answers.refusal_line(refusal, lines, InChat(language, "telegram"))
            == lines.provider_resting
        )
        assert lines.provider_resting != lines.answer_failed


async def test_an_answer_that_was_only_citations_says_it_failed() -> None:
    edits = await _edits_while_streaming(CITATION)
    assert edits[-1].text == EN.answer_failed
