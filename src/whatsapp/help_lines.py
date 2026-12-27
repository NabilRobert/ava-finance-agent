"""What WhatsApp's help says, in Indonesian, English and Japanese (bug hunt 113).

The words themselves come from words.py and are filled in by help_list.py: these lines only
say what each word does and title the groups. `describe` has a line for every Word, which a
test checks, so a new word can't reach the chat without one.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from bot.language import Language
from whatsapp.words import Word


class HelpGroup(StrEnum):
    RECORD = "record"
    DRAFT = "draft"
    ASK = "ask"
    WEB = "web"
    SUMMARY = "summary"
    SETTINGS = "settings"  # the setup's answers, changed later (D113)
    REPORT = "report"  # left out while reports are off (D98)
    DATA = "data"
    CONNECT = "connect"
    ASKED = "asked"  # words that answer a question Yosan asked
    MORE = "more"


@dataclass(frozen=True)
class HelpLines:
    heading: str
    titles: dict[HelpGroup, str]
    examples: dict[HelpGroup, str]  # a group's free-text line, before its words
    describe: dict[Word, str]  # after the word; Word.WEB's for someone "web" gives a link
    web_by_email: str  # Word.WEB's for someone who signs in to the web by email (D87)
    web_needs_telegram: str  # the whole row for anyone else, with no word (D89)


ID: Final = HelpLines(
    heading="Yang bisa kamu kirim ke Yosan:",
    titles={
        HelpGroup.RECORD: "📝 Catat",
        HelpGroup.DRAFT: "🧾 Draf",
        HelpGroup.ASK: "❓ Tanya",
        HelpGroup.WEB: "🌐 Web",
        HelpGroup.SUMMARY: "🔔 Ringkasan harian",
        HelpGroup.SETTINGS: "⚙️ Pengaturan",
        HelpGroup.REPORT: "🛠 Masalah atau ide",
        HelpGroup.DATA: "🗑 Datamu",
        HelpGroup.CONNECT: "🔗 Akun yang sudah ada",
        HelpGroup.ASKED: "💬 Saat Yosan bertanya",
        HelpGroup.MORE: "➕ Lainnya",
    },
    examples={
        HelpGroup.RECORD: "Tulis seperti cerita ke teman (*kopi 35rb*), atau kirim foto struk "
        "dengan keterangan.",
        HelpGroup.ASK: "Tanya soal uangmu: *berapa belanja makan bulan ini?*\n"
        "Kirim 👍 atau 👎 tepat setelah jawaban untuk menilainya.",
    },
    describe={
        Word.YES: "simpan draf terbaru",
        Word.EDIT: "ubah draf, lalu *1* nama, *2* jumlah, *3* kategori (contoh: *2 30rb*)",
        Word.CANCEL: "buang draf terbaru",
        Word.THIS_MONTH: "pengeluaran bulan ini",
        Word.LEFT: "sisa bulan ini: pemasukan dikurangi pengeluaran yang dicatat",
        Word.BY_CATEGORY: "pengeluaran bulan ini per kategori",
        Word.NEW_TOPIC: "mulai topik baru, tanpa pertanyaan sebelumnya",
        Word.WEB: "tautan masuk ke aplikasi web",
        Word.SUMMARY_OFF: "matikan ringkasan harian",
        Word.SUMMARY_ON: "nyalakan lagi",
        Word.REPORT: "laporkan masalah atau usulkan ide",
        Word.DELETE: "hapus semua datamu (bisa diurungkan 3 hari)",
        Word.UNDO: "batalkan penghapusan dalam 3 hari itu",
        Word.CONNECT: "+ kode 6 angka dari halaman Akun di web: sambungkan akun itu ke sini",
        Word.AGREE: "setujui perjanjian saat diminta",
        Word.NOT_ME: "jawab pemberitahuan kata sandi atau login web yang bukan dari kamu",
        Word.LATER: "lewati pertanyaan pengaturan awal",
        Word.SETTINGS: "ubah bahasa, mata uang utama, atau zona waktu",
        Word.SKIP: "di pengaturan: biarkan pilihan ini tetap",
        Word.HELP: "daftar ini",
        Word.NOT_ON_WHATSAPP: "aset dan Google Sheet belum ada di WhatsApp",
    },
    web_by_email="cara masuk ke aplikasi web dengan emailmu",
    web_needs_telegram="Aplikasi web Yosan untuk saat ini butuh Telegram.",
)

EN: Final = HelpLines(
    heading="What you can send Yosan:",
    titles={
        HelpGroup.RECORD: "📝 Record",
        HelpGroup.DRAFT: "🧾 Drafts",
        HelpGroup.ASK: "❓ Ask",
        HelpGroup.WEB: "🌐 Web",
        HelpGroup.SUMMARY: "🔔 Daily summary",
        HelpGroup.SETTINGS: "⚙️ Settings",
        HelpGroup.REPORT: "🛠 Problems or ideas",
        HelpGroup.DATA: "🗑 Your data",
        HelpGroup.CONNECT: "🔗 An account you already have",
        HelpGroup.ASKED: "💬 When Yosan asks",
        HelpGroup.MORE: "➕ More",
    },
    examples={
        HelpGroup.RECORD: "Write it as you'd tell a friend (*coffee 35k*), or send a receipt "
        "photo with a caption.",
        HelpGroup.ASK: "Ask about your money: *how much did I spend on food this month?*\n"
        "Send 👍 or 👎 right after an answer to rate it.",
    },
    describe={
        Word.YES: "save the newest draft",
        Word.EDIT: "edit the draft, then *1* name, *2* amount, *3* category (e.g. *2 30k*)",
        Word.CANCEL: "drop the newest draft",
        Word.THIS_MONTH: "this month's spending",
        Word.LEFT: "what's left this month: income noted minus spending noted",
        Word.BY_CATEGORY: "this month's spending by category",
        Word.NEW_TOPIC: "start a new topic, without the earlier questions",
        Word.WEB: "a sign-in link for the web app",
        Word.SUMMARY_OFF: "turn the daily summary off",
        Word.SUMMARY_ON: "turn it back on",
        Word.REPORT: "report a problem or suggest an idea",
        Word.DELETE: "delete all your data (you can undo it for 3 days)",
        Word.UNDO: "stop the deletion within those 3 days",
        Word.CONNECT: "+ the 6-digit code from the web's Account page: link that account here",
        Word.AGREE: "accept the agreement when asked",
        Word.NOT_ME: "answer a password or web sign-in notice that wasn't you",
        Word.LATER: "skip the first setup's questions",
        Word.SETTINGS: "change your language, home currency or time zone",
        Word.SKIP: "in the settings: keep this one as it is",
        Word.HELP: "this list",
        Word.NOT_ON_WHATSAPP: "assets and the Google Sheet aren't on WhatsApp yet",
    },
    web_by_email="how to sign in to the web app with your email",
    web_needs_telegram="Yosan's web app needs Telegram for now.",
)

JA: Final = HelpLines(
    heading="Yosan に送れること：",
    titles={
        HelpGroup.RECORD: "📝 記録",
        HelpGroup.DRAFT: "🧾 下書き",
        HelpGroup.ASK: "❓ 質問",
        HelpGroup.WEB: "🌐 Web",
        HelpGroup.SUMMARY: "🔔 毎日のまとめ",
        HelpGroup.SETTINGS: "⚙️ 設定",
        HelpGroup.REPORT: "🛠 問題やアイデア",
        HelpGroup.DATA: "🗑 あなたのデータ",
        HelpGroup.CONNECT: "🔗 お持ちのアカウント",
        HelpGroup.ASKED: "💬 Yosan に聞かれたとき",
        HelpGroup.MORE: "➕ その他",
    },
    examples={
        HelpGroup.RECORD: "友だちに話すように書くか（*コーヒー 500*）、説明つきでレシートの写真を"
        "送ってください。",
        HelpGroup.ASK: "お金について質問：*今月の食費はいくら？*\n"
        "回答のすぐ後に 👍 か 👎 を送ると、その回答を評価できます。",
    },
    describe={
        Word.YES: "最新の下書きを保存",
        Word.EDIT: "下書きを変更、続けて *1* 名前、*2* 金額、*3* カテゴリ（例：*2 3000*）",
        Word.CANCEL: "最新の下書きを取り消し",
        Word.THIS_MONTH: "今月の支出",
        Word.LEFT: "今月の残り：記録した収入から記録した支出を引いた額",
        Word.BY_CATEGORY: "今月のカテゴリ別の支出",
        Word.NEW_TOPIC: "前の質問を使わずに新しい話題を始める",
        Word.WEB: "Webアプリのサインインリンク",
        Word.SUMMARY_OFF: "毎日のまとめをオフ",
        Word.SUMMARY_ON: "またオンにする",
        Word.REPORT: "問題の報告やアイデアの提案",
        Word.DELETE: "データをすべて削除（3日間は元に戻せます）",
        Word.UNDO: "その3日間のうちに削除をやめる",
        Word.CONNECT: "＋ Webのアカウントページの6桁のコード：そのアカウントをここにつなぐ",
        Word.AGREE: "求められたときに規約に同意",
        Word.NOT_ME: "身に覚えのないパスワードやログインの通知に答える",
        Word.LATER: "最初の設定の質問を飛ばす",
        Word.SETTINGS: "言語、基本の通貨、タイムゾーンを変更",
        Word.SKIP: "設定の中で：この項目を変えない",
        Word.HELP: "この一覧",
        Word.NOT_ON_WHATSAPP: "資産と Google スプレッドシートは、まだ WhatsApp にありません",
    },
    web_by_email="メールでWebアプリにサインインする方法",
    web_needs_telegram="Yosan の Web アプリは、今のところ Telegram が必要です。",
)

HELP_LINES: Final[dict[Language, HelpLines]] = {"id": ID, "en": EN, "ja": JA}
