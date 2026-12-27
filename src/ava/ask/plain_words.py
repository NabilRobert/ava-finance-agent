"""The closed word tables of D125's plain questions: every word code may meet in one.

Code answers a question only when every word in it is in these tables (ask/plain_reader.py).
So a word belongs here only if it can't change what is asked: "berapa" and "my" are safe,
"rata-rata", "except" and "again" are not, and stay out, sending the question on to the
agent. Matched on NFKC, case-folded text: Latin words whole, with -ku/-mu/-nya allowed,
Japanese anywhere. Phrases are lower case; the longest match wins.

Category names map to the built-in category (entries are filed under the Indonesian name
in every language). A word that is both a category and a general word ("belanja": shopping
or any spending; "lain": other, or else) is listed in AMBIGUOUS: met
alone, it sends the question on; "kategori belanja" still names the category. Words that
could ask something else ("transaksi": "berapa transaksi" is how many) stay out.
"""

from typing import Final, Literal

type Measure = Literal["spending", "income", "left", "biggest", "categories"]
type PeriodWord = Literal[
    "today", "yesterday", "this_week", "last_week", "this_month", "last_month", "this_year",
    "last_year",
]  # fmt: skip

MEASURES: Final[dict[Measure, tuple[str, ...]]] = {
    "spending": (
        "pengeluaran", "keluar", "keluarin", "ngeluarin", "dikeluarkan", "habis", "abis",
        "habisin", "ngabisin", "bayar", "spending", "spend", "spent", "pay", "paid", "expense",
        "purchase", "支出", "出費", "使った", "使いました", "使ってる", "使っている", "つかった",
        # Typos seen in the study's questions: one known misspelling can't change the meaning.
        "pengeluran", "pengluaran", "spned", "spnt",
    ),
    "income": (
        "pemasukan", "pendapatan", "penghasilan", "masuk", "income", "earned", "earn",
        "earnings", "money in", "came in", "come in", "収入", "入金", "入った", "稼いだ",
    ),
    "left": (
        "sisa", "tersisa", "nyisa", "left", "left over", "leftover", "remaining", "残り",
        "残った", "残ってる", "収支",
    ),
    "biggest": (
        "terbesar", "paling besar", "paling gede", "termahal", "paling mahal", "paling boros",
        "biggest", "largest", "top", "most expensive", "一番大きい", "一番高い", "一番高かった",
        "最大", "高い順", "大きい順", "トップ", "ベスト", "高額", "大きい",
    ),
    "categories": (
        "per kategori", "tiap kategori", "setiap kategori", "semua kategori", "by category",
        "per category", "each category", "categories", "breakdown", "pembagian",
        "where did my money go", "カテゴリ別", "カテゴリー別", "カテゴリごと", "カテゴリーごと",
        "内訳",
    ),
}  # fmt: skip

PERIOD_WORDS: Final[dict[PeriodWord, tuple[str, ...]]] = {
    "today": ("hari ini", "today", "今日", "きょう", "本日"),
    "yesterday": ("kemarin", "kmrn", "yesterday", "昨日"),
    "this_week": ("minggu ini", "this week", "今週"),
    "last_week": ("minggu lalu", "minggu kemarin", "last week", "先週"),
    "this_month": ("bulan ini", "bln ini", "this month", "今月", "こんげつ"),
    "last_month": ("bulan lalu", "bulan kemarin", "bln lalu", "last month", "先月"),
    "this_year": ("tahun ini", "thn ini", "this year", "今年"),
    "last_year": ("tahun lalu", "tahun kemarin", "last year", "去年", "昨年"),
}  # fmt: skip

# Spending words that ask for several: with "biggest" and no number, the biggest 5.
PLURALS: Final[tuple[str, ...]] = ("expenses", "purchases")

# Month names, 1 to 12: Indonesian, English and short forms. Japanese months ("12月") are
# read from their digits (plain_reader.py).
MONTH_NAMES: Final[dict[str, int]] = {
    "januari": 1, "january": 1, "jan": 1, "februari": 2, "february": 2, "feb": 2,
    "maret": 3, "march": 3, "mar": 3, "april": 4, "apr": 4, "mei": 5, "may": 5,
    "juni": 6, "june": 6, "jun": 6, "juli": 7, "july": 7, "jul": 7, "agustus": 8,
    "august": 8, "agu": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9, "oktober": 10,
    "october": 10, "okt": 10, "oct": 10, "november": 11, "nov": 11, "desember": 12,
    "december": 12, "des": 12, "dec": 12,
}  # fmt: skip

