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
        "habisin", "ngabisin", "bayar", "spending", "spend", "spent", "paid", "did i pay",
        "have i spent", "have spent", "i have spent", "was spent", "was my spending",
        "were my expenses", "expense", "purchase", "biaya", "spends", "spendings",
        "expenditure", "expenditures", "outgoings",
        "money out", "went out", "支出", "出費", "使った", "使いました", "使ってる",
        "使っている", "つかった", "支払い", "支払った", "払った", "出ていった", "ししゅつ",
        # Common misspellings: one known misspelling can't change the meaning.
        "pengeluran", "pengluaran", "pengeluarn", "pengelaran", "spned", "spnt", "spedning",
        "spendng", "spening", "expences", "expence",
    ),
    "income": (
        "pemasukan", "pendapatan", "penghasilan", "masuk", "income", "earned", "earn",
        "earnings", "earning", "incomes", "revenue", "have i earned", "have earned",
        "was my income", "were my earnings", "money in", "came in", "come in",
        "penerimaan", "収入", "入金", "入った", "入ってきた", "稼いだ", "稼ぎ", "所得",
        "しゅうにゅう",
        "pemasukkan", "pemasukn", "pendapatn", "incom", "incoem", "imcome",  # misspellings
    ),
    "left": (
        "sisa", "tersisa", "nyisa", "masih sisa", "left", "have left", "was left", "left over",
        "leftover", "remaining", "remain",
        "remains", "net", "残り", "残った", "残ってる", "のこり", "あと", "収支",
        # Out: "balance" and 残高 (a bank balance, which this is not), "tinggal" (also
        # "to live"), "savings" (an account).
    ),
    "biggest": (
        "terbesar", "paling besar", "paling gede", "termahal", "paling mahal", "paling boros",
        "tertinggi", "paling tinggi", "terbanyak", "paling banyak", "biggest", "largest",
        "top", "most expensive", "priciest", "costliest", "most costly", "highest",
        "single biggest", "一番大きい", "一番高い", "一番高かった", "いちばん大きい",
        "いちばん高い", "いちばん高かった", "最も高い", "最も高かった", "最も大きい", "最高額",
        "最大", "高い順", "大きい順", "トップ", "ベスト", "高額", "大きい", "大きな出費",
        # Out: "big" and 高い alone ("is my spending high?" asks yes or no).
    ),
    "categories": (
        "per kategori", "tiap kategori", "setiap kategori", "semua kategori", "by category",
        "per category", "each category", "every category", "all categories", "categories",
        "by categories", "split by category", "grouped by category", "breakdown", "pembagian",
        "bagi per kategori", "dibagi per kategori", "per jenis", "where did my money go",
        "カテゴリ別", "カテゴリー別", "カテゴリごと", "カテゴリーごと", "カテゴリ毎",
        "カテゴリー毎", "各カテゴリ", "各カテゴリー", "カテゴリ一覧", "カテゴリー一覧",
        "費目別", "項目別", "内訳",
    ),
}  # fmt: skip

PERIOD_WORDS: Final[dict[PeriodWord, tuple[str, ...]]] = {
    "today": ("hari ini", "hr ini", "today", "todays", "tody", "今日", "きょう", "本日"),
    "yesterday": (
        "kemarin", "kemaren", "kmrn", "kmrin", "kmaren", "kmarin", "yesterday", "yday",
        "yesterdays", "yesteday", "yesturday", "昨日", "きのう",
    ),
    "this_week": ("minggu ini", "mgg ini", "pekan ini", "this week", "今週", "こんしゅう"),
    "last_week": (
        "minggu lalu", "minggu kemarin", "minggu kemaren", "mgg lalu", "pekan lalu",
        "minggu kmrn", "minggu kmarin", "mgg kemarin", "mgg kemaren", "mgg kmrn", "last week",
        "previous week", "先週", "せんしゅう",
    ),
    "this_month": (
        "bulan ini", "bln ini", "this month", "current month", "month to date", "今月",
        "こんげつ", "当月",
    ),
    "last_month": (
        "bulan lalu", "bulan kemarin", "bulan kemaren", "bulan sebelumnya", "bln lalu",
        "bln kemarin", "bln kemaren", "bulan kmrn", "bln kmrn", "bulan kmarin", "bln kmarin",
        "bulan kmrin", "bln kmrin", "bulan kmaren", "bln kmaren", "last month", "previous month",
        "先月", "せんげつ", "前月",
    ),
    "this_year": (
        "tahun ini", "thn ini", "this year", "year to date", "ytd", "今年", "ことし", "年初から",
    ),
    "last_year": (
        "tahun lalu", "tahun kemarin", "tahun kemaren", "tahun sebelumnya", "thn lalu",
        "last year", "previous year", "去年", "昨年", "きょねん", "前年",
    ),
    # Out: "past week" and "past month" (the last 7 or 30 days, not the calendar ones),
    # 今年度 (a fiscal year), "semalam" (last night).
}  # fmt: skip

