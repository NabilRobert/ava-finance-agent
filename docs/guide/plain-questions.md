# Plain money questions, answered by code (D125)

Most questions are a handful of totals: what went out this month, what came in, one
category, every category, the biggest few. Code answers those itself, from the same SQL
the agent's entries tool runs, and writes the sentence too. It does so only when it knows
**every word** of the question. One word it doesn't know, and the agent answers, as before.
No model and no judge are called, so these answers still work when the provider is down
or the month's spending cap is reached.

## What the person sees

- They ask **pengeluaran bulan ini** (or **spending this month**, or **今月の支出**).
  The answer starts by saying how it read the question: "Pengeluaran 1–27 Desember 2026:
  Rp1.250.000 dan ¥3,000, dari 42 catatan." Then come the three biggest entries, cited.
- Rupiah and yen are never added together. Each currency has its own amount.
- A month with nothing noted gets its own sentence: "Belum ada pengeluaran yang dicatat
  untuk 1–30 November 2025."
- They ask **sisa bulan ini**. Code answers "Sisa 1–27 Desember 2026: Rp4.200.000. Ini
  pemasukan yang dicatat (…) dikurangi pengeluaran yang dicatat (…), bukan saldo rekening."
- They ask **pengeluaran kopi bulan ini**. "kopi" could be a shop, an item or a category,
  so code doesn't guess. The agent answers.
- Under every Telegram answer, beside 👍 and 👎, are three buttons: **Bulan ini**,
  **Sisa** and **Per kategori**. On WhatsApp, the same three are typed words ("bulan ini",
  "sisa", "per kategori"), listed in **bantuan**. On the web, they are the chips after an
  answer.

## Before Ask: a question with a number

