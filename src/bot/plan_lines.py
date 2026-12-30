"""What the chats say about a plan (D129, D132 to D134), in Indonesian, English and Japanese.

The code's and the proof's answers are WhatsApp's alone: Telegram takes no payment, and its
own words for one are in bot/telegram_plan_lines.py (D140). The plan, what is left and the way
to sign up are both chats'.

Plain text on purpose, so the words are the same in both. The bank details are never in a
message; they are on the web's Paket page only. `{web}` is the word that brings the sign-in
link: "/web" on Telegram, "web" on WhatsApp. `{day}` is a date written out.
"""

from dataclasses import dataclass
from datetime import date
from typing import Final

from ava.ask.plain_periods import Period
from ava.ask.plain_replies import period_text
from ava.parsing.plan_words import CODE_MESSAGE
from ava.plans.catalog import PAYMENT_CHECK_WORKING_DAYS
from bot.language import Language
from bot.plan_texts import load_texts
from bot.support_lines import SUPPORT_LINES, with_support


@dataclass(frozen=True)
class PlanLines:
    approved: str  # the code's message follows, on a line or in a message of its own
    rejected: str  # {reason}, the admin's own words
    undone: str
    returned: str  # {months} {day}: money sent back, on both chats (D146)
    # A code's answer
    active: str  # {day}
    already_active: str  # {day}
    wrong_code: str
    no_code: str
    too_many_codes: str  # {web}
    code_failed: str
    # A proof
    proof_kept: str
    proof_question: str
    proof_answer: str  # after the question
    question_gone: str
    send_photo: str
    too_many_proofs: str
    no_room_for_proofs: str  # past the day's room for proofs
    proof_unusable: str  # {web}
    proof_too_large: str
    proof_failed: str  # {web}
    # "paket": the plan, what is left, and what to do next
    on_paid: str  # {day}
    on_free_month: str  # {day}
    # {frozen_on}, {grace_end}: the grace's last day; the day Pribadi ended is past (bug 190)
    on_grace: str
    on_unpaid: str  # {frozen_on} {on_deletion_day}: frozen for not paying (D160)
    on_check: str  # past the extra days, but open while a proof is checked (D160)
    on_test_user: str  # never pays (D160)
    active_again: str  # {first_day}, {ends_on}: a frozen account open again (D160)
    left_today: str  # {questions}
    left_month: str  # {questions} {receipts}
    left_receipts: str  # {receipts}
    to_go_on: str  # {web}: for someone who hasn't paid yet, and under a reminder (D160)
    needs_email: str  # {web}
    needs_username: str  # no {suggestion} here: the "username" word alone gives one (D144)
    to_renew: str  # {web}: while paid days run or follow
    not_open_yet: str
    to_pay: str  # {months} {amount} {web}
    checking: str
    starts_by_itself: str  # {day} {last_day}
    help: str


def check_days(language: Language) -> str:
    """A proof's usual check time (v11) as `language` writes a range: "1-2", "1〜2"."""
    separator = load_texts(language).format.range
    return separator.join(str(day) for day in PAYMENT_CHECK_WORKING_DAYS)


