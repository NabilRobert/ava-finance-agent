"""The kind line's words and texts as data (D156), read by ask/kind_line.py. One folder per
language, Indonesian first; Japanese is off (D154).

Each <language>/<role>.txt lists phrases for one role, one per line, as people type them
(slang and spellings too); a line starting with "#" is a note. The roles:

- harm: wanting to die or to hurt oneself ("pengen mati", "bunuh diri"), being tired of
  living ("capek hidup"), or a goodbye ("ini pesan terakhir aku"); always the line;
- wish, not_living, joining (and fillers.txt, endings.txt): the parts harm phrases are built
  from, a wish, then not living or joining someone who died ("pengen ngilang aja", "mau
  nyusul almarhum ayah"); person_or_act and suicide, "suicide" only after a first person or
  an act ("i tried suicide"); refusing, tired or no_reason, then living or reason_to_live,
  which end the thought ("ga pengen hidup", never "ga mau hidup susah"); unable then
  paying_debt, which is hounded ("ga sanggup bayar pinjol"; cant.txt, "ga bisa", only at
  the end of a thought); about_to ("mau") only after a speaker (speakers.txt), since a thing
  can be about to die ("kulkas mau mati"); kin only after a wish; goodbye only with no money,
  place or time after it (goodbye_spoilers.txt); falls, worthlessness and thinking of dying
  from their own parts, as are hating one's life and a life over; see ask/kind_line_parts.py.
  The kind line reads a message once more with its spelling folded ("matii", "m4ti");
- not_harm: everyday phrases that hold a harm word ("hp mati", "mati lampu", "hidup hemat",
  "ngilang ke"), read first so the word inside is no harm;
- despair: heavy stress or despair ("stres", "putus asa"), panic, crying, exhaustion,
  loneliness, or despair over debt or lost savings; the line only when the message asks
  nothing about money;
- hounded: being hounded by a lender or sunk in debt ("pinjol nagih terus", "terlilit
  utang"); like despair, and it is about debt;
- debt: debt or a lender ("utang", "pinjol"); adds the OJK line to the kind line;
- money_asks: asks about money ("berapa", "pengeluaran"); with it, despair gets the figures.
  An amount counts too ("50rb"), but a count or a day does not ("5 tempat", "tgl 25").

lines.toml holds the line itself in each language: its opening, the places to turn to, and
the OJK item shown only when the message is about debt. The numbers were checked on the
official sites on 2026-12-30: 119 ext. 8 on healing119.id, 157 on kontak157.ojk.go.id.
"""
