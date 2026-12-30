"""What WhatsApp says to sign someone up, and for what Telegram does with commands (D89).

The agreement's summary follows the bot's (src/bot/agreement.py), formal like the agreement
itself, with what WhatsApp changes: Yosan keeps the WhatsApp id and the phone number, no
name, and WhatsApp (Meta, through an unofficial gateway) carries the messages, as
agreement v7 says (src/ava/agreement/texts/v7.*.md). A change here that changes what the
clauses say is a new NOTICE_VERSION (src/ava/whatsapp/terms.py).

Placeholders: {version} {url} {whatsapp_terms}, and the typed words {agree} {connect}
{delete} {undo} {summary_off} {summary_on} {yes}, filled in the person's language
(words.py).
"""

from dataclasses import dataclass
from typing import Final

from bot.agreement_points import FINGERPRINT_POINT, UNPAID_POINT
from bot.language import Language


@dataclass(frozen=True)
class SignUpLines:
    summary: str  # {whatsapp_terms}: the agreement's summary; its first line is the heading
    # WhatsApp's clauses (D90), in the stranger's summary and under the connect question
    whatsapp_terms: str
    connect_terms: str  # {yes} {whatsapp_terms} {url}: under "Connect this WhatsApp…?"
    # {whatsapp_terms} {url}: for someone in who owes only the clauses (connected before them)
    terms_notice: str
    terms_accepted: str
    choose: str  # under the summary: {agree}, or {connect} for an existing account
    renew: str  # {agree}: under a newer version, for someone already in
    unavailable: str  # the operator isn't set, so no agreement can be shown
    accepted: str  # {version}
    welcome: str  # {edit} {help}: how to use Yosan, after the first setup
    taken: str  # {connect}: this phone is on another account
    no_lid_yet: str  # WAHA knows no LID for the chat yet: nothing kept, send again later,
    # or use the Telegram bot if it lasts
    deleting_waits: str  # {undo}: their deletion waits out its 3 days
    delete_confirm: str  # {yes}, under the bot's "Delete everything…?"
    deletion_pending: str  # {day} {undo}
    summary_off: str  # {summary_on}
    summary_on: str
    summary_footer: str  # {summary_off}: for someone with no Account page to reach


