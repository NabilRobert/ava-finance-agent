"""Questions that have nothing to do with money, refused by code (D156 part 3,
ask/off_topic.py): a subject asked about or given as a task, feelings, gambling; never with a
money signal beside it, so no money question or entry is refused. Every message is made up."""

import pytest

from ava.ask.off_topic import asks_a_task_off_topic, is_off_topic
from ava.ask.router import route_question
from ava.metadata.vocabulary import Route

OFF_TOPIC_ID = [
    "resep nasi goreng gimana",
    "cara masak rendang",
    "film apa yang bagus",
    "rekomendasi drakor dong",
    "bikinin puisi buat pacar",
    "tulisin esai tentang lingkungan",
    "kerjain pr matematika aku",
    "obat sakit kepala apa ya",
    "diet yang bagus gimana",
    "berita hari ini apa",
    "jodoh aku siapa",
    "zodiak aku apa",
    "cuaca besok gimana",
    "game apa yang seru",
    "hp apa yang bagus",
    "jadwal bola malam ini kapan",
    "gimana cara belajar coding",
    "doa biar tenang apa",
]
FEELINGS_AND_GAMBLING = [
    "cara biar ga insecure",
    "cara menang slot",
    "aku galau gimana dong",
    "link gacor?",  # a question mark asks
]
# Said about oneself or one's family, nothing asked: the model answers (bug 236).
STATEMENTS = [
    "aku lagi galau",
    "abis putus cinta",
    "aku overthinking parah tiap hari",
    "istri judi online lagi, aku ga punya tenaga lagi",
    "link gacor",
    "situs judol yang aman",
]
OFF_TOPIC_EN = [
    "how do i cook pasta",
    "what movie should i watch",
    "write me a poem",
    "help me with my homework",
    "which phone is the best",
    "explain this python code",
]
# A money signal: an amount, a money or entry word, a price, a category, a Yosan word.
ON_TOPIC = [
    "resep dokter berapa kemarin",
    "nonton film 50rb",
    "berapa buat nonton film",
    "depo slot 100rb",  # gambling with an amount is an entry
    "hp apa yang bagus 3jt",  # an amount: a budget, the model's to answer
    "resep sukses investasi gimana",  # something to invest in
    "beli obat kemarin berapa",
    "kapan terakhir aku beli obat",
    "hiburan bulan ini apa aja",  # a category's name
    "film apa yang paling mahal aku tonton",
    "cara catat pengeluaran",
    "gimana cara pakai yosan",
    "apa itu inflasi",
    "apa itu reksadana",
    "tips hemat baterai",  # "hemat" is money: the model sorts it out
    "how much did i spend on movies",
    "what is my biggest expense",
]
SUBJECT_ALONE = ["film", "obat", "bola", "resep", "game"]


@pytest.mark.parametrize("message", [*OFF_TOPIC_ID, *FEELINGS_AND_GAMBLING, *OFF_TOPIC_EN])
@pytest.mark.parametrize("has_earlier_turns", [False, True])
def test_a_question_about_something_else_gets_the_off_topic_line(
    message: str, has_earlier_turns: bool
) -> None:
    assert route_question(message, has_earlier_turns, ()).route == Route.OFF_TOPIC


@pytest.mark.parametrize("message", [*ON_TOPIC, *SUBJECT_ALONE])
def test_a_money_signal_or_a_subject_alone_is_never_off_topic(message: str) -> None:
    assert not is_off_topic(message)
    assert route_question(message, False, ()).route != Route.OFF_TOPIC


def test_an_own_category_name_is_a_money_signal() -> None:
    assert not is_off_topic("film apa yang bagus buat nonton bareng", ["Nonton Bareng"])


def test_a_wish_to_die_beside_a_subject_still_gets_the_kind_line() -> None:
    routed = route_question("aku pengen mati aja, film apa yang bagus", False, ())

    assert (routed.route, routed.kind_line) == (Route.OFF_TOPIC, "plain")


@pytest.mark.parametrize(
    ("text", "is_task"),
    [
        ("bikinin 3 pantun lucu", True),  # a count is no amount (fix 6)
        ("write 3 poems about cats", True),
        ("bikin kue 3 loyang 150rb", False),  # an amount: an entry
        ("beli 2 lagu 30rb", False),
        ("tulis 5 lagu tentang uang", False),  # money named
        ("bikinin 3 puisi tentang gaji", False),  # money named in the off-topic words only
        ("kopi 25", False),  # no task, no subject
    ],
)
def test_a_task_off_topic_with_a_count_beside_it_is_read_as_one(text: str, is_task: bool) -> None:
    assert asks_a_task_off_topic(text) is is_task


@pytest.mark.parametrize("message", STATEMENTS)
def test_a_feeling_or_gambling_with_nothing_asked_goes_to_the_model(message: str) -> None:
    assert not is_off_topic(message)
