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
    PLAN = "plan"  # left out while plans are off (D134)
    WEB = "web"
    SUMMARY = "summary"
    ASSETS = "assets"  # left out until assets open (D51, D119)
    SHEET = "sheet"  # the same (D120)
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
    describe: dict[Word, str]  # after the word


ID: Final = HelpLines(
    heading="Yang bisa kamu kirim ke Yosan:",
    titles={
        HelpGroup.RECORD: "📝 Catat",
        HelpGroup.DRAFT: "🧾 Draf",
        HelpGroup.ASK: "❓ Tanya",
        HelpGroup.ASSETS: "💰 Aset",
        HelpGroup.SHEET: "📊 Google Sheet",
        HelpGroup.PLAN: "⭐ Paket",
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
        HelpGroup.PLAN: "Kirim *paket* untuk melihat paketmu, sisanya, dan langkah berikutnya.",
        HelpGroup.ASSETS: "Tulis yang kamu punya atau utang: *emas 10 gram*, *hutang 2jt*.",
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
        Word.ASSETS: "total asetmu, atau nyalakan aset",
        Word.ASSETS_OFF: "matikan aset, atau hapus asetmu",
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
        Word.SHEET: "tautan dan pembaruan terakhir sheet kamu, atau cara menyambungkannya",
        Word.SHEET_UPDATE: "perbarui sekarang",
        Word.SHEET_OFF: "putuskan sheet",
    },
)

EN: Final = HelpLines(
    heading="What you can send Yosan:",
    titles={
        HelpGroup.RECORD: "📝 Record",
        HelpGroup.DRAFT: "🧾 Drafts",
        HelpGroup.ASK: "❓ Ask",
        HelpGroup.ASSETS: "💰 Assets",
        HelpGroup.SHEET: "📊 Google Sheet",
        HelpGroup.PLAN: "⭐ Plan",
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
        HelpGroup.PLAN: "Send *plan* to see your plan, what is left, and what to do next.",
        HelpGroup.ASSETS: "Write what you own or owe: *gold 10 gram*, *debt 2jt*.",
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
        Word.ASSETS: "your total, or switch assets on",
        Word.ASSETS_OFF: "switch assets off, or delete your holdings",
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
        Word.SHEET: "your sheet's link and last update, or how to connect one",
        Word.SHEET_UPDATE: "update it now",
        Word.SHEET_OFF: "disconnect the sheet",
    },
)

JA: Final = HelpLines(
    heading="Yosan に送れること：",
    titles={
        HelpGroup.RECORD: "📝 記録",
        HelpGroup.DRAFT: "🧾 下書き",
        HelpGroup.ASK: "❓ 質問",
        HelpGroup.ASSETS: "💰 資産",
        HelpGroup.SHEET: "📊 Googleスプレッドシート",
        HelpGroup.PLAN: "⭐ プラン",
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
        HelpGroup.PLAN: "*プラン* と送ると、プラン、残り、次にすることを確認できます。",
        HelpGroup.ASSETS: "持っているものや借りているもの：*金 10グラム*、*借金 ¥500000*。",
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
        Word.ASSETS: "合計を見る、または資産をオンにする",
        Word.ASSETS_OFF: "資産をオフにする、または記録を削除する",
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
        Word.SHEET: "シートのリンクと最終更新、またはつなぎ方",
        Word.SHEET_UPDATE: "今すぐ更新",
        Word.SHEET_OFF: "シートを切断",
    },
)

HELP_LINES: Final[dict[Language, HelpLines]] = {"id": ID, "en": EN, "ja": JA}