ID: Final = SignUpLines(
    summary=(
        "Sebelum mulai, mohon setujui ketentuan dan pemberitahuan privasi Yosan "
        "(versi {version}):\n"
        "• Yosan menyimpan transaksi yang Anda simpan dan foto struk (terenkripsi, hanya untuk "
        "Anda).\n"
        "{whatsapp_terms}\n"
        "• Pertanyaan Anda dan transaksi yang dipakai untuk menjawabnya dikirim ke SumoPod "
        "(model AI), mungkin di luar Indonesia, begitu juga nama transaksi yang kategorinya "
        "perlu ditebak. Foto tidak.\n"
        "• Untuk memperbaiki masalah, pengelola bisa melihat pesan Anda, balasan Yosan, dan "
        "transaksi Anda di halaman admin. Foto struk dan berkas lain tidak.\n"
        + UNPAID_POINT["id"]
        + "• Anda memilih username Yosan, yang juga dilihat pengelola. Jika Anda membayar paket, "
        "Yosan menyimpan pembayaran dan bukti transfernya untuk diperiksa pengelola, dan nomor "
        "kontak Anda agar pengelola bisa menghubungi Anda jika ada masalah. Catatan pembayaran "
        "yang disetujui disimpan 10 tahun, juga setelah akun dihapus.\n"
        + FINGERPRINT_POINT["id"]
        + "• Jika Yosan salah membaca transaksi, pengelola boleh memperbaikinya (tidak pernah "
        "menghapusnya), dan Anda diberi tahu di sini.\n"
        "• Yosan bukan nasihat keuangan dan bisa keliru.\n"
        "• Jangan kirim PIN, kata sandi, OTP, atau nomor kartu. Yang Anda kirim menjadi "
        "tanggung jawab Anda.\n"
        "• Anda bisa menghapus data Anda kapan saja dengan mengirim *{delete}*.\n"
        "• Anda minimal berusia 18 tahun, atau mendapat izin orang tua atau wali.\n\n"
        "Baca selengkapnya: {url}"
    ),
    whatsapp_terms=(
        "• Yosan menyimpan ID WhatsApp Anda, dan nomor telepon Anda jika WhatsApp "
        "memberikannya. Nama tidak. Pengelola tidak melihat nomor itu, kecuali jika "
        "Anda memberikannya sebagai nomor kontak untuk paket berbayar.\n"
        "• WhatsApp, yang dijalankan Meta, membawa pesan Anda. Yosan memakai jalur tidak resmi "
        "ke WhatsApp, jadi WhatsApp bisa menghentikannya tanpa pemberitahuan."
    ),
    connect_terms=(
        "Dengan membalas *{yes}*, Anda juga menyetujui ketentuan Yosan untuk WhatsApp:\n"
        "{whatsapp_terms}\n\n"
        "Baca selengkapnya: {url}"
    ),
    terms_notice=(
        "*Baru: ketentuan Yosan untuk WhatsApp.* Mohon setujui untuk lanjut memakai Yosan di "
        "WhatsApp:\n"
        "{whatsapp_terms}\n\n"
        "Baca selengkapnya: {url}"
    ),
    terms_accepted="✅ Anda menyetujui ketentuan Yosan untuk WhatsApp.",
    choose=(
        "Balas *{agree}* untuk setuju dan mulai. Tidak ada yang disimpan sebelum itu.\n"
        "Sudah punya akun Yosan? Kirim *{connect} <kode>* dengan kode dari web Yosan atau "
        "/web di bot Telegram."
    ),
    renew="Balas *{agree}* untuk setuju dan lanjut.",
    unavailable="Yosan belum siap menerima pengguna. Silakan coba lagi nanti.",
    accepted="✅ Anda menyetujui versi {version}.",
    welcome=(
        "Akun Yosan sudah aktif. Cara pakainya:\n"
        "• Catat: tulis pengeluaran seperti cerita ke teman, misalnya *kopi 35rb*, atau kirim "
        "foto struk dengan keterangan.\n"
        "• Ubah: balas *{edit}* di bawah catatan sebelum disimpan.\n"
        "• Tanya: misalnya *bulan ini habis berapa untuk makan?*\n"
        "• Bantuan: kirim *{help}*."
    ),
    no_lid_yet=(
        "Yosan belum bisa menyambungkan chat ini. Tunggu sebentar, lalu kirim lagi. "
        "Kalau besok masih begini, pakai Yosan lewat bot Telegram dulu."
    ),
    taken=(
        "Nomor ini sudah ada di akun Yosan. Hubungkan dengan mengirim *{connect} <kode>*, "
        "kodenya dari web Yosan atau /web di bot Telegram."
    ),
    deleting_waits="Data Anda menunggu dihapus. Kirim *{undo}* untuk menyimpannya.",
    delete_confirm="Balas *{yes}* untuk menghapus.",
    deletion_pending=(
        "Yosan berhenti memakai data Anda. Data dihapus setelah {day}.\n"
        "Kirim *{undo}* untuk menyimpannya."
    ),
    summary_off="Ringkasan harian mati. Kirim *{summary_on}* untuk menyalakannya lagi.",
    summary_on="Ringkasan harian nyala: datang bersama pesan pertama Anda setiap hari.",
    summary_footer="Kirim *{summary_off}* untuk mematikan ringkasan ini.",
)

