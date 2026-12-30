# Holdings answers and question recipes, by code (D155)

Two pieces of the "less AI" plan (docs/spikes/question-blocks.md):

- **Holdings answers.** A holdings question code reads whole ("berapa emasku sekarang?",
  "What is my net worth?") is answered from the holdings lookup with no model. Before, a
  model wrote the sentence from rows code had looked up.
- **Question recipes.** An entries question code is sure of ("berapa kopi?", "kapan
  terakhir beli bensin?") is read into four read-only blocks, run as one entries search,
  and answered with no model, with a line saying how it counted. Off until
  `AVA_QUESTION_RECIPES_ON` is set; while off, the model answers as before.

## What the person sees

> Kekayaan bersih per 29 Desember 2026: Rp43.800.000. Ini aset (Rp47.800.000) dikurangi
> utang (Rp4.000.000).
> - Emas Antam (10 gram): Rp25.000.000, harga 29 Desember 2026
> - Pinjaman KTA: Rp4.000.000 (utang)
> - …

The answer works like a D125 plain answer:
- **The first words say how the question was read** and for which day.
- **Every holding counted is listed and cited,** with its price's day and its marks ("belum
  ada harga", "perkiraan").
- **A total says what it leaves out:** what is owed, or a holding with no price yet
  ("Belum dihitung karena belum ada harganya: 1.").

## The flow: "berapa kekayaan bersihku?"

```mermaid
flowchart LR
    A[Question] --> B[Router picks a path]
    B --> C[Holdings reader knows every word?]
    C -->|yes| D[Code writes the answer]
    C -->|no| E[Rows or agent, as before]
```

1. `ava/ask/router.py: route_question` reads the question first. Net worth now has its
   own route (`net_worth`), so the rows answer it as they do one holding's worth. Net
   worth with a holding or a business named in it still goes to the agent.
2. `ava/ask/routes.py: answer_by_code` tries code's own answers in order: a plan line, a
   fixed line, a plain money answer, then the holdings answer. The holdings answer is
   tried for the agent's route and the holdings routes, first questions only.
3. `ava/ask/holdings_reader.py: read_holdings` reads the question with D125's tokenizer
   (`plain_tokens.py: tokens_of`) and its own words (`holdings_words.py`). One unknown word
   and it returns None. The shapes are value, list, owned, owed, net worth and biggest.
4. `ava/ask/holdings_answer.py: answer_holdings` looks the holdings up with the tool's own
   call (`tools.py: look_up_holdings`). It goes on only when the status is ok and the
   language is Indonesian or English.
5. `ava/ask/holdings_replies.py: write_holdings` writes the answer from the lines in
   `holdings_lines.py`. It returns None when no holding of the person's matches the word
   ("stocks" against their "Saham"): the model can tell, code can't.
6. The answer is noted like the tool's result (`holdings.py: note_holdings`). Its route is
   `plain_holdings`. Its figures and citations are checked like a plain answer's
   (`vocabulary.py: CODE_FIGURE_ROUTES`), no judge runs, and "Yosan at work" counts it as
   code's answer (`activity/ai_groups.py`, D150).

## Question recipes

```mermaid
flowchart LR
    Q[Question] --> R[Read into readings]
    R --> C[Check each reading]
    C --> S[Run, pick one]
    S --> A[Answer, or the AI]
```

1. `ask/routes.py: _entries_by_code` tries recipes after D125's plain answer, only when the
   router sent the question to the agent, and only with the switch on
   (`ava/settings.py: AvaSettings.question_recipes_on`). Where the money went is the one
   recipe asked before D125 (`recipes/answer.py: answer_where_went`), since D125 answers its
   own "where did my money go" by category.
2. `recipes/reading.py: read_recipes` cuts the question into words with roles
   (`plain_tokens.py: pieces_of`). The roles come from word files in
   `recipes/words/id/` and `en/`: what is asked (berapa, terakhir, kapan, berapa kali), the
   period, the side (spending, income), the joiners (dan, sama, sm), and the words that
   change the meaning (selain, kecuali, belum, lebih dari, rata-rata). Words code doesn't
   know are names (`reading_names.py: names_of`). It keeps up to three readings, such as
   "makan siang" as Makan's entries with "siang" or as one name.
   Words with two meanings (habis, abis, keluar, masuk: "kopi habis" is the coffee running
   out) are in `maybe_spending.txt` and `maybe_income.txt`, and count only beside an asking
   word such as "berapa" or "total". Alone they decide nothing.
3. `recipes/checks.py: checked` tests each reading against the words: every word used, the
   asking, the period and the count each said. A changer word, a holdings word, a
   business word in a personal chat, or an unread word means no reading at all.
4. `recipes/answer.py: choose` runs the readings. A name none of the person's entries hold
   drops a reading. So does a name that also starts a longer word of an entry the count left
   out ("tol" and a "Tolak Angin", "grab" and a "GrabFood": `_leaves_out_longer_words`).
   Readings that find different entries go to the AI: code doesn't guess.
5. `recipes/replies.py: write_recipe_answer` writes the answer: the period first, the
   figures, then the line saying how it counted. The route is `recipe_question`
   (migration 0089), grounded like a model answer.

The blocks (`blocks.py`):
- `Entries(period, side)`: the owner's entries;
- `Only("name" | "category", values)`: keeps some of them;
- `Total()`: the totals;
- `Top(count, "biggest" | "newest")`: the first few. The biggest are ranked within each
  currency, never across them: over rupiah and yen it lists each currency's own biggest
  `count`, one currency after the other, and says "tiap mata uang sendiri" (bug 212;
  `entries/biggest_by_currency.py: find_biggest_in_each_currency`).

`check` refuses a wrong recipe in words before anything runs: no entries first, a filter
twice, too many steps or names.

`run.py: run_recipe` turns a recipe into one `EntryQuery` and one `find_entries` call, on a
connection scoped to the owner. Several names match as any of them, each as whole words (`EntryQuery.names`): "tol" finds
"Tol Cipularang", never "Tolak Angin". The Indonesian endings -nya, -ku, -mu and a doubled
"2" leave a word the same ("Kopinya", "Kopi2"), from one list,
`ava/ask/plain_tokens.py: NAME_ENDINGS`.
`counted.py: counted_line` writes "Dihitung dari pengeluaran 1–29 Desember 2026, nama
berisi "grab" atau "gojek": 3 catatan.", or "Tidak ada catatan yang cocok: …" when nothing
is found.

**When a question names no period,** it means this month, the person's own month in their
zone. Yosan never asks which period. The one exception is "kapan terakhir …" ("when did I
last …"), which looks at every date. Both are written once, in
`recipes/unnamed_periods.py`: `PERIOD_WHEN_NONE_NAMED` and `EVERY_DATE_KINDS`. The answer
names the period it used ("Bulan ini (1–29 Desember 2026), …") and offers every date
('Kirim "semua" untuk semua tanggal.'). The reply "semua" asks the question before it again
over every date (`recipes/answer.py`, words in `words/*/all.txt`). If nothing matches this
month but something earlier does, it says so ("Sebelumnya ada 1 catatan, yang terakhir
…") rather than give 0.

**Follow-ups** (`recipes/follow_ups.py`). After an answer, a question code can't read alone
may change one part of the last one: the period ("kalo bulan lalu?"), the name or category
("kalo bensin?"), the side, what is asked ("yg paling besar?", "terakhir kapan?") or how
many ("kalo 5?"). Nothing is stored. `recipes/answer.py: readings_of` reads the remembered
previous question again, as code read it then (with the turns before it), so a chain of
follow-ups works and a question code didn't read leaves its follow-up to the AI. Every word
of the follow-up must change a part, after an opener (`words/*/follow_up_openers.txt`). A
bare name ("bensin?") needs an opener, and a new side after a name ("kalo pemasukan?" after
coffee) is unclear, so both go to the AI. After earlier turns, a question naming no
subject ("yg terakhir kapan?") is never read alone, since it leans on the last turn's name.

**The second look** (`recipes/second_look.py`, `recipes/spelling.py`). When the first
reading leaves nothing to answer, `recipes/answer.py: _chosen_by_looking` looks once more,
seeing more than the first time. Small talk that carries nothing ("eh min mau nanya dong",
"btw", from `words/*/small_talk.txt`) is left out. A word the reader doesn't know is kept
if it is in the person's own entry names or categories, and one of those with -nya, -ku or
-mu on it is read as that word ("kopinya" as "kopi", `_own_without_ending`). Any other
unknown word must be one
slip (a letter wrong, missing, extra, or two swapped) from exactly one word the reader or
the person's entries know: "kpoi" is read as "kopi", and the answer ends "Dibaca: kopi
(kamu tulis: kpoi)." Two different words to choose from, a word of three letters or fewer,
or a slip near a word that changes the meaning ("tnapa" near "tanpa") means code isn't
sure, and the AI answers. A second look that finds no entries goes to the AI, never Rp0.
A question with no word the reader doesn't know (`recipes/second_look.py: may_look_again`)
gets no second look, and costs no query; a step is recorded only for a search code runs,
the second look's as attempt 2.
Its answers keep the route `recipe_second_look` (migration 0090), so the routes alone count
how each question ended: `recipe_question` (first look), `recipe_second_look`, or `agent`.
"Yosan at work" counts both recipe routes as code's (`activity/ai_groups.py`).

**Comparing two periods** (`recipes/reading_compare.py`, `recipes/compared.py`). "Bensin
bulan ini vs bulan lalu" is the same total for two periods: two period words or months of
the same unit, apart, with a comparing word (`words/*/compare.txt`: "vs", "dibanding",
"than") or "sama"/"and" between them. A running month is compared with the same days of
the other (to the 15th of December against 1 to 15 November), and so are a running week
(Monday and Tuesday against last Monday and Tuesday) and year (to 1 March against the same
dates last year; 29 February is the 28th in a year without it); the answer says "hari yang
sama". Days are compared whole. It gives both totals and the difference in words ("Rp43.000 lebih banyak"),
per currency. A currency only one period holds gets no difference: nothing noted is not
Rp0, so `recipes/compared.py: write_comparison` says there is nothing to compare it with
yet, and with nothing in either period says only that, never "sama". When the same-days
cut leaves one period empty it names those dates ("Pada 1–14 November 2026 belum ada yang
dicatat, jadi belum ada pembanding untuk tanggal yang sama"), since the rest of that month
may hold entries. The difference is
code's own arithmetic on the two totals, so `recipes/answer.py: _note_second` notes it as a figure the tie check accepts, as D122's
left-over is. Anything else asked (the biggest, how many times), no subject ("bulan ini vs
bulan lalu"), a changer, two units or overlapping periods: the AI answers.

People compare in more ways than that, so `recipes/compare_pieces.py: comparison_pieces`
first reads the words around the comparing word, each by its role and only in its one place.
A yes/no tail ("naik ga", "or not", `compare_tail.txt`) is left out at the end or right after
the comparing word. "Dari" or "from" after it joins it (`compare_from.txt`). "Lebih dari" or
"more than" compares only right before a period (`compare_link.txt`); before an amount it is
still a changer. "Antara"/"between" before a period is left out only beside a comparing word
(`compare_between.txt`). "Lebih boros", "lebih hemat" or "spend more"
(`compare_spending.txt`) compare and mean spending: with no subject, all spending is
compared, and beside an income word the reader refuses the two. Plain "boros" is not one of
them: "boros bulan lalu" asks about one month. A comparison of two subjects ("kopi sm bensin
bulan ini dibanding bulan lalu") goes to the AI: one joined total compares neither. Then `recipes/reading_compare.py: _split`
also takes the period compared with first ("dibanding bulan lalu, kopi bulan ini"), or said
alone after the comparing word ("kopi naik dari bulan lalu"): the other is this one, and only
a period before this one implies it. A rise word (`words/*/compare_rise.txt`: "naik",
"banyakan", "go up", "higher") beside this period alone, with no word naming a base
(`compare_pieces.py: is_only_rising`), compares it with the one before ("kopi bulan ini
naik ga", "did coffee go up this month"); "naik bulan lalu" asks about last month itself,
so the AI answers. "Naik" and "turun" (`words/*/compare_rise_verb.txt`) are also verbs of
their own, so they compare only after their subject or at the end, never right before a
name: "tiket naik bus" is a bus ticket. Comparatives stand anywhere ("lebih banyak kopi bulan
ini dibanding bulan lalu"). Fillers alone between the two periods join them in a question that
compares ("banyakan minggu ini apa minggu lalu"), and "gede mana" or "banyak mana" compare
like "vs". Anywhere else those words stay changers, and the AI answers.

**Where the money went** (`recipes/reading_where.py`, `recipes/where_went.py`). "Kenapa aku
boros?", "habis ke mana?" and "lebih boros ga?" are read by word roles: a where-went phrase
(`words/*/where_went.txt`), "where" (`where_at.txt`) with a money word and one that it
went (`gone.txt`: "where is my money going"), or a word that spending rose
(`spent_more.txt`, `compare_spending.txt`; "naik" beside "kenapa" or a spending word;
"gede banget" from `spent_high.txt` beside a spending or money word; "cepet" from
`fast.txt` beside money running out), with "kenapa" (`why.txt`), "di mana" or a yes/no
tail around it. "Padahal baru tanggal 12" (`day_said.txt`) may name today's day; another
day goes to the AI. Any other word must say nothing more (a filler,
"uang", "pengeluaran", "bulan ini"); a name, a category, another period or a changer goes to
the AI. "Bulan lalu" may stand only as the base of a word that compares spending ("lebih boros
dari bulan lalu", "spending more than last month"), or of a comparing word in a question
that says spending rose or asks why ("am i overspending compared to last month"), the base
the answer uses anyway.
D125's "where did my money go" (`words/en/where_went_d125.txt`) is read here too, with
recipes on; with them off, or for another period, D125 answers it by category. `recipes/where_went.py: find_where_went` then compares this month up to today with
the same days last month, and `_shown` picks, per currency, the categories that rose most,
each with its two biggest entries in that currency. The answer gives the figures and ends
"Ini menunjukkan ke mana uangnya, bukan kenapa."; it never says why, and never says "boros".
With nothing noted on those days last month it shows the biggest categories and says there
is nothing to compare with for those dates ("untuk tanggal yang sama"). Nothing spent this month: the AI answers. `recipes/answer.py:
_where_went_answer` notes every figure, and the differences it states, for the tie check.

**Shares and averages** (`recipes/reading_ratio.py`, `recipes/ratios.py`). "Berapa persen
transport bulan ini" divides one total (a name or a category) by the side's whole total
over the same period; "rata2 pengeluaran per hari bulan ini" divides a total by the
period's days, weeks or whole months. Both need a period the person named, and an average
needs two or more of its unit (months only once wholly passed). The answer says what is
divided by what ("Rp30.000 ÷ Rp100.000 = 30,0%", "Rp2.279.000 ÷ 30 hari = rata-rata
Rp75.967 per hari"), each currency apart. A share is in tenths of a percent and never reads
0% or 100% short of the truth ("<0,1%", ">99,9%"). The average is code's own arithmetic, so
`recipes/answer.py: answer_by_recipe` notes it as a figure the tie check accepts.

**The last seven days** ("seminggu terakhir", "7 hari terakhir", "in the last week", "the past
week") aren't read: no period says that yet, so the AI answers. "Minggu lalu" and "last
week" are the calendar week, Monday to Sunday.

**A follow-up that names no period** ("teh?" after "kopi bulan lalu?") isn't read: its
period is the earlier turn's, which the AI sees and code doesn't.

**Measured on dev** (`tests/ava/ask/test_recipe_reading_dev.py`, the router's dev
questions on made-up entries in `evals/question_recipes/`): 42 right, 0 wrong, 35 left to
the AI, 33 for D125's plain answer, 85 not entries questions. The trial's bar is scored on
sealed sets, not here. A generated grid of about 8,000 everyday questions
(`tests/ava/ask/test_recipe_reading_grid.py`) checks the totals read right in both
languages, and that a word that changes the meaning, or a two-meaning word alone, is never
read.

## Where to change things

- **Teach the holdings reader a word:** `ava/ask/holdings_words.py`. Leave out a word with
  a second meaning (it sends the question on). Then add a case to
  `tests/ava/ask/test_holdings_reader.py`.
- **Change a holdings answer's sentence:** `ava/ask/holdings_lines.py`, both languages.
- **Change the period used when none is named:** `PERIOD_WHEN_NONE_NAMED` and
  `EVERY_DATE_KINDS` in `ava/ask/recipes/unnamed_periods.py`, and nowhere else.
- **Teach the recipe reader a word:** the file for its role in
  `ava/ask/recipes/words/id/` (Indonesian first), then `en/`. A word that changes the
  meaning goes in `changer.txt`, so the question goes to the AI. A word that means money
  only when something asks ("habis") goes in `maybe_spending.txt` or `maybe_income.txt`. A name's other spellings
  ("kopi", "coffee") go on one line of `names.txt`. Then add a case to
  `tests/ava/ask/test_recipe_reading.py`.
- **Change how a count is said** ("1 entry", "1 time"): `ava/ask/how_many.py`, shared
  with D125's plain answers. **Add a rolling span** ("sebulan terakhir"):
  `ava/ask/rolling_periods.py`, which both readers send to the AI.
- **Teach a way to ask where the money went** ("duitku kemana"): `words/*/where_went.txt`;
  a word that spending rose: `spent_more.txt`. Their words live in
  `recipes/where_went_lines.py`.
- **Teach small talk the second look leaves out** ("numpang tanya"):
  `words/*/small_talk.txt`. Never a word that changes the meaning; a test checks it.
- **Teach a share or average word** ("persentase", "rerata", "per pekan"):
  `words/*/share.txt`, `average.txt`, `per_day.txt`, `per_week.txt`, `per_month.txt`.
- **Teach a comparing word** ("dibandingin", "versus"): `words/*/compare.txt`; one that
  also means spending ("lebih boros"): `compare_spending.txt`; a yes/no tail ("ga sih"):
  `compare_tail.txt`. Each word in one file only: the loader refuses a second meaning.
- **Teach a follow-up opener** ("kalau", "and what about"): `words/*/follow_up_openers.txt`.
- **Turn the recipes on or off:** `AVA_QUESTION_RECIPES_ON` (off when unset).
- **Add a block:** a dataclass and its rule in `ava/ask/recipes/blocks.py`, then its part
  of the query in `run.py` and its words in `counted.py`.
