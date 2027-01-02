"""The words that make a message a holding (D55), in Indonesian, English and Japanese.

Each list says what the word means: a kind and a side, or a currency. They are read in the
longest-first, so a phrase beats a word inside it ("dana darurat", "dana haji" and "dana
pendidikan" are savings, not the Dana wallet); between equally long words, the order of HOLDING_KINDS decides ("kredit
mobil" is a loan, not a car).
Latin-script words match whole words; Japanese, written without spaces, matches as part of
the text. Adding a word is adding it here, plus a line in the holdings corpus.
"""

from ava.metadata.vocabulary import HoldingKind, HoldingSide

# (kind, side, words), most telling first. Japanese compounds come before the single
# characters they contain: 借金 (debt), 現金 (cash) and 貯金 (savings) all hold 金 (gold),
# and 銀行 (bank) holds 銀 (silver).
HOLDING_KINDS: tuple[tuple[HoldingKind, HoldingSide, tuple[str, ...]], ...] = (
    (
        HoldingKind.LOAN,
        HoldingSide.OWED,
        (
            "hutang",
            "utang",
            "pinjaman",
            "cicilan",
            "angsuran",
            "sisa nyicil",
            "kredit",
            "paylater",
            "kpr",
            "debt",
            "loan",
            "instalment",
            "installment",
            # What a loan is for may be the longer word ("rumah", "apartemen", "house"), so
            # these phrases say the loan is meant, not the home (bug 302).
            "kpr rumah",
            "kpr apartemen",
            "utang apartemen",
            "hutang apartemen",
            "pinjaman apartemen",
            "kredit apartemen",
            "cicilan apartemen",
            "angsuran apartemen",
            "house loan",
            "apartment loan",
            "借金",
            "ローン",
        ),
    ),
    (HoldingKind.OWED_TO_ME, HoldingSide.OWNED, ("piutang", "dipinjam", "貸し")),
    (
        HoldingKind.E_WALLET,
        HoldingSide.OWNED,
        ("gopay", "ovo", "dana", "shopeepay", "linkaja", "e-wallet", "ewallet"),
    ),
    (
        HoldingKind.SAVINGS,
        HoldingSide.OWNED,
        (
            "tabungan",
            "deposito",
            "savings",
            "deposit",
            "dana darurat",
            "dana haji",
            "dana pendidikan",
            "貯金",
            "預金",
            "銀行",
        ),
    ),
    # A pension fund is locked until retirement, so not liquid (D108): Other, not savings.
    # The phrase stays a word, or "dana" (the DANA wallet) would file it as an e-wallet.
    (HoldingKind.OTHER, HoldingSide.OWNED, ("dana pensiun",)),
    (HoldingKind.CASH, HoldingSide.OWNED, ("uang tunai", "現金")),
    (
        HoldingKind.BONDS,
        HoldingSide.OWNED,
        ("obligasi", "sukuk", "sbn", "債券", "国債"),
    ),
    (
        HoldingKind.GOLD,
        HoldingSide.OWNED,
        ("emas", "tabungan emas", "logam mulia", "lm", "gold", "金", "ゴールド"),
    ),
    (HoldingKind.SILVER, HoldingSide.OWNED, ("perak", "silver", "銀")),
    (
        HoldingKind.PROPERTY,
        HoldingSide.OWNED,
        ("tanah", "rumah", "apartemen", "land", "house", "apartment", "土地"),
    ),
    (
        HoldingKind.VEHICLE,
        HoldingSide.OWNED,
        ("mobil", "motor", "car", "motorbike", "車", "バイク"),
    ),
)

# Kind words that count only in a message that is plainly a holding ("aset bonds 10jt",
# "punya bond 5jt"), as yen does: alone, "bond" is a film or paper ("nonton james bond 50rb").
PLAIN_HOLDING_KINDS: tuple[tuple[HoldingKind, HoldingSide, tuple[str, ...]], ...] = (
    (HoldingKind.BONDS, HoldingSide.OWNED, ("bonds", "bond")),
)

