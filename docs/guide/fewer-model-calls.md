# Fewer model calls: a bare amount's name, and small talk (D112)

Two kinds of message used to pay a model for nothing. "25rb" paid the category model to
file a nameless entry under Lainnya. "halo", "makasih", "?" and "🙂" each paid for a full
agent run. Now a bare amount asks what it was for, and small talk gets a fixed line. On
the hunter's 20-message sample, model calls fell from 16 to 9 on Telegram and from 12
to 5 on WhatsApp.

## What the person sees

- They write **25rb**. Yosan asks: "25rb untuk apa? Balas namanya, misalnya **kopi**. Lain
  kali bisa langsung: **kopi 25rb**". The example is built from the amount they typed.
- They write **kopi**. The usual draft comes back: kopi, Rp25.000, Makan, with ✅ / ya.
- Or they write **batal**: "Oke, jumlah itu tidak kucatat."
- Or they say **halo**, or ask **berapa pengeluaran bulan ini**. That is answered as
  itself, and the amount keeps waiting.
- Or they write a whole entry (**teh 10rb**). That is a new entry, and the amount is
  dropped.
- With a receipt photo captioned **25rb**, the same question comes back, and the photo
  stays with the amount until it is named and saved.
- They write **halo**, **makasih** or **🙂**. A short fixed line comes back, pointing to
  **bantuan** (help on WhatsApp and Telegram).

## The flow: "25rb", then "kopi"

1. **The front end sends the text as an entry.** This is `bot/handlers.py: entry_from_text`
   on Telegram, `whatsapp/plain_message.py: draft_or_question` on WhatsApp, and
   `web/src/lib/chat.ts: readAsEntry` on the web. Each calls `POST /v1/entries/drafts`.
2. **Ava reads it.** `ava/entries/drafts.py: _read_message` parses "25rb": an amount, and
   no words left (`parsed.description == ""`). First it asks
   `ava/entries/name_wait.py: reply_to_waiting` whether anything is waiting; nothing is.
3. **The amount waits for its name.** `drafts.py: _wait_for_name` stores the draft with no
   name (`draft_changes.py: AWAITING_NAME`) and no model call, noting whether its currency
   was typed (`changes.is_currency_implied`), and answers `{"status": "needs_name"}`.
   Step 2 already dropped any older wait, so a person has at most one.
