"""The words of a complaint about Yosan as data (D158), read by ask/complaints.py. One folder
per language, Indonesian first; Japanese is off (D154).

Each <language>/<role>.txt lists phrases for one role, one per line, as people type them; a
line starting with "#" is a note. A phrase has one role only, and loading stops on a second.

What is complained about:
- yosan: Yosan by any name people use ("yosan", "bot", "aplikasinya");
- you: Yosan spoken to ("kamu", "lu");
- part: something Yosan does ("upload", "foto"), which can fail but not go missing: a lost
  receipt may be the paper one;
- answer: what can be wrong ("jawaban", "total", "kategori");
- record: what Yosan keeps ("catatan", "data"), which can also go missing;
- me: the writer. Beside a word that may be about themselves, it is no complaint.

What is wrong with it:
- broken_alone ("error", "lemot"), cant ("gak bisa login"): a complaint with nothing named;
- "gak bisa dibuka" is unsaved.txt's: it and "gak kesimpan" go beside a record too;
- broken ("gagal"): only beside Yosan, a part or an answer, since a plan can fail too;
- down ("mati", "rusak", "lama"): only beside Yosan, since a lamp and a paper receipt can be;
- missing ("hilang"): only beside a record. "uangku hilang" is not read;
- wrong_alone ("ngaco"); wrong ("salah"): beside what can be wrong, or a word that complains
  (marks: "terus", "lagi"; why: "kok", "kenapa");
- bad_alone ("nyebelin"); bad ("jelek", "kecewa"): only beside yosan or you.

The rest: fillers change nothing; guards anywhere make it no complaint ("salahku");
spellings.txt holds one word and its other spellings a line, read as the first.
"""
