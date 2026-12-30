"""The word lists behind message.py, kept apart so changing a word touches no logic.

Whole words only, matched on the lowered message. The category word lists are data, in
category_words/ (starter_words.py reads them, D123).
"""

import re
import unicodedata
from typing import Final

DEFAULT_SPENDING_CATEGORY: Final = "Lainnya"
SALARY_CATEGORY: Final = "Gaji"
OTHER_INCOME_CATEGORY: Final = "Pemasukan Lain"

# Every category an entry can be in, by direction: what the person may pick on a draft (D31).
# Their words are data (starter_words.py, D123); each has a word file per language.
SPENDING_CATEGORIES: Final[tuple[str, ...]] = (
    "Makan",
    "Transport",
    "Belanja",
    "Tagihan",
    "Hiburan",
    "Kesehatan",
    DEFAULT_SPENDING_CATEGORY,
)
INCOME_CATEGORIES: Final[tuple[str, ...]] = (SALARY_CATEGORY, OTHER_INCOME_CATEGORY)

SALARY_WORDS: Final = frozenset("gaji gajian thr bonus upah honor lembur".split())
# Selling counts as money in ("jual kopi 850rb"), but not "dijual": that's for sale, not sold.
OTHER_INCOME_WORDS: Final = frozenset(
    "terima nerima diterima dapat dapet mendapat pemasukan pendapatan angpao cashback refund "
    "jual jualan terjual penjualan laku omzet omset".split()
)
# "masuk" (came in) is money in: "850rb masuk", "uang masuk". Not when it's an entrance or a
# cold: "tiket masuk", "biaya masuk", "karcis masuk", "ongkos masuk", "masuk angin".
MONEY_IN_PATTERN: Final = r"(?<!tiket )(?<!biaya )(?<!karcis )(?<!ongkos )\bmasuk\b(?! angin)"
# English selling, done (bug 245): "got 200k from selling my old desk", "sold my bike". Not
# "sell" ("sell my desk 200k" may be for sale, as "dijual" is), a "selling fee", nor "sold out".
SOLD_PATTERN: Final = r"\bsold\b(?! out)|\bfrom selling\b"
# "bayar gaji art" is money leaving, whatever the word "gaji" suggests.
SPENDING_VERBS: Final = frozenset("bayar beli".split())

# Slice 3 routes these before parsing. Refusing here too means a routing slip
# can't turn "budget makan 2jt" into a Rp2,000,000 entry.
COMMAND_WORDS: Final = frozenset("rekap budget kategori hapus ekspor bantuan".split())

# A number right after one of these isn't money: "tgl 25", "jam 7", "part 2", "season 3".
NUMBER_LABEL_WORDS: Final = frozenset(
    "tgl tanggal jam pukul tahun thn no nomor kode lantai kamar meja "
    "part season eps episode chapter vol volume jilid".split()
)
# A small number beside one of these is an age, a stage or a span, never money: "umurku 47",
# "semester 5", "anak ke 3", "udah 6 taun" (bug 230). Only under MIN_UNITLESS_RUPIAH, so
# "bayar semester 5000000" stays an entry.
STAGE_LABEL_WORDS: Final = frozenset("umur umurku usia usiaku semester kelas".split())
STAGE_LABEL_PHRASES: Final = ("anak ke",)
STAGE_MEASURE_WORDS: Final = frozenset("taun thn bln semester".split())
# A number right before one of these counts something else: "5 kg", "2 orang", "6 months"
# (a span, never an amount: bug 211).
# Quantities of a thing ("5 kg", "10 gb"), which may come with a purchase (bug 243), and spans
# of time or people ("2 minggu", "5 orang"), which money received is often paid for.
QUANTITY_WORDS: Final = frozenset(
    "kg kilo gram gr ons liter l km meter ml pcs buah biji butir bungkus botol gelas porsi kotak lembar ekor "
    "gb mb".split()
)
SPAN_WORDS: Final = frozenset(
    "orang kali hari minggu bulan tahun jam menit harinya "
    "day days week weeks month months year years hour hours minute minutes".split()
)
MEASURE_WORDS: Final = QUANTITY_WORDS | SPAN_WORDS
# What may come right before an item count: "beli 2 kopi 50rb", "jual 3 kue 45rb".
COUNTING_VERBS: Final = frozenset("beli jual terjual".split())