# Spending words that ask for several: with "biggest" and no number, the biggest 5.
PLURALS: Final[tuple[str, ...]] = ("expenses", "purchases")

# Month names, 1 to 12: Indonesian, English and short forms. Japanese months ("12月") are
# read from their digits (plain_reader.py).
MONTH_NAMES: Final[dict[str, int]] = {
    "januari": 1, "january": 1, "jan": 1, "februari": 2, "february": 2, "feb": 2,
    "maret": 3, "march": 3, "mar": 3, "april": 4, "apr": 4, "mei": 5, "in may": 5,
    "for may": 5, "of may": 5, "during may": 5,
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
    "Makan": (
        "makan", "makanan", "food", "meals", "eating", "食費", "食事", "食べ物", "しょくひ",
    ),
    "Transport": (
        "transport", "transportasi", "transportation", "交通費", "交通", "こうつうひ",
    ),
    "Belanja": ("kategori belanja", "shopping", "ショッピング"),
    # 固定費 (fixed costs) are filed as bills; the answer names Tagihan, so a reader who
    # meant rent too sees which category was totalled.
    "Tagihan": (
        "tagihan", "bills", "bill", "utilities", "utility", "光熱費", "公共料金", "固定費", "請求",
    ),
    "Hiburan": ("hiburan", "entertainment", "leisure", "娯楽費", "娯楽", "エンタメ", "レジャー"),
    "Kesehatan": ("kesehatan", "health", "healthcare", "medical", "医療費", "医療", "健康"),
    # The catch-all, named as "the other expenses": "lain" alone stays ambiguous.
    "Lainnya": (
        "lainnya", "lain-lain", "lain lain", "lainlain", "other", "others", "misc",
        "miscellaneous", "その他", "雑費",
    ),
    "Gaji": (
        "gaji", "gajian", "upah", "salary", "wages", "paycheck", "給料", "給与", "きゅうりょう",
    ),
    # Out: "jajan" (snacks, a part of Makan), "groceries" and "travel" (each fits two).
}  # fmt: skip

# Category words that are also general words: met alone, no answer.
# "買い物" is the shopping category or any purchase ("一番高かった買い物").
AMBIGUOUS: Final[tuple[str, ...]] = (
    "belanja", "belanjaan", "lain", "買い物",
    # Bug 156: words or phrases that ask something else beside a plain reading.
    "pay",  # also a salary ("my pay"); "did i pay" is read as spending
    "may",  # also "may I spend"; a month only as "in may", "for may", "of may"
    "ada berapa", "berapa banyak",  # also how many entries
    "jumlah kategori", "total kategori", "total categories",  # also how many categories
)  # fmt: skip

# Words naming the business: read only in a business's question, where its own entries are
# the ones asked about. In a personal question, no answer.
BUSINESS_WORDS: Final[tuple[str, ...]] = (
    "bisnis", "usaha", "business", "business's", "the business", "ビジネス", "事業",
)  # fmt: skip

# "How much": no measure of its own, but with none named, a first question asking how
# much of a period means spending ("berapa bulan ini?").
HOW_MUCH: Final[tuple[str, ...]] = (
    "berapa", "brp", "brapa", "brpa", "berapakah", "seberapa", "how much",
    "much", "いくら", "どれくらい", "どのくらい", "どれぐらい", "どのぐらい", "どれだけ",
    "どんだけ",
    # Out: "how many" and いくつ, which ask how many entries.
)  # fmt: skip

