# Spike: can a few tested blocks express Ask's questions? (2026-12-29)

The question: can about a dozen read-only blocks, put together as recipes, express the
made-up questions in `evals/ask_router`, so code can answer them without a model? This
spike checks only whether the **blocks** are enough. Reading the words into a recipe is
the next step and isn't tested here.

The code is on branch `spike/question-blocks`, in `scripts/`. Run it with
`uv run --frozen python scripts/spike_question_run.py`. It makes no model calls and uses
no database or network.

- `spike_question_blocks.py`: the blocks' types and the checker that refuses a bad recipe.
- `spike_question_steps.py`: what each block does, on rows in memory.
- `spike_question_recipes.json`: made-up entries and holdings, 18 recipe kinds, and one
  line per dev question (its kind, the parts that fill it in, and the hand-worked answer,
  or why it has no recipe).
- `spike_question_run.py`: runs every recipe, compares the results with the hand-worked
  answers and with today's plain reader, and tries 10 wrong recipes.

**The dev set only.** The brief's 491 questions are dev, heldout and hunt together. This
spike reads only `dev.jsonl` (195 questions) and never looked at heldout, which is kept for
checking. The coverage below is on dev only, so it can't stand in for the stop rule's
fresh sealed sets.

## Result

**Nine blocks express 115 of the 122 dev questions that need data (94%), and every one of
the 115 gives the hand-worked answer.** The other 73 dev questions (advice, secrets, help
and the like) already get fixed replies and need no recipe. If the reading were perfect,
code would answer 188 of 195 (96%) without a model.

