# Less AI: categories from words (D123), help (D124), the AI share (D150), complaints (D158)

Most entries used to need a paid model call to get a category. Only 97 words were listed,
all Indonesian, so "lunch", "ランチ" and "kopi kenangan" went to the model. Now about
5,259 phrases in Indonesian, English, Japanese and brand names place most names on their
own. A name the lists can't place still goes to the model. When the person keeps the
model's guess, Yosan learns that name for them, so the same name never costs twice.

Help questions cost less too: the common how-to questions get a fixed answer with no
model, and the model's help tool reads the whole page instead of searching an index of
embeddings (see [Help without the model](#help-without-the-model-d124)).

## What the person sees

Nothing new. The draft card shows a category as before, and the person can change it as
before. It is just right more often, and it arrives without waiting for a model.

## The flow: "ランチ 1200円"

```mermaid
flowchart LR
    A[Entry's name] --> B[Taught words and own categories]
    B --> C[Starter lists]
    C --> D[Shared words, then the model]
```

1. `entries/drafts.py: _read_message` reads the message and calls
   `entries/categories.py: choose_category` with the name "ランチ".
2. `categories.py: category_without_model` tries three steps in order:
   1. `entries/taught_words.py: remembered_category`: what this owner taught. Their
      corrections come first, then the guesses they kept; in each, the whole name before
      its words.
   2. `categories.py: own_category_in`: one of the owner's own categories named inside
      the entry's name. "makanan kucing" goes in their "Kucing", not Belanja (D60).
   3. `parsing/starter_words.py: starter_category`: the starter lists. Income uses its
      salary words instead, as before.
3. The lists fold the name first (`parsing/name_matching.py: fold_name`): widths as they
   look, lower case, and hiragana as katakana. "ﾗﾝﾁ", "らんち" and "ランチ" are one word.
4. `name_matching.py: phrase_in_name` finds the listed phrases in it:
   - Latin phrases match whole words only ("kos" is not found in "kosmetik"), and may
     take a plural "s" or "es".
   - Japanese phrases match anywhere inside the name. There is no tokenizer.
   - What was bought comes before where. A line starting with "@" in a list is a place
     (a shop, a hospital, a cinema, a marketplace). `starter_category` looks for the
     other phrases first, and a place names the category only when none is found. So
     "popcorn bioskop" is Makan and "parkir rumah sakit" is Transport.
   - A phrase inside a place doesn't count: "train station udon" isn't a train, and
     "まいばすけっと" isn't a bus (`best_match`'s `outside`).
   - The longest phrase wins, then the one first in the name. When every phrase found is
     from the English files, the one ending last wins: English names the thing last
     ("airport sandwich"), Indonesian first ("sabun mobil"). Brands don't count, since a
     brand often comes first and is the thing ("chatime brown sugar").
   - The head is searched first (`head_of`): what comes before "di", "ke", "at", "to"
     or "for", or a time word ("after", "habis", "setelah"), or after a Japanese の with
     a word after it. So "taksi ke rumah sakit" is
     Transport, and "映画館のポップコーン" and "映画館までのバス" find the thing after の.
   - A dish or drink beats the groceries in it (`parsing/kind_words.py: category_by_kind`). The longest
     phrase would make "jus semangka" and "tumis kangkung" Belanja, from the fruit and
     the vegetable. So when a Belanja name also has a word from
     `category_words/dish_words.txt` outside the phrase that won (jus, es, tumis, rujak,
     sayur before; bakar, goreng, peras, balado after), it is Makan. Inside that phrase
     the word changes nothing: "minyak goreng" stays Belanja, and so do "pisang
     sesisir" and "telur 1kg".
   - And the other way: a name whose first word is a thing for food or a seasoning
     (`category_words/kitchen_words.txt`: bumbu, gelas, sendok, panci, tusuk…) is
     Belanja when the lists found Makan. Indonesian says the thing first, so "tusuk
     sate" and "gelas jus" are Belanja, while "nasi kotak" and "nasi bumbu" stay Makan.
   - A service said first (`category_words/service_words.txt`: jahit, permak, bordir,
     sablon, reparasi, sol, cuci…) makes a Belanja name Lainnya, where laundry goes:
     "jahit celana", "sol sepatu". "mesin jahit" and "benang jahit" are listed Belanja
     phrases, and "cuci motor" stays Transport, since only Belanja names move.
     "犬のおやつ" stays whole, as hiragana follows its の.
5. "ランチ" is in `category_words/ja/makan.txt`, so the draft is Makan and no model is
   asked. Lainnya has words of its own ("zakat", "haircut", "散髪"), so those names skip
   the model too.
6. Otherwise `shared_category` (D81) and then the model's guess (`_guess`) are tried, as
   before. A guess comes back as `Chosen(category, is_guess=True)`, and the draft row
   stores `is_category_guessed`.

## Learning a kept guess

When the person saves a draft without changing its category,
`entries/confirm.py: _final_category` calls `taught_words.py: learn_kept_guess` if the
draft's category was the model's guess:

- The whole name is learned at once, as `taught_by = 'guess'`.
- A single word of a longer name is learned only once a different kept name agrees, in
  the same category (`_another_name_agrees`). Keeping "avengers doomsday" teaches only
  "avengers doomsday". Keeping "avengers endgame" too also teaches "avengers".
- Lainnya and Pemasukan Lain are never learned from a guess.
- A guess never replaces a correction. A correction (`remember_category`) always replaces
  a guess.
- Only corrections count toward the shared words (`shared_words.py: _agreement`). Three
  people keeping one wrong guess would otherwise share the model's mistake.
- Deleting a person or business deletes all their taught words (`deletion/rows.py`).
- Agreement v10 says so: what Yosan learns from a name saved with its guessed category is
  kept, like taught words ([agreement v10](agreement-v10.md), D126).

## The edges

- A word that means two things is left out ("apple", a bare "gas", "sewa", "periksa",
  "gigi"), and so is one the practice set marks unclear ("pijat"). A phrase that settles
  it is listed instead ("gas elpiji", "water bill").
- A phrase may sit in one category only. Loading fails otherwise, naming both, and
  `tests/ava/parsing/test_starter_words.py` checks it.
- A name longer than 40 characters is not learned as a whole, only by its words.
- "A different kept name" means a different name, not another save. Saving, resending or
  editing one entry writes the same row again, so it never counts twice. Editing a saved
  entry teaches only through "Ingat untuk", which is a correction.
- Deleting an entry leaves what it taught, as corrections always have. Deleting the
  person or business deletes all of it.
- A rollback is safe: both new columns have a server default and the upsert's key is
  unchanged, so the version before still saves corrections and drafts
  (`tests/repo/test_migration_0075.py`). One gap: that version's correction of a word
  already learned from a guess keeps `taught_by = 'guess'`. It still files the name, but
  doesn't count toward the shared words.
- Japanese names were never learned before, because `words_of` read only a to z. They are
  now, one run of Japanese letters being one word.
- Migration 0075 gave every existing taught word `taught_by = 'correction'`. Drafts
  already waiting have `is_category_guessed = false`, so nothing is learned from them.

## Measured

| Set | Placed without the model | Wrong |
|---|---|---|
| Before, 40 names per language | id 19, en 4, ja 0 | |
| Practice set, id (115 scored) | 115 (100%) | 0 |
| Practice set, en (115 scored) | 112 (97.4%) | 0 |
| Practice set, ja (115 scored) | 115 (100%) | 0 |
| First sealed score (1,280 phrases), id / en / ja | 86.1% / 81.7% / 81.7% | 3.5% / 0% / 1.7% |
| Fresh blind set (≈115 per language), id / en / ja | 93.8% / 93.0% / 95.7% | 1.8% / 1.7% / 3.4% |
| Sealed set 2 (3,600 phrases, 115 per language), id / en / ja | 96.5% / 88.7% / 95.7% | 1.7% / 6.1% / 0% |
| Two English trap sets, before / after "the last English phrase wins" | | 25% → 8%, 27% → 10% of traps |
| Sealed set 3, en, first build (4c5e1251) | 86.1% | 2.6% (misses the bar by one name) |
| Sealed set 3, en, second build (03c38ea0); id and ja on set 2 | en 87.0%, id 96.5%, ja 95.7% | en 1.7%, id 1.7%, ja 0% |

The words were written with the practice set in view, so the sealed set, which the bug
hunter scores, is the honest number. The bar is 85% placed and at most 2% wrong per
language. The first sealed score missed it. The words were then widened from general
knowledge (everyday goods, dishes, medicines, vehicle parts, chains), places were marked,
and two more blind sets were tuned on. The last blind set was scored once before any fix;
the 3.4% Japanese wrong was 4 names, fixed afterwards (coffee beans, a park "passport",
a photo exhibition, ネイル).

### Grown to about 500 a category (D149)

Tagihan, Lainnya, Transport, Hiburan and Kesehatan had 282 to 467 phrases, against more
than 870 for Belanja and Makan. Each now has about 500 or more (493, 555, 502, 527, 571),
and Makan and Belanja grew too (925, 960). Most of it is English, which scored lowest; the
aim is 95% placed in every language with at most 2% wrong. The words were checked by a
script, not by the sealed sets:

- A word the lists already placed right (a near-copy: "monthly water bill") was left out.
- Each new phrase, on its own, lands in its own file, and no old phrase moved.
- Made-up trap names were tried, and the words that took them over were dropped or tied to
  a phrase. "emi" is also a name ("lunch with emi"), so only "emi payment" is listed.
  "retribusi" alone would beat "parkir", so only "retribusi sampah" is. Japanese matches
  inside a word, so "地代" (would catch 生地代, fabric) is out. "ballet flats" and
  "blu-ray player" went into Belanja so the shows and discs don't claim them.
- Left out as doubtful: gym, spa, massage, the vet, lottery tickets, helmets, e-wallet
  top-ups, school "les", and daycare (Lainnya in English; nursery fees are split today).

- A three-letter word takes no plural ("toy" doesn't find "toys"), so both are listed.
- English Belanja gained everyday things by kind (skin care, bathroom, storage, kitchen,
  bedding, cleaning, the home), not by one test set's misses. Some fixed names the lists
  placed wrongly: "laundry basket" (was Lainnya), "cling film" (was Hiburan, from "film").
  "lunch box" stays Makan, a boxed meal; "iron" and "wok" are left out, having other meanings.
- A word file may hold 600 lines: it is data, not code, so the 300-line limit for code
  doesn't apply (`MAX_LINES_PER_FILE` in `tests/ava/parsing/test_starter_words.py`).
- A car's yearly tax and registration are Tagihan in every language ("stnk", "car
  registration", "自動車税"); its inspection ("smog check", "車検") and its number plates are
  Transport.

A made-up English set written after the words and scored once placed 92.5% with 1.2%
wrong (160 names); tuned sets say less. The bug hunter scores the lists on fresh sealed
sets, and that score decides.

### Indonesian first (29 December)

Most people using Yosan write Indonesian, so its lists are now the largest in every
category: 1,934 phrases (1,946 after the fixes below), from 1,233 (Belanja 431, Makan 364, Hiburan 244, Transport 239,
Kesehatan 228, Lainnya 216, Tagihan 212). A test keeps each Indonesian file bigger than the
English and Japanese ones. What was added is what people type for an entry: shortenings
("bensin mtr", "mkn siang", "pulsa ortu"), street and regional food (seblak, cilok, gudeg,
pempek, kerak telor), Javanese and Sundanese words (madang, sego, liwetan), local apps,
telcos, paylater and finance companies, bills (PDAM, IPL, iuran RW, SKS), and religious
and family giving (zakat, kondangan, buwuh, fidyah).

The same script checked them as in D149: no near-copies, each phrase lands in its own file
and no old phrase moved. Some fix names that were wrong before ("kerak telor" and "tahu
gimbal" were Belanja, from "telor" and "tahu"; "cek gula" was Belanja; "sim c" was
Tagihan). Left out: words with two likely homes (mie instan, frozen food, kotak makan,
durian, kepiting, terminal, arisan outside Lainnya, a bare "ulang tahun", which took
"kue ulang tahun" from Makan) and D149's doubtful ones (massage, les, helmets, e-money).

A fresh made-up set of 160 Indonesian names, written after the words: 98.8% placed (95.0%
before), 1.9% wrong, the same three names as before ("mie instan sekardus", "bpjs ke
puskesmas", "tip ojol"). It was scored before and after removing "ulang tahun", which it
caught, so it is no longer unseen.

A second fresh set, of 143 names, found the flaw the dish rule fixes: 19 dishes and drinks
had become Belanja from an ingredient word, where the model used to get them. With the
rule, all 19 are Makan. Hiburan's places to visit now carry "@" (Bromo, Dieng,
Borobudur, Ragunan, Curug and 25 more), so "ongkos ke bromo" is Transport; "banten" is gone from
Lainnya, since the province is far more common than the offering. A third fresh set of 118
names, heavy on dishes, drinks and trips: 98.3% placed, 0.8% wrong (7 wrong before the
rule). The one left is "roti tawar", listed as Makan before this work.

## How much is answered without the AI (D150)

"Yosan at work" (Proses Yosan) shows the share of the window's questions answered without a
model, how the rest were answered, and how many entries needed the model for their category.
It follows the page's window, person and channel. Admin only, counts only: a question's text
still shows only where it did before (the admin's own, terms v3 or later).

```mermaid
flowchart LR
  A[Question stored] --> B[Group from route, cache and steps]
  B --> C[Counts for the window]
  C --> D[Card and tags]
```

1. Each question's route is stored in `request_routes` (since migration 0070).
2. `src/ava/activity/ai_groups.py: group_of` puts it in one group. The route says where it
   was headed (`ROUTE_GROUPS`, which covers every `Route`); a cached answer goes to "cache",
   and a question on a model route that never reached a `generate` step (cap, day's limit)
   to "refused". A fixed line also records a `generate` step, but no model runs for it, so
   the step only counts on a model route.
3. `src/ava/activity/ai_share.py: ai_share` counts the groups, and the drafts with a
   `categorise` step (that step is recorded only when the model was asked,
   `entries/categories.py`). `used_the_ai` is the same rule as SQL, for the "AI only" filter.
4. `GET /v1/admin/activity` returns them as `ai_share`; each listed question has `ai_group`
   (`activity/overview.py: _response_of`). The web passes `only_ai` through
   (`src/web/routes/business.py`).
5. `web/src/components/admin/AiShareCard.vue` shows the figures; `lib/aiShare.ts` does the
   sums. `AiTag.vue` labels each row on Proses Yosan and the Logs page; `FilterToggle.vue` is
   the "AI only" switch beside "Problems only".
6. Under them, the plan questions' own line (`PlanQuestionsLine.vue`, sums in
   `lib/planQuestions.ts`): how plan messages were answered at once, picked from the menu
   or sent to the AI, then each topic. Ava reads D147's `plan_question_counts`
   (`src/ava/activity/plan_question_share.py: plan_questions`, called by the route, since
   `admin_filters.py` already imports `ai_share` through `overview.py`). Those counts are
   whole days on the admin's clock with no person, request or chat, so the line starts at
   the window's first day, stays apart from the share (whose window starts at an hour), and
   is left out (`null`) when a person or a channel is picked. Topics show as Ava names them
   (`how_to_pay`), since they grow with the word files; "menu" (the menu shown) is a sum of
   its own, and "unread" (a plan word the reader couldn't read) has words of its own.

What counts:
- **Used the AI:** a model wrote or tried to write the answer: the agent, and the holdings
  answers, whose sentence the rows agent writes. A failed model call still counts.
- **Refused:** a fixed refusal, or a question a limit turned away before any answer (the
  day's limit, the cap, the plan, the line). Its route is stored with the refusal
  (`request/recorded.py: refused`), and `group_of` counts it as refused on every route but
  small talk, so a plain money question turned away is never "answered by code" (bug 196).
- **Left out of the share:** small talk, and questions with no stored route ("unknown").
  A window with no counted question shows "—", never 0% or 100%.
- **Not counted at all:** the AI judge that grades a sample; its cost is in "Spent today".

## Help without the model (D124)

"How do I delete my data?" used to go to the model, which called the help tool, which
embedded the question and searched the help index for the three closest sections. Now:

```mermaid
flowchart LR
    Q[How-to question] --> R{Asks how, one topic,<br/>no figure?}
    R -- yes --> F[Fixed answer, no model]
    R -- no --> M[Model reads the whole help page]
```

1. **The router reads the question** (`src/ava/ask/router.py: route_question`, then
   `help_routing.py: help_route`). It takes a help route only when the question asks how
   (`HOW_TO`) and names exactly one topic: its thing ("data", "yen") and its action
   ("delete", "record"), with no word left once those, the how-to words and the filler
   words (`FILLER`: "my", "the", "please", "dong", "教えて"…) are taken out. In Japanese,
   leftover hiragana must split into known particles and endings (`JAPANESE_ENDINGS`).
   Any other word ("coffee", "old", "yesterday", "send me", a figure) makes it a question
   about the person's own entries, and it goes to the model (bug 152). The phrases are in
   `help_phrases.py`. The four routes: `help_delete`, `help_receipt`, `help_currency`,
   `help_budget`.
2. **The fixed answer is put together** (`routes.py: fixed_line`, then
   `help_answers.py: help_answer`): the asker's context (personal or business), then the
   channel the question came in by (`request/channel.py: current_channel`), then the
   language. The web names its buttons, Telegram its commands, WhatsApp its typed words; a
   question from no known channel hears every way. The sentences are in
   `help_answers.toml`, and each says what the help page says.
3. **Anything else goes to the model**, whose help tool (`tools.py: search_my_help`, and
   the same over MCP in `mcp_server.py`) returns the context's whole page
   (`help_pages.py: help_page`). The pages are under 4,000 characters, about 1,000
   tokens, so this is cheap and needs no embedding call. The name still says "search" so
   the gateway's allow-list and the recorded step (`search_help`) stay as they were.

Gone with it: the embedder, `AVA_EMBEDDING_MODEL` and `AVA_EMBEDDING_BASE_URL` (a line
left in `.env` is ignored), `ava index-help`, and the embedding prices. The `help_chunks`
table and the `vector` extension stay one release, unused.

| Router sets | Questions | Sent to a help route wrongly | How-to questions answered fixed |
|---|---|---|---|
| dev, heldout, hunt | 492 | 0 | 14 of 14 (seen while writing the phrases) |
| help.jsonl, scored blind | 96 | 1 ("anggaran gimana nih") | 20 of 48 |
| help.jsonl, after widening the phrases on it | 96 | 0 | 42 of 48 |
| dev, heldout, hunt, leftover-word rule (bug 152) | 492 | 0 | 6 of 14 |
| help.jsonl, leftover-word rule (bug 152) | 96 | 0 | 24 of 48 |

The leftover-word rule answers fewer questions fixed on purpose: the rules before it kept
leaking questions about the person's entries into a fixed how-to ("can you delete all my
coffee data" got the steps for deleting everything). A how-to question the router misses
still gets a right answer from the model: a miss costs money, never a wrong answer.
`test_help_routing.py` keeps wrong help routes at none in every set and at least 23 of
help.jsonl's 48 how-to questions answered fixed.

## Complaints point to a report (D158)

"Aplikasinya gak bisa dibuka" used to go to the model, which can neither fix it nor tell
anyone. Now code reads it and answers with one line that says how to report it.

```mermaid
flowchart LR
  A[Message] --> B{About Yosan, every word known?}
  B -->|yes| C[Sorry, thanks, how to report]
  B -->|no| D[As before]
```

1. The chats offer the message as an entry first, so an amount always wins. When it is no
   entry, Ava's answer says whether it is a complaint (`is_complaint`,
   `src/ava/api/draft_notes.py: with_notes`). A complaint skips the chat's plan reader and
   goes to Ask, as every web question does.
   One that asks how to reach the web ("websitenya gak bisa dibuka",
   `complaints.py: asks_to_open_the_web`) still gets the plan's web-access line where plans
   apply, in the chats and in Ask (`routes.py: answer_by_code`); Yosan being down stays a
   complaint (bug 258).
2. Both that note and Ask use `src/ava/ask/complaints.py: complaint_to_answer`. It says no
   while reports are off (`REPORTS_ON`), while its rule is switched off
   ([rule switch](rule-switch.md)), and for a message the kind line takes. Otherwise `complaints.py: read_complaint` gives each word its role from
   `src/ava/ask/complaint_words/`. A word left over, a number, or a "?" without a "why" means
   no complaint.
3. `src/ava/ask/complaint_lines.py: route_complaint` gives it the route `complaint`,
   and `complaint_line` writes the line
   for the channel: "lapor" on WhatsApp, `/lapor` on Telegram, the flag on the web.
4. The day's limit neither stops nor counts it (`UNCOUNTED_ROUTES` in
   `src/ava/metadata/vocabulary.py`), no judge reads it, and "Yosan at work" counts it as a
   fixed answer.

Nothing is sent for the person: only their own "lapor" opens a [report](reports.md).

## Where to change things

- **What a complaint is told (D158):** `src/ava/ask/complaint_words/lines.toml`. **Which
  words make one:** the role files beside it, explained in that folder's `__init__.py`; add
  the message, and one that looks like it, to `tests/ava/ask/test_complaints.py`.
- **Which group a new route belongs to (D150):** `ROUTE_GROUPS` in
  `src/ava/activity/ai_groups.py`; `test_every_route_belongs_to_one_group` fails until it has one.
- **Add a word:** the file of its language and category in
  `src/ava/parsing/category_words/` (see that folder's `__init__.py`).
- **Add a place word:** `PLACE_WORDS` in `src/ava/parsing/name_matching.py`.
- **A fixed help answer's wording:** its sentence in `src/ava/ask/help_answers.toml`
  (tests check the web labels and WhatsApp words it quotes still exist).
- **Which questions get a fixed help answer:** `src/ava/ask/help_phrases.py`; add a
  question that must or mustn't to `tests/ava/ask/test_help_routing.py` or
  `evals/ask_router/help.jsonl`.
- **A new help topic:** a `Route` (`src/ava/metadata/vocabulary.py`, in `HELP_ROUTES`) and
  a migration widening `request_routes`, its phrases, a `HelpTopic` in `help_routing.py`
  and its `HelpAnswer` in `help_answers.py`.
- **How long a whole name may be to be learned:** `MAX_WORD_LENGTH` in
  `src/ava/entries/taught_words.py` (the column's size).

## Glossary

| Term | Meaning | Where |
|---|---|---|
| Starter lists | The phrases that place a name in a category without the model, one file per language and category | `src/ava/parsing/category_words/`, `starter_words.py` |
| Folding | Writing a name the way the lists compare it: widths, case and hiragana made alike | `name_matching.py: fold_name` |
| Head | The part of a name that says what was bought, searched first | `name_matching.py: head_of` |
| Kept guess | A model's category the person saved unchanged; learned for that owner only | `taught_words.py: learn_kept_guess`, `category_words.taught_by` |
| Help route | A how-to question answered by a fixed line with no model: deleting, receipts, currencies, budgets | `src/ava/ask/help_routing.py`, `Route.HELP_*` |
| Leftover word | A word in a how-to question that isn't the topic's thing or action, a how-to word or filler; any one sends the question to the model | `help_routing.py: _has_word_left`, `help_phrases.py: FILLER` |
| Fixed help answer | The line for a help route, by context, channel and language | `src/ava/ask/help_answers.py`, `help_answers.toml` |
| Whole help page | What the model's help tool returns since D124, instead of searched sections | `src/ava/ask/help_pages.py: help_page` |
| AI group | How a question was answered: by the AI, a plain money question, a fixed answer, small talk, refused, the cache, or unknown | `src/ava/activity/ai_groups.py: AiGroup` |
| Complaint | A message that says something is wrong with Yosan itself, every word of it known; three kinds: broken, wrong, unhappy | `src/ava/ask/complaints.py: read_complaint` |
| Share without AI | Questions not answered by a model, out of all but small talk and unknown | `ai_share.py: ai_share`, `web/src/lib/aiShare.ts: shareSums` |
| Plan questions' line | How plan messages were answered per topic, over whole days, with no person or chat | `src/ava/activity/plan_question_share.py`, `web/src/lib/planQuestions.ts` |
