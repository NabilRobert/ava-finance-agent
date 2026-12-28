"""The photo of a proof on Telegram (D133): kept, asked about, or left as the receipt it is
on any other day."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.content.tables import attachments
from ava.payments import proofs
from bot.lines_en import EN as BOT_EN
from bot.plan_lines import PLAN_LINES

from ..conftest import Databases
from ..support.ava_client import jpeg
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.plan_chats import PayingPerson

EN = PLAN_LINES["en"]
PAID = "sudah transfer"
YES, NO = 0, 1


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        await conversation.agree_and_set_up()
        for number in range(4):  # four photos that differ, so none is the same file again
            conversation.session.files[f"p{number}"] = jpeg(400 + number, 300)
        yield conversation


@pytest.fixture
async def person(talk: Conversation) -> PayingPerson:
    return PayingPerson(talk.databases, await talk.user_id())


async def _tap(talk: Conversation, button: int) -> None:
    await talk.person.tap(last_buttons(talk.session)[button])


async def test_payment_words_alone_make_the_photo_the_proof(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await talk.person.send_photo(PAID)
    assert talk.seen()[-1] == EN.proof_kept
    assert (await person.state(), await person.proofs()) == ("proof_sent", 1)


@pytest.mark.parametrize("caption", [None, "lunas", "sudah bayar listrik 200rb"])
async def test_any_doubt_asks_and_yes_keeps_it(
    talk: Conversation, person: PayingPerson, caption: str | None
) -> None:
    await person.signs_up()
    await talk.person.send_photo(caption)
    assert (talk.seen()[-1], await person.proofs()) == (EN.proof_question, 0)
    await _tap(talk, YES)
    assert (talk.seen()[-1], await person.proofs()) == (EN.proof_kept, 1)


async def test_no_makes_it_the_receipt_its_caption_says(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await talk.person.send_photo("sudah bayar listrik 200rb")
    await _tap(talk, NO)
    await _tap(talk, 0)  # ✅ on the draft
    assert await talk.count(attachments) == 1
    assert await person.proofs() == 0


async def test_no_without_a_caption_asks_what_it_was(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await talk.person.send_photo(None)
    await _tap(talk, NO)
    assert talk.seen()[-1] == BOT_EN.photo_needs_caption


async def test_a_receipt_stays_a_receipt_while_a_payment_waits(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await talk.person.send_photo("kopi 35rb")
    assert last_buttons(talk.session)[0].startswith("save:")


async def test_with_no_request_open_a_photo_is_as_before(talk: Conversation) -> None:
    await talk.person.send_photo(None)
    assert talk.seen()[-1] == BOT_EN.photo_needs_caption
    await talk.person.send_photo("sudah bayar listrik 200rb")
    assert last_buttons(talk.session)[0].startswith("save:")


async def test_an_album_is_one_proof_with_one_answer(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    before = len(talk.seen())
    await talk.person.send_photo(PAID, "p0", album="a")
    await talk.person.send_photo(None, "p1", album="a")
    await talk.person.send_photo(None, "p2", album="a")
    assert talk.seen()[before:] == [EN.proof_kept]
    assert await person.proofs() == 3


async def test_an_album_without_words_is_asked_about_once(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    before = len(talk.seen())
    await talk.person.send_photo(None, "p0", album="a")
    await talk.person.send_photo(None, "p1", album="a")
    assert talk.seen()[before:] == [EN.proof_question]
    await _tap(talk, YES)
    assert (talk.seen()[-1], await person.proofs()) == (EN.proof_kept, 2)


async def test_a_fourth_photo_is_said_not_to_be_kept(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    for number in range(4):
        await talk.person.send_photo(PAID, f"p{number}")
    assert talk.seen()[-1] == EN.too_many_proofs
    assert await person.proofs() == 3


async def test_past_the_days_room_a_proof_waits_for_tomorrow(
    talk: Conversation, person: PayingPerson, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proofs, "PROOF_BYTES_PER_DAY", 0)
    await person.signs_up()
    await talk.person.send_photo(PAID)
    assert (talk.seen()[-1], await person.proofs()) == (EN.no_room_for_proofs, 0)


async def test_a_new_proof_after_a_rejection_waits_to_be_checked(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.is_rejected()
    await talk.person.send_photo(PAID)
    assert (talk.seen()[-1], await person.state()) == (EN.proof_kept, "proof_sent")


async def test_a_proof_for_an_approved_payment_shows_the_code_instead(
    talk: Conversation, person: PayingPerson
) -> None:
    code = await person.is_approved()
    await talk.person.send_photo(PAID)
    assert f"PAKET {code}" in talk.seen()
    assert await person.state() == "approved"


async def test_an_approval_while_the_question_stood_shows_the_code(
    talk: Conversation, person: PayingPerson
) -> None:
    request = await person.signs_up()
    await talk.person.send_photo(None)
    await person.is_approved_after(request)
    await _tap(talk, YES)
    assert EN.approved in talk.seen()


async def test_a_question_is_answered_once(talk: Conversation, person: PayingPerson) -> None:
    await person.signs_up()
    await talk.person.send_photo(None)
    button = last_buttons(talk.session)[YES]
    await talk.person.tap(button)
    await talk.person.tap(button)
    assert talk.seen()[-1] == EN.question_gone
    assert await person.proofs() == 1


async def test_the_banks_pdf_is_a_proof_while_a_payment_waits(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await talk.person.send_file("application/pdf", PAID)
    assert (talk.seen()[-1], await person.proofs()) == (EN.proof_kept, 1)


async def test_a_file_is_met_with_silence_on_any_other_day(talk: Conversation) -> None:
    before = len(talk.seen())
    await talk.person.send_file("application/pdf", PAID)
    assert len(talk.seen()) == before


async def test_a_file_that_cannot_be_read_says_what_to_send(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    talk.session.files["file-1"] = b"not a picture"
    await talk.person.send_file("image/png", PAID)
    assert talk.seen()[-1] == EN.proof_unusable.format(web="/web")


async def test_a_file_too_large_is_refused_before_it_is_fetched(
    talk: Conversation, person: PayingPerson
) -> None:
    await person.signs_up()
    await talk.person.send_file("application/pdf", PAID, file_size=30 * 1024 * 1024)
    assert talk.seen()[-1] == EN.proof_too_large
