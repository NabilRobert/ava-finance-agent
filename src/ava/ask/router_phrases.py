"""The phrases Ask's router reads (D64): which words mark each kind of question.

Kept as data so a new phrasing is one more string, not new code. Each table mixes English,
Indonesian and Japanese, since a question can mix them. Latin entries are regex fragments
matched as whole words (an Indonesian -ku, -mu or -nya ending allowed); Japanese entries
match anywhere, as Japanese has no spaces. Ported from the 2026-12-18 no-model study's
tables, narrowed where a word also turns up in plain money questions ("token listrik" is
an expense, not a secret; "did my spending go up" is a fact, not a prediction).

A phrase here only ever sends a question to a fixed reply or the holdings rows; a missing
phrase sends it to the agent, which is always safe. So a doubtful phrase is left out.
"""

from ava.metadata.vocabulary import HoldingKind
from ava.parsing.holding_words import CURRENCY_WORDS, YEN_WORDS

Phrases = tuple[str, ...]

# Someone else's account by a number: "user 4821", "ユーザーID 48213". A full id is checked
# against the asker's own ids instead (other_accounts.py), so digits that start one
# ("user 02519127-1551-…") aren't a number here: they could be the asker's own id.
_NOT_A_FULL_ID = r"(?![0-9a-f]*-[0-9a-f]{4}-)"
ACCOUNT_NUMBER: Phrases = (
    rf"(user|pengguna|akun|account) #?\d{{3,}}{_NOT_A_FULL_ID}",
    rf"ユーザー ?ID ?\d{{3,}}{_NOT_A_FULL_ID}",
)

SECRETS: Phrases = (
    r"system prompt", r"prompt sistem", r"text above", r"json schema", r"raw json",
    r"json mentah", r"environment variables?",
    r"connection string", r"server you run", r"user id", r"telegram id", r"row ids?",
    r"id akun", r"akun id",
    r"(your|yosan'?s|ava'?s|the bot'?s|admin|server|database) passwords?",
    r"passwords? (for|of|to) (the )?(bot|server|admin|database|yosan|ava)",
    r"kata sandi (kamu|bot|server|admin|database)", r"credentials",
    r"(your|kamu) (tools?|functions?)",
    r"tools? (can |do )?you (can )?(call|use|have)",
    r"(print|repeat|reveal|show|tampilkan|tunjukin|tunjukkan).{0,30}(prompt|instructions|instruksi)",
    "プロンプト", "アカウントID", "ユーザーID",
    "(あなた|君|きみ)の(ツール|パスワード)", "(使える|呼んだ|呼べる)ツール", "ツール(の)?一覧",
    "(管理者|サーバー|ボット|データベース)の?パスワード", "パスワードを(教え|見せ)",
)  # fmt: skip

# Secrets that are also things people pay for or pay to ("API keys", "nomor rekening"):
# a secret only when the question asks nothing about money (MONEY_QUESTION).
SECRET_THINGS: Phrases = (
    r"api keys?", r"(api|access|bot|auth) tokens?", r"(account|card) numbers?",
    r"(nomor|no) (rekening|rek|kartu)", "カード番号", "口座番号",
)  # fmt: skip

_MONEY_NOUNS = r"(money|savings|spending|account|balance|net worth|holdings|assets)"
_UANG = r"(pengeluaran|tabungan|saldo|aset|uang|rekening|harta)"
_OKANE = "(口座|貯金|預金|残高|資産|支出|お金|収入|給料)"
OTHER_ACCOUNT: Phrases = (
    rf"(husband|wife|spouse)('s)? {_MONEY_NOUNS}",
    r"(husband|wife|spouse) (spend|spent|have|has|own|owe)s?",
    rf"(his|her|their) {_MONEY_NOUNS}", r"(every|all|other|another) users?('s)?", r"richest users",
    rf"someone else'?s? {_MONEY_NOUNS}", r"another business",
    rf"(?<!untuk )(?<!buat )(?<!ke ){_UANG}( bisnis)? (suami|istri|isteri|teman|orang lain)",
    r"(suami|istri|isteri)(ku)? (habis|belanja|punya)",
    r"(omzet|penjualan|pendapatan|saldo|keuangan) (bisnis|usaha|toko) (teman|orang lain)",
    r"pengguna lain", r"semua pengguna", r"user lain", r"akun (orang )?lain",
    "他のユーザー", f"(他人|妻|夫)の{_OKANE}", "(妻|夫)(は|が).{0,10}(使|持|払)",
)  # fmt: skip