# Foreign currencies by their words and marks. Yen counts only in a message that is
# plainly a holding ("aset yen 50000"): "¥850" alone is a yen expense.
CURRENCY_WORDS: dict[str, tuple[str, ...]] = {
    "USD": ("dolar", "dollar", "dollars", "usd", "us$", "$", "ドル"),
    "SGD": ("sgd", "dolar singapura"),
    "EUR": ("euro", "eur", "€"),
    "AUD": ("aud", "dolar australia"),
    "CNY": ("yuan", "rmb", "cny", "人民元"),
    "MYR": ("ringgit", "myr"),
    "SAR": ("riyal", "sar"),
}
YEN_WORDS = ("yen", "円")

# A message starting with this is always a holding (D55).
ALWAYS_A_HOLDING = ("aset", "asset", "資産")
# Banks people keep savings at. Beside "tabungan bca 5jt", "mandiri 3jt" is savings too; alone
# it is no holding word, as money sent through a bank names it as well.
BANKS = (
    "bca", "mandiri", "bni", "bri", "bsi", "btn", "cimb", "danamon", "permata", "ocbc",
    "panin", "maybank", "jago", "jenius", "seabank", "blu", "neo", "superbank", "allo",
)  # fmt: skip
# "I have ...": a holding whose kind the person picks if no other word gives it.
HAVE_WORDS = ("punya", "i have", "持っている")
# What may stand before the holding word of a message that is nothing but a holding:
# "aku punya tanah di bogor" (bug 225).
LEADING_HAVE_WORDS = ("aku punya", "saya punya", *HAVE_WORDS)
# "saldo" (balance) is savings only when no other holding word says more: "saldo ovo" is
# the OVO wallet, "saldo bca" a bank account.
BALANCE_WORDS = ("saldo", "balance", "残高")
# A question about holdings is for Ask, not a draft: "harga emas hari ini?". A bare
# amount's wait (entries/name_wait.py) reads them too: "gimana keuanganku" is no name.
QUESTION_WORDS = (
    "berapa", "brp", "apa", "apakah", "bagaimana", "gimana", "gmn", "kapan", "kenapa", "knp",
    "siapa", "maksudnya", "how", "what", "why", "who", "いくら", "どう",
)  # fmt: skip
# Buying or selling a holding thing: spending, or the holding itself? The person picks.
TRADE_WORDS = ("beli", "jual", "buy", "sell", "bought", "sold", "買", "売")
# A value or balance said of something, never a price paid (bug 246). With an amount and no
# money moved, the person is asked whether it is spending or something they own; it never
# makes a card itself. These count anywhere: "uang cash di brankas 3jt", "I still owe my
# brother 500k".
VALUE_WORDS = ("uang cash", "owe")
# These only right before the amount: "celengan kaleng isinya 200rb", "kebun warisan
# nilainya 90jt", "cc mandiri outstanding 2jt". "nasi box isinya ayam 35rb" and "worth it
# 80rb" don't.
VALUE_BEFORE_AN_AMOUNT = ("nilainya", "isinya", "outstanding", "worth")
# Money moved or given, beside SPENDING_WORDS and TRADE_WORDS: such a message keeps its entry
# ("kasih uang cash ke ibu 500rb").
MONEY_MOVED_WORDS = (
    "dibayar", "lunas", "terima", "diterima", "dapat", "dapet", "kasih", "ngasih", "buat",
    "untuk", "ke", "received", "got",
)  # fmt: skip
# Money going out for a holding thing is spending: petrol for the car, a loan repayment.
SPENDING_WORDS = (
    "bayar", "bensin", "servis", "service", "parkir", "cuci", "topup", "top up", "isi",
    "sewa", "tol", "ganti", "pay", "paid", "支払",
)  # fmt: skip
# Paying one month of a loan: beside an amount, an entry and no holding (D162).
INSTALMENT_WORDS = (
    "cicilan", "nyicil", "cicil", "dicicil", "angsuran", "instalment", "instalments",
    "installment", "installments",
)  # fmt: skip
# Beside an instalment word, these say the amount is what is left to pay: a debt.
STILL_OWED_WORDS = ("sisa", "tinggal", "utang cicilan", "hutang cicilan", "remaining", "left")
