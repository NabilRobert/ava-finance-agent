"""The kind line's words and texts as data (D156), read by ask/kind_line.py. One folder per
language, Indonesian first; Japanese is off (D154).

Each <language>/<role>.txt lists phrases for one role, one per line, as people type them
(slang and spellings too); a line starting with "#" is a note. The roles:

- harm: wanting to die or to hurt oneself ("pengen mati", "bunuh diri"); always the line;
- not_harm: everyday phrases that hold a harm word ("hp mati", "mati lampu"), read first so
  the word inside is no harm;
- despair: heavy stress or despair ("stres", "putus asa", "capek hidup"); the line only when
  the message asks nothing about money;
- hounded: being hounded by a lender ("pinjol nagih terus", "diteror debt collector"); like
  despair, and it is about debt;
- debt: debt or a lender ("utang", "pinjol"); adds the OJK line to the kind line;
- money_asks: asks about money ("berapa", "pengeluaran"); with it, despair gets the figures.
  A number counts too.

lines.toml holds the line itself in each language: its opening, the places to turn to, and
the OJK item shown only when the message is about debt. The numbers were checked on the
official sites on 2026-12-30: 119 ext. 8 on healing119.id, 157 on kontak157.ojk.go.id.
"""