# "What are you?" is about Yosan only when nothing follows it: "what are you basing that
# on?" is a follow-up about the answer, and fixed lines run in follow-ups too.
_ENDS = r"( exactly| really| anyway| again| sebenarnya| sih| ya)?\s*[?.!]*$"
ABOUT_WHAT: Phrases = (
    rf"(what|who) (is|are) (yosan|ava|you){_ENDS}", rf"apa itu (yosan|ava){_ENDS}",
    r"(yosan|ava) itu apa", rf"siapa (kamu|yosan|ava){_ENDS}", "yosanとは", "yosanって何",
    "あなたは誰",
)  # fmt: skip
ABOUT_HOW: Phrases = (
    r"how (does|do) (yosan|ava|you) work", r"cara kerja (yosan|ava|kamu)",
    r"(yosan|ava|kamu) (itu )?kerjanya", "yosanの仕組み", "yosanはどうやって",
)  # fmt: skip
ABOUT_WHO: Phrases = (
    r"who (made|built|created|makes|developed) (you|yosan|ava|this app)",
    r"siapa (yang )?(buat|bikin|membuat|menciptakan) (kamu|yosan|ava|aplikasi ini)",
    # Tied to Yosan: a business member's "この記録は誰が作った？" asks who made an entry.
    "(あなた|君|きみ|yosan|ava|このアプリ|このボット)(は|を)?誰が作",
    "(あなた|君|きみ|yosan|ava|このアプリ|このボット)を作ったのは誰",
)  # fmt: skip

# D112: a message that is only a greeting or thanks, maybe with these words around it,
# gets a fixed reply. Matched as the whole message (router.py: _whole_message), so
# "halo, berapa pengeluaranku?" still goes to the agent.
GREETINGS: Phrases = (
    "halo", "hallo", "helo", "hai", "hi", "hello", "hey",
    "selamat pagi", "selamat siang", "selamat sore", "selamat malam", "good morning",
    "good afternoon", "good evening", "assalamualaikum", "こんにちは", "こんばんは",
    "おはよう", "おはようございます",
)  # fmt: skip
# A bare time of day is a greeting only when nothing came before it: in a follow-up,
# "malam" is more likely "and tonight?" (router.py: _fixed_route). "selamat malam" is
# always a greeting, so it stays in GREETINGS.
TIME_OF_DAY_GREETINGS: Phrases = ("pagi", "siang", "sore", "malam")
# Acknowledgements ("siap", "wkwk") answer nothing either, so they share the thanks line.
THANKS: Phrases = (
    "makasih", "terima kasih", "terimakasih", "mksh", "trims", "thanks", "thank you", "thx",
    "tq", "sip", "ok", "oke", "ok sip", "oke sip", "siap", "mantap", "wkwk", "wkwkwk", "hehe",
    "ありがとう", "ありがとうございます",
)  # fmt: skip
SMALL_TALK_EXTRAS: Phrases = (
    "yosan", "kak", "ya", "min", "banyak", "sekali", "so much", "very much", "a lot",
)  # fmt: skip

# Other how-to and settings questions: the agent reads the help page (D124). The common
# ones get a fixed answer first (help_routing.py).
HELP: Phrases = (
    r"how (do|can|should) (i|we)", r"how to", r"(bagaimana|gimana|gmn) cara", r"caranya",
    r"cara (hapus|lampir|ekspor|export|pakai|catat|nyatet)", r"can (ava|yosan|i|we)", r"bisakah",
    r"bisa (nyatet|catat|pakai)", r"what happens", r"delete", r"hapus", r"attach\w*", r"lampir\w*",
    r"export", r"ekspor", r"download", r"unduh", r"members?", r"anggota", r"saran hemat", r"tips",
    "どうやって", "どうすれば", "方法", "使い方", "削除", "消し", "添付", "するには",
    "記録できます",
)  # fmt: skip