EN: Final = SignUpLines(
    summary=(
        "Before we start, please accept Yosan's terms and privacy notice (version {version}):\n"
        "• Yosan keeps the entries you save and receipt photos (encrypted, only for you).\n"
        "{whatsapp_terms}\n"
        "• Your questions and the entries used to answer them go to SumoPod (an AI model), "
        "possibly outside Indonesia, and so does an entry's name when its category needs "
        "guessing. Photos don't.\n"
        "• To fix problems, the operator can see your messages, Yosan's replies and your "
        "entries on the admin page. Not your receipt photos or other files.\n"
        + UNPAID_POINT["en"]
        + "• You choose a Yosan username, which the operator sees too. If you pay for a plan, "
        "Yosan keeps the payment and its proof of transfer for the operator to check, and your "
        "contact number so they can reach you if something goes wrong. The "
        "record of an approved payment is kept for 10 years, also after the account is "
        "deleted.\n"
        + FINGERPRINT_POINT["en"]
        + "• If Yosan read an entry wrong, the operator may fix it (never delete it), and "
        "you'll be told here.\n"
        "• Yosan isn't financial advice and can be wrong.\n"
        "• Don't send PINs, passwords, OTP codes or card numbers. What you send is your "
        "responsibility.\n"
        "• You can delete your data at any time by sending *{delete}*.\n"
        "• You're 18 or older, or have a parent's or guardian's consent.\n\n"
        "Read it in full: {url}"
    ),
    whatsapp_terms=(
        "• Yosan keeps your WhatsApp id, and your phone number when WhatsApp gives it. No "
        "name. The operator doesn't see that number, unless you give it as your contact "
        "number for a paid plan.\n"
        "• WhatsApp, run by Meta, carries your messages. Yosan reaches WhatsApp through an "
        "unofficial gateway, so WhatsApp may stop it without warning."
    ),
    connect_terms=(
        "By replying *{yes}*, you also accept Yosan's terms for WhatsApp:\n"
        "{whatsapp_terms}\n\n"
        "Read them in full: {url}"
    ),
    terms_notice=(
        "*New: Yosan's terms for WhatsApp.* Please accept them to keep using Yosan on "
        "WhatsApp:\n"
        "{whatsapp_terms}\n\n"
        "Read them in full: {url}"
    ),
    terms_accepted="✅ You accepted Yosan's terms for WhatsApp.",
    choose=(
        "Reply *{agree}* to accept and start. Nothing is kept until you do.\n"
        "Already on Yosan? Send *{connect} <code>* with the code from Yosan's web app or "
        "/web in the Telegram bot."
    ),
    renew="Reply *{agree}* to accept and continue.",
    unavailable="Yosan isn't ready for new people yet. Please try again later.",
    accepted="✅ You accepted version {version}.",
    welcome=(
        "Your Yosan account is ready. How to use it:\n"
        "• Record: write what you spent as you'd tell a friend, for example *kopi 35rb*, or "
        "send a receipt photo with a caption.\n"
        "• Edit: reply *{edit}* under an entry before it's saved.\n"
        "• Ask: for example *how much did I spend on food this month?*\n"
        "• Help: send *{help}*."
    ),
    no_lid_yet=(
        "Yosan can't link this chat yet. Wait a moment, then send it again. If it still "
        "happens tomorrow, use Yosan through the Telegram bot for now."
    ),
    taken=(
        "This number is already on a Yosan account. Connect it by sending *{connect} <code>*, "
        "with the code from Yosan's web app or /web in the Telegram bot."
    ),
    deleting_waits="Your data is waiting to be deleted. Send *{undo}* to keep it.",
    delete_confirm="Reply *{yes}* to delete.",
    deletion_pending=(
        "Yosan stopped using your data. It will be deleted after {day}.\nSend *{undo}* to keep it."
    ),
    summary_off="Daily summary off. Send *{summary_on}* to turn it back on.",
    summary_on="Daily summary on: it comes with your first message each day.",
    summary_footer="Send *{summary_off}* to turn this summary off.",
)

