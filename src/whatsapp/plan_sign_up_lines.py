"""What WhatsApp says while someone signs up for Pribadi or renews it in the chat (D148), in
Indonesian, English and Japanese. The amounts come from Ava. The account to pay to is never
here: it is on the web's Paket page, which the reply links to.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ava.parsing.plan_words import RENEW_WORDS
from ava.people.phone_numbers import NumberProblem
from bot.language import Language
from bot.plan_chat import SignUpHere


@dataclass(frozen=True)
class PlanSignUpLines:
    to_go_on: str  # under "paket" and a reminder, for someone who hasn't paid yet (D160)
    to_renew: str  # under "paket", while paid days run or follow
    # Under a proof just sent, for someone with no Telegram: Yosan can't write first (D160).
    ask_when_paid: str
    which_length: str  # above the lengths
    length: str  # one of them: {months} {amount}
    length_answer: str  # {months}: the numbers to choose from; {cancel}
    not_sold: str  # a length Yosan doesn't sell; the lengths follow
    confirm: str  # {months} {amount} {yes} {cancel}
    price_changed: str  # before `confirm` again, when the price changed before "ya"
    which_number: str  # asks for a contact number, with none to offer: {cancel}
    check_number: str  # one to say "ya" to, WhatsApp's or typed: {number} {yes} {cancel}
    number_problems: Mapping[NumberProblem, str]  # why a typed one can't be used
    number_again: str  # after it: {cancel}
    made: str  # {months} {amount}; the link to the Paket page follows
    link_failed: str  # in its place: {web}
    not_made: str
    to_cancel: str  # "batal" once it is made: {web}
    too_late: str  # "ya" to a question that ran out
    too_many: str
    failed: str


PLAN_SIGN_UP_LINES: Final[dict[Language, PlanSignUpLines]] = {
    "id": PlanSignUpLines(
        to_go_on=f"Untuk lanjut, kirim “{RENEW_WORDS['id']}”.",
        to_renew=f"Mau memperpanjang? Kirim “{RENEW_WORDS['id']}”. Hari yang sudah "
        "dibayar tidak hilang.",
        ask_when_paid="Yosan tidak bisa mengirim kabar duluan di WhatsApp. Kirim “sudah bayar” ke "
        "Yosan untuk melihat apakah paketmu sudah aktif.",
        which_length="Pribadi untuk berapa lama?",
        length="• {months} bulan: {amount}",
        length_answer="Balas {months}, atau *{cancel}*.",
        not_sold="Pilihan itu tidak tersedia.",
        confirm="Pribadi {months} bulan: {amount}. Balas *{yes}* untuk mendaftar, atau *{cancel}*.",
        price_changed="Harga Pribadi sudah berubah, jadi belum ada permintaan yang dibuat.",
        which_number="Satu lagi: kirim nomor WhatsApp atau teleponmu, misalnya 0812…, agar "
        "pengelola bisa menghubungimu jika ada masalah dengan pembayaranmu. Atau balas "
        "*{cancel}*.",
        check_number="Satu lagi: nomor yang bisa dihubungi pengelola jika ada masalah dengan "
        "pembayaranmu. Pakai {number}? Periksa lagi nomornya. Balas *{yes}* kalau sudah benar, "
        "kirim nomor lain, atau balas *{cancel}*. Nanti bisa diganti di halaman Paket.",
        number_problems={
            "not_a_number": "Itu belum bisa dibaca sebagai nomor.",
            "too_short": "Nomornya terlalu pendek.",
            "too_long": "Nomornya terlalu panjang.",
            "no_country": "Awali nomornya dengan 0, atau dengan kode negara seperti +62.",
        },
        number_again="Periksa lagi, lalu kirim nomornya sekali lagi, atau balas *{cancel}*.",
        made="Permintaanmu sudah dibuat: Pribadi {months} bulan, {amount}.\n"
        "1. Buka halaman Paket untuk melihat rekening tujuannya, lalu transfer {amount}.\n"
        "2. Kirim foto bukti transfernya ke sini.",
        link_failed="Kirim “{web}” untuk tautan masuknya.",
        not_made="Baik, tidak jadi. Tidak ada permintaan yang dibuat.",
        to_cancel="Permintaan Pribadimu sudah dibuat. Untuk membatalkannya, buka halaman Paket "
        "di web (kirim “{web}”). Kalau tidak jadi, jangan transfer.",
        too_late="Pertanyaan tentang Pribadi tadi sudah lewat, jadi belum ada permintaan yang "
        f"dibuat. Kirim “{RENEW_WORDS['id']}” untuk mulai lagi.",
        too_many="Kamu sudah terlalu sering mendaftar hari ini, jadi permintaan ini tidak "
        "dibuat. Coba lagi besok.",
        failed="Yosan belum bisa memprosesnya. Kirim jawabanmu sekali lagi sebentar lagi.",
    ),
    "en": PlanSignUpLines(
        to_go_on=f"To go on, send “{RENEW_WORDS['en']}”.",
        to_renew=f"Want to renew? Send “{RENEW_WORDS['en']}”. Days you've paid for aren't lost.",
        ask_when_paid="Yosan can't write to you first on WhatsApp. Send “already paid” to Yosan to "
        "see whether your plan is active.",
        which_length="How long do you want Pribadi for?",
        length="• {months} mo: {amount}",
        length_answer="Reply {months}, or *{cancel}*.",
        not_sold="That length isn't available.",
        confirm="Pribadi, {months} mo: {amount}. Reply *{yes}* to sign up, or *{cancel}*.",
        price_changed="Pribadi's price has changed, so no request was made yet.",
        which_number="One more thing: send your WhatsApp or phone number, for example 0812…, so "
        "the operator can reach you if there is a problem with your payment. Or reply "
        "*{cancel}*.",
        check_number="One more thing: a number the operator can reach you on if there is a "
        "problem with your payment. Use {number}? Check it again. Reply *{yes}* if it's right, "
        "send another number, or reply *{cancel}*. You can change it later on the Plan page.",
        number_problems={
            "not_a_number": "That can't be read as a number.",
            "too_short": "That number is too short.",
            "too_long": "That number is too long.",
            "no_country": "Start the number with 0, or with a country code such as +62.",
        },
        number_again="Check it and send the number once more, or reply *{cancel}*.",
        made="Your request is made: Pribadi, {months} mo, {amount}.\n"
        "1. Open the Plan page to see the account to pay to, and transfer {amount}.\n"
        "2. Send a photo of the proof here.",
        link_failed="Send “{web}” for the sign-in link.",
        not_made="OK, never mind. No request was made.",
        to_cancel="Your Pribadi request is already made. To cancel it, open the web's Plan "
        "page (send “{web}”). If you don't want it, don't transfer.",
        too_late="That question about Pribadi has run out, so no request was made. Send "
        f"“{RENEW_WORDS['en']}” to start again.",
        too_many="You've signed up too many times today, so this request wasn't made. Try "
        "again tomorrow.",
        failed="Yosan couldn't do that yet. Send your answer once more in a moment.",
    ),
    "ja": PlanSignUpLines(
        to_go_on=f"続けるには「{RENEW_WORDS['ja']}」と送ってください。",
        to_renew=f"延長するには「{RENEW_WORDS['ja']}」と送ってください。"
        "お支払い済みの日数はなくなりません。",
        ask_when_paid="Yosan から先に WhatsApp でお知らせすることはできません。プランが有効に"
        "なったかは「振込済み」と送って確認してください。",
        which_length="Pribadi を何か月使いますか？",
        length="・{months}か月：{amount}",
        length_answer="{months} のどれかで答えてください。やめるときは *{cancel}*。",
        not_sold="その期間はありません。",
        confirm="Pribadi {months}か月、{amount} です。申し込むには *{yes}*、やめるときは "
        "*{cancel}* と答えてください。",
        price_changed="Pribadi の料金が変わったため、まだ申し込みはしていません。",
        which_number="あと一つ：お支払いに問題があったときに運営者が連絡できるよう、WhatsApp "
        "または電話番号を送ってください（例：0812…）。やめるときは *{cancel}*。",
        check_number="あと一つ：お支払いに問題があったときに運営者が連絡する番号です。{number} "
        "を使いますか？もう一度番号を確かめてください。正しければ *{yes}*、別の番号ならその番号を"
        "送ってください。やめるときは *{cancel}*。あとでプランのページで変更できます。",
        number_problems={
            "not_a_number": "番号として読み取れませんでした。",
            "too_short": "番号が短すぎます。",
            "too_long": "番号が長すぎます。",
            "no_country": "0 か、+62 のような国番号から始めてください。",
        },
        number_again="確かめてからもう一度番号を送るか、*{cancel}* と答えてください。",
        made="お申し込みを受け付けました：Pribadi {months}か月、{amount}。\n"
        "1. プランのページで振込先を確認し、{amount} を振り込んでください。\n"
        "2. 振込の証明の写真をここに送ってください。",
        link_failed="「{web}」と送るとログインのリンクが届きます。",
        not_made="わかりました。申し込みはしていません。",
        to_cancel="Pribadi のお申し込みは受付済みです。取り消すには、ウェブのプランのページを"
        "開いてください（「{web}」と送信）。不要な場合は振り込まないでください。",
        too_late="Pribadi についての質問は期限切れのため、申し込みはしていません。"
        f"もう一度始めるには「{RENEW_WORDS['ja']}」と送ってください。",
        too_many="今日は申し込みの回数が多すぎるため、受け付けませんでした。"
        "明日もう一度お試しください。",
        failed="まだ処理できませんでした。少し後でもう一度答えを送ってください。",
    ),
}


def sign_up_here(language: Language) -> SignUpHere:
    """What "paket" and a plan's reminder say to do next, instead of "open the web"."""
    lines = PLAN_SIGN_UP_LINES[language]
    return SignUpHere(lines.to_go_on, lines.to_renew)
