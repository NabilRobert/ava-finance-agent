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
- Or they write a whole entry (**teh 10rb**), or ask something. That message is read as
  itself, and the amount is dropped.
- They write **halo**, **makasih** or **🙂**. A short fixed line comes back, pointing to
  **bantuan** (help on WhatsApp and Telegram).

## The flow: "25rb", then "kopi"

1. **The front end sends the text as an entry.** This is `bot/handlers.py: entry_from_text`
   on Telegram, `whatsapp/conversation.py: _entry_or_question` on WhatsApp, and
   `web/src/lib/chat.ts: readAsEntry` on the web. Each calls `POST /v1/entries/drafts`.
2. **Ava reads it.** `ava/entries/drafts.py: _read_message` parses "25rb": an amount, and
   no words left (`parsed.description == ""`). First it asks
   `ava/entries/name_wait.py: reply_to_waiting` whether anything is waiting; nothing is.
3. **The amount waits for its name.** `drafts.py: _wait_for_name` drops any older waiting
   amount (`end_waits`). It stores the draft with no name
   (`draft_changes.py: AWAITING_NAME`) and no model call, and answers
   `{"status": "needs_name"}`.
4. **The front end asks.** `bot/replies.py: name_question` builds the line from the
   bot's lines (`bare_amount_question`, `example_name`). Telegram bolds with `<b>`, and
   WhatsApp with `*` (`whatsapp/drafts.py: name_wait_reply`). The web uses
   `web/src/lib/nameQuestion.ts`, with the words in `add.needsName`.
5. **"kopi" comes back to the same route.** `reply_to_waiting` finds the waiting draft
   (`_waiting_draft`: the person's own, newer than `NAME_WAIT`, locked `FOR UPDATE`).
   `parsing/message.py: read_name` reads "kopi" as a name: it has letters, it isn't a
   question, and it has no amount. `_named` picks its side from its words, picks its
   category with `entries/categories.py: choose_category` (a model only when the words
   and lists don't place it), and updates the row. The usual draft goes back.
6. **Saving is as always.** Until it has a name, the draft can't be saved or changed:
   `confirm.py: _claim_draft` and `draft_changes.py: change_draft` both add
   `is_named()`.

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

- **Two messages at once.** The waiting row is locked. One message names it; the other
  waits, finds it named, and is read as itself (`test_two_names_at_once_name_it_once`).
- **Late.** After 10 minutes a waiting draft is never named, and the 7-day draft purge
  removes it.
- **WhatsApp's own words.** A numbered pick ("2" while choosing an amount) is read before
  Ava sees the message. "batal" goes to Ava only while WhatsApp remembers asking
  (`ChatState.asked_for_name`). Asking also forgets the open draft before it, so "ya"
  can't save the older one.
- **Amounts to choose from with no words** ("3 2") still ask which amount, but no
  model files them under Lainnya any more.

## Small talk

`ava/ask/router.py: FIXED_TABLES` starts with three tables, matched on the whole message:

- `NO_WORDS`: no letter or digit at all;
- greetings and thanks: `router_phrases.py: GREETINGS`, `THANKS`, with
  `SMALL_TALK_EXTRAS` ("yosan", "kak", "ya"...), punctuation and emoji allowed around them
  (`_whole_message`).

The lines are `ask/prompts.py: SMALL_TALK_LINES`. Telegram reads the help word typed alone
(bantuan, help, ヘルプ) as /help (`bot/handlers.py: HELP_WORDS`). And `ask/answer.py`
never hands a fixed reply to the judge.

## Where to change things

- **How long an amount waits:** `NAME_WAIT` in `ava/entries/name_wait.py`, and
  `NAME_QUESTION_SECONDS` in `whatsapp/chat_state.py` to match.
- **The cancel words:** `CANCEL_WORDS` in `name_wait.py`, kept equal to WhatsApp's in
  `whatsapp/words.py`.
- **The question's words:** `bare_amount_question` and `example_name` in
  `src/bot/lines_{id,en,ja}.py`, and `add.needsName`, `add.exampleName` in
  `web/src/i18n/*/pages.ts`.
- **A greeting or thanks to add:** `GREETINGS` or `THANKS` in `ava/ask/router_phrases.py`;
  then run `tests/ava/ask/test_ask_small_talk.py` and the router eval.

## Glossary

| Term | Meaning | Where |
|---|---|---|
| Bare amount | A message whose amount leaves no words behind: "25rb", "35.000 kemarin" | `ava/entries/drafts.py: _wait_for_name` |
| Waiting draft | A bare amount's draft with no name yet (`AWAITING_NAME`), which only the next message can finish | `ava/entries/name_wait.py` |
| Small talk | A message that is only a greeting, thanks, or no words at all, answered with a fixed line | `ava/ask/router.py`, `ava/ask/prompts.py: SMALL_TALK_LINES` |
