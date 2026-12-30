"""Complaints about Yosan read by code (D158), and the messages that look like one. Every
message is made up. A look-alike read as a complaint would hide someone's question or entry
behind "lapor", so those lists matter most."""

import pytest

from ava.ask.complaints import ComplaintKind, read_complaint

ID_COMPLAINTS: dict[ComplaintKind, list[str]] = {
    "broken": [
        "aplikasinya gak bisa dibuka", "fotonya gagal terus", "kok lemot banget",
        "yosan error terus", "catatanku hilang", "error mulu", "kok error sih",
        "botnya lemot bgt", "app nya ngelag", "ga bisa login", "kok aku gabisa login ya",
        "gk bs upload foto", "kenapa ga bisa kirim struk", "botnya ga jawab jawab",
        "yosan lama banget balesnya", "botnya mati ya, kok ga dibales", "catetanku ga kesimpen",
        "catatan kemarin kok ga masuk", "data aku ilang semua", "riwayatku kehapus",
        "webnya ga bisa dibuka dari tadi", "loading terus", "upload struknya gagal mulu",
        "yosan lagi gangguan ya kak, kok ga jawab", "lemottt bangettt", "aduh ngebug lagi",
        "min aplikasinya macet", "bot nya hang terus",
    ],
    "wrong": [
        "jawabannya salah", "kok salah sih", "ngaco", "yosan ngaco", "totalnya salah",
        "salah terus", "salah semua", "kategorinya salah lagi", "hitungannya ngawur",
        "jumlahnya kok ga sesuai", "tanggalnya keliru", "kenapa salah mulu", "jawabanmu ga bener",
        "kok totalnya ga cocok", "catatannya berantakan", "angkanya ga masuk akal",
        "ngasal banget jawabannya",
    ],
    "unhappy": [
        "bot bego", "nyebelin", "kecewa sama yosan", "yosan jelek", "kecewa banget sama yosan",
        "aplikasi sampah", "ngeselin bgt", "yosan ga guna", "kamu ga ngerti ngerti",
        "lu bego banget sih", "aku kesel sama bot ini", "kapok pake yosan",
        "nyesel pake aplikasi ini", "payah banget yosan", "botnya ga membantu sama sekali",
        "kamu goblok ya",
    ],
}  # fmt: skip
EN_COMPLAINTS: dict[ComplaintKind, list[str]] = {
    "broken": [
        "the app keeps crashing", "it's not working", "why is the app so slow", "i can't log in",
        "the bot doesn't answer", "my entries are gone", "yosan is down", "it stopped working",
        "the app won't open", "it won't load", "so slow today", "can't upload my receipt",
        "my entry was not saved", "the photo keeps failing", "yosan is broken",
        "the app is stuck again", "my records disappeared", "the website doesn't load",
        "ugh it crashed again", "you're so slow", "why is yosan not responding",
        "the app is laggy", "it keeps freezing", "all my entries vanished",
    ],
    "wrong": [
        "this is wrong", "that's wrong", "the answer is wrong", "wrong again",
        "the numbers don't add up", "your math is wrong", "the total is wrong",
        "why is the category wrong?", "it's all wrong", "you're wrong", "the date is incorrect",
        "this makes no sense", "the amounts are messed up", "wrong category again",
        "your answers are always wrong", "the sum is not right", "that is wrong again",
        "yosan is wrong",
    ],
    "unhappy": [
        "yosan sucks", "you're useless", "stupid bot", "so annoying", "i hate this app",
        "i'm disappointed with yosan", "this app is terrible", "worst app", "you suck",
        "the bot is dumb", "yosan is garbage", "really frustrating", "i'm not happy with yosan",
        "this bot is awful", "you're not helpful", "the app is trash", "yosan is so bad",
        "i'm fed up with this app",
    ],
}  # fmt: skip
ID_LOOK_ALIKES = [
    # an entry
    "servis hp rusak 500rb", "ganti lcd rusak 1jt", "salah beli kopi 20rb", "beli foto 10rb",
    "error 50rb", "bayar denda salah parkir lima puluh ribu", "yosan jelek 20rb",
    # their own money or life
    "kok boros banget aku", "gajiku kecil", "kecewa sama bos", "aku kecewa", "gagal terus",
    "aku gagal terus", "lagi down", "aku bego banget", "aku payah", "aku kesel sama pacar",
    "nyesel beli hp", "uangku hilang", "dompetku ilang", "tabunganku kok ga ada",
    "strukku hilang", "strukku rusak", "aku salah", "salahku", "maaf salah aku",
    "aku nyebelin ya", "hidupku berantakan", "transferku gagal", "transaksiku gagal terus",
    "pesanku ga dibales", "gajiku salah hitung",
    # another thing or place
    "makan di sini mahal banget", "hpku error", "laptopku lemot banget", "wifi lemot",
    "dataku lemot", "listrik mati", "jalanan macet", "macet banget", "aplikasi gojek error",
    "shopee ga bisa dibuka", "bank bca lagi gangguan", "restonya payah", "bosku nyebelin",
    "gojeknya lama banget",
    # a question
    "jawabannya salah?", "kamu ga bisa kirim foto ya", "kalau yosan error gimana",
    "apa yang salah", "kamu kecewa sama aku?", "kategori apa aja", "catatanku apa aja",
    "data lama masih ada ga", "berapa total bulan ini", "kenapa pengeluaranku naik",
    "gimana hapus catatan",
    # the opposite, or too little said
    "selalu salah", "semuanya salah", "aku kok salah terus", "kamu mati aja",
    "yosan ga jelek kok", "jawabannya ga salah", "ga error lagi", "salah", "yosan", "kamu",
    "kok gitu",
]  # fmt: skip
EN_LOOK_ALIKES = [
    # an entry
    "phone repair 500k", "broken screen 300rb", "wrong bus ticket 20k", "bad coffee 35rb",
    "app store 50k", "the app 20rb", "slow juicer 200k",
    # their own money or life
    "i'm so stupid", "i'm useless", "i feel terrible", "i hate my job", "my salary is bad",
    "i'm broke", "i lost my wallet", "i lost my receipt", "my money is gone", "i was wrong",
    "my bad", "my mistake", "i'm so slow today", "i'm annoying", "i failed again",
    "disappointed in my boss", "i'm unhappy", "my savings are gone", "i'm stuck",
    "everything is terrible",
    # another thing or place
    "my phone is broken", "the wifi is so slow", "gojek keeps crashing", "my laptop won't open",
    "food here is too expensive", "the service was awful", "my bank is down", "terrible traffic",
    "my boss is annoying", "the shop is offline", "netflix is not working",
    "my card doesn't work",
    # a question
    "is the answer wrong?", "are you broken?", "are you stupid?", "is yosan down?",
    "what's wrong", "what if yosan is down", "can you upload photos", "which category is it",
    "why did i spend so much", "how do i delete my entries", "what went wrong with my budget",
    "is my data gone?", "what's the total", "how many entries are missing this month",
    # the opposite, or too little said
    "everything is wrong", "yosan is not bad", "the answer is not wrong", "you're not useless",
    "wrong", "slow", "yosan",
    "the app", "still", "you",
]  # fmt: skip
COMPLAINTS = [
    (kind, message)
    for by_kind in (ID_COMPLAINTS, EN_COMPLAINTS)
    for kind, messages in by_kind.items()
    for message in messages
]


@pytest.mark.parametrize(("kind", "message"), COMPLAINTS)
def test_a_complaint_is_read_as_its_kind(kind: ComplaintKind, message: str) -> None:
    assert read_complaint(message) == kind


@pytest.mark.parametrize("message", [*ID_LOOK_ALIKES, *EN_LOOK_ALIKES])
def test_a_look_alike_is_no_complaint(message: str) -> None:
    assert read_complaint(message) is None