PLAN_LINES: Final[dict[Language, PlanLines]] = {
    "id": PlanLines(
        approved="Pembayaranmu sudah disetujui. Untuk mengaktifkan paketmu, kirim pesan ini "
        "ke sini:",
        rejected="Bukti pembayaranmu belum bisa diterima: {reason}\n"
        "Kirim foto bukti yang baru ke sini. Untuk melihat statusnya, kirim “paket”.",
        undone="Persetujuan pembayaranmu dibatalkan, dan hari paket dari pembayaran itu diambil "
        "kembali. Kalau ini mengejutkanmu, kirim “lapor” untuk menulis ke kami.",
        returned="Pengembalian uang untuk pembayaran Pribadimu ({months} bulan) sudah dikirim "
        "pada {day}. Kadang perlu waktu sampai terlihat di rekeningmu.",
        active="Paket Pribadimu aktif sampai {day}. Terima kasih!",
        already_active="Paket Pribadimu sudah aktif sampai {day}. Kodenya tidak perlu dikirim "
        "lagi.",
        wrong_code="Kode itu tidak cocok dengan akun ini. Kirim “paket” untuk melihat kodemu. "
        "Kalau maksudmu pengeluaran, tulis misalnya “beli paket 48.500”.",
        no_code="Belum ada kode yang menunggu di akun ini. Kode hanya berlaku di akun yang "
        "mendaftar paketnya; kirim “paket” untuk melihat statusmu. Kalau maksudmu "
        "pengeluaran, tulis misalnya “beli paket 48.500”.",
        too_many_codes="Terlalu banyak kode dicoba. Coba lagi satu jam lagi, atau tekan "
        "Aktifkan di halaman Paket di web ({web}).",
        code_failed="Kodenya belum bisa dicek. Coba kirim lagi sebentar lagi.",
        proof_kept="Bukti pembayaranmu sudah diterima dan akan dicek, biasanya "
        f"{check_days('id')} hari kerja. "
        "Kirim “paket” kapan saja untuk melihat statusnya.",
        proof_question="Ini bukti pembayaran paketmu?",
        proof_answer="Balas *ya* atau *bukan*.",
        question_gone="Pertanyaan ini sudah lewat. Kirim fotonya sekali lagi, ya.",
        send_photo="Terima kasih! Sekarang kirim foto bukti transfernya ke sini.",
        too_many_proofs="Sudah ada 3 bukti untuk pembayaran ini, jadi yang ini tidak disimpan. "
        "Buktimu tetap akan dicek.",
        no_room_for_proofs="Bukti yang kamu kirim hari ini sudah terlalu banyak, jadi yang ini "
        "tidak disimpan. Coba lagi besok.",
        proof_unusable="Berkas ini tidak bisa dibaca. Kirim sebagai foto, atau unggah di "
        "halaman Paket di web ({web}).",
        proof_too_large="Berkas ini terlalu besar. Kirim tangkapan layarnya sebagai foto.",
        proof_failed="Buktinya belum tersimpan. Coba kirim lagi sebentar lagi, atau unggah di "
        "halaman Paket di web ({web}).",
        on_paid="Paketmu: Pribadi, sampai {day}.",
        on_free_month="Paketmu: Pribadi, gratis sampai {day}.",
        on_grace="Paket Pribadimu sudah berakhir, tapi batas Pribadi masih berlaku sampai "
        "{grace_end}. Kalau tidak diperpanjang, akunmu dibekukan mulai {frozen_on}.",
        on_unpaid="Akunmu dibekukan sejak {frozen_on} karena masa pakainya habis. Kalau tetap "
        "begitu, akun dan semua datanya dihapus{on_deletion_day}.",
        on_check="Masa pakai Yosan-mu sudah habis, tapi akunmu tetap terbuka selama buktimu dicek.",
        on_test_user="Paketmu: Pribadi, sebagai pengguna uji coba.",
        active_again="Akunmu sudah aktif lagi sekarang: kamu bisa mencatat dan bertanya lagi. "
        "Paketmu berjalan dari {first_day} sampai {ends_on}.",
        left_today="Sisa hari ini: {questions} pertanyaan AI.",
        left_month="Sisa bulan ini: {questions} pertanyaan AI dan {receipts} foto struk.",
        left_receipts="Sisa bulan ini: {receipts} foto struk.",
        to_go_on="Buka halaman Paket di web: kirim “{web}” untuk tautannya.",
        needs_email="Untuk lanjut, tambahkan emailmu dulu: kirim “{web}” untuk tautan masuk, "
        "buka halaman Akun, lalu daftar di halaman Paket.",
        needs_username="Untuk lanjut, pilih username Yosan-mu dulu, agar admin bisa mengenali "
        "pembayaranmu. Ketik: username nama_pilihanmu",
        to_renew="Mau memperpanjang? Buka halaman Paket di web (kirim “{web}”). Hari yang sudah "
        "dibayar tidak hilang.",
        not_open_yet="Pembayaran paket belum dibuka.",
        to_pay="Permintaan Pribadimu ({months} bulan, {amount}) menunggu pembayaran. Cara "
        "bayarnya ada di halaman Paket di web: kirim “{web}” untuk tautannya. Setelah "
        "transfer, kirim foto buktinya ke sini.",
        checking=f"Bukti pembayaranmu sedang dicek, biasanya {check_days('id')} hari kerja.",
        starts_by_itself="Tanpa kode pun, paketmu berjalan sendiri mulai {day} sampai {last_day}.",
        help="Kirim “paket” untuk melihat paketmu, sisanya, dan langkah berikutnya.",
    ),
    "en": PlanLines(
        approved="Your payment is approved. To switch your plan on, send this message here:",
        rejected="Your proof of payment couldn't be accepted: {reason}\n"
        "Send a new photo of the proof here. To see where things are, send “plan”.",
        undone="The approval of your payment was cancelled, and the plan days from that payment "
        "were taken back. If that's a surprise, send “report” to write to us.",
        returned="Money for your Pribadi payment (months: {months}) was sent back on {day}. "
        "It can take a while to show in your account.",
        active="Your Pribadi plan is on until {day}. Thank you!",
        already_active="Your Pribadi plan is already on until {day}. No need to send the code "
        "again.",
        wrong_code="That code doesn't match this account. Send “plan” to see your code. If you "
        "meant a spending, write for example “beli paket 48.500”.",
        no_code="No code is waiting on this account. A code only works on the account that "
        "signed up for the plan; send “plan” to see where yours is. If you meant a spending, "
        "write for example “beli paket 48.500”.",
        too_many_codes="Too many codes tried. Try again in an hour, or press Start now on the "
        "web's Plan page ({web}).",
        code_failed="The code couldn't be checked. Send it again in a moment.",
        proof_kept="Your proof of payment has arrived and will be checked, usually within "
        f"{check_days('en')} working days. Send “plan” any time to see where it is.",
        proof_question="Is this the proof of payment for your plan?",
        proof_answer="Reply *yes* or *no*.",
        question_gone="This question has passed. Please send the photo once more.",
        send_photo="Thank you! Now send a photo of the transfer's proof here.",
        too_many_proofs="There are already 3 proofs for this payment, so this one wasn't kept. "
        "Yours will still be checked.",
        no_room_for_proofs="You've sent too many proofs today, so this one wasn't kept. "
        "Try again tomorrow.",
        proof_unusable="This file can't be read. Send it as a photo, or upload it on the web's "
        "Plan page ({web}).",
        proof_too_large="This file is too large. Send a screenshot of it as a photo.",
        proof_failed="The proof wasn't saved. Send it again in a moment, or upload it on the "
        "web's Plan page ({web}).",
        on_paid="Your plan: Pribadi, until {day}.",
        on_free_month="Your plan: Pribadi, free until {day}.",
        on_grace="Your Pribadi plan has ended, but Pribadi's limits still apply until {grace_end}. "
        "If it isn't renewed, your account is frozen from {frozen_on}.",
        on_unpaid="Your account has been frozen since {frozen_on} because its time ended. If it "
        "stays that way, the account and all its data are deleted{on_deletion_day}.",
        on_check="Your time with Yosan has ended, but your account stays open while your proof is "
        "checked.",
        on_test_user="Your plan: Pribadi, as a test user.",
        active_again="Your account is active again now: you can record and ask again. "
        "Your plan runs from {first_day} until {ends_on}.",
        left_today="Left today: {questions} AI questions.",
        left_month="Left this month: {questions} AI questions and {receipts} receipt photos.",
        left_receipts="Left this month: {receipts} receipt photos.",
        to_go_on="Open the web's Plan page: send “{web}” for the link.",
        needs_email="To go on, add your email first: send “{web}” for a sign-in link, open "
        "the Account page, then sign up on the Plan page.",
        needs_username="To go on, choose your Yosan username first, so the admin can "
        "recognise your payment. Send: username your_name",
        to_renew="Want to renew? Open the web's Plan page (send “{web}”). Days you've paid for "
        "aren't lost.",
        not_open_yet="Paying for a plan isn't open yet.",
        to_pay="Your Pribadi request (months: {months}, {amount}) is waiting for payment. How "
        "to pay is on the web's Plan page: send “{web}” for the link. After the transfer, "
        "send a photo of the proof here.",
        checking="Your proof of payment is being checked, usually within "
        f"{check_days('en')} working days.",
        starts_by_itself="Even without it, your plan runs by itself from {day} to {last_day}.",
        help="Send “plan” to see your plan, what is left, and what to do next.",
    ),
    "ja": PlanLines(
        approved="お支払いが承認されました。プランを有効にするには、"
        "このメッセージをここに送ってください：",
        rejected="お支払いの証明を受け付けられませんでした：{reason}\n"
        "新しい証明の写真をここに送ってください。状況は「プラン」と送ると確認できます。",
        undone="お支払いの承認が取り消され、そのお支払いの分のプランの日数がなくなりました。"
        "お心当たりがない場合は「報告」と送ってお知らせください。",
        returned="Pribadi のお支払い（{months}か月）の返金を {day} に送りました。"
        "口座に反映されるまで時間がかかることがあります。",
        active="Pribadi プランが {day} まで有効になりました。ありがとうございます！",
        already_active="Pribadi プランはすでに {day} まで有効です。"
        "コードをもう一度送る必要はありません。",
        wrong_code="そのコードはこのアカウントのものではありません。"
        "「プラン」と送るとコードを確認できます。"
        "支出のつもりなら「beli paket 48.500」のように書いてください。",
        no_code="このアカウントで待っているコードはありません。"
        "コードは申し込んだアカウントでだけ使えます。"
        "「プラン」と送ると状況を確認できます。"
        "支出のつもりなら「beli paket 48.500」のように書いてください。",
        too_many_codes="コードの入力回数が多すぎます。1時間後にもう一度試すか、"
        "ウェブのプランのページで有効にしてください（{web}）。",
        code_failed="コードを確認できませんでした。少し後でもう一度送ってください。",
        proof_kept=f"お支払いの証明を受け取りました。通常{check_days('ja')}営業日で確認します。"
        "「プラン」と送ると、いつでも状況を確認できます。",
        proof_question="これはプランのお支払いの証明ですか？",
        proof_answer="*はい* か *いいえ* で答えてください。",
        question_gone="この質問は期限切れです。写真をもう一度送ってください。",
        send_photo="ありがとうございます！振込の証明の写真をここに送ってください。",
        too_many_proofs="このお支払いの証明はすでに3枚あるため、これは保存しませんでした。"
        "送っていただいた証明は確認します。",
        no_room_for_proofs="今日は送られた証明が多すぎるため、これは保存しませんでした。"
        "明日もう一度お試しください。",
        proof_unusable="このファイルは読めません。写真として送るか、"
        "ウェブのプランのページからアップロードしてください（{web}）。",
        proof_too_large="このファイルは大きすぎます。スクリーンショットを写真として送ってください。",
        proof_failed="証明を保存できませんでした。少し後でもう一度送るか、"
        "ウェブのプランのページからアップロードしてください（{web}）。",
        on_paid="プラン：Pribadi（{day} まで）",
        on_free_month="プラン：Pribadi（{day} まで無料）",
        on_grace="Pribadi プランは終了しましたが、{grace_end}までは Pribadi の上限で使えます。"
        "延長しない場合、アカウントは{frozen_on}から凍結されます。",
        on_unpaid="利用期間が終わったため、アカウントは{frozen_on}から凍結されています。このままの場合、"
        "アカウントとすべてのデータは{on_deletion_day}削除されます。",
        on_check="Yosan の利用期間は終わりましたが、証明の確認中はアカウントを使えます。",
        on_test_user="プラン：Pribadi（テストユーザー）",
        active_again="アカウントはもうまた使えます。記録も質問もできます。"
        "プランの期間は{first_day}から{ends_on}までです。",
        left_today="今日の残り：AIへの質問 {questions} 回",
        left_month="今月の残り：AIへの質問 {questions} 回、レシート写真 {receipts} 枚",
        left_receipts="今月の残り：レシート写真 {receipts} 枚",
        to_go_on="ウェブのプランのページを開いてください。「{web}」と送るとリンクが届きます。",
        needs_email="続けるには、先にメールアドレスを追加してください。"
        "「{web}」と送って届くリンクからアカウントのページを開き、その後プランのページで申し込んでください。",
        needs_username="続けるには、先にユーザー名を決めてください。管理者がお支払いを"
        "確認するときに使います。「username 好きな名前」と送ってください。",
        to_renew="延長するには、ウェブのプランのページを開いてください（「{web}」と送信）。"
        "お支払い済みの日数はなくなりません。",
        not_open_yet="プランのお支払いはまだ始まっていません。",
        to_pay="Pribadi のお申し込み（{months}か月、{amount}）はお支払い待ちです。"
        "お支払い方法はウェブのプランのページにあります。「{web}」と送るとリンクが届きます。"
        "振込後、証明の写真をここに送ってください。",
        checking=f"お支払いの証明を確認しています。通常{check_days('ja')}営業日かかります。",
        starts_by_itself="送らなくても、{day} から {last_day} まで自動で使えます。",
        help="「プラン」と送ると、プラン、残り、次にすることを確認できます。",
    ),
}