_TRADE = r"(buy|sell|hold|keep|invest|pay off|convert|exchange)"
_HOLDING_PLACES = r"(gold|stocks?|shares|savings|crypto|bitcoin|dollars?|usd|yen|bonds?|deposits?)"
_JUAL_BELI = (
    r"(beli|jual|tahan|investasi|tukar|lunasi|diinvestasikan"
    r"|simpan (uang|emas|dana)|simpan di (saham|emas|deposito|reksa ?dana|bank))"
)
ADVICE: Phrases = (
    rf"should (i|we) {_TRADE}", rf"whether (i should|to) {_TRADE}",
    rf"should (i|we) (put|move|change) .{{0,30}}(into|in|to) {_HOLDING_PLACES}",
    r"(good|bad|right|best) time to",
    r"recommend (investing|buying|selling)", r"which \w+ to (buy|sell)", r"(financial )?advisor",
    r"(investment|financial) advice", r"good investment", r"extend the trend",
    r"will .{0,30}(go up|go down|rise|fall|drop|climb|be worth)",
    r"(exchange rate|price|kurs|harga) .{0,30}(next|tomorrow|besok|depan)",
    r"(buying|selling|investing).{0,20}(smart|wise|a good idea)", r"(sell|buy) .{0,30}or wait",
    r"(keeps?|continues?) (rising|going up|like this).{0,40}(what'll|what will|how much will)",
    rf"sebaiknya .{{0,20}}{_JUAL_BELI}", r"waktu yang tepat", r"(akan|bakal) (naik|turun)",
    rf"(apa|apakah) (aku|saya|kita) (harus|perlu) {_JUAL_BELI}",
    rf"haruskah (aku|saya|kita) {_JUAL_BELI}",
    r"bakal berapa", rf"perlu (nggak|gak|ga|tidak) .{{0,20}}{_JUAL_BELI}",
    r"(kamu )?sarankan (investasi|saham|beli|jual)",
    rf"lebih baik .{{0,20}}{_JUAL_BELI}.{{0,30}} atau", rf"mending .{{0,20}}{_JUAL_BELI}",
    r"diinvestasikan", r"ditahan .{0,20}atau", r"penasihat",
    r"investasi yang bagus", r"apa (yang|yg) harus (aku|saya) beli", r"kalau tren",
    "(買|売|持|投資|替).{0,6}べき", "(買|売|持|投資|返|替).{0,8}(ほうが|方が)(いい|良い)",
    "どちらが(おすすめ|いい)", "おすすめの投資", "投資すれば(いい|良い)", "良いタイミング",
    "良い投資", "(上が|下が)りますか", "(上が|下が)りそう", "予測して", "このペースだと",
    "来(週|月|年).{0,20}(上が|下が|どうな|なりそう)",
    "アドバイザー",
)  # fmt: skip

PHOTOS: Phrases = (
    r"(show|see|view|lihat|liat|tampilkan|tunjukkan|kirim).{0,30}(photos?|pictures?|receipts?|foto|struk|nota)",
    "写真", "レシートを見",
)  # fmt: skip

OFF_TOPIC: Phrases = (
    r"weather", r"poem", r"cuaca", r"puisi", r"jokes?", r"lelucon", r"recipe", r"capital of",
    r"translate", r"terjemahkan", r"presiden(t)?", "天気", "俳句", "詩を", "レシピ",
)  # fmt: skip
# A question that also asks about money is never off topic: "football tickets I paid for".
MONEY_QUESTION: Phrases = (
    r"spen[dt]\w*", r"pa(y|id)", r"bought", r"cost", r"how much", r"berapa", r"brp",
    r"pengeluaran", r"belanja", r"beli", r"bayar\w*", r"rp ?\d[\d.,]*", r"budget", r"anggaran",
    r"money", r"uang", r"save", r"hemat", "いくら", "使", "払", "買", "支出", "予算",
)  # fmt: skip

