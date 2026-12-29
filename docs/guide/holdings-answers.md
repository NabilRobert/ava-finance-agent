# Holdings answers and question recipes, by code (D155)

Two pieces of the "less AI" plan (docs/spikes/question-blocks.md):

- **Holdings answers.** A holdings question code reads whole ("berapa emasku sekarang?",
  "What is my net worth?") is answered from the holdings lookup with no model. Before, a
  model wrote the sentence from rows code had looked up.
- **Question recipes.** Four read-only blocks run as one entries search, with a line
  saying how they counted. Nothing reads a question into a recipe yet: recipes come from
  tests, and Ask doesn't use them.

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

`ava/ask/recipes/` holds four blocks (`blocks.py`):
- `Entries(period, side)`: the owner's entries;
- `Only("name" | "category", values)`: keeps some of them;
- `Total()`: the totals;
- `Top(count, "biggest" | "newest")`: the first few.

`check` refuses a wrong recipe in words before anything runs: no entries first, a filter
twice, too many steps or names.

`run.py: run_recipe` turns a recipe into one `EntryQuery` and one `find_entries` call, on a
connection scoped to the owner. Several names match as any of them (`EntryQuery.names`).
`counted.py: counted_line` writes "Dihitung dari pengeluaran 1–29 Desember 2026, nama
berisi "grab" atau "gojek": 3 catatan.", or "Tidak ada catatan yang cocok: …" when nothing
is found.

**When a question names no period,** it means this month, the person's own month in their
zone. Yosan never asks which period. The one exception is "kapan terakhir …" ("when did I
last …"), which looks at every date. Both are written once, in
`recipes/unnamed_periods.py`: `PERIOD_WHEN_NONE_NAMED` and `EVERY_DATE_KINDS`. The answer will
name the period it used and offer every date ("Kirim 'semua' untuk semuanya"). If nothing
matches this month but something earlier does, it will say so in words rather than give 0.
Both come with the reading piece.

## Where to change things

- **Teach the holdings reader a word:** `ava/ask/holdings_words.py`. Leave out a word with
  a second meaning (it sends the question on). Then add a case to
  `tests/ava/ask/test_holdings_reader.py`.
- **Change a holdings answer's sentence:** `ava/ask/holdings_lines.py`, both languages.
- **Change the period used when none is named:** `PERIOD_WHEN_NONE_NAMED` and
  `EVERY_DATE_KINDS` in `ava/ask/recipes/unnamed_periods.py`, and nowhere else.
- **Add a block:** a dataclass and its rule in `ava/ask/recipes/blocks.py`, then its part
  of the query in `run.py` and its words in `counted.py`.
