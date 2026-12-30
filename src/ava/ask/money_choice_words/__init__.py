"""The money-choice reader's words as data (D156): one folder per language, Indonesian first,
read by ask/money_choice.py. Japanese is off (D154): its questions keep the router's own
advice phrases (ask/router_phrases.py).

Each <language>/<role>.txt lists phrases for one role, one per line, as people type them in a
chat (slang and typos too); a line starting with "#" is a note. The roles:

- things: what one invests in or borrows ("saham", "pinjol"); codes.txt, for every
  language, holds stock codes ("bbca"), read as things;
- invest: investing itself ("investasi"), a thing to choose on its own;
- acts: buying, selling, holding or borrowing ("beli", "jual"); they choose only with a thing;
- places: putting money somewhere ("ditaruh"); they choose only with money;
- money: money and its units ("uang", "juta");
- advising: asks what one should do, which is best or safe, or what a price will do
  ("harus", "rekomendasi", "bakal naik");
- choosing: asks which, what or where ("mana", "atau");
- timing: now ("sekarang"); it asks only beside an act, investing or a place;
- safety: whether it is safe ("aman"); only beside an act, investing or a place too;
- second_meaning: asking words with a second meaning ("bisa", "bagus", "untung ga", "akan");
  only beside an act, investing or a place too;
- facts: asks what was or is ("berapa", "terakhir", "punya", "udah"). Any digit counts as
  one too. A fact beside an asking word leaves the question to the model;
- what_to_do: asks what to do with money ("diapain", "buat apa"); beside an advising or
  choosing word and money or an amount it asks a choice, a number or a fact beside it too
  ("punya 20jt enaknya diapain");
- splitting: asks how to split money ("gaji 8jt idealnya dibagi gimana"); no money choice,
  a budget the model answers, but no entry either (entries/instead_of_entry.py);
- changes: a change in what is held ("naik", "rugi", "went down"): a fact too, except beside
  an advising word, which asks what to do about it ("kenapa sahamku turun, jual aja?").

A phrase sits in one role only: loading fails otherwise. Words are made up or general
knowledge, never taken from anyone's messages.
"""
