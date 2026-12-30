"""Plan questions about choosing a plan (D147): what Pribadi is, what stays free, prices,
promos, the free month and signing up, each read with the case it names, as people type
them in a chat. Indonesian first, as most people write it. Every sentence is made up."""

import pytest

from ava.parsing.plan_questions import PlanQuestion, PlanTopic, read_plan_question

T = PlanTopic

ABOUT: list[tuple[str, tuple[str, ...]]] = [
    ("apa itu pribadi kak", ()),
    ("paket apa aja yg ada min", ()),
    ("beda gratis sama pribadi apa", ("compare",)),
    ("bedanya paket gratis dan pribadi apa ya", ("compare",)),
    ("pribadi dapet apa aja", ("compare",)),
    ("mending gratis atau pribadi", ("compare",)),
    ("paket pribadi unlimited gak", ("unlimited",)),
    ("pribadi bebas tanya sepuasnya?", ("unlimited",)),
    ("ainya lebih pinter gak kalo pribadi", ("better_ai",)),
    ("di pribadi ai nya sama aja?", ("better_ai",)),
    ("what's the difference between free and pribadi", ("compare",)),
    ("is pribadi unlimited", ("unlimited",)),
    ("is the ai smarter on pribadi", ("better_ai",)),
    ("無料プランとpribadiの違いは", ("compare",)),
    ("pribadiは使い放題ですか", ("unlimited",)),
]

FREE_STUFF: list[tuple[str, tuple[str, ...]]] = [
    ("yang gratis apa aja kak", ()),
    ("kalo paket gratis masih bisa catat pengeluaran?", ("recording",)),
    ("nyatat tetap gratis kan", ("recording",)),
    ("struk lama ilang gak kalo balik ke paket gratis", ("old_receipts",)),
    ("foto struk lama tetap ada di paket gratis?", ("old_receipts",)),
    ("fitur aset ada di paket gratis gak", ("features",)),
    ("google sheet bisa di paket gratis?", ("features",)),
    ("is recording free", ("recording",)),
    ("can i export on the free plan", ("features",)),
    ("無料プランでも記録できますか", ("recording",)),
]

PRICE: list[tuple[str, tuple[str, ...]]] = [
    ("brp sebulan kak", ()),
    ("pkt pribadi brp", ()),
    ("berapaan langganannya min", ()),
    ("mahal gak paketnya", ()),
    ("paket pribadi bisa berapa bulan aja", ("per_length",)),
    ("pilihan durasinya apa aja", ("per_length",)),
    ("harganya bakal naik gak", ("price_change",)),
    ("harga paket naik gak tahun depan", ("price_change",)),
    ("mending berapa bulan biar hemat", ("best_length",)),
    ("paket setahun lebih murah gak", ("best_length",)),
    ("ada paket harian gak", ("other_unit",)),
    ("langganan seumur hidup bisa?", ("other_unit",)),
    ("ada biaya tambahan gak", ("fees",)),
    ("harga paket udah termasuk pajak?", ("fees",)),
    ("harus pakai kode unik gak", ("fees",)),
    ("paket bisa custom gak?", ("not_sold",)),
    ("will the price go up", ("price_change",)),
    ("which length is best", ("best_length",)),
    ("lebih hemat mana 3 bulan atau 12 bulan", ("best_length",)),
    ("mending sebulan atau 6 bulan", ("best_length",)),
    ("paket 3 bulan sama setahun murah mana", ("best_length",)),
    ("which is cheaper, 3 months or 12 months?", ("best_length",)),
    ("is there a weekly plan", ("other_unit",)),
    ("any hidden fees", ("fees",)),
    ("プランの値上げはありますか", ("price_change",)),
    ("プランの手数料はかかりますか", ("fees",)),
]

PROMO: list[tuple[str, tuple[str, ...]]] = [
    ("ada promo paket gak", ()),
    ("ada diskon paket pribadi kak", ("code",)),
    ("punya kode voucher langganan nih", ("code",)),
    ("ada kode promo buat paket pribadi", ("code",)),
    ("ajak teman dapet bonus paket gak", ("invite",)),
    ("ada kode referral langganan?", ("invite",)),
    ("is there a discount on pribadi", ("code",)),
    ("referral bonus for the plan", ("invite",)),
    ("プランのクーポンはありますか", ("code",)),
]

FREE_MONTH: list[tuple[str, tuple[str, ...]]] = [
    ("bulan gratis sampai kapan", ("trial",)),
    ("ada masa percobaan gak", ("trial",)),
    ("bisa coba gratis dulu?", ("trial",)),
    ("is there a free trial", ("trial",)),
    ("無料期間はありますか", ("trial",)),
]

SIGN_UP: list[tuple[str, tuple[str, ...]]] = [
    ("gw mau langganan dong", ()),
    ("mau daftar paket pribadi", ()),
    ("pgn upgrade ke pribadi kak", ()),
    ("langkah langkah daftar paket gimana", ("steps",)),
    ("kenapa harus pakai email buat langganan", ("why_email",)),
    ("email buat apa", ("why_email",)),
    ("gak punya email bisa langganan?", ("why_email",)),
    ("harus setuju perjanjian baru buat daftar paket?", ("agreement",)),
    ("what are the steps to sign up for pribadi", ("steps",)),
    ("why do you need my email", ("why_email",)),
    ("pribadiに申し込みたいです", ()),
    ("申し込みの手順を教えて", ("steps",)),
]

ROWS = (
    [(text, T.ABOUT, details) for text, details in ABOUT]
    + [(text, T.FREE_STUFF, details) for text, details in FREE_STUFF]
    + [(text, T.PRICE, details) for text, details in PRICE]
    + [(text, T.PROMO, details) for text, details in PROMO]
    + [(text, T.FREE_MONTH, details) for text, details in FREE_MONTH]
    + [(text, T.SIGN_UP, details) for text, details in SIGN_UP]
)


@pytest.mark.parametrize(("text", "topic", "details"), ROWS)
def test_a_question_about_choosing_a_plan_is_read_with_its_case(
    text: str, topic: PlanTopic, details: tuple[str, ...]
) -> None:
    assert read_plan_question(text) == PlanQuestion(topic, None, details)
