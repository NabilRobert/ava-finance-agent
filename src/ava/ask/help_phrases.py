"""The phrases that send a how-to question to a fixed help answer (D124), not the agent.

Read like ask/router_phrases.py: Latin fragments as whole words (with -ku, -mu or -nya),
Japanese anywhere. A question gets a help answer only when it asks how (HOW_TO), names
exactly one topic with its action (CURRENCY_ACTIONS and the like), asks for no figure
(ASKS_FOR_A_FIGURE), and is not about the person's own entries (LOOKS_AT_ENTRIES,
NAMES_A_DAY_OR_PERIOD). Anything doubtful goes to the agent, which reads the same help
page, so a phrase that might mislead is left out.
"""

from ava.ask.phrase_matching import Phrases

# A bare "gimana" or "how is" asks how something is going ("anggaran gimana nih"), so
# Indonesian needs "cara" or a "gimana" that leads into doing something.
HOW_TO: Phrases = (
    r"how (do|can|could|should|would|to|does (that|it|this) work)", r"how (i|we|one) ",
    r"is it possible", r"is there a way", r"any way", r"what'?s the (way|process|steps?)",
    r"walk me through", r"where (do|can|should) (i|we)", r"can (ava|yosan|i|we|you)",
    r"(does|do|will) (ava|yosan|you|it) (handle|support|take|accept)",
    r"(bagaimana|gimana|gmn|gmana|bgmn) (cara|biar|kalau|kalo|mau|bikin|buat|mulai)",
    r"caranya", r"cara", r"bisa(kah)?", r"bs", r"di ?mana", r"lewat mana", r"(dari|dr) mana",
    r"ajarin", r"mendukung", r"support",
    "どうやって", "どうやる", "どうやん", "どうすれば", "どうすりゃ", "どうしたら", "方法",
    "やり方", "立て方", "手順", "するには", "使い方", "できますか", "できるの", "できる[?？]",
    "られるの", "られる[?？]", "どこで", "どこから", "対応して",
)  # fmt: skip

# A figure, a conversion or a check on progress: the agent works those out from entries.
ASKS_FOR_A_FIGURE: Phrases = (
    r"how (much|many)", r"berapa", r"brp", r"total", r"jumlah", r"worth", r"nilai",
    r"convert\w*", r"konversi", r"tukar", r"kurs", r"exchange rates?", r"sisa", r"left",
    r"remaining", r"am i doing", r"on track", r"aman", r"lewat", r"melebihi",
    r"\d[\d.,]*(rb|k|jt|ribu|juta)?", "いくら", "合計", "残り", "換算", "評価", "超え",
    r"afford", r"mampu", "余裕",
)  # fmt: skip

# "can you", "bisa" and "できますか" ask how as often as they ask Yosan to do something with
# the person's entries: "can you show my yen entries", "bisa hapus data kemarin". Asking to
# see, list, compare or sum something, or naming a day or a period, makes it the latter, for
# every topic: the agent reads the entries (bug 152). Words for entries or spending alone
# don't count, since a real how-to uses them too ("how do I record an expense in yen").
LOOKS_AT_ENTRIES: Phrases = (
    r"show", r"see", r"view", r"list", r"display", r"compare", r"break ?down", r"check",
    r"look", r"sum( up)?", r"summar\w*", r"lihat", r"liat", r"tampil\w*", r"tunjuk\w*",
    r"cek", r"bandingk\w*", r"rinci\w*", r"rekap\w*", "見せ", "見る", "見た", "見られ", "見れ",
    "比べ", "比較", "一覧", "確認", "内訳",
)  # fmt: skip
# Whole words only: "monthly budget" names no period, and Japanese needs 今月 or 12月, not 月.
NAMES_A_DAY_OR_PERIOD: Phrases = (
    r"today", r"tonight", r"yesterday", r"tomorrow", r"(this|last|next|past) (week|month|year)",
    r"weekend", r"(mon|tues|wednes|thurs|fri|satur|sun)day", r"january", r"february", r"march",
    r"april", r"june", r"july", r"august", r"september", r"october", r"november", r"december",
    r"hari ini", r"kemarin", r"kemaren", r"besok", r"tadi",
    r"(minggu|bulan|tahun) (ini|lalu|kemarin|depan)",
    r"senin", r"selasa", r"rabu", r"kamis", r"jumat", r"sabtu", r"januari", r"februari", r"maret",
    r"mei", r"juni", r"juli", r"agustus", r"oktober", r"desember",
    "今日", "昨日", "明日", "今朝", "今夜", "今週", "先週", "来週", "今月", "先月", "来月", "今年",
    "去年", "[月火水木金土日]曜", r"\d+月", r"\d+日",
)  # fmt: skip