# Words that say nothing about what is asked: question words, pronouns, particles, and
# "total", which every measure here already is.
FILLERS: Final[tuple[str, ...]] = (
    # Indonesian
    "aku", "saya",
    "gue", "gw", "ku", "ya", "dong", "sih", "nih", "kah", "yang", "di", "untuk", "buat",
    "selama", "sejauh", "apa", "saja", "aja", "semua", "ada", "tolong", "coba", "kasih",
    "tau", "tahu", "mau tau", "mau tahu", "minta", "sudah", "udah", "udh", "pada",
    "dalam", "ke", "bulan", "ongkos", "sepanjang", "deh", "kak",
    # English
    "how", "what", "whats", "what's", "is", "are", "my", "i", "did", "do", "the", "a",
    "so far", "in", "on", "for", "during", "show", "me", "tell", "give", "please",
    "pls", "all", "of", "amount", "thing", "it", "it's", "i've", "ive", "can you tell me",
    "can you show me", "could you tell me", "could you show me", "can you give me",
    "what was my", "what were my", "what was the", "what were the",
    # Japanese: particles and set phrases, matched anywhere
    "金額", "の", "は", "を", "に", "で", "が", "か", "ね",
    "よ", "私", "僕", "俺", "今まで", "これまで", "今日まで", "教えて", "ください",
    "です", "でした", "全部", "全体", "何円", "分", "って", "どの", "もの", "だった", "ですか",
    "知りたい", "お願い", "お願いします", "ちょうだい",
    # Out (bug 156), as each can change what is asked: can, could, may and mau (what one
    # could or will spend); have, has, been, was, were ("was I paid", "what do I have");
    # until, up to, sampai, dari and まで (a span, not one period); あと and masih (what is
    # still to come; あと is read as "left"); you; します (a plan); 円 ("in yen"). Their safe
    # uses come back as whole phrases ("can you tell me", "what were my", "have i spent",
    # "今日まで"); "what was i paid" has none of them.
)  # fmt: skip

# Words asking for the entries themselves: today the agent lists them all, where code
# would give a total and the 3 biggest. No answer, unless the question is the biggest N,
# per category or what is left, or names a total ("show me my total spending").
LIST_WORDS: Final[tuple[str, ...]] = (
    "list", "show all", "show me my", "daftar", "rincian", "apa saja", "apa aja", "一覧",
    "明細", "見せて",
)  # fmt: skip

# Words naming a total: nothing to read on their own, but they keep a list word's question
# with code, since a total is what it asks.
TOTAL_WORDS: Final[tuple[str, ...]] = (
    "total", "totalnya", "total's", "jumlah", "jumlahnya", "keseluruhan", "sum", "overall",
    "合計", "総額", "トータル", "ごうけい",
)  # fmt: skip

# Money words name no measure: "berapa uangku bulan ini" asks what is left or owned, not
# what was spent. With no measure and no category, no answer; "uang makan" names Makan.
MONEY_WORDS: Final[tuple[str, ...]] = ("uang", "duit", "money", "お金")

# Built-in income categories. A spending word with one ("habis gajian": after payday;
# "spent salary") asks something else, and so does an income word with a spending one.
INCOME_CATEGORIES: Final[frozenset[str]] = frozenset({"Gaji"})

# "kategori" alone: a category's total when a category is named ("kategori makan"), every
# category's when none is ("kategori apa yang paling besar").
CATEGORY_WORDS: Final[tuple[str, ...]] = (
    "kategori", "kategory", "katagori", "category", "catagory", "categroy", "カテゴリ",
    "カテゴリー",
)  # fmt: skip

# Japanese counters after a count: "3つ", "5件".
COUNTERS: Final[tuple[str, ...]] = ("つ", "件", "個")

MAX_COUNT: Final = 10  # the biggest N: past the entries table's 10 rows, the agent answers
DEFAULT_COUNT: Final = 1  # "pengeluaran terbesar", "my biggest expense": the one
DEFAULT_PLURAL_COUNT: Final = 5  # "my biggest expenses", no number given
EARLIEST_YEAR: Final = 2000  # a 4-digit number in these bounds is a year; others, no answer
LATEST_YEAR: Final = 2100