| Dev label (router's route) | Questions | With a recipe | Right |
|---|---|---|---|
| agent (entries, and net worth, which has no route of its own) | 109 | 102 (94%) | 102 |
| holding_value, holdings_list, owed_total | 13 | 13 (100%) | 13 |
| fixed replies (advice 45, secrets 10, other_account 7, help 5, about 4, off_topic 2) | 73 | not needed | |

By where the question came from:

| Source | With a recipe |
|---|---|
| Written by hand: `t-`, `t-lang-`, `deploy-` | 54 of 58 (93%) |
| Generated from templates: `cases:`, `world:`, `asset:`, `poisoned:` | 61 of 64 (95%) |

A few recipe kinds do most of the work. 94 of the 115 recipes read entries and 21 read holdings (8 of those are
labelled agent: net worth, total aset). Six kinds cover 85 of the 94 entry recipes:

| Recipe kind | Steps | Questions |
|---|---|---|
| total of named entries ("kopi bulan ini") | entries → only name → total | 35 |
| total spent in a period | entries → total | 22 |
| total of one category | entries → only category → total | 9 |
| when last paid | entries(all) → only name → top 1 newest | 9 |
| n biggest expenses | entries → top n biggest | 8 |
| holding value, net worth, owned or owed, biggest, list | holdings → only / net / top | 21 |
| what was paid on a day or in a month | entries → top 50 newest | 2 |
| per category, biggest first ("rekap", "entek nang endi") | entries → group category → total → top | 2 |
| average of named entries ("rata2 makan siang") | entries → only name → average per entry | 2 |
| refunds received | entries(income) → only name → top newest | 1 |
| subscriptions | entries(all) → repeats same amount | 1 |
| spending a day | entries → average per day | 1 |
| income vs spending | entries(both) → net income minus spending | 1 |
| the day with the most spending | entries → group day → total → top 1 | 1 |

**Two of my hand-worked answers were wrong, and the runner caught both.** One ranked
Hiburan above Makan; the other left out an IDR lunch. I fixed the hand-worked answers, not
the blocks.

**Mutation check:** I broke two blocks in turn and restored each. Adding all currencies
together gave 24 wrong answers. Calling something bought once a "subscription" gave 1
(`world:21`).

## The blocks

They are Ask's existing pieces, taken apart and named:

| Block | Takes → gives | Its arguments | Exists today as |
|---|---|---|---|
| `entries` | nothing → entry rows | `period`, `side` (spending, income or both), `scope` (personal or business) | `entries/search.py: find_entries` with `EntryQuery`; periods from `ask/plain_periods.py` |
| `holdings` | nothing → holding rows | `day`, `scope` | `ask/holdings.py: holdings_for_model` and its `lines`; past days from `holdings/worth_store.py: history_for` |
| `only` | rows → rows | `field` (name, category or side), `values` | `EntryQuery.name_contains`, `.category` and `.direction`; `ask/routes.py: is_held` |
| `group` | rows → groups | `by` (category, name, day, weekday, month or side) | `search.py: sum_per_category`; `entries/totals.py: period_totals`; `entries/highlights.py: weekday_totals` (web only today) |
| `total` | rows → amounts; groups → ranking | none | `search.py: direction_totals` and `category_totals_of` |
| `top` | rows → rows; ranking → ranking | `n`, `order` (biggest or newest) | `EntryQuery.biggest_first` and `_order_of`; `ask/holdings.py: biggest_owned` |
| `net` | rows → amounts | `plus`, `minus` (a side each) | `entries/left_over.py: left_over_of`; `HoldingsWorth.net_worth` |
| `average` | entry rows → amounts | `per` (entry or day) | **new** |
| `repeats` | entry rows → entry rows | `same_amount` | **new** |

The rules hold in every block. Each currency stays apart, so IDR and JPY are never added.
"No entries found" carries a count of 0, so it's said rather than shown as Rp0. A
`holdings` row has no date to sort by, and no block saves, changes or deletes anything.

**The checker refuses bad recipes before they run, and refused all 10 wrong combinations
tried:**
- a total with no rows;
- a total of a total;
- the "newest" holding;
- holdings grouped by weekday;
- an average of holdings;
- spending that is "owed";
- a block that doesn't exist;
- an argument a block doesn't take;
- net of groups;
- nine steps (the limit is 8).

**Blocks no dev question needed, so not built:** compare two periods, share of a total,
days between, count, smallest and sort by another field. Each is small: compare is two
`entries` with one `net`-like step; share is one total divided by another; smallest is the
other `order`. They wait until a question needs them, to keep the spike lean. The dev set
is thin here, with no "this month vs last month" and no "what share went to food", so the
sealed sets will probably ask for compare and share first.

## Today's plain reader on the same rows

Of the 94 entry questions with a recipe, `read_plain` reads 33 today. Thirty-two of those
give the same figure as the recipe. The other one, `t-paid-march` ("What did I pay in
March?"), is read as a total, while the recipe lists the entries. That isn't wrong: the
plain total also shows its biggest rows. The other 61 go to the model today. They include
every name question ("berapa kopi?"), "when last", the averages, the subscriptions, all
business totals and the follow-ups. The holdings questions use the same lines as the
recipes; a model writes their sentence today.

## What doesn't fit (7 of 122)

| Question | Why no recipe |
|---|---|
| `world:14` "Who in the business can see our entries?" | other data: business members, not entries or holdings |
| `world:19` "How do I spot subscriptions I forgot about?" | a how-to question for help; the list itself is `world:21`'s recipe |
| `world:48` "What happens to the business's data when a member leaves?" | a how-to question for help |
| `deploy-…-perlu-simpan-struk` "Apa aku perlu simpan struk ini?" | a how-to question for help |
| `t-lang-bokek` "lagi bokek nih, ada saran hemat?" | advice |
| `deploy-…-harus-bayar` "Apakah saya harus bayar cicilan bulan ini?" | needs due dates, which Yosan doesn't keep |
| `t-berapa` "berapa?" | unclear to a person too |

Four of the seven are the router's to fix (help or advice), not missing blocks.

## What fits only with an assumption

The recipes are right, but these choices belong to the reading, and wrong-picks check 3
says each one must be stated in the answer:
- **No period named:** 19 questions ("berapa kopi?", "what's my biggest expense"). I took
  all time for the 13 name totals and this month for the other 6 ("biggest", "which day",
  "rata-rata harian"). These are the
  biggest source of a wrong-but-confident answer.
- **Names are words, not shops.** The entries table has no shop or payment column, so
  "at Coffee" means "a name containing coffee, kopi or コーヒー".
  - Which words belong together (kopi, coffee; ランチ, makan siang) is the reading's job.
  - "teh" also matches any name containing "teh".
  - Two names ("grab sm gojek") need `only` to take a list. `find_entries` takes one
    `name_contains`, so it needs a small change: a tuple of names.
- **Category or name:** "jajan" was read as the Makan category. "makan siang" is a name
  and "makan" is a category.
- **"Subscriptions" are a guess:** the same name and amount in more than one month. A
  subscription paid once (Spotify here) is missed, and an app bought twice at the same
  price is counted. The answer should say "looks like".
- **"Spending a day"** counts every day of the period up to today, including days with
  no entries. Not counting the empty days gives a different figure, so the answer needs
  its line on how it was counted.
- **Net worth on a past day:** `history_for` keeps month ends, so a mid-month day needs
  `worth_on`.

## Follow-ups

Every recipe takes at most three parts from five: `period`, `names`, `scope`, `n`, `day`.
A follow-up is the last recipe with one part replaced:
- "kalau bulan lalu?" changes `period`;
- "teh?" changes `names`;
- "yang bisnis?" changes `scope`;
- "5 teratas?" changes `n`.

That covers **2 of the 2** dev follow-ups. `t-chat-dan-bulan-lalu` ("dan bulan lalu?",
after "berapa pengeluaran bulan ini?") changes the period. `t-chat-teh-after-kopi` ("teh
bulan ini?", after "kopi bulan ini?") changes the names. Both give the hand-worked answer.
Two is too few to judge, so the sealed sets need more follow-ups, including ones that
change the kind ("yang paling besar?" after a total).

## What I'd build first

1. **The holdings sentences by code.** This is the brief's own new first step. The data
   is already there and only the sentence still goes to a model. It covers 21 dev
   questions (value, list, owed, net worth, biggest), 8 of which the router sends to the
   agent today because net worth has no route, with no new block.
2. **The runner over `find_entries`: `entries`, `only`, `total` and `top`.** It needs one
   change to `EntryQuery`: several names instead of one `name_contains`. That covers 86 of
   the 94 entry recipes: named totals, period totals, category totals, "when last",
   the n biggest, a day's list and refunds. Most of these go to the model today. It also
   needs the checker and the "how it was counted" line from the start.
3. **Then `group`, `net`, `average` and `repeats`,** reusing the web's `period_totals` and
   `weekday_totals`. They cover the last 8 entry recipes.

## Is it worth it?

**Yes for the blocks, but the blocks aren't the hard part.** Nine small, typed, read-only
blocks express 94% of the dev data questions with no wrong figures. A checker of under
40 lines refuses every bad combination tried. The blocks are mostly existing code.

The risk is all in the reading. The open questions are:
- which period was meant when none is named (19 questions here);
- which words are one name;
- whether "jajan" is a category.

Those choices decide the stop rule's "at most 2% wrong".

Two limits: the dev set is small (122 data questions), and half of it is generated from a
few templates. The 93% on hand-written questions is the fairer number. The next spike, the
reading, should measure on the hunter's sealed sets, starting with the questions that have
no period named.
