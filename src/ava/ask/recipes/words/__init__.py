"""The recipe reader's words as data (D155): one folder per language, Indonesian first, read by
ask/recipes/reading_words.py on top of D125's tables (ask/plain_words.py).

Each <language>/<role>.txt lists phrases for one role, one per line, as people type them in a
chat ("kpn terakhir", "brp kali"); a line starting with "#" is a note. The roles:

- asks_last: the last time ("terakhir"), read as the newest entry, over every date;
- asks_when: asks a date ("kapan"); only with asks_last, else not sure;
- asks_count: how many times ("berapa kali");
- every_date: no period at all ("selama ini");
- joiner: between two names, "any of them" ("grab sm gojek");
- changer: a word that changes what is asked and that no block can do yet ("selain", "belum",
  "lebih dari", "rata-rata", "kenapa"). One of these and the question goes to the AI;
- elsewhere: another topic than entries ("paket", "yosan"); the holdings words come from
  ask/holdings_words.py, not from here;
- spending, income: more words for a side ("pay for", "spent on");
- fillers: words that change nothing ("beli", "kamu", "at").

The files in reading_words.py's TWO_MEANING_FILES are the only ones that give D125 phrases
another meaning, on purpose: maybe_spending, maybe_income, and where_went_d125 ("where did my
money go" is by category in D125 and where the money went here, bug 216).

all.txt holds the replies to an answer's offer of every date ("semua", "all"): the whole
message, which then asks the last question again over every date.

names.txt is different: each line is one group of names for the same thing ("kopi, coffee"),
so a question naming one counts entries named with any.

A phrase may sit in one role only, and never in a role D125's tables already give it another
meaning: loading fails otherwise. Words are made up or general knowledge, never taken from
anyone's messages.
"""
