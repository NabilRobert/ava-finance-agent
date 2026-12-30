# Tips under a saved entry (D152)

Now and then, Yosan adds one short line under a saved entry, on Telegram and WhatsApp:
"Tahukah kamu? Kirim “web” untuk membuka dasbormu." Each tip says how to do one thing
the person may not know yet. The tips are fixed lines in id, en and ja; no model writes them.

## The flow

```mermaid
flowchart LR
    A[Chat: ✅ or ya] --> B[Ava saves the entry]
    B --> C[Ava picks a tip, or none]
    C --> D[Chat words it under the card]
```

1. **The chat saves.** Telegram's ✅ (`src/bot/buttons.py: _save`) or WhatsApp's "ya"
   (`src/whatsapp/drafts.py: save`) calls the confirm, with the tips that chat can show
   (`offered_tips` in `src/bot/save_tips.py` and `src/whatsapp/save_tips.py`, both from
   `src/bot/tip_lines.py: chat_offers`). Assets and the sheet are offered only while
   `BOT_ASSETS_OPEN` is on, reports only with `REPORTS_ON`. WhatsApp offers none when the reply will bring yesterday's summary or a
   notice (`has_news_waiting`), so the day's tip waits for a later save.
2. **Ava saves, then picks.** In the same transaction, `src/ava/entries/confirm.py:
   _save_entry` calls `src/ava/entries/chat_tips.py: tip_after_save`. A tip comes only:
   - under a plain save: nothing corrected, not a business's entry, no other draft waiting.
     A paused account or an agreement still owed never gets here: the gate refuses the save;
   - from the person's 3rd saved entry;
   - at most once a day, on the person's own day, over both chats;
   - each tip at most twice, the second at least 30 days after the first.

   The first tip in `TIP_ORDER` (`src/ava/entries/chat_tip_kinds.py`) that passes, and that
   the person doesn't already use (`src/ava/entries/chat_tip_uses.py: tips_in_use`), wins.
   It is kept in `chat_tips`, and the save's answer carries it as `tip`.
3. **The chat words it.** `src/bot/tip_lines.py` holds the sentences, with `{word}` for the
   chat's own word: Telegram's commands (`src/bot/commands.py`, so "/web"), WhatsApp's word
   table (`src/whatsapp/words.py`, so "web"). Two tips name an example to type instead,
   the same in both chats (`TIP_EXAMPLES`): "kemarin kopi 20rb" for another day, and
   "cara hemat" ("how to save") for D156's saving tips. Telegram adds it to the saved card it edits
   in place; WhatsApp joins it to the card's message in `src/whatsapp/reply.py:
   with_what_is_owed`.

So the tips end by themselves: 13 tips, each at most twice, and none needs an off switch.

## Things to know

- **Choosing never breaks a save.** It runs in a savepoint; any failure is logged and the
  entry is saved without a tip.
- **One a day is the table's key.** `chat_tips` is keyed by (person, day), so two saves at
  the same moment can't both get one; the second inserts nothing.
- **"Already uses" reads only what Ava stores anyway**, never a message: a web request in
  the last 30 days, a question in the last 30 days, saving tips given by code in the last
  30 days (route `saving_tips`; other questions don't count, since someone who asks them may
  still not know this one), a receipt photo, a category taught by a
  correction, an entry dated before its save, the summary switched on, assets on, a sheet
  connected. For the web: a recorded web request, or a WhatsApp-only person's web sign-in
  not told yet (`users.signin_notice_due_at`). Web sessions are signed cookies and a sign-in
  link's row goes once used, so nothing else remains: a Telegram person who only reads the
  dashboard still gets the web tip, at most twice. No tracking was added for this.
- **A tip not sent mostly doesn't count.** WhatsApp asks for none when news is waiting.
  Only rare cases still drop one Ava has kept as shown: a save whose photo couldn't be
  attached (refused by the plan or the disk, or not fetched), on either chat, uses up the
  day's tip without showing it; so does a notice that turned up between the save and the
  reply on WhatsApp.
- **Looking for news never breaks a save.** WhatsApp's look before the confirm runs with
  the draft already taken, so if the summary or the notices can't be read,
  `has_news_waiting` logs it and counts it as news: no tips, and the save goes on (bug 199).
- **A save sent twice** finds its draft gone and gets no tip.
- **No paid plans.** No tip is about a plan or a payment.
- **Privacy.** The rows go with the account (the foreign key cascades). They aren't in the
  data export: like the username changes, they say only when, never what was said.

## Where to change things

- **A tip's words:** `src/bot/tip_lines.py` (all three languages; a test checks each has
  them, that the "another day" examples save for yesterday, and that the saving tips'
  questions get the saving tips with no plan reader taking them first:
  `tests/bot/test_saving_tips_tip.py`).
- **A new tip:** add it to `ChatTip` (`src/ava/entries/chat_tip_kinds.py`) where it belongs
  in the order, to the migration's list of names, to `TIP_LINES`, and to each chat's words
  (`src/bot/save_tips.py: _words`, `src/whatsapp/save_tips.py: TIP_WORDS`, or
  `src/bot/tip_lines.py: TIP_EXAMPLES` for an example to type). The saving tips' tip came
  with migration 0093.
- **The numbers** (3rd save, twice, 30 days): the constants at the top of
  `src/ava/entries/chat_tips.py`; "lately" for the web and questions is `RECENT_USE` in
  `src/ava/entries/chat_tip_uses.py`.

## Glossary

| Word | Meaning | Where |
|---|---|---|
| Tip | One short line under a saved entry saying how to do one thing. | `src/ava/entries/chat_tip_kinds.py` |
| Offered tips | The tips a chat can show, sent with the confirm; the web sends none. | `offered_tips` in each chat's `save_tips.py` |
| In use | A tip about something the person already does, so it's skipped. | `src/ava/entries/chat_tip_uses.py` |