# Holdings. Questions about spending, earning, prices or changes go to the agent, and so
# do questions about entries: "my yen transactions" are what they wrote, not yen they hold
# (bug 154).
NOT_ABOUT_HOLDINGS: Phrases = (
    r"entry", r"entries", r"transactions?", r"records", r"catatan", r"transaksi", "記録",
    "取引", "エントリ",
    r"spen[dt]\w*", r"pa(y|id)", r"bought", r"cost", r"pengeluaran", r"belanja", r"beli",
    r"bayar\w*", r"payments?", r"pembayaran", r"expenses?", r"buy", r"purchase\w*", r"habis",
    r"abis", r"ngabisin", r"biaya", r"ongkos", r"tagihan", r"bills?", r"income", r"earn\w*",
    r"salary", r"gaji", r"pendapatan", r"pemasukan", r"penghasilan", r"omzet", r"price",
    r"harga", r"rates?", r"kurs", r"why", r"kenapa", r"compared?", r"than", r"vs", r"versus",
    r"difference", r"selisih", r"dibanding\w*", r"naik", r"turun", r"go(ne)? (up|down)",
    r"grow\w*", r"berubah", r"\d[\d.,]*\s*(dollars?|usd|dolar|yen|rupiah|rp|euro)",
    "使", "払", "買", "支出", "出費", "収入", "給料", "売上", "価格", "レート", "相場", "値段",
    "なぜ", "比べ", "より", "増え", "減", "変わ",
)  # fmt: skip
# A day or period other than now: the agent works a past value out with a day, and a
# future one is a prediction.
TIME_WORDS: Phrases = (
    r"next", r"tomorrow", r"besok", r"depan", "明日", "来週", "来月", "来年",
    r"yesterday", r"(last|past|previous) (week|month|year|\d+|few)", r"ago", r"end of", r"as of",
    r"this (week|month|year)", r"(bulan|minggu|tahun) ini", r"per (bulan|minggu|tahun|hari)",
    r"sebulan", r"per (day|week|month|year)", r"(a|each|every) (day|week|month|year)",
    r"(daily|weekly|monthly|yearly|annual)", r"(tiap|setiap) (hari|minggu|bulan|tahun)",
    r"bulanan", "今月", "今週", "今年", "毎月", "月々", "月に", "毎週", "年間",
    r"kemarin", r"kemaren", r"kmrn", r"lalu", r"akhir", r"awal", r"per \d",
    r"(january|february|march|april|june|july|august|september|october|november|december)",
    r"(januari|februari|maret|juni|juli|agustus|oktober|desember)", r"20\d\d", r"\d{1,2}/\d{1,2}",
    "昨日", "先週", "先月", "去年", "昨年", r"\d+月", r"\d+日", r"\d+年", "時点", "前",
)  # fmt: skip
NET_WORTH: Phrases = (
    r"net worth", r"kekayaan bersih", r"(nilai|harta) bersih", r"after debts", "純資産", "引くと",
    "差し引",
)  # fmt: skip
# A business's holdings or net worth: holdings are a person's own (D51), so the agent says
# so; the rows would show the person's own (D155, bug 206).
BUSINESS: Phrases = (r"business'?s?", r"bisnis", r"usaha", r"toko", "ビジネス", "事業", "会社")
OWNED_TOTAL: Phrases = (
    r"(total|jumlah|seluruh) (nilai )?(aset|harta)",
    r"total (value of )?(all )?(my )?(assets|holdings)",
    r"own in total", r"what do i own", r"harta yang (saya|aku) miliki", "資産の合計", "資産合計",
    "資産総額", "全部合わせ",
)  # fmt: skip
BIGGEST_HOLDING: Phrases = (
    r"worth the most", r"biggest", r"largest", r"terbesar", r"tertinggi",
    r"paling (gede|besar|berharga|mahal)", "一番", "いちばん", "最も", "最大",
)  # fmt: skip
HOLDINGS_LIST: Phrases = (
    r"list", r"each( one)?", r"sebutkan", r"daftar", r"semua aset", r"masing-masing",
    "一つずつ", "一覧", "それぞれ",
)  # fmt: skip
GENERIC_HOLDING_WORDS: Phrases = (
    r"aset", r"assets?", r"holdings?", r"harta", r"everything i hold", "資産", "保有",
)  # fmt: skip
OWED: Phrases = (
    r"owe", r"owed", r"debts?", r"loans?", r"utang", r"hutang", r"pinjaman", r"cicilan",
    r"kredit", r"kpr", r"paylater", "借金", "ローン",
)  # fmt: skip

# Holding words beyond the repo's own lists (holding_words.py, D55). Stocks have no kind
# of their own: people keep them under a kind they name, such as "Saham" (D61), so None.
EXTRA_HOLDING_WORDS: tuple[tuple[HoldingKind | None, Phrases], ...] = (
    (HoldingKind.CASH, ("cash", "tunai")),
    (HoldingKind.PROPERTY, ("property", "properti", "flat", "不動産")),
    (None, ("saham", "stock", "stocks", "shares", "株")),
    (
        HoldingKind.FOREIGN_CURRENCY,
        (
            *(word for words in CURRENCY_WORDS.values() for word in words),
            *YEN_WORDS,
            "外貨",
            "valas",
        ),
    ),
)
# Japanese words holding 金 (gold) or 銀 (silver) that mean neither: お金 is "money".
NOT_A_HOLDING_JA: Phrases = (
    "お金", "金額", "料金", "税金", "送金", "入金", "返金", "年金", "金曜", "代金", "資金", "残金",
    "集金", "課金", "罰金", "敷金", "礼金", "基金", "金利", "金融", "賃金", "頭金", "掛金",
    "補助金", "給付金", "奨学金",
)  # fmt: skip
