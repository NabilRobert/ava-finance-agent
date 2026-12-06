"""How Yosan's answers look on Telegram: the model's markdown, rebuilt as Telegram formatting.

Checked through `as_html()`, the HTML Telegram would draw from the text and its entities.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, cast

from aiogram import Bot
from aiogram.methods import EditMessageText
from aiogram.types import Chat, Message, User

from ava_client import AvaClient
from bot import answers
from bot.cell import BLOCK_WIDTH, WIDE_SPACE, padded
from bot.formatting import answer_text
from bot.lines_en import EN
from bot.lines_ja import JA
from tests.fake_telegram import FAKE_TOKEN, FakeSession

CITATION = "[entry:2f3a4b5c-0000-4000-8000-000000000001]"


def html(markdown: str, is_finished: bool = True) -> str:
    return answer_text(markdown, EN, is_finished).as_html()


def test_bold_italics_and_code_become_telegram_formatting() -> None:
    assert html("You spent **Rp35.000** on *kopi* on `4 Dec`.") == (
        "You spent <b>Rp35.000</b> on <i>kopi</i> on <code>4 Dec</code>."
    )


def boxed(*lines: str) -> str:
    """The box as Telegram draws it: each line padded to the box's full width."""
    return "<pre>" + "\n".join(padded(line) for line in lines) + "</pre>"


def test_a_heading_stays_bold_and_the_rest_goes_in_the_box() -> None:
    assert html("## This week\n\nYou spent Rp35.000.") == (
        "<b>This week</b>\n" + boxed("You spent Rp35.000.")
    )


def test_the_first_paragraph_keeps_its_bold_and_a_list_after_it_goes_in_the_box() -> None:
    assert html("Spending:\n\n- kopi\n- **bensin**") == "Spending:\n" + boxed("• kopi", "• bensin")


def test_a_wrapped_list_line_starts_under_its_text_not_its_bullet() -> None:
    long_line = "Makan is your biggest category this month, well ahead of transport."
    assert html(f"Spending:\n\n- {long_line}\n- Kopi is down.") == "Spending:\n" + boxed(
        "• Makan is your biggest category this month,",
        "  well ahead of transport.",
        "• Kopi is down.",
    )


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
        "This week:\n"
        + boxed(
            "Makan                              Rp185.000",
            "Transport                            Rp7.500",
        )
    )


def test_a_list_line_with_words_after_its_amount_keeps_the_list() -> None:
    assert html("- Fore: Rp38.000 on 3 Dec\n- Kenangan: Rp32.000") == (
        boxed("• Fore: Rp38.000 on 3 Dec", "• Kenangan: Rp32.000")
    )


def test_a_name_too_long_for_a_phone_wraps_under_its_own_column() -> None:
    long_name = "makan siang di restoran padang sederhana dekat kantor"
    assert html(f"- {long_name}: Rp50.000\n- kopi: Rp35.000") == boxed(
        "makan siang di restoran padang      Rp50.000",
        "sederhana dekat kantor",
        "kopi                                Rp35.000",
    )


def test_a_list_line_still_being_written_is_held_back_while_streaming() -> None:
    assert html("Spent:\n\n- Makan: Rp185.000\n- Transp", is_finished=False) == (
        "Spent:\n" + boxed("Makan                              Rp185.000")
    )


def test_a_table_becomes_the_box_with_amounts_lined_up_on_the_right() -> None:
    table = "| Category | Total |\n|---|---|\n| Makan | Rp185.000 |\n| Transport | Rp7.500 |"
    assert html(table) == boxed(
        "Category                               Total",
        "Makan                              Rp185.000",
        "Transport                            Rp7.500",
    )


def test_entries_with_days_get_the_entry_date_amount_columns() -> None:
    shown = html("- Fore | 3 Dec | Rp38.000\n- Kopi Kenangan | 5 Dec | Rp32.000")
    assert shown == boxed(
        "Entry                        Date     Amount",
        "Fore                         3 Dec  Rp38.000",
        "Kopi Kenangan                5 Dec  Rp32.000",
    )


def test_an_entry_from_another_year_shows_its_year_in_the_date_column() -> None:
    shown = html("- Fore | 3 Dec 2025 | Rp38.000\n- Kopi Kenangan | 5 Dec | Rp32.000")
    assert "Fore                    3 Dec 2025  Rp38.000" in shown
    assert "Kopi Kenangan           5 Dec       Rp32.000" in shown


def test_a_row_without_a_day_keeps_its_amount_in_the_amount_column() -> None:
    shown = html("- Fore | 3 Dec | Rp38.000\n- Total | Rp70.000")
    assert shown.endswith("\n" + padded("Total                               Rp70.000") + "</pre>")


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
    name = "新宿駅前のラーメン屋さんで夜ご飯を食べた後のデザート"
    shown = answer_text(f"- {name} | 28 Nov | ¥1,200\n- kopi | 28 Nov | ¥450", JA).as_html()
    assert "新宿駅前のラーメン屋さんで夜ご      11/28  ¥1,200\n飯を食べた後のデザート" in shown


def test_japanese_is_padded_to_threes_so_the_next_column_lands_exactly() -> None:
    table = "| Entry | Total |\n|---|---|\n| ラーメン | ¥900 |\n| kopi | ¥450 |"
    # Four characters plus two Japanese spaces make six, which take ten columns.
    assert f"ラーメン{WIDE_SPACE * 2}{' ' * 30}¥900" in html(table)


def test_a_half_written_citation_is_held_back_while_streaming() -> None:
    assert html("You bought kopi [entry:2f3a4b5c-00", is_finished=False) == "You bought kopi"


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

    async def ask(self, *_: object, **__: object) -> AsyncIterator[dict[str, Any]]:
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
    monkeypatch: Any,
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


async def test_an_answer_that_was_only_citations_says_it_failed() -> None:
    edits = await _edits_while_streaming(CITATION)
    assert edits[-1].text == EN.answer_failed
