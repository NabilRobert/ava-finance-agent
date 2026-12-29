"""What WhatsApp says while someone signs up for Pribadi or renews it in the chat (D148), in
Indonesian, English and Japanese. The amounts come from Ava. The account to pay to is never
here: it is on the web's Paket page, which the reply links to.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language
from bot.plan_chat import SignUpHere


@dataclass(frozen=True)
class PlanSignUpLines:
    to_sign_up: str  # under "paket" and a reminder, on Gratis
    to_renew: str  # the same, with a plan
    which_length: str  # above the lengths
    length: str  # one of them: {months} {amount}
    length_answer: str  # {months}: the numbers to choose from; {cancel}
    not_sold: str  # a length Yosan doesn't sell; the lengths follow
    confirm: str  # {months} {amount} {yes} {cancel}
    price_changed: str  # before `confirm` again, when the price changed before "ya"
    made: str  # {months} {amount}; the link to the Paket page follows
    link_failed: str  # in its place: {web}
    not_made: str
    to_cancel: str  # "batal" once it is made: {web}
    too_late: str  # "ya" to a question that ran out
    too_many: str
    failed: str


PLAN_SIGN_UP_LINES: Final[dict[Language, PlanSignUpLines]] = {
    "id": PlanSignUpLines(
        to_sign_up="Mau Pribadi? Kirim “daftar pribadi”.",
        to_renew="Mau memperpanjang? Kirim “perpanjang”. Hari yang sudah dibayar tidak hilang.",
        which_length="Pribadi untuk berapa lama?",
        length="• {months} bulan: {amount}",
        length_answer="Balas {months}, atau *{cancel}*.",
        not_sold="Pilihan itu tidak tersedia.",
        confirm="Pribadi {months} bulan: {amount}. Balas *{yes}* untuk mendaftar, atau *{cancel}*.",
        price_changed="Harga Pribadi sudah berubah, jadi belum ada permintaan yang dibuat.",
        made="Permintaanmu sudah dibuat: Pribadi {months} bulan, {amount}.\n"
        "1. Buka halaman Paket untuk melihat rekening tujuannya, lalu transfer {amount}.\n"
        "2. Kirim foto bukti transfernya ke sini.",
        link_failed="Kirim “{web}” untuk tautan masuknya.",
        not_made="Baik, tidak jadi. Tidak ada permintaan yang dibuat.",
        to_cancel="Permintaan Pribadimu sudah dibuat. Untuk membatalkannya, buka halaman Paket "
        "di web (kirim “{web}”). Kalau tidak jadi, jangan transfer.",
        too_late="Pertanyaan tentang Pribadi tadi sudah lewat, jadi belum ada permintaan yang "
        "dibuat. Kirim “perpanjang” untuk mulai lagi.",
        too_many="Kamu sudah terlalu sering mendaftar hari ini, jadi permintaan ini tidak "
        "dibuat. Coba lagi besok.",
        failed="Yosan belum bisa memprosesnya. Kirim jawabanmu sekali lagi sebentar lagi.",
    ),
    "en": PlanSignUpLines(
        to_sign_up="Want Pribadi? Send “sign up for pribadi”.",
        to_renew="Want to renew? Send “renew”. Days you've paid for aren't lost.",
        which_length="How long do you want Pribadi for?",
        length="• {months} mo: {amount}",
        length_answer="Reply {months}, or *{cancel}*.",
        not_sold="That length isn't available.",
        confirm="Pribadi, {months} mo: {amount}. Reply *{yes}* to sign up, or *{cancel}*.",
        price_changed="Pribadi's price has changed, so no request was made yet.",
        made="Your request is made: Pribadi, {months} mo, {amount}.\n"
        "1. Open the Plan page to see the account to pay to, and transfer {amount}.\n"
        "2. Send a photo of the proof here.",
        link_failed="Send “{web}” for the sign-in link.",
        not_made="OK, never mind. No request was made.",
        to_cancel="Your Pribadi request is already made. To cancel it, open the web's Plan "
        "page (send “{web}”). If you don't want it, don't transfer.",
        too_late="That question about Pribadi has run out, so no request was made. Send "
        "“renew” to start again.",
        too_many="You've signed up too many times today, so this request wasn't made. Try "
        "again tomorrow.",
        failed="Yosan couldn't do that yet. Send your answer once more in a moment.",
    ),
    "ja": PlanSignUpLines(
        to_sign_up="Pribadi を使うには「申し込み」と送ってください。",
        to_renew="延長するには「更新」と送ってください。お支払い済みの日数はなくなりません。",
        which_length="Pribadi を何か月使いますか？",
        length="・{months}か月：{amount}",
        length_answer="{months} のどれかで答えてください。やめるときは *{cancel}*。",
        not_sold="その期間はありません。",
        confirm="Pribadi {months}か月、{amount} です。申し込むには *{yes}*、やめるときは "
        "*{cancel}* と答えてください。",
        price_changed="Pribadi の料金が変わったため、まだ申し込みはしていません。",
        made="お申し込みを受け付けました：Pribadi {months}か月、{amount}。\n"
        "1. プランのページで振込先を確認し、{amount} を振り込んでください。\n"
        "2. 振込の証明の写真をここに送ってください。",
        link_failed="「{web}」と送るとログインのリンクが届きます。",
        not_made="わかりました。申し込みはしていません。",
        to_cancel="Pribadi のお申し込みは受付済みです。取り消すには、ウェブのプランのページを"
        "開いてください（「{web}」と送信）。不要な場合は振り込まないでください。",
        too_late="Pribadi についての質問は期限切れのため、申し込みはしていません。"
        "もう一度始めるには「更新」と送ってください。",
        too_many="今日は申し込みの回数が多すぎるため、受け付けませんでした。"
        "明日もう一度お試しください。",
        failed="まだ処理できませんでした。少し後でもう一度答えを送ってください。",
    ),
}


def sign_up_here(language: Language) -> SignUpHere:
    """What "paket" and a plan's reminder say to do next, instead of "open the web"."""
    lines = PLAN_SIGN_UP_LINES[language]
    return SignUpHere(lines.to_sign_up, lines.to_renew)
