"""Plan questions about a plan already held (D147): renewing it, its status, the limits,
its end, its start day, stopping it and its reminders, each read with the case it names,
as people type them in a chat. Indonesian first, as most people write it. Every sentence
is made up."""

import pytest

from ava.parsing.plan_questions import PlanQuestion, PlanTopic, read_plan_question

T = PlanTopic

RENEW: list[tuple[str, tuple[str, ...]]] = [
    ("mau perpanjang paket dong", ()),
    ("perpanjang langganan gmn", ()),
    ("perpanjang dimana kak", ("how",)),
    ("perpanjang sekarang harinya hangus gak", ("how",)),
    ("bisa ganti durasi paket?", ("change_length",)),
    ("salah pilih durasi", ("change_length",)),
    ("bisa nambah bulan di tengah jalan?", ("longer_mid",)),
    ("perpanjang paket sebelum habis bisa?", ("how_early",)),
    ("perpanjang dari kapan bisa", ("how_early",)),
    ("where do i renew", ("how",)),
    ("can i renew early", ("how_early",)),
    ("早めに更新できますか", ("how_early",)),
]

STATUS: list[tuple[str, tuple[str, ...]]] = [
    ("pkt gw smp kpn", ()),
    ("paket saya aktif sampai kapan", ()),
    ("sisa hari paket berapa", ()),
    ("riwayat pembayaran saya", ("history",)),
    ("lihat riwayat bayar paket", ("history",)),
    ("tanggal berakhir paket salah", ("end_date",)),
    ("kok harinya kurang paketnya", ("end_date",)),
    ("which plan am i on", ()),
    ("payment history", ("history",)),
    ("プランはいつまで", ()),
    ("支払い履歴を見たい", ("history",)),
]

LIMITS: list[tuple[str, tuple[str, ...]]] = [
    ("batas pertanyaan berapa", ()),
    ("jatah tanya sehari berapa", ()),
    ("kok udah gak bisa nanya", ("why_limited",)),
    ("kuota tanya habis", ("why_limited",)),
    ("bisa beli tambahan pertanyaan?", ("extra",)),
    ("pertanyaan apa aja yang dihitung", ("what_counts",)),
    ("jatahnya reset jam berapa", ("reset_time",)),
    ("hitungannya salah kayaknya", ("count_wrong",)),
    ("sisa pertanyaan hangus gak", ("carry_over",)),
    ("pertanyaan yang gagal dihitung?", ("failed",)),
    ("pakai jam jakarta atau jam jepang?", ("time_zone",)),
    ("how many questions a day", ()),
    ("when does the limit reset", ("reset_time",)),
    ("do unused questions carry over", ("carry_over",)),
    ("質問の上限は何回ですか", ()),
    ("いつリセットされますか", ("reset_time",)),
]

PLAN_END: list[tuple[str, tuple[str, ...]]] = [
    ("kalau paket habis gimana", ()),
    ("paket abis data ilang gak", ("what_happens",)),
    ("perpanjang otomatis gak", ("auto_renew",)),
    ("langganan otomatis potong saldo?", ("auto_renew",)),
    ("ada masa tenggang gak", ("grace",)),
    ("bisa langsung balik ke gratis sekarang?", ("to_gratis_now",)),
    ("does it renew automatically", ("auto_renew",)),
    ("is there a grace period", ("grace",)),
    ("自動更新ですか", ("auto_renew",)),
]

START_DAY: list[tuple[str, tuple[str, ...]]] = [
    ("aktifnya kapan", ("when",)),
    ("paket mulai kapan", ("when",)),
    ("langsung aktif gak abis bayar", ("when",)),
    ("bisa mulai bulan depan?", ("when",)),
    ("bisa punya dua paket sekaligus?", ("two_plans",)),
    ("when does my plan start", ("when",)),
    ("can i have two plans", ("two_plans",)),
    ("いつから使えますか", ("when",)),
]

STOP: list[tuple[str, tuple[str, ...]]] = [
    ("berhenti langganan", ()),
    ("mau stop paket", ()),
    ("batalin pendaftaran dong", ("cancel",)),
    ("kalau gak jadi bayar gimana", ("expire",)),
    ("gak sengaja daftar paket", ("by_accident",)),
    ("bisa jeda paket?", ("pause",)),
    ("cancel my plan", ()),
    ("signed up by mistake", ("by_accident",)),
    ("pause my plan", ("pause",)),
    ("解約したい", ()),
    ("一時停止できますか", ("pause",)),
]

REMINDERS: list[tuple[str, tuple[str, ...]]] = [
    ("ada pengingat paket gak", ()),
    ("kapan diingatkan sebelum habis paketnya", ("when",)),
    ("matiin pengingat langganan", ("off",)),
    ("udah bayar kok masih diingatkan", ("after_paying",)),
    ("when will i be reminded", ("when",)),
    ("turn off reminders", ("off",)),
    ("通知を止めたい", ("off",)),
]

ROWS = (
    [(text, T.RENEW, details) for text, details in RENEW]
    + [(text, T.STATUS, details) for text, details in STATUS]
    + [(text, T.LIMITS, details) for text, details in LIMITS]
    + [(text, T.PLAN_END, details) for text, details in PLAN_END]
    + [(text, T.START_DAY, details) for text, details in START_DAY]
    + [(text, T.STOP, details) for text, details in STOP]
    + [(text, T.REMINDERS, details) for text, details in REMINDERS]
)


@pytest.mark.parametrize(("text", "topic", "details"), ROWS)
def test_a_question_about_a_plan_held_is_read_with_its_case(
    text: str, topic: PlanTopic, details: tuple[str, ...]
) -> None:
    assert read_plan_question(text) == PlanQuestion(topic, None, details)