# Count words for "the biggest N"; digits are read as numbers.
COUNT_WORDS: Final[dict[str, int]] = {
    "satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5, "enam": 6, "tujuh": 7,
    "delapan": 8, "sembilan": 9, "sepuluh": 10, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}  # fmt: skip

# Built-in categories by the words that name them, in three languages.
CATEGORY_NAMES: Final[dict[str, tuple[str, ...]]] = {
    "Makan": ("makan", "makanan", "food", "meals", "eating", "食費", "食事", "食べ物"),
    "Transport": ("transport", "transportasi", "transportation", "交通費", "交通"),
    "Belanja": ("kategori belanja", "shopping"),
    "Tagihan": ("tagihan", "bills", "bill", "utilities", "光熱費", "請求"),
    "Hiburan": ("hiburan", "entertainment", "娯楽費", "娯楽", "エンタメ"),
    "Kesehatan": ("kesehatan", "health", "medical", "医療費", "医療", "健康"),
    # The catch-all, named as "the other expenses": "lain" alone stays ambiguous.
    "Lainnya": ("lainnya", "other", "others", "その他"),
    "Gaji": ("gaji", "gajian", "salary", "wages", "給料", "給与"),
}  # fmt: skip

# Category words that are also general words: met alone, no answer.
# "買い物" is the shopping category or any purchase ("一番高かった買い物").
AMBIGUOUS: Final[tuple[str, ...]] = ("belanja", "belanjaan", "lain", "買い物")

# Words naming the business: read only in a business's question, where its own entries are
# the ones asked about. In a personal question, no answer.
BUSINESS_WORDS: Final[tuple[str, ...]] = (
    "bisnis", "usaha", "business", "business's", "the business", "ビジネス", "事業",
)  # fmt: skip

# "How much": no measure of its own, but with none named, a first question asking how
# much of a period means spending ("berapa bulan ini?").
HOW_MUCH: Final[tuple[str, ...]] = (
    "berapa", "brp", "berapakah", "how much", "much", "いくら", "どれくらい", "どのくらい",
)  # fmt: skip

# Words that say nothing about what is asked: question words, pronouns, particles, and
# "total", which every measure here already is.
FILLERS: Final[tuple[str, ...]] = (
    # Indonesian
    "total", "totalnya", "jumlah", "jumlahnya", "aku", "saya",
    "gue", "gw", "ku", "ya", "dong", "sih", "nih", "kah", "yang", "di", "untuk", "buat",
    "selama", "sejauh", "sampai", "apa", "saja", "aja", "semua", "ada", "tolong", "coba",
    "kasih", "tau", "tahu", "mau", "minta", "sudah", "udah", "udh", "uang", "duit", "daftar",
    "rincian", "dari", "pada", "dalam", "ke", "masih", "bulan", "ongkos",
    # English
    "how", "what", "whats", "what's", "is", "are", "was", "were", "my", "i", "did",
    "do", "have", "has", "been", "the", "a", "so far", "in", "on", "for", "during", "show",
    "me", "tell", "list", "give", "please", "pls", "all", "of", "money", "amount", "sum",
    "overall", "until", "up to", "far", "thing",
    # Japanese: particles and set phrases, matched anywhere
    "合計", "総額", "金額", "の", "は", "を", "に", "で", "が", "か", "ね",
    "よ", "私", "僕", "俺", "今まで", "これまで", "教えて", "ください", "見せて", "です",
    "でした", "全部", "全体", "何円", "円", "まで", "分", "って", "あと", "どの", "もの",
)  # fmt: skip

# "kategori" alone: a category's total when a category is named ("kategori makan"), every
# category's when none is ("kategori apa yang paling besar").
CATEGORY_WORDS: Final[tuple[str, ...]] = ("kategori", "category", "カテゴリ", "カテゴリー")

# Japanese counters after a count: "3つ", "5件".
COUNTERS: Final[tuple[str, ...]] = ("つ", "件", "個")

MAX_COUNT: Final = 10  # the biggest N: past the entries table's 10 rows, the agent answers
DEFAULT_COUNT: Final = 1  # "pengeluaran terbesar", "my biggest expense": the one
DEFAULT_PLURAL_COUNT: Final = 5  # "my biggest expenses", no number given
EARLIEST_YEAR: Final = 2000  # a 4-digit number in these bounds is a year; others, no answer
LATEST_YEAR: Final = 2100