JA: Final = SignUpLines(
    summary=(
        "はじめる前に、Yosan の利用規約とプライバシーに関するお知らせ（バージョン{version}）に"
        "同意してください。\n"
        "• Yosan は、あなたが保存した記録とレシートの写真（暗号化され、あなたにだけ表示）を"
        "保管します。\n"
        "{whatsapp_terms}\n"
        "• 質問と、その回答に使う記録は SumoPod（AI モデル）に送られ、インドネシア国外で"
        "処理されることがあります。カテゴリを推測する必要がある記録の名前も送られます。"
        "写真は送られません。\n"
        "• 問題を直すため、運営者は管理画面であなたのメッセージ、Yosan の返信、記録を見ることが"
        "あります。レシートの写真とほかのファイルは含まれません。\n"
        + UNPAID_POINT["ja"]
        + "• Yosan のユーザー名を選びます。運営者にも表示されます。プランの料金を支払うと、"
        "Yosan はお支払いと振込の控えを保管し、運営者が確認します。問題があるときに運営者が"
        "連絡できるよう、連絡先の電話番号も保管します。承認されたお支払いの記録は、"
        "アカウントを削除したあとも含めて10年間保管します。\n"
        + FINGERPRINT_POINT["ja"]
        + "• Yosan が記録を読み間違えたとき、運営者が修正することがあります（削除はしません）。"
        "修正はここでお知らせします。\n"
        "• Yosan は金融に関する助言ではなく、誤ることもあります。\n"
        "• PIN、パスワード、OTP、カード番号は送らないでください。送ったものはあなたの責任です。\n"
        "• *{delete}* と送れば、いつでもデータを削除できます。\n"
        "• 18歳以上であるか、親または保護者の同意を得ている必要があります。\n"
        "• 正本はインドネシア語版です。\n\n"
        "全文はこちら：{url}"
    ),
    whatsapp_terms=(
        "• Yosan は WhatsApp の ID と、WhatsApp が渡す場合は電話番号を保管します。名前は"
        "保管しません。有料プランの連絡先として知らせた場合を除き、"
        "運営者がその番号を見ることはありません。\n"
        "• メッセージは Meta が運営する WhatsApp が運びます。Yosan は非公式の経路で WhatsApp に"
        "つないでいるため、WhatsApp が予告なく止めることがあります。"
    ),
    connect_terms=(
        "*{yes}* と返信すると、WhatsApp に関する Yosan の規約にも同意したことになります。\n"
        "{whatsapp_terms}\n\n"
        "全文はこちら：{url}"
    ),
    terms_notice=(
        "*新しく：WhatsApp に関する Yosan の規約。* WhatsApp で Yosan を使い続けるには"
        "同意してください。\n"
        "{whatsapp_terms}\n\n"
        "全文はこちら：{url}"
    ),
    terms_accepted="✅ WhatsApp に関する Yosan の規約に同意しました。",
    choose=(
        "同意してはじめるには *{agree}* と返信してください。それまで何も保管しません。\n"
        "すでに Yosan をお使いですか？ Yosan の Web か Telegram ボットの /web で作ったコードを"
        "添えて *{connect} <コード>* と送ってください。"
    ),
    renew="同意して続けるには *{agree}* と返信してください。",
    unavailable=(
        "Yosan はまだ新しい方を受け付けていません。しばらくしてからもう一度お試しください。"
    ),
    accepted="✅ バージョン{version}に同意しました。",
    welcome=(
        "Yosan のアカウントができました。使い方：\n"
        "• 記録：使ったお金を友だちに話すように書いてください（例：*kopi 35rb*）。説明つきの"
        "レシートの写真も送れます。\n"
        "• 変更：保存する前の記録に *{edit}* と返信。\n"
        "• 質問：例 *今月の食費はいくら？*\n"
        "• ヘルプ：*{help}* と送ってください。"
    ),
    no_lid_yet=(
        "Yosan はまだこのチャットをつなげられません。少し待ってから、もう一度送ってください。"
        "明日もこのままなら、当面は Telegram ボットで Yosan を使ってください。"
    ),
    taken=(
        "この番号はすでに Yosan のアカウントにあります。Yosan の Web か Telegram ボットの /web で"
        "作ったコードを添えて *{connect} <コード>* と送り、つないでください。"
    ),
    deleting_waits="データは削除を待っています。残すには *{undo}* と送ってください。",
    delete_confirm="削除するには *{yes}* と返信してください。",
    deletion_pending=(
        "Yosan はあなたのデータを使うのをやめました。{day}のあとに削除されます。\n"
        "残すには *{undo}* と送ってください。"
    ),
    summary_off="毎日のまとめをオフにしました。オンに戻すには *{summary_on}* と送ってください。",
    summary_on="毎日のまとめをオンにしました。毎日最初のメッセージと一緒に届きます。",
    summary_footer="このまとめをオフにするには *{summary_off}* と送ってください。",
)

SIGN_UP_LINES: Final[dict[Language, SignUpLines]] = {"id": ID, "en": EN, "ja": JA}
