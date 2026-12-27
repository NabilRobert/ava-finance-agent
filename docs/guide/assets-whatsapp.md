# The flow of assets on WhatsApp: from "aset" to a saved holding (D119)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Assets on WhatsApp are [Telegram's](assets-telegram.md) with typed words for its buttons:
the same reader, routes, cards, total and refusals. A shared table of messages runs through
both chats and must come out the same (`tests/whatsapp/test_assets_on_both_chats.py`).

```mermaid
flowchart LR
    message["tabungan bca 15jt"] --> card["the holding's card"]
    card -->|ubah| change["kind or description"]
    change --> card
    card -->|ya| saved["saved"]
```

1. **Switching on.** "aset" with assets off shows the notice, and "ya" within 10 minutes
   switches them on under that version of it (`src/whatsapp/assets.py:
   reply_about_assets`). If the notice changed meanwhile, the new one is shown instead. It
   works only while `BOT_ASSETS_OPEN` is on, the bot's own setting, read by
   `src/whatsapp/settings.py`; closed, "aset" gets help.
2. **A holding.** `src/whatsapp/plain_message.py: answer_plain` offers a text or a photo's
   caption to `src/whatsapp/holding_drafts.py: offer_holding` before reading it as an entry.
   `src/bot/holding_answers.py: read_as_holding` decides for both chats. While assets
   are closed, savings get a line pointing to the web or Telegram
   (`src/whatsapp/drafts.py: closed_assets_reply`, bug 134).
3. **Spending, or something you own?** "beli emas 2jt" could be either, so it asks: 1 or 2.
   So does "tabungan bca 15jt" with the person's assets off
   (`src/bot/holding_answers.py: is_owned_savings`). 2 then shows the notice, and after "ya"
   the same message becomes the holding; "batal" says nothing was saved. Telegram does this
   with buttons (`src/bot/assets.py: on_switch_for`). Someone paused hears that instead of
   the question (`src/bot/holding_answers.py: refusal_before_asking`).
4. **The card's words.** "ya" saves, "batal" drops, "ubah" changes the kind ("1 emas",
   "1 3") or the description ("2 rumah di Bandung"). A kind that doesn't exist is offered,
   and "ya" makes it (`src/whatsapp/holding_changes.py: reply_to_change`). A card with no
   kind lists the kinds straight away, and a name several holdings share asks which one.
   A new name or amount is the holding written again, as on Telegram.
5. **One newest draft.** "ya" means the newest draft, a holding's or an entry's. Keeping one
   forgets the other (`src/whatsapp/chat_state.py: keep_holding`), and the new card names
   the unsaved one it replaced (`src/whatsapp/replaced_draft.py: noted`, D116).
6. **The total.** "aset" with assets on shows Telegram's total. "aset mati" switches assets
   off and keeps the holdings.

What the chat remembers is in memory (`src/whatsapp/asset_state.py: AssetMemory`): after a
restart "ya" no longer knows the holding, and the person writes it again.

**Not yet:** deleting all holdings from WhatsApp, with its undo and reminder.
