"""The plan question words as data (D147): one folder per language, read by
parsing/plan_questions.py.

Each <language>/<topic>.txt lists phrases for one PlanTopic, one per line, as people type them
in a chat ("perpanjng", "brp harga"); a line starting with "#" is a note. A line starting with
"!" is an action word ("perpanjang", "refund"): it counts only beside a plan word ("paket",
"langganan") or as the whole message, since "perpanjang stnk" is not about Yosan.
plan.txt holds the plan words and fillers.txt the words that only carry a question ("dong",
"gimana", "my"). units.txt and lengths.txt give months: "bulan = 1" is a unit after a number
("3 bulan"), "setahun = 12" a length said alone. A phrase may sit in one file only: loading fails otherwise, and
tests/ava/parsing/test_plan_questions.py says which.

Leave a phrase out when it is also a spending ("langganan netflix" is an entry), and never put a
price or a bare number in: a message with a price is an entry, always.
"""
