"""Messages the parser found a number in that are asked, not entries (D156, fix 6): a money
choice ("punya 20jt enaknya diapain", "mending beli emas 10jt atau saham"), a task about
something other than money ("bikinin 3 pantun lucu"), how to split money ("gaji 8jt
idealnya dibagi gimana"), a money choice beside an amount ("duit 5jt bagusnya ditaro mana",
which Ask leaves to the model), or the saving tips with an amount
("gimana biar hemat 500rb"). The draft route asks this before drafting (entries/drafts.py),
so every chat sends them to Ask instead of offering "Rp3 or Rp3.000?".

Losing an entry is the worst mistake here, so each reading is strict: "beli saham ANTM 20jt"
names a thing and an amount but asks nothing, and stays an entry; "bikin kue 3 loyang 150rb"
holds an amount, which no task beside it outweighs. The router's older advice phrases are not
asked: they take "mending makan di rumah, beli sayur 40rb".
"""

from ava.ask.money_choice import ChoiceRole, is_money_choice, roles_in
from ava.ask.off_topic import asks_a_task_off_topic
from ava.ask.role_words import BLANK
from ava.ask.saving_tips import asks_for_saving_tips_beside_an_amount
from ava.parsing.amount import without_amounts


def asks_instead_of_entry(text: str) -> bool:
    """Whether `text`, which holds a number, asks a money choice, a task off topic or the
    tips instead of noting an entry."""
    roles = roles_in(text)
    if is_money_choice(text) or "splitting" in roles:
        return True  # splitting is a budget, the model's to answer, but no entry
    if _weighs_a_choice_beside_an_amount(text, roles):
        return True
    return asks_a_task_off_topic(text) or asks_for_saving_tips_beside_an_amount(text)


def _weighs_a_choice_beside_an_amount(text: str, roles: set[ChoiceRole]) -> bool:
    """ "duit 5jt bagusnya ditaro mana": a money choice once its amount is out, which Ask
    leaves to the model (the amount is a fact, D156) but is no entry. An advising and a
    choosing word, and no act: "beli saham bbca 1jt sekarang" buys, and stays an entry."""
    if not {"advising", "choosing"} <= roles or "acts" in roles:
        return False
    return is_money_choice(without_amounts(text, BLANK))
