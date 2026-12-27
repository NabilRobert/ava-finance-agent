"""The phrases that send a how-to question to a fixed help answer (D124), not the agent.

Read like ask/router_phrases.py: Latin fragments as whole words (with -ku, -mu or -nya),
Japanese anywhere. A question gets a help answer only when it asks how (HOW_TO), names
exactly one topic, and asks for no figure (ASKS_FOR_A_FIGURE). Anything doubtful goes to
the agent, which reads the same help page, so a phrase that might mislead is left out.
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
# Seeing or finding a receipt already kept is the agent's (its photo tool).
NOT_ATTACHING: Phrases = (
    r"show", r"see", r"view", r"find", r"lihat", r"liat", r"tampilkan", r"tunjukkan",
    r"cari", "見せ", "見る", "見た", "探",
)  # fmt: skip

CURRENCY_THINGS: Phrases = (
    r"currenc(y|ies)", r"mata uang", r"valuta", r"yen", r"dollars?", r"dolar", r"usd",
    r"rupiah", "通貨", "円", "ドル", "外貨", "ルピア",
)  # fmt: skip

BUDGET_THINGS: Phrases = (r"budget\w*", r"ngebudget", r"anggaran", "予算")
