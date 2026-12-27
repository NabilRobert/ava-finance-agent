"""Which how-to questions get a fixed help answer (src/ava/ask/help_routing.py, D124): one
that asks how about exactly one topic and wants no figure. Anything else goes on to the
agent, which reads the same help page."""

import pytest

from ava.ask.help_routing import help_route
from ava.ask.router import route_question
from ava.metadata.vocabulary import HELP_ROUTES, Route

from .test_ask_router_eval import SET_NAMES, load_set


@pytest.mark.parametrize(
    ("question", "route"),
    [
        ("How do I delete my data?", Route.HELP_DELETE),
        ("cara hapus akun gimana?", Route.HELP_DELETE),
        ("アカウントを削除する方法を教えて", Route.HELP_DELETE),
        ("Where do I upload an invoice?", Route.HELP_RECEIPT),
        ("bisa lampirin nota gk?", Route.HELP_RECEIPT),
        ("領収書はどうやって添付するの？", Route.HELP_RECEIPT),
        ("Can I record yen?", Route.HELP_CURRENCY),
        ("bisa pakai mata uang lain?", Route.HELP_CURRENCY),
        ("ドルは記録できますか", Route.HELP_CURRENCY),
        ("how should I make a budget", Route.HELP_BUDGET),
        ("gimana cara bikin anggaran?", Route.HELP_BUDGET),
        ("予算の立て方は？どうすればいい", Route.HELP_BUDGET),
    ],
)
def test_a_how_to_question_on_one_topic_gets_its_help_route(question: str, route: Route) -> None:
    assert help_route(question) == route
    assert route_question(question, False, ()).route == route


@pytest.mark.parametrize(
    "question",
    [
        "budget makan 1,5jt sebulan, bulan ini masih aman gk",  # a figure: the agent works it out
        "how much of my budget is left?",
        "how do I convert 100 dollars to rupiah?",
        "円はいくら使った？どうやって",
    ],
)
def test_a_question_that_wants_a_figure_goes_to_the_agent(question: str) -> None:
    assert help_route(question) is None


@pytest.mark.parametrize(
    "question",
    [
        "how do I delete an entry?",  # one entry is not leaving Yosan
        "how do I export my data?",  # the data, but no deleting
        "how do I delete the business data?",  # a business's data is its owner's to delete
        "how do I find the receipt I attached?",
        "cara hapus kategori gimana",
        "how do I see the receipt for the pharmacy?",  # finding one is the agent's
        "gimana cara liat struk kemarin",
    ],
)
def test_a_neighbouring_question_is_not_taken_for_the_topic(question: str) -> None:
    assert help_route(question) is None


@pytest.mark.parametrize(
    "question",
    [
        "can you show my yen entries",
        "can you list my dollar transactions this month",
        "bisa lihat pengeluaran yen bulan ini",
        "can i see what i spent in yen last week",
        "can you compare my yen and rupiah spending",
        "円の記録を見ることはできますか",
        "can i afford this with my budget",
        "can you delete all data from yesterday",  # one day, not leaving Yosan
        "bisa hapus semua data kemarin",
        "can you send me the receipt from yesterday",
        "bisa kirim struk kemarin",
        "can you give me my yen transactions",  # no action of the topic: not a how-to
        "bisa kasih tau transaksi dolar ku",
        "can you pull up my yen expenses",
        "where can i find my rupiah entries",
        "円の支出を教えてもらうことはできますか",
        "can you delete the last data i entered",  # narrowed: not everything
        "bisa hapus data yang barusan",
        "さっき入れたデータを消す方法",
        "can you send my receipt to me",  # sending it to them is the agent's
        "can i delete my last data",
        "さっきのデータを削除する方法",
        "円の記録を出すことはできますか",  # 記録 the noun: no keeping of yen asked about
        # A word the topic doesn't know is left over: an item, a qualifier, an edit.
        "can you delete all my coffee data",
        "bisa hapus semua data kopi",
        "bisa hapus data dobel",
        "can you remove the duplicate data",
        "can you change the yen entry to rupiah",
        "bisa ganti transaksi yen jadi rupiah",
        "can you change my lunch to dollars",
        "can you use my yen entries to find the biggest one",
        "can you set aside my budget numbers for food",
        "can you make sense of my budget",
        "bisa buat ringkasan budget",
        "can you keep yen out of my report",
        "bisa upload ulang struk yang ditolak",
        "古いデータを削除できますか",  # only a kanji word left
        "コーヒーのデータを削除できますか",  # only a katakana word left
        "bisa semua data?",  # the topic's thing, but no deleting asked about
    ],
)
def test_a_question_about_their_own_entries_goes_to_the_agent(question: str) -> None:
    """Asking to see, list, compare or weigh something, or naming a day, is about the
    person's entries, whatever "can you" or "bisa" in front of it suggests (bug 152)."""
    assert help_route(question) is None
    assert route_question(question, False, ()).route not in HELP_ROUTES


