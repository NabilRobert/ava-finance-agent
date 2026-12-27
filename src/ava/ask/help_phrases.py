"""The phrases that send a how-to question to a fixed help answer (D124), not the agent.

Read like ask/router_phrases.py: Latin fragments as whole words (with -ku, -mu or -nya),
Japanese anywhere. A question gets a help answer only when it asks how (HOW_TO), names one
topic's thing and action, and has no word left once those and FILLER are taken out
(help_routing.py). Anything doubtful goes to the agent, which reads the same help page, so
a phrase that might mislead is left out.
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
RECEIPT_THINGS: Phrases = (
    r"receipts?", r"photos?", r"pictures?", r"foto", r"gambar", "写真", r"struk", r"nota",
    r"bon", r"bills?", r"invoices?", r"faktur",
    r"transfer proofs?", r"bukti (tf|transfer|bayar|pembayaran)", r"pdfs?", "レシート",
    "領収書", "請求書", "振込の控え",
)  # fmt: skip
RECEIPT_ACTIONS: Phrases = (
    r"attach\w*", r"lampir\w*", r"upl\w*d\w*", r"unggah", r"(di)?kirim", r"send",
    # "add my electricity bill" records a bill; adding a photo of one attaches it.
    r"add (a |an |the )?(\w+ )?photos?", r"tempel\w*", "添付", "アップ", "送", "つけ", "付け",
)  # fmt: skip
# A qualifier that belongs to the thing ("home currency", "monthly budget") is part of it.
CURRENCY_THINGS: Phrases = (
    r"((home|main|default|base|other|foreign) )?currenc(y|ies)",
    r"mata uang( (lain|utama|asing))?", r"valuta( asing)?", r"yen", r"dollars?", r"dolar",
    r"usd", r"idr", r"jpy", r"rupiah", "基本通貨", "通貨", "円", "ドル", "外貨", "ルピア",
)  # fmt: skip
# Each topic says what the how-to is about: keeping a currency, making a budget. Without
# one ("can you give me my yen transactions") the question is about the person's entries,
# and the agent answers it (bug 152). Japanese 記録 alone is the noun, so it needs a verb.
CURRENCY_ACTIONS: Phrases = (
    # Recording an expense in a currency is the how-to itself, not one entry of theirs.
    r"(record|log|track|write|catat|catet)( an?| my)? "
    r"(expenses?|spending|transactions?|pengeluaran|transaksi)",
    "(支出|出費)を?記録", r"record(ing)?", r"keep(ing)?", r"log(ging)?", r"writ(e|ing)",
    r"track(ing)?",
    r"support\w*", r"accept\w*", r"handle\w*", r"take", r"us(e|ing)", r"chang(e|ing)",
    r"switch(ing)?", r"(men|di)?cat[ae]t", r"nyatet", r"(me|di)?pak(ai|e)", r"(meng|di)?ganti",
    r"(meng|di)?ubah", r"mendukung", r"terima", r"simpan",
    "記録(する|でき|して|し)", "付け", "対応", "使", "変え", "変更", "切り替え", "設定",
)  # fmt: skip

BUDGET_THINGS: Phrases = (
    r"((monthly|weekly|yearly) )?budget\w*( (bulanan|mingguan|tahunan))?", r"ngebudget",
    r"anggaran( (bulanan|mingguan|tahunan))?", "(毎月|毎週|月|週|年)の?予算", "予算",
)  # fmt: skip
BUDGET_ACTIONS: Phrases = (
    r"make", r"making", r"set( up)?", r"setting", r"plan\w*", r"start\w*", r"creat\w*",
    r"stick to", r"keep(ing)?", r"manag\w*", r"budgeting", r"ngebudget", r"bikin",
    r"(mem)?buat", r"(meng|di)?atur", r"mulai", r"pasang", r"(meny|di)?susun",
    "立て", "作", "設定", "組", "管理",
)  # fmt: skip

# Words that can't change what a how-to asks: pronouns, articles, politeness, particles.
# Not "me" ("send me the receipt" is the agent's), and no qualifiers: "old", "last", "kopi"
# or "duplicate" left over is what sends a question to the agent (bug 152). A word that
# might matter stays out of here, and its question goes to the agent, which reads the same
# help page.
FILLER: Phrases = (
    r"i", r"i'?m", r"i'?d", r"my", r"we", r"our", r"you", r"your", r"it", r"this", r"that",
    r"the", r"a", r"an", r"to", r"in", r"into", r"on", r"for", r"of", r"with", r"and", r"or",
    r"please", r"pls", r"all", r"any", r"is", r"are", r"am", r"be", r"do", r"does", r"can",
    r"could", r"would", r"should", r"will", r"there", r"here", r"just", r"ok(ay)?", r"hi",
    r"hello", r"hey", r"yosan", r"ava", r"want", r"wanna", r"need", r"how", r"way",
    r"possible", r"so", r"what",
    r"aku", r"saya", r"gue", r"gw", r"ku", r"kamu", r"ini", r"itu", r"yang", r"di", r"ke",
    r"dari", r"untuk", r"dengan", r"dan", r"atau", r"semua", r"mau", r"ingin", r"pengen",
    r"tolong", r"mohon", r"dong", r"ya", r"yah", r"deh", r"sih", r"nih", r"kah", r"lah",
    r"gak", r"ga", r"gk", r"nggak", r"ngga", r"enggak", r"tidak", r"apa", r"apakah",
    r"gimana", r"bagaimana", r"gmn", r"aja", r"saja", r"juga", r"kak", r"min", r"sini",
    r"permisi", r"seluruh", r"beserta", r"kalo", r"kalau", r"completely", r"permanently",
    r"secara permanen",
    "教えて(ください|下さい)?", "私の", "僕の", "自分の", "お願い(します)?",
)  # fmt: skip
# Hiragana left over is fine only when it splits wholly into these particles and endings,
# so "さっき" or "この" still counts as a word.
JAPANESE_ENDINGS: Phrases = (
    "は", "が", "を", "に", "で", "と", "の", "も", "へ", "や", "か", "ね", "よ", "な", "ん",
    "る", "り", "て", "た", "ば", "ら", "す", "う", "く", "せ", "え", "れ", "い", "って",
    "ます", "ました", "ません", "ましょう", "です", "でしょう", "だ", "する", "します", "して",
    "した", "したい", "しよう", "しない", "される", "できる", "でき", "られる", "れる", "れば",
    "たら", "たい", "ない", "いい", "よい", "ください", "くれ", "くれる", "もらえ", "もらう",
    "ほしい", "けど", "んだ", "のか", "かな", "あり", "ある", "いる", "います", "どう",
)  # fmt: skip
