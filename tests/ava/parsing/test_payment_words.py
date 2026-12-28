"""Whether a caption or a message says only that a plan was paid for (D133)."""

import pytest

from ava.parsing.payment_words import read_caption, read_payment_text


@pytest.mark.parametrize(
    "typed",
    [
        "sudah transfer",
        "Bukti bayar paket!",
        "udah tf ya kak",
        "proof of payment",
        "I've paid",
        "支払いました",
    ],
)
def test_payment_words_alone_are_only_payment(typed: str) -> None:
    assert read_payment_text(typed) == "only"


@pytest.mark.parametrize(
    "typed", ["sudah bayar listrik 200rb", "transfer ke ibu", "paid 40000", "電気代を支払いました"]
)
def test_payment_words_with_anything_more_are_mixed(typed: str) -> None:
    assert read_payment_text(typed) == "mixed"


@pytest.mark.parametrize("typed", ["kopi 35rb", "paket shopee 50rb", "sudah", "paket", ""])
def test_no_payment_word_is_none(typed: str) -> None:
    assert read_payment_text(typed) == "none"


@pytest.mark.parametrize("caption", ["lunas", "LUNAS!", "Paid", "支払い済み"])
def test_a_word_printed_on_receipts_is_no_proof_on_a_photo_by_itself(caption: str) -> None:
    assert (read_caption(caption), read_payment_text(caption)) == ("mixed", "only")


@pytest.mark.parametrize("caption", ["sudah transfer", "sudah bayar", "sudah lunas", "I've paid"])
def test_saying_it_was_paid_makes_the_photo_the_proof(caption: str) -> None:
    assert read_caption(caption) == "only"


@pytest.mark.parametrize("caption", ["", "👍", "kopi 35rb"])
def test_a_caption_with_no_payment_word_is_a_receipts(caption: str) -> None:
    assert read_caption(caption) == "none"