4. **The front end asks.** `bot/replies.py: name_question` builds the line from the
   bot's lines (`bare_amount_question`, `example_name`), quoting at most 40 characters of
   the amount. Telegram bolds with `<b>`, and WhatsApp with `*`
   (`whatsapp/name_wait.py: reply_to_wait`, from `drafts.py: shown_draft`, so a bare
   amount can't go unanswered). The web uses `web/src/lib/nameQuestion.ts`, with the
   words in `add.needsName`; the Ask thread keeps the question, so a reload shows it.
5. **"kopi" comes back to the same route.** `reply_to_waiting` takes the person's lock
   (`lists/own_lists.py: take_turn`, key `name_wait:<user id>`), closes a wait older than
   `NAME_WAIT`, and finds the waiting draft (`_waiting_draft`, locked `FOR UPDATE`). A
   cancel word ends it (`typed_words.is_cancel_word`). What isn't a name
   (`_is_said_as_itself`) is answered as itself, and the wait stays: a message the router
   answers with a fixed line (`router.py: has_fixed_reply`), one of WhatsApp's typed words
   (`typed_words.py: NEVER_A_NAME`), or one opening with a question or report word
   (`typed_words.py: opens_a_question`, "?" allowed). Ava's `needs_name` carries the
   waiting draft's id; its stored answer is updated when the wait ends, so a retried
   "25rb" shows the named draft or "cancelled", never the question again
   (`name_wait.py: _restate_answer`).
   `parsing/message.py: read_name` reads "kopi" as a name: it has letters, it isn't a
   question, and it has no amount; a day word in it ("kemarin") dates the draft. `_named` picks its side from its words, picks its
   category with `entries/categories.py: choose_category` (a model only when the words
   and lists don't place it), and updates the row. The usual draft goes back.
6. **Saving is as always.** Until it has a name, the draft can't be saved or changed:
   `confirm.py: _claim_draft` and `draft_changes.py: change_draft` both add
   `named_condition()`, and the admin's activity leaves waiting rows out.

```mermaid
sequenceDiagram
  participant P as Person
  participant F as Telegram / WhatsApp / web
  participant A as Ava (drafts.py, name_wait.py)
  participant D as entry_drafts
  P->>F: 25rb
  F->>A: POST /v1/entries/drafts
  A->>D: draft, name '' (waiting)
  A-->>F: needs_name
  F-->>P: 25rb untuk apa? ... kopi 25rb
  P->>F: kopi
  F->>A: POST /v1/entries/drafts
  A->>D: lock the waiting draft, set name, side, category
  A-->>F: draft
  F-->>P: Simpan? kopi · Rp25.000 · Makan
```

## The edges

- **Two messages at once.** The person's lock lets one in at a time. One message names it;
  the other finds it named and is read as itself (`test_two_names_at_once_name_it_once`).
  Two bare amounts at once leave one wait (`test_two_bare_amounts_at_once_leave_one_wait`).
- **Late.** After 10 minutes the wait is closed at the person's next message.
- **WhatsApp's own words.** A numbered pick ("2" while choosing an amount) and an open
  "ubah" edit are read before Ava sees the message (`plain_message.py: _about_open_draft`).
  "batal" with no card open asks Ava to end the wait (`whatsapp/name_wait.py:
  cancel_in_ava`), so a restart or a wait begun on another channel still ends. Asking
  forgets the open card before it, so "ya" can't save the older one.
- **Photos.** A photo captioned with only an amount is kept with the draft id of Ava's
  `needs_name` answer (`bot/waiting_photos.py: WaitingPhotos`, used by Telegram's
  `bot/name_wait_photos.py` and WhatsApp's `whatsapp/name_wait.py`). It moves only to the
  shown draft with that same id, within the wait's 10 minutes, so a wait replaced or
  cancelled on another channel never hands its receipt to a different amount.
  The photo itself lives only in memory, so Ava marks the wait (`has_photo`) and the
  named draft says `photo_was_waiting`. If WhatsApp no longer holds the photo (it
  restarted), `whatsapp/name_wait.py: drop_if_photo_lost` drops the draft and says the
  photo was lost, rather than letting "ya" save it without its receipt.
- **A yen-home person** who wrote "Rp 50rb" isn't asked to confirm rupiah once it is
  named; one who wrote "50rb" is.
- **Amounts to choose from with no words** ("3 2") still ask which amount, but no
  model files them under Lainnya any more.

## Small talk

`ava/ask/router.py: FIXED_TABLES` starts with three tables, matched on the whole message:

- `NO_WORDS`: no letter or digit at all;
- greetings and thanks: `router_phrases.py: GREETINGS`, `THANKS`, with
  `SMALL_TALK_EXTRAS` ("yosan", "kak", "ya"...), punctuation and emoji allowed around them
  and between Latin words a gap (`_whole_message`). A bare time of day
  (`TIME_OF_DAY_GREETINGS`: pagi, siang, sore, malam) counts only on a first turn: "malam"
  after a question goes to the agent. "halo" or "selamat malam" is a greeting always.

The lines are `ask/prompts.py: SMALL_TALK_LINES`. Telegram reads the help word typed alone
(bantuan, help, ヘルプ) as /help (`ava/parsing/typed_words.py: HELP_WORDS`).
`ask/answer.py` hands no small-talk reply to the judge (`metadata/vocabulary.py: SMALL_TALK_ROUTES`);
refusals are still sampled, and count toward the 30 questions a day like any question.
Only small talk skips the daily check and isn't counted: each question's route is kept in
`request_routes` (migration 0070), which `limits/rate_limits.py: questions_asked_today`
reads. The judge checks the person's fair share of the day's budget (`judge.py:
_may_spend`) and reads a bounded prompt (`judge.py: question_to_judge`): a fixed line's
question alone, cut to 300 characters; a model answer's question cut to 1,000 characters
with earlier turns within 1,000 tokens. One answer's model requests stop at 50,000 input
tokens (`agent.py: MAX_INPUT_TOKENS`).

## Where to change things

- **How long an amount waits:** `NAME_WAIT` in `ava/entries/name_wait.py`.
- **The cancel or help words:** `CANCEL_WORDS`, `HELP_WORDS` in
  `ava/parsing/typed_words.py`, which Ava, WhatsApp and Telegram all read.
- **What is answered as itself during a wait:** `_is_said_as_itself` in `name_wait.py`.
- **The question's words:** `bare_amount_question` and `example_name` in
  `src/bot/lines_{id,en,ja}.py`, and `add.needsName`, `add.exampleName` in
  `web/src/i18n/*/pages.ts`.
- **Words that are never a name:** `NEVER_A_NAME` (WhatsApp's typed words, kept in step
  by a test) and `REPORT_WORDS` in `ava/parsing/typed_words.py`; question words in
  `ava/parsing/holding_words.py: QUESTION_WORDS`.
- **A greeting or thanks to add:** `GREETINGS`, `TIME_OF_DAY_GREETINGS` or `THANKS` in
  `ava/ask/router_phrases.py`;
  then run `tests/ava/ask/test_ask_small_talk.py` and the router eval.

## Glossary

| Term | Meaning | Where |
|---|---|---|
| Bare amount | A message whose amount leaves no words behind: "25rb", "35.000 kemarin" | `ava/entries/drafts.py: _wait_for_name` |
| Waiting draft | A bare amount's draft with no name yet (`AWAITING_NAME`), which only the next message can finish | `ava/entries/name_wait.py` |
| Small talk | A message that is only a greeting, thanks, or no words at all, answered with a fixed line | `ava/ask/router.py`, `ava/ask/prompts.py: SMALL_TALK_LINES` |
