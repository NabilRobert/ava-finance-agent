"""Plan questions about paying (D147): how to pay, scams, the transfer proof, the check,
a rejected or wrong payment, money back, the plan code and invoices, each read with the
case it names, as people type them in a chat. Indonesian first, as most people write it.
Every sentence is made up."""

import pytest

from ava.parsing.plan_questions import PlanQuestion, PlanTopic, read_plan_question

T = PlanTopic

HOW_TO_PAY: list[tuple[str, tuple[str, ...]]] = [
    ("gmn cr byr", ()),
    ("bayarnya gimana kak", ()),
    ("transfer kemana min", ()),
    ("norek yosan berapa", ()),
    ("bayar dimana kak", ("where",)),
    ("bisa bayar pakai gopay?", ("methods",)),
    ("bayar paket pake qris bisa?", ("methods",)),
    ("bisa pakai kartu kredit gak", ("methods",)),
    ("aku di jepang bayarnya gimana", ("abroad",)),
    ("bisa bayar dari luar negeri?", ("abroad",)),
    ("keterangan transfernya diisi apa", ("note",)),
    ("rekeningnya atas nama siapa", ("account_name",)),
    ("kok rekening pribadi bukan rekening perusahaan", ("account_name",)),
    ("bayar paket beda bank kena biaya admin gak", ("bank_fee",)),
    ("how do i pay", ()),
    ("can i pay with a credit card", ("methods",)),
    ("can i pay from japan", ("abroad",)),
    ("whose account is it", ("account_name",)),
    ("支払い方法を教えて", ()),
    ("海外から払えますか", ("abroad",)),
]

SAFETY: list[tuple[str, tuple[str, ...]]] = [
    ("ini aman gak sih", ()),
    ("yosan penipuan bukan", ()),
    ("ini bukan scam kan", ()),
    ("ini rekening asli yosan?", ("real_account",)),
    ("ada yang minta transfer ngaku dari yosan", ("money_request",)),
    ("siapa yang punya yosan", ("operator",)),
    ("is this a scam", ()),
    ("who runs yosan", ("operator",)),
    ("詐欺ですか", ()),
]

PROOF: list[tuple[str, tuple[str, ...]]] = [
    ("kirim bukti kemana", ("how_to_send",)),
    ("bukti tf dikirim kemana kak", ("how_to_send",)),
    ("siapa yang lihat bukti transfer saya", ("who_sees",)),
    ("salah kirim foto bukti", ("replace",)),
    ("buktinya bisa pdf?", ("pdf",)),
    ("kirim bukti lewat telegram bisa?", ("telegram",)),
    ("bukti harus kelihatan apa aja", ("must_show",)),
    ("bukti transfer hilang gimana", ("lost",)),
    ("saldo boleh ditutup gak di bukti", ("cover_balance",)),
    ("where do i send the proof", ("how_to_send",)),
    ("can i hide my balance on the proof", ("cover_balance",)),
    ("証明はどこに送ればいいですか", ("how_to_send",)),
]

PAYMENT_CHECK: list[tuple[str, tuple[str, ...]]] = [
    ("udh tf nih", ()),
    ("kak sudah transfer ya", ()),
    ("bukti transfer udah masuk belum", ()),
    ("tolong dicek ya kak", ()),
    ("kok lama banget dicek", ("how_long",)),
    ("berapa lama verifikasinya", ("how_long",)),
    ("transfer pending, paket belum aktif", ("pending_transfer",)),
    ("saldo udah kepotong tapi paket belum aktif", ("pending_transfer",)),
    ("transfer hari sabtu dicek kapan", ("weekend",)),
    ("kalau transfer pas tanggal merah gimana", ("weekend",)),
    ("email konfirmasi gak masuk", ("email",)),
    ("how long does it take", ("how_long",)),
    ("i paid for my plan on saturday", ("weekend",)),
    ("didn't get the email", ("email",)),
    ("振り込みました", ()),
    ("確認にどのくらいかかりますか", ("how_long",)),
]