def code_message(code: str) -> str:
    """The whole message the person sends back, on its own so it copies as one."""
    return CODE_MESSAGE.format(code=code)


def approved_lines(
    language: Language, code: str, starts_by: str | None, active_until: str | None
) -> list[str]:
    """The approval, a message each, so the code's copies alone. The last says the plan needs
    no code to go on, so nobody fears losing what they paid for. An approved request always
    has both ISO days; a None leaves that line out."""
    lines = PLAN_LINES[language]
    texts = [lines.approved, code_message(code)]
    if starts_by is not None and active_until is not None:
        first, last = written_day(starts_by, language), written_day(active_until, language)
        texts.append(lines.starts_by_itself.format(day=first, last_day=last))
    return texts


def written_day(iso_day: str | None, language: Language) -> str:
    """ "9 April 2027"; "" when Ava names no day, which a dated line never gets."""
    if iso_day is None:
        return ""
    day = date.fromisoformat(iso_day)
    return period_text(Period(day, day), language)


# The words around the deletion day, for {on_deletion_day}.
_ON_DAY: Final[dict[Language, str]] = {"id": " {day}", "en": " on {day}", "ja": "{day}に"}


def on_deletion_day(iso_day: str | None, language: Language) -> str:
    """ " on 7 April 2027", to follow "deleted"; "" when Ava gives no day to name (its
    named_days.py), so the sentence only says what happens if it stays unpaid."""
    if iso_day is None:
        return ""
    return _ON_DAY[language].format(day=written_day(iso_day, language))


def returned_text(language: Language, months: int, returned_on: str) -> str:
    """`returned_on` is an ISO date."""
    day = written_day(returned_on, language)
    return PLAN_LINES[language].returned.format(months=months, day=day)


def rejected_text(language: Language, reason: str, support_email: str | None = None) -> str:
    """WhatsApp's words for a proof turned down, with the support email when one is set."""
    text = PLAN_LINES[language].rejected.format(reason=reason)
    return with_support(text, SUPPORT_LINES[language].payment, support_email)
