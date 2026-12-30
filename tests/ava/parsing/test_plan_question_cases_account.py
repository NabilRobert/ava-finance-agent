"""Plan questions about the account around a plan (D147): sharing it, a business, one
account across the chats, the web page, deleting or a paused account, downtime and
talking to us, each read with the case it names, as people type them in a chat.
Indonesian first, as most people write it. Every sentence is made up."""

import pytest

from ava.parsing.plan_questions import (
    PlanQuestion,
    PlanTopic,
    read_plan_message,
    read_plan_question,
)

T = PlanTopic

SHARING: list[tuple[str, tuple[str, ...]]] = [
    ("paket bisa dipakai bareng?", ()),
    ("mau bayarin paket buat mama", ("for_someone",)),
    ("bisa beliin langganan buat teman?", ("for_someone",)),
    ("paket bisa pindah ke akun lain?", ("move",)),
    ("satu paket berapa orang", ("how_many",)),
    ("yang bayarin bisa lihat catatan saya?", ("payer_sees",)),
    ("can i pay for my wife", ("for_someone",)),
    ("how many people can use the plan", ("how_many",)),
    ("家族の分も払えますか", ("for_someone",)),
]

BUSINESS: list[tuple[str, tuple[str, ...]]] = [
    ("ada paket bisnis gak", ("plan",)),
    ("paket usaha ada?", ("plan",)),
    ("pribadi bisa buat usaha?", ("covered",)),
    ("langganan pribadi untuk toko bisa?", ("covered",)),
    ("is there a business plan", ("plan",)),
    ("ビジネスプランはありますか", ("plan",)),
]

ONE_ACCOUNT: list[tuple[str, tuple[str, ...]]] = [
    ("web sama telegram satu akun?", ()),
    ("udah bayar tapi masih gratis", ("still_gratis",)),
    ("kok statusnya masih gratis", ("still_gratis",)),
    ("paketnya berlaku di wa juga?", ("all_chats",)),
    ("ganti nomor wa gimana paketnya", ("new_number",)),
    ("cara hapus nomor hp gimana", ("contact_number",)),
    ("nomorku bisa dihapus ga", ("contact_number",)),
    ("ganti nomor kontak dimana", ("contact_number",)),
    ("how do i remove my phone number", ("contact_number",)),
    ("paid but still free", ("still_gratis",)),
    ("does my plan work on whatsapp too", ("all_chats",)),
    ("まだ無料のままです", ("still_gratis",)),
]

WEB_ACCESS: list[tuple[str, tuple[str, ...]]] = [
    ("halaman paket dimana", ("find_page",)),
    ("link login kadaluarsa", ("link_expired",)),
    ("gak bisa login", ("link_expired",)),
    ("kok gak bisa bayar", ("not_open",)),
    ("ganti email gimana", ("change_email",)),
    ("can't find the plan page", ("find_page",)),
    ("change my email", ("change_email",)),
    ("ログインできない", ("link_expired",)),
]

DELETE_ACCOUNT: list[tuple[str, tuple[str, ...]]] = [
    ("kalau hapus akun paketnya gimana", ("with_plan",)),
    ("hapus akun tapi masih langganan", ("with_plan",)),
    ("what if i delete my account", ("with_plan",)),
    ("プランがあるのにアカウントを削除したら", ("with_plan",)),
]

PAUSED: list[tuple[str, tuple[str, ...]]] = [
    ("akun saya dibekukan padahal sudah bayar", ("paid_while_paused",)),
    ("akun dihentikan gimana paketnya", ("paid_while_paused",)),
    ("my account is paused", ("paid_while_paused",)),
    ("アカウントが停止されました", ("paid_while_paused",)),
]

DOWNTIME: list[tuple[str, tuple[str, ...]]] = [
    ("bot down kemarin hari diganti gak", ("was_down",)),
    ("kemarin yosan error, harinya diganti?", ("was_down",)),
    ("kalau yosan tutup gimana", ("closes",)),
    ("what if yosan closes", ("closes",)),
    ("サービス終了したらどうなりますか", ("closes",)),
]

TALK_TO_US: list[tuple[str, tuple[str, ...]]] = [
    ("mau komplain soal paket", ("complaint",)),
    ("paketnya mahal banget", ("complaint",)),
    ("bisa hubungi admin?", ("admin",)),
    ("mau ngobrol sama admin", ("admin",)),
    ("the plan is too expensive", ("complaint",)),
    ("talk to a human", ("admin",)),
    ("管理者と話したい", ("admin",)),
]

ROWS = (
    [(text, T.SHARING, details) for text, details in SHARING]
    + [(text, T.BUSINESS, details) for text, details in BUSINESS]
    + [(text, T.ONE_ACCOUNT, details) for text, details in ONE_ACCOUNT]
    + [(text, T.WEB_ACCESS, details) for text, details in WEB_ACCESS]
    + [(text, T.DELETE_ACCOUNT, details) for text, details in DELETE_ACCOUNT]
    + [(text, T.PAUSED, details) for text, details in PAUSED]
    + [(text, T.DOWNTIME, details) for text, details in DOWNTIME]
    + [(text, T.TALK_TO_US, details) for text, details in TALK_TO_US]
)


@pytest.mark.parametrize(("text", "topic", "details"), ROWS)
def test_a_question_about_the_account_is_read_with_its_case(
    text: str, topic: PlanTopic, details: tuple[str, ...]
) -> None:
    assert read_plan_question(text) == PlanQuestion(topic, None, details)


@pytest.mark.parametrize(
    "message", ["hapus nomor rekening", "akun ini bisa dihapus ga", "hapus kontak mama"]
)
def test_removing_something_else_is_not_about_the_contact_number(message: str) -> None:
    assert read_plan_message(message) is None