# Deleting everything kept about the person; not one entry, a category or a business.
# Leaving Yosan names both the thing and the action: "退会", "leave Yosan".
LEAVING: Phrases = (r"leave (yosan|ava)", r"close (my |the )?account", "退会")
DELETE_THINGS: Phrases = (
    r"data", r"everything", r"(my )?account", r"akun", r"all (of )?(my|their) records",
    "データ", "アカウント", "情報", "全部", "すべて", "全て", *LEAVING,
)  # fmt: skip
DELETE_ACTIONS: Phrases = (
    r"delet\w*", r"remov\w*", r"eras\w*", r"wip\w*", r"hapus", r"menghapus", r"dihapus",
    r"(h)?ilang(in|kan)", "削除", "消", *LEAVING,
)  # fmt: skip
NOT_ALL_MY_DATA: Phrases = (
    r"entry", r"entries", r"transactions?", r"catatan", r"transaksi", r"categor(y|ies)",
    r"kategori", r"receipts?", r"struk", r"photos?", r"foto", r"holdings?", r"assets?",
    r"aset", r"sheet", r"business", r"bisnis", r"usaha", "記録", "エントリ", "カテゴリ",
    "レシート", "写真", "資産", "事業",
    # Narrowed to what was just written: "the last data I entered" is one entry or a few
    # (bug 152).
    r"last", r"latest", r"recent\w*", r"just now", r"a moment ago", r"entered", r"added",
    r"logged", r"put in", r"typed", r"input", r"terakhir", r"barusan", r"tadi", r"baru",
    r"(ku|di)?masuk(kan|in)", r"(di)?tambah(kan|in)?", "さっき", "先ほど", "最後", "最近",
    "入れた", "入力", "追加",
)  # fmt: skip

RECEIPT_THINGS: Phrases = (
    r"receipts?", r"struk", r"nota", r"bon", r"bills?", r"invoices?", r"faktur",
    r"transfer proofs?", r"bukti (tf|transfer|bayar|pembayaran)", r"pdfs?", "レシート",
    "領収書", "請求書", "振込の控え",
)  # fmt: skip
RECEIPT_ACTIONS: Phrases = (
    r"attach\w*", r"lampir\w*", r"upl\w*d\w*", r"unggah", r"(di)?kirim", r"send",
    # "add my electricity bill" records a bill; adding a photo of one attaches it.
    r"add (a |an |the )?(\w+ )?photos?", r"tempel\w*", "添付", "アップ", "送", "つけ", "付け",
)  # fmt: skip
# Seeing, finding or being sent a receipt already kept is the agent's (its photo tool).
NOT_ATTACHING: Phrases = (
    r"show", r"see", r"view", r"find", r"lihat", r"liat", r"tampilkan", r"tunjukkan",
    r"cari", "見せ", "見る", "見た", "探",
    r"send (it |them )?(back )?(to )?me", r"to me", r"back", r"forward\w*",
    r"kirim(in|kan)? (ke|buat|untuk) (aku|saya|gue|gw)", r"kirimin", r"balik", "送って",
    "送り返", "私に",
)  # fmt: skip

CURRENCY_THINGS: Phrases = (
    r"currenc(y|ies)", r"mata uang", r"valuta", r"yen", r"dollars?", r"dolar", r"usd",
    r"rupiah", "通貨", "円", "ドル", "外貨", "ルピア",
)  # fmt: skip
# Each topic says what the how-to is about: keeping a currency, making a budget. Without
# one ("can you give me my yen transactions") the question is about the person's entries,
# and the agent answers it (bug 152). Japanese 記録 alone is the noun, so it needs a verb.
CURRENCY_ACTIONS: Phrases = (
    r"record(ing)?", r"keep(ing)?", r"log(ging)?", r"writ(e|ing)", r"track(ing)?",
    r"support\w*", r"accept\w*", r"handle\w*", r"take", r"us(e|ing)", r"chang(e|ing)",
    r"switch(ing)?", r"(men|di)?cat[ae]t", r"nyatet", r"(me|di)?pak(ai|e)", r"(meng|di)?ganti",
    r"(meng|di)?ubah", r"mendukung", r"terima", r"simpan",
    "記録(する|でき|して|し)", "付け", "対応", "使", "変え", "変更", "切り替え", "設定",
)  # fmt: skip

BUDGET_THINGS: Phrases = (r"budget\w*", r"ngebudget", r"anggaran", "予算")
BUDGET_ACTIONS: Phrases = (
    r"make", r"making", r"set( up)?", r"setting", r"plan\w*", r"start\w*", r"creat\w*",
    r"stick to", r"keep(ing)?", r"manag\w*", r"budgeting", r"ngebudget", r"bikin",
    r"(mem)?buat", r"(meng|di)?atur", r"mulai", r"pasang", r"(meny|di)?susun",
    "立て", "作", "設定", "組", "管理",
)  # fmt: skip