NUMBER_WORDS: Final = frozenset(
    "satu dua tiga empat lima enam tujuh delapan sembilan sepuluh sebelas belas puluh ratus ribu juta "
    "seratus setengah seperempat".split()
)

# Currencies Ava doesn't read. Yen is read (amount.py), so it isn't here. Every Unicode
# currency sign but the yen signs (₩ ₫ ₹ ฿ € $ …), 元 (yuan), the codes people around
# Indonesia and Japan meet, and a few unmistakable names. Without them "makan ₩5000" would
# be drafted as Rp5.000. Words that are also everyday Indonesian are left out: "dong"
# ("bayar dong 50rb"), "rs" (rumah sakit), "won".
_KEPT_SIGNS: Final = "¥￥"
_FOREIGN_SIGNS: Final = "".join(
    char
    for char in map(chr, range(0x10000))  # every currency sign sits in the first plane
    if unicodedata.category(char) == "Sc" and char not in _KEPT_SIGNS
)
_FOREIGN_CODES: Final = (
    "usd sgd myr eur gbp aud nzd cad chf hkd twd cny rmb krw vnd thb php inr sar aed"
)
_FOREIGN_NAMES: Final = "dollar dolar ringgit euro yuan renminbi baht rupee rupees peso pesos"
# "RM" is ringgit only right beside a number ("rm 50", "15 rm"); elsewhere it is a rumah makan,
# a restaurant: "sarapan di rm sederhana 32.000" (bug 237).
_RINGGIT_MARK: Final = r"\brm ?[0-9]|[0-9] ?rm\b"
FOREIGN_CURRENCY_PATTERN: Final = (
    rf"[{re.escape(_FOREIGN_SIGNS)}元]"
    rf"|\b(?:{'|'.join((_FOREIGN_CODES + ' ' + _FOREIGN_NAMES).split())})\b"
    rf"|{_RINGGIT_MARK}"
)
# "2 x 25rb" and "@25rb": the total still needs working out.
PER_ITEM_PATTERN: Final = (
    r"@|(?<![a-z])[0-9]+ ?[x\u00d7](?![a-z])|(?<![a-z0-9])[x\u00d7] ?[0-9]"
    r"|\b(?:per|tiap|setiap|masing|each)\b|(?:rb|ribu|k|jt|juta|[0-9])/[a-z]"
)
# "tiap" or "setiap" before a date says how often, not when: "kirim adek 500rb tiap tgl 10"
# is no price per item and wasn't sent on the 10th (bug 239).
EVERY_WORDS: Final = frozenset("tiap setiap".split())
# The word before a total beside a price each: "risol 4 biji @3rb total 12rb" (bug 238).
TOTAL_WORDS: Final = frozenset("total totalnya jadi".split())
# One of a series, never money: the 3 and 12 of "cicilan kulkas ke 3 dari 12, 400rb" (bug 247).
SERIES_PLACE_PATTERN: Final = r"\bke ?[0-9]+ dari [0-9]+\b"
# How often, after a times sign: "2x seminggu" is twice a week, no price per item (bug 227).
HOW_OFTEN_WORDS: Final = frozenset(
    "sehari seminggu sepekan sebulan setahun daily weekly monthly yearly".split()
)
# Money that hasn't moved, isn't the person's, or is being denied: "gak dapat 25rb".
NOT_A_TRANSACTION_PATTERN: Final = (
    r"\b(?:saldo|sisa|harga|mau|akan|rencana|besok|nanti|target|batal|belum|kalau|kalo|utang|hutang|pinjam|minjem"
    r"|minus|diskon|kembalian|ga|gak|nggak|ngga|enggak|tidak|tak|kagak)\b|\?$"
)
