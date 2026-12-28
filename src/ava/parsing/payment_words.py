"""Whether a photo's caption, or a message, says it is about a payment for a plan (D133).

Asked only while the person has a plan request open. Code reads it from two short lists and
never a model, so a proof costs nothing and reaches nobody but the admin:

- "sudah transfer", "bukti bayar paket": only payment words. The photo is the proof.
- "sudah bayar listrik 200rb": payment words and something more. It may be a receipt, so
  Yosan asks. It asks about a photo captioned only "lunas" or "paid" too.
- "kopi 35rb": no payment word. A receipt, as on any other day.
"""

import re
from typing import Final, Literal

from ava.parsing.typed_words import normal_word

# only: nothing but payment words; mixed: some, with more around them; none: not one.
type PaymentText = Literal["only", "mixed", "none"]

PAYMENT_WORDS: Final = frozenset(
    {
        "bukti", "bayar", "dibayar", "terbayar", "bayarnya", "pembayaran", "pembayarannya",
        "membayar", "transfer", "ditransfer", "transferan", "tf", "trf", "lunas",
        "proof", "paid", "pay", "payment", "transferred",
    }
)  # fmt: skip
# Words that may stand around them and change nothing.
AROUND_WORDS: Final = frozenset(
    {
        "sudah", "udah", "dah", "sdh", "udh", "telah", "aku", "saya", "ini", "itu", "ya", "yaa",
        "kak", "min", "admin", "yosan", "untuk", "buat", "nya", "foto", "paket", "paketnya",
        "paketku", "pribadi", "langganan", "berlangganan",
        "i", "ve", "have", "already", "of", "for", "my", "the", "this", "is", "here", "it",
        "plan", "subscription", "done", "just",
    }
)  # fmt: skip
# Japanese has no spaces between words: whole messages, and the pieces they are made of.
JAPANESE_ONLY: Final = frozenset(
    {
        "支払い済み", "支払済み", "支払いました", "支払いしました", "支払い完了", "支払い証明",
        "振込済み", "振り込み済み", "振り込みました", "振込しました", "振込完了", "振込証明",
        "送金済み", "送金しました", "入金しました", "入金済み",
    }
)  # fmt: skip
JAPANESE_PIECES: Final = ("支払", "振込", "振り込", "送金", "入金")


# Printed on ordinary receipts, so on a photo they don't say which payment it was for.
STAMPED_ON_RECEIPTS: Final = frozenset({"lunas", "paid", "支払い済み", "支払済み"})


def read_caption(caption: str) -> PaymentText:
    """A photo's caption, read as any text but for the words receipts carry themselves: on
    their own they are "mixed", so Yosan asks before a receipt could reach the admin."""
    words = set(re.findall(r"\w+", normal_word(caption)))
    if words and words <= STAMPED_ON_RECEIPTS:
        return "mixed"
    return read_payment_text(caption)


def read_payment_text(text: str) -> PaymentText:
    normal = normal_word(text)
    if normal in JAPANESE_ONLY:
        return "only"
    words = set(re.findall(r"\w+", normal))
    if not words & PAYMENT_WORDS and not any(piece in normal for piece in JAPANESE_PIECES):
        return "none"
    return "only" if words <= PAYMENT_WORDS | AROUND_WORDS else "mixed"