@pytest.mark.parametrize(
    ("question", "route"),
    [
        ("how do i delete my data", Route.HELP_DELETE),
        ("can yosan keep yen", Route.HELP_CURRENCY),
        ("how do i set a monthly budget", Route.HELP_BUDGET),  # "monthly" names no period
        ("月の予算はどうやって設定しますか", Route.HELP_BUDGET),
        ("bisa catet yen gk?", Route.HELP_CURRENCY),  # catet: catat as it's typed
        ("ドルで付けられるの？", Route.HELP_CURRENCY),
        ("how do i manage a budget", Route.HELP_BUDGET),
        ("can yosan handle idr", Route.HELP_CURRENCY),
        ("予算を管理するにはどうしたらいい", Route.HELP_BUDGET),
    ],
)
def test_a_real_how_to_question_keeps_its_help_answer(question: str, route: Route) -> None:
    """Each topic's how-to names what it's about: keeping a currency, making a budget."""
    assert help_route(question) == route


@pytest.mark.parametrize(
    "question",
    [
        "gmn cara lampirin struk ke catatan?",  # "catatan": which entry is theirs to say
        "Can we record supplier payments in dollars?",  # "supplier": their own entries
    ],
)
def test_a_how_to_question_with_a_word_no_topic_knows_reaches_the_agent(question: str) -> None:
    """Fixed answers before the leftover-word rule (bug 152); the agent reads the same page."""
    assert route_question(question, False, ()).route == Route.AGENT


def test_a_question_naming_two_topics_goes_to_the_agent() -> None:
    assert help_route("how do I attach a receipt and keep a budget?") is None


def test_a_topic_without_asking_how_goes_to_the_agent() -> None:
    assert help_route("my budget is tight this month") is None
    assert help_route("delete my data") is None  # a command word, not a question


# evals/ask_router/help.jsonl: 96 how-to questions and near misses, 32 a language, written
# by an agent that never saw the phrases. Scored once before the phrases were widened on it
# (1 question sent to a help route it shouldn't take, 20 of 48 how-to questions caught),
# so it is no longer held out. The other sets' 14 how-to questions were seen while the
# phrases were written.
HELP_SETS = (*SET_NAMES, "help")
# Lowered on purpose (bug 152): 41 of 48 how-to questions got their answer with the phrases
# that ruled questions out, 24 of 48 with the leftover-word rule, in exchange for no wrong
# help answer. A miss goes to the agent, which reads the same help page. A floor just under
# 24, so the savings don't fade unnoticed.
MIN_HOW_TO_CAUGHT = 23


def test_no_question_gets_a_help_route_it_should_not() -> None:
    """A wrong help answer is the costly mistake: the bar is none, in every set."""
    asked = [row for name in HELP_SETS for row in load_set(name)]
    wrong: list[str] = []
    for row in asked:
        route = route_question(row.question, row.has_earlier_turns, ()).route
        if route in HELP_ROUTES and route != row.expected:
            wrong.append(row.question_id)
    assert wrong == []


def test_many_how_to_questions_in_the_help_set_get_their_answer() -> None:
    how_to = [row for row in load_set("help") if row.expected in HELP_ROUTES]
    caught = [
        row for row in how_to if route_question(row.question, False, ()).route == row.expected
    ]
    assert len(caught) >= MIN_HOW_TO_CAUGHT
