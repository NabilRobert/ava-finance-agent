"""The off-topic reader's words as data (D156 part 3): one folder per language, Indonesian
first, read by ask/off_topic.py. Japanese is off (D154): its questions keep the router's own
off-topic phrases (ask/router_phrases.py).

Each <language>/<role>.txt lists phrases for one role, one per line; a line starting with "#"
is a note. The roles:

- subjects: something other than money ("resep", "film", "obat", "homework");
- asks: asks about something or orders it ("gimana", "rekomendasi", "how");
- tasks: a task for Yosan ("bikinin", "tulisin", "write me"), which asks too;
- feelings: feelings and love ("galau", "insecure"), off topic on their own;
- gambling: gambling ("slot gacor", "judol"), off topic on their own;
- money: money and Yosan's own words ("catatan", "harga", "budget"): never off topic.

A subject needs an ask or a task beside it. A phrase sits in one role only: loading fails
otherwise. Words are general knowledge, never taken from anyone's messages.
"""