Every chat sends a message to the entry reader first, and asks only when it finds no
entry. A number in a plain question ("**3** pengeluaran terbesar bulan ini",
"pengeluaran desember **2025**") used to look like an amount: Yosan offered Rp3 or
Rp3.000, or drafted Rp2.025 (bug 158). Now `ava/entries/drafts.py: _entry_unless_question`
asks `ava/entries/question_check.py: is_plain_question` whenever the parser found a
number. If `read_plain` (below) reads the message, with the person's own categories, it
is no entry and goes on to Ask. So does a money choice, a task about something other than
money, or the saving tips with a number in them ("punya 20jt enaknya diapain", "bikinin 3
pantun lucu"; `ava/entries/instead_of_entry.py`, D156). A waiting bare amount still waits:
the question doesn't name it (`name_wait.py: NextMessage.is_question`).

One shape stays an entry: a category with only a bare year after it ("parkir 2000",
"makan 2025"). Ask reads that as the category in that year, but Rp2.000 is an everyday
parking fee and ¥2,025 an ordinary lunch, so the message is drafted, to be confirmed
(`question_check.py: reads_as_question`). A month, a count, a measure or a question word
beside the year makes it a question again: "tagihan desember 2025", "pengeluaran 2025",
"berapa makan 2025". "pengeluaran 2000" is a question too: a measure is no entry's name,
and a nameless amount is sent alone ("2000"), which asks for its name (D112). The answer
says how it read the message, so a misreading shows. Typed in Ask itself, "makan 2025" is
still the year's question.

## The flow: "pengeluaran bulan ini"

```mermaid
flowchart LR
    Q[Question] --> R{Every word known?}
    R -- yes --> C[Code: search, write, cite]
    R -- no --> A[Agent, as before]
```

1. **The router picks a path first.** `ava/ask/answer.py: _look_up_or_line_up` calls
   `ava/ask/router.py: route_question`. Fixed lines (advice, small talk, about Yosan) and
   holdings come first. The day's question limit is counted here, for plain questions too.
2. **Code tries to read it.** When the router says "agent", `ava/ask/plain_answer.py:
   answer_plainly` loads the person's own categories and calls `ava/ask/plain_reader.py:
   read_plain`.
3. **Every word must be known.** `ava/ask/plain_tokens.py: tokens_of` splits the question
   into phrases from the tables in `ava/ask/plain_words.py`: measures ("pengeluaran"),
   periods ("bulan ini"), month names, counts, category names in three languages, and
   fillers ("berapa", "my", "の"). The longest phrase wins. Latin words must be whole
   (with -ku, -mu or -nya allowed); Japanese matches anywhere. One unknown piece, and it
   returns None.
4. **The words must make one question.** `read_plain` sorts the words by role and picks
   the question's shape: a total, what is left, one category, every category, or the
   biggest N. It needs exactly one period (`ava/ask/plain_periods.py`). "Left" alone means
   this month. Anything else, such as two periods, two categories, or "sisa makan", is no
   answer, and the agent gets the question.
5. **The entries tool's own search runs.** `plain_answer.py: _search` calls
   `ava/entries/search.py: find_entries` for the period, the side and the category, with the
   biggest entries first. `_note` keeps the rows and totals exactly as
   `ava/ask/tools.py: find_my_entries` does. That way the citations, the entry count and
   the answer's grading work as they do for the agent.
6. **Code writes the sentence.** `ava/ask/plain_replies.py: write_answer` fills a line from
   `ava/ask/plain_lines.py` in the question's language. It writes out the period's dates
   and each currency's amount, then the entries table's marker. `TableFiller`
   (`ava/ask/answer_tables.py`) puts real rows and citations in its place.
7. **It is sent like a fixed line.** `_look_up_or_line_up` returns it as the prepared
   answer, with the `plain_question` route (`ava/metadata/vocabulary.py: Route`, kept in
   `request_routes` since migration 0077). That skips the cache, the spending cap and the
   model's queue. `_answer_in_turn` checks its citations and skips the judge
   (`UNJUDGED_ROUTES`).

## The quick questions

`ava/ask/quick_questions.py: QUICK_QUESTIONS` holds each quick question's label and the
question it asks, in three languages.

- **Telegram:** `bot/answers.py: answer_buttons` adds them under 👍 and 👎. A tap
  (`on_quick`) asks the question in the person's language, as a new answer.
- **WhatsApp:** each quick question is a `Word` (`whatsapp/words.py`), with its spellings
  in `ava/parsing/typed_words.py`. `whatsapp/answers.py: quick_question` turns the word into
  its question. Those spellings are in `NEVER_A_NAME`, so a bare amount's wait never takes
  "sisa" as the amount's name. A final "?" still reads as the word ("Bulan ini?",
  `whatsapp/words.py: _quick_question`, bug 160); no other word keeps it, as "?" alone is
  help and "simpan?" asks rather than saves.
- **Web:** the chips in `web/src/pages/AskPage.vue` take their labels and questions from
  `ask.suggestions` and `ask.quickQuestions` in `web/src/i18n/*/pages.ts`.
  `tests/repo/test_quick_questions_match_web.py` keeps the web's questions equal to the
  Python table.
- **Typed, on any chat:** a message that is only a quick word ("bulan ini", "per
  kategori?", "今月？") asks its button's question in the person's language, so it gets the
  button's reply by code (`ava/ask/quick_questions.py: asked_as_typed`, called first in
  `answer.py: _look_up_or_line_up`; the spellings and `quick_word_of` are in
  `ava/parsing/typed_words.py`; bug 161). It is one spot for Telegram's text, the web's Ask
  box and WhatsApp. WhatsApp's own words still turn the word into the question before Ask
  sees it, and they do so in a follow-up too, so they stay. Only the last remembered turn
  decides (`_stands_alone`). After a quick question, typed as the word or asked as a
  button, chip or WhatsApp word asks it (`ASKED_BY_A_BUTTON`), in any language, code
  answers: "bulan ini", then "per kategori", then "sisa?" need no model. After any other
  turn Ask leaves the word as typed, so the model reads it with that turn: after "berapa
  pengeluaran kopi?", "bulan ini?" means coffee this month. That holds after a plain
  question too: after "pengeluaran november", "per kategori" means November. A bare
  amount's wait reads the word as itself too (`is_never_a_name`), so "25rb", then "bulan
  ini?", then "kopi" still names the 25rb.

## How well it reads

The bar is at most 2% wrong among the questions code takes, and at least 60% of simple
questions taken in each language. In the first round, code got none of the sealed set's
questions wrong, but took only 60% of the simple Japanese ones. The second round added
whole families of everyday words. On a fresh sealed set it took 92% of the simple
Indonesian questions, 90% of the English ones and 94% of the Japanese ones, with none
wrong. The scores of both rounds are in D125. The no-LLM study's held-out set is used only to check
that nothing is read wrongly, never to tune.

## Where to change things

- **Teach it a word:** add it to the right table in `src/ava/ask/plain_words.py`. A
  filler must mean nothing in every sentence the other words can make ("can" fails: "how
  much can I spend"); a word that is safe only in one phrase goes in as that phrase ("can
  you tell me"). Then add an attempt to break it to `tests/ava/ask/test_plain_meaning_words.py`
  (bug 156). Add a
  word only if it can't change what is asked. A word that could ("transaksi": "berapa
  transaksi" asks how many) stays out. A word with two meanings goes in `AMBIGUOUS`.
- **Change an answer's wording:** `src/ava/ask/plain_lines.py`, in all three languages. How
  a count is said ("1 entry", "3 entries") is `src/ava/ask/how_many.py: ENTRY_FORMS`,
  shared with the recipe answers.
- **Change a quick question:** `src/ava/ask/quick_questions.py`, the spellings in
  `src/ava/parsing/typed_words.py`, and the web's copy in `web/src/i18n/*/pages.ts`.
- **Change what a period covers:** `src/ava/ask/plain_periods.py`. A rolling span ("in the
  last week", "seminggu terakhir": the last seven days, not the calendar week) isn't read: it
  goes to the agent, from one list shared with the recipes, `src/ava/ask/rolling_periods.py`.

## Traps

- "What is left" is D122's own figure: the search works it out (`entries/left_over.py:
  left_over_of`) for any search no category narrows, and the reply quotes it. Code never
  subtracts a second time. A currency with spending but no income gets a sentence saying
  so, not a figure. "Left" lists no entries, so it has nothing to cite.
- A plain answer is checked like the model's: every figure must be one the search gave
  (`ask/record.py: conclude`). Only fixed lines skip that check.
- "The biggest 2" with rupiah and yen lists each currency's own 2 biggest, one currency after
  the other, and the heading says "tiap mata uang sendiri" (bug 212): amounts in different
  currencies can't be ranked against each other, so ¥1,200 never pushes out a Rp46.000.
  `entries/biggest_by_currency.py: find_biggest_in_each_currency` does it, for the recipes too.
- A new word in `plain_words.py` can also take a message away from the entry reader, when
  the message holds a number. No entry in the parser's dev corpus (`ava/parsing/corpus/dev.jsonl`)
  may read as a plain question, even for a person whose own categories are named like the
  entry's words; `tests/ava/entries/test_draft_plain_questions.py` keeps
  entries like "beli 3 kopi 25rb" drafted.
- A typed quick word is answered in the person's saved language, not the word's: an
  Indonesian person typing "this month" gets the Indonesian reply, as their button would.
- An own category named like a quick word ("Bulan ini") makes the button's own question
  unclear (the category or the month?), so the typed word and the button both go to the
  model for that person.
- Tests that need *any* model question must not use a plain one. "What did I pay in
  March?" is plain now; such tests ask about internet or coffee instead.
