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
from bot.figures import BLOCK_WIDTH
from bot.formatting import answer_text
from bot.lines_en import EN
from tests.fake_telegram import FAKE_TOKEN, FakeSession

CITATION = "[entry:2f3a4b5c-0000-4000-8000-000000000001]"


def html(markdown: str, is_finished: bool = True) -> str:
    return answer_text(markdown, EN, is_finished).as_html()


def test_bold_italics_and_code_become_telegram_formatting() -> None:
    assert html("You spent **Rp35.000** on *kopi* on `4 Dec`.") == (
        "You spent <b>Rp35.000</b> on <i>kopi</i> on <code>4 Dec</code>."
    )


def test_a_heading_becomes_a_bold_line_without_a_gap_after_it() -> None:
    assert html("## This week\n\nYou spent Rp35.000.") == "<b>This week</b>\nYou spent Rp35.000."


def test_bullets_become_dots_on_their_own_lines() -> None:
    assert html("Spending:\n\n- kopi\n- **bensin**") == "Spending:\n\n• kopi\n• <b>bensin</b>"


def test_a_numbered_list_keeps_its_numbers() -> None:
    assert html("1. kopi\n2. bensin") == "1. kopi\n2. bensin"


def test_a_nested_list_is_indented() -> None:
    assert html("- Makan\n  - kopi") == "• Makan\n  • kopi"


def test_paragraphs_are_one_blank_line_apart() -> None:
    assert html("First.\n\n\n\nSecond.") == "First.\n\nSecond."


def test_citations_are_taken_out() -> None:
    assert html(f"You bought kopi {CITATION}.") == "You bought kopi."


def test_text_that_looks_like_html_is_shown_as_written() -> None:
    assert answer_text("A&W <b>", EN).as_kwargs()["text"] == "A&W <b>"


def test_a_link_shows_its_words_but_never_its_address() -> None:
    assert html("See [your entries](https://evil.example/steal).") == "See your entries."


def test_a_list_of_amounts_is_laid_out_by_the_template() -> None:
    assert html("This week:\n\n- Makan: Rp185.000\n- **Transport**: Rp 7.500") == (
        "This week:\n\n<pre>Makan      Rp185.000\nTransport    Rp7.500</pre>"
    )


def test_a_list_line_with_words_after_its_amount_keeps_the_list() -> None:
    assert html("- Fore: Rp38.000 on 3 Dec\n- Kenangan: Rp32.000") == (
        "• Fore: Rp38.000 on 3 Dec\n• Kenangan: Rp32.000"
    )


def test_a_name_in_a_list_of_amounts_is_never_cut() -> None:
    shown = html("- Fore, 3 Dec: Rp38.000\n- Kopi Kenangan, 5 Dec: Rp32.000")
    assert shown == "<pre>Fore, 3 Dec           Rp38.000\nKopi Kenangan, 5 Dec  Rp32.000</pre>"


def test_a_name_too_long_for_a_phone_wraps_with_its_amount_on_the_first_line() -> None:
    shown = html("- makan siang di restoran padang sederhana: Rp50.000\n- kopi: Rp35.000")
    assert shown == (
        "<pre>makan siang di   Rp50.000\n"
        "restoran padang\n"
        "sederhana\n"
        "kopi             Rp35.000</pre>"
    )


def test_a_list_line_still_being_written_is_held_back_while_streaming() -> None:
    assert html("Spent:\n\n- Makan: Rp185.000\n- Transp", is_finished=False) == (
        "Spent:\n\n<pre>Makan  Rp185.000</pre>"
    )


def test_a_table_becomes_a_monospace_block_with_amounts_lined_up_on_the_right() -> None:
    table = "| Category | Total |\n|---|---|\n| Makan | Rp185.000 |\n| Transport | Rp7.500 |"
    assert html(table) == (
        "<pre>Category       Total\nMakan      Rp185.000\nTransport    Rp7.500</pre>"
    )


def test_entries_with_days_get_the_entry_date_amount_columns() -> None:
    shown = html("- Fore | 3 Dec | Rp38.000\n- Kopi Kenangan | 5 Dec | Rp32.000")
    assert shown == (
        "<pre>Entry          Date     Amount\n"
        "Fore           3 Dec  Rp38.000\n"
        "Kopi Kenangan  5 Dec  Rp32.000</pre>"
    )


def test_a_row_without_a_day_keeps_its_amount_in_the_amount_column() -> None:
    shown = html("- Fore | 3 Dec | Rp38.000\n- Total | Rp70.000")
    assert shown.endswith("\nTotal         Rp70.000</pre>")


def test_the_block_is_never_wider_than_a_phone_shows() -> None:
    entries = (
        "- Makan siang di restoran padang sederhana | 6 Dec | Rp1.250.000\n- kopi | 5 Dec | Rp35"
    )
    block = answer_text(entries, EN).as_kwargs()["text"]
    assert max(len(line) for line in block.split("\n")) <= BLOCK_WIDTH
    assert "padang" in block  # wrapped, not cut


def test_a_long_japanese_name_wraps_by_screen_width() -> None:
    shown = html(
        "- 新宿駅前のラーメン屋さんで夜ご飯を食べた | 3 Dec | ¥1,200\n- kopi | 5 Dec | ¥450"
    )
    assert "新宿駅前のラーメ  3 Dec  ¥1,200\nン屋さんで夜ご飯\nを食べた\n" in shown


def test_wide_characters_count_twice_when_columns_are_lined_up() -> None:
    table = "| Entry | Total |\n|---|---|\n| ラーメン | ¥900 |\n| kopi | ¥450 |"
    assert "ラーメン   ¥900\nkopi       ¥450" in html(table)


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
