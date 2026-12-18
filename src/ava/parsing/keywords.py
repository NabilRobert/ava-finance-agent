"""The word lists behind message.py, kept apart so changing a word touches no logic.

Whole words only, matched on the lowered message. Per-person keywords (C3)
arrive with the ledger in slice 2 and sit on top of these starter lists.
"""

import re
import unicodedata
from typing import Final

DEFAULT_SPENDING_CATEGORY: Final = "Lainnya"
SALARY_CATEGORY: Final = "Gaji"
OTHER_INCOME_CATEGORY: Final = "Pemasukan Lain"

SPENDING_KEYWORDS: Final[dict[str, frozenset[str]]] = {
    "Makan": frozenset(
        "makan makanan sarapan minum kopi ngopi nasi bakso soto sate mie ayam roti teh jajan gorengan kerupuk "
        "permen warteg warung gofood grabfood shopeefood".split()
    ),
    "Transport": frozenset(
        "grab gojek ojol ojek taksi bensin pertamax pertalite parkir tol krl mrt lrt busway transjakarta kereta "
        "angkot bus pesawat motor mobil".split()
    ),
    "Belanja": frozenset(
        "belanja belanjaan indomaret alfamart shopee tokopedia lazada pasar supermarket baju sepatu tas laptop "
        "beras sabun sayur".split()
    ),
    "Tagihan": frozenset(
        "tagihan listrik pln pdam wifi internet indihome pulsa kuota kos kost sewa kontrakan cicilan bpjs "
        "asuransi pajak".split()
    ),
    "Hiburan": frozenset(
        "hiburan nonton bioskop netflix spotify youtube karaoke konser game liburan wisata".split()
    ),
    "Kesehatan": frozenset("obat dokter apotek klinik rs sakit gigi vitamin periksa".split()),
}

# Every category an entry can be in, by direction: what the person may pick on a draft (D31).
SPENDING_CATEGORIES: Final[tuple[str, ...]] = (*SPENDING_KEYWORDS, DEFAULT_SPENDING_CATEGORY)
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
# A number right before one of these counts something else: "5 kg", "2 orang".
MEASURE_WORDS: Final = frozenset(
    "kg kilo gram gr ons liter l km meter ml pcs buah biji butir bungkus botol gelas porsi kotak lembar ekor "
    "orang kali hari minggu bulan tahun jam menit".split()
)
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
_FOREIGN_NAMES: Final = "rm dollar dolar ringgit euro yuan renminbi baht rupee rupees peso pesos"
FOREIGN_CURRENCY_PATTERN: Final = (
    rf"[{re.escape(_FOREIGN_SIGNS)}元]"
    rf"|\b(?:{'|'.join((_FOREIGN_CODES + ' ' + _FOREIGN_NAMES).split())})\b"
)
# "2 x 25rb" and "@25rb": the total still needs working out.
PER_ITEM_PATTERN: Final = (
    r"@|(?<![a-z])[0-9]+ ?[x\u00d7](?![a-z])|(?<![a-z0-9])[x\u00d7] ?[0-9]"
    r"|\b(?:per|tiap|setiap|masing|each)\b|(?:rb|ribu|k|jt|juta|[0-9])/[a-z]"
)
# Money that hasn't moved, isn't the person's, or is being denied: "gak dapat 25rb".
NOT_A_TRANSACTION_PATTERN: Final = (
    r"\b(?:saldo|sisa|harga|mau|akan|rencana|besok|nanti|target|batal|belum|kalau|kalo|utang|hutang|pinjam|minjem"
    r"|minus|diskon|kembalian|ga|gak|nggak|ngga|enggak|tidak|tak|kagak)\b|\?$"
)
