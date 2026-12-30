"""Messages the parser found a number in that are asked, not entries (D156, fix 6): a money
choice ("punya 20jt enaknya diapain", "mending beli emas 10jt atau saham"), a task about
something other than money ("bikinin 3 pantun lucu"), or the saving tips with an amount
("gimana biar hemat 500rb"). The draft route asks this before drafting (entries/drafts.py),
so every chat sends them to Ask instead of offering "Rp3 or Rp3.000?".

Losing an entry is the worst mistake here, so each reading is strict: "beli saham ANTM 20jt"
names a thing and an amount but asks nothing, and stays an entry; "bikin kue 3 loyang 150rb"
holds an amount, which no task beside it outweighs. The router's older advice phrases are not
asked: they take "mending makan di rumah, beli sayur 40rb".
"""

from ava.ask.money_choice import is_money_choice
from ava.ask.off_topic import asks_a_task_off_topic
from ava.ask.saving_tips import asks_for_saving_tips_beside_an_amount


def asks_instead_of_entry(text: str) -> bool:
    """Whether `text`, which holds a number, asks a money choice, a task off topic or the
    tips instead of noting an entry."""
    if is_money_choice(text):
        return True
    return asks_a_task_off_topic(text) or asks_for_saving_tips_beside_an_amount(text)