REJECTED: list[tuple[str, tuple[str, ...]]] = [
    ("kok pembayaran saya ditolak", ()),
    ("alasan ditolak apa ya", ("why",)),
    ("udah disetujui tapi dibatalkan kenapa", ("undone",)),
    ("why was my payment rejected", ("why",)),
    ("却下されました", ()),
]

PAYMENT_PROBLEM: list[tuple[str, tuple[str, ...]]] = [
    ("salah nominal transfer paket gimana", ("wrong_amount",)),
    ("paket udah tf tapi transfernya kurang", ("wrong_amount",)),
    ("udah tf tapi lupa daftar", ("no_sign_up",)),
    ("bisa dicicil gak paketnya", ("in_parts",)),
    ("bayar pakai rekening suami boleh?", ("other_sender",)),
    ("dibayarin istri gapapa?", ("other_sender",)),
    ("salah transfer paket ke rekening lain", ("wrong_account",)),
    ("i paid the wrong amount", ("wrong_amount",)),
    ("can i pay in installments", ("in_parts",)),
    ("金額を間違えました", ("wrong_amount",)),
]

MONEY_BACK: list[tuple[str, tuple[str, ...]]] = [
    ("bisa refund gak", ()),
    ("uang bisa balik?", ()),
    ("refundnya kapan masuk", ("how",)),
    ("cara refund gimana", ("how",)),
    ("aku kebayar dua kali", ("paid_twice",)),
    ("tf dobel nih kak", ("paid_twice",)),
    ("kalau berhenti di tengah jalan uang balik?", ("stop_early",)),
    ("refund sisa bulan paket bisa?", ("stop_early",)),
    ("i paid twice", ("paid_twice",)),
    ("refund the unused months", ("stop_early",)),
    ("二重払いです", ("paid_twice",)),
    ("返金方法を教えて", ("how",)),
]

CODE: list[tuple[str, tuple[str, ...]]] = [
    ("kode paket saya apa", ()),
    ("kodenya dimana", ("where",)),
    ("kode gak muncul", ("where",)),
    ("kok dapet kode dua kali", ("twice",)),
    ("kode saya dipakai orang lain", ("someone_else",)),
    ("kode lama masih bisa dipakai?", ("too_old",)),
    ("kode gak bisa dipakai", ("too_old",)),
    ("where is my code", ("where",)),
    ("code expired", ("too_old",)),
    ("コードが届かない", ("where",)),
]

RECEIPT: list[tuple[str, tuple[str, ...]]] = [
    ("minta invoice paket dong", ("invoice",)),
    ("bisa minta kwitansi langganan?", ("invoice",)),
    ("receipt for my plan", ("invoice",)),
    ("プランの領収書がほしい", ("invoice",)),
]

ROWS = (
    [(text, T.HOW_TO_PAY, details) for text, details in HOW_TO_PAY]
    + [(text, T.SAFETY, details) for text, details in SAFETY]
    + [(text, T.PROOF, details) for text, details in PROOF]
    + [(text, T.PAYMENT_CHECK, details) for text, details in PAYMENT_CHECK]
    + [(text, T.REJECTED, details) for text, details in REJECTED]
    + [(text, T.PAYMENT_PROBLEM, details) for text, details in PAYMENT_PROBLEM]
    + [(text, T.MONEY_BACK, details) for text, details in MONEY_BACK]
    + [(text, T.CODE, details) for text, details in CODE]
    + [(text, T.RECEIPT, details) for text, details in RECEIPT]
)


@pytest.mark.parametrize(("text", "topic", "details"), ROWS)
def test_a_question_about_paying_is_read_with_its_case(
    text: str, topic: PlanTopic, details: tuple[str, ...]
) -> None:
    assert read_plan_question(text) == PlanQuestion(topic, None, details)
