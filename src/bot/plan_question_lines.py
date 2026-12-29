"""The chats' answers to plan questions (D147), in each language. bot/plan_answers.py picks
one per topic and state; the plan's own lines (status, the way to sign up, an open request's
next step) are bot/plan_lines.py's.

Telegram names no price, amount or code (D140), so it has `prices_on_web` where WhatsApp has
the prices and `how_to_pay`. No line ever holds bank details: those are on the Paket page.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language


@dataclass(frozen=True)
class PlanQuestionLines:
    prices: str  # {monthly} {lengths}
    price_for: str  # {months} {amount}
    not_sold: str  # {months} {lengths} {monthly}
    prices_on_web: str  # {web}
    how_to_pay: str  # {web}
    nothing_to_check: str
    code_after_approval: str
    money_back: str  # {days}
    contact: str  # {contact}
    contact_by_report: str  # {report}: the chat's own word for /lapor
    stop_paid: str  # {day}
    stop_gratis: str
    stop_waiting: str  # {web}
    comma: str  # between lengths: "1, 3, 6 atau 12", "1・3・6・12"
    or_word: str  # between the last two


PLAN_QUESTION_LINES: Final[dict[Language, PlanQuestionLines]] = {
    "id": PlanQuestionLines(
        prices="Pribadi {monthly} sebulan, dibeli untuk {lengths} bulan; lebih lama tidak "
        "lebih murah. Gratis tetap Rp0.",
        price_for="Pribadi {months} bulan: {amount}.",
        not_sold="Pribadi tidak dijual untuk {months} bulan, hanya {lengths} bulan, {monthly} "
        "sebulan.",
        prices_on_web="Harga dan cara daftar ada di halaman Paket di web. Kirim “{web}” untuk "
        "tautannya.",
        how_to_pay="Daftar Pribadi di halaman Paket di web (kirim “{web}”): nomor rekening dan "
        "jumlahnya ada di sana. Setelah transfer, kirim foto buktinya ke sini.",
        nothing_to_check="Belum ada pembayaran yang menunggu dicek. Kirim “paket” untuk "
        "melihat paketmu.",
        code_after_approval="Kode paket dikirim setelah pembayaranmu disetujui. Kirim “paket” "
        "untuk melihat statusnya.",
        money_back="Uang dikembalikan paling lambat {days} hari kerja setelah operator "
        "menyetujuinya dan menerima nomor rekeningmu. Berikan nomor itu langsung ke operator, "
        "bukan lewat Yosan.",
        contact="Hubungi operator: {contact}",
        contact_by_report="Kirim “{report}” untuk menulis ke operator.",
        stop_paid="Paket tidak diperpanjang sendiri. Setelah {day} kamu kembali ke Gratis, dan "
        "semua catatanmu tetap. Tidak ada yang perlu dibatalkan.",
        stop_gratis="Kamu memakai Gratis, jadi tidak ada yang perlu dihentikan.",
        stop_waiting="Permintaanmu yang belum dibayar bisa dibatalkan di halaman Paket di web "
        "(kirim “{web}”). Kalau tidak dibayar, tidak ada yang berubah.",
        comma=", ",
        or_word=" atau ",
    ),
    "en": PlanQuestionLines(
        prices="Pribadi is {monthly} a month, bought for {lengths} months; longer is no "
        "cheaper. Gratis stays Rp0.",
        price_for="Pribadi for {months} months: {amount}.",
        not_sold="Pribadi isn't sold for {months} months, only for {lengths} months, at "
        "{monthly} a month.",
        prices_on_web="Prices and how to sign up are on the web's Plan page. Send “{web}” for "
        "the link.",
        how_to_pay="Sign up for Pribadi on the web's Plan page (send “{web}”): the account number "
        "and the amount are there. After the transfer, send a photo of the proof here.",
        nothing_to_check="No payment is waiting to be checked. Send “plan” to see your plan.",
        code_after_approval="The plan code comes once your payment is approved. Send “plan” to "
        "see where it is.",
        money_back="Money is returned within {days} working days of the operator agreeing to "
        "it and receiving your account number. Give that number to the operator directly, "
        "not through Yosan.",
        contact="Contact the operator: {contact}",
        contact_by_report="Send “{report}” to write to the operator.",
        stop_paid="Plans don't renew by themselves. After {day} you're back on Gratis, and all "
        "your entries stay. There's nothing to cancel.",
        stop_gratis="You're on Gratis, so there's nothing to stop.",
        stop_waiting="Your unpaid request can be cancelled on the web's Plan page (send "
        "“{web}”). If it isn't paid, nothing changes.",
        comma=", ",
        or_word=" or ",
    ),
    "ja": PlanQuestionLines(
        prices="Pribadiは月{monthly}で、{lengths}か月単位で購入できます。長くても割引はありません。"
        "Gratisは無料のままです。",
        price_for="Pribadi {months}か月：{amount}。",
        not_sold="Pribadiは{months}か月では購入できません。{lengths}か月単位で、月{monthly}です。",
        prices_on_web="料金と申し込み方法は、ウェブのプランのページにあります。リンクは「{web}」と送って"
        "ください。",
        how_to_pay="ウェブのプランのページでPribadiに申し込んでください（「{web}」と送る）。口座番号と"
        "金額はそこにあります。振り込んだら、証明の写真をここに送ってください。",
        nothing_to_check="確認待ちの支払いはありません。プランは「プラン」と送ると見られます。",
        code_after_approval="プランのコードは、支払いが承認されてから届きます。状況は「プラン」と送ると"
        "見られます。",
        money_back="返金は、運営者が同意し、あなたの口座番号を受け取ってから{days}営業日以内です。"
        "口座番号はYosanを通さず、運営者に直接伝えてください。",
        contact="運営者への連絡先：{contact}",
        contact_by_report="運営者に書くには「{report}」と送ってください。",
        stop_paid="プランは自動で更新されません。{day}のあとはGratisに戻り、記録はすべて残ります。"
        "解約の手続きは要りません。",
        stop_gratis="Gratisをお使いなので、止めるものはありません。",
        stop_waiting="未払いの申し込みは、ウェブのプランのページで取り消せます（「{web}」と送る）。"
        "支払わなければ、何も変わりません。",
        comma="・",
        or_word="・",
    ),
}
