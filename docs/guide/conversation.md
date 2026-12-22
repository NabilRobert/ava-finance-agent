# The flow of a conversation: one Ask thread on Telegram and the web

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Ask is one conversation per person and scope (D37): their personal thread,
shared by the bot and the web, and their own thread inside each business (on
the web; the bot asks in personal scope only). Yosan keeps it; the web reads it.

```mermaid
flowchart TD
    tg["src/bot/handlers.py: on_text<br/>channel telegram"] --> draft
    web["web/src/lib/chat.ts: send<br/>src/web/routes/entries.py, channel web"] --> draft
    draft["POST /v1/entries/drafts<br/>src/ava/api/entries.py"] -- entry --> keepE["src/ava/api/chat.py: keep_draft_exchange"]
    draft -- not an entry --> ask["POST /v1/questions<br/>src/ava/api/app.py: ask_question"]
    ask --> recall["src/ava/ask/chat_memory.py: remembered_turns<br/>since the last topic, ~4,000 tokens"]
    recall --> answer["src/ava/ask/answer.py: prepare, answer_stream<br/>cache skipped when anything is remembered"]
    answer --> keepQ["src/ava/api/chat.py: kept_answer"]
    keepE --> rows[("chat_messages<br/>sealed with the person's key")]
    keepQ --> rows
    rows --> read["GET /v1/chat (after=…)<br/>src/ava/ask/chat_read.py: read_thread"]
    read --> poll["web/src/lib/chat.ts: load, catchUp<br/>every 5 s while Ask is in view"]
```

1. **A message names its channel.** The bot sends every message to Yosan with
   `channel` `telegram` (`src/bot/answers.py: CHANNEL`); the web back end adds
   `web` to Ask's messages (`src/web/routes/entries.py: WEB_CHANNEL`). Without a
   channel (the entry form, the offline suite) a request stays one-shot and
   leaves nothing in the thread.
2. **An entry is kept with its draft** (`src/ava/api/chat.py:
   keep_draft_exchange`): the message and Yosan's draft card, or the note saying
   why there's none, as one row. Saving or turning the draft down records its
   outcome (`record_saved_draft`, `src/ava/ask/chat.py: mark_draft`). A ✅ or ❌ on a draft
   that was already saved or turned down, perhaps on the other channel, gets
   `draft_not_found` with that outcome (`src/ava/api/chat.py: gone_draft`), and the
   bot (`src/bot/layout.py: gone_card`) and the web's draft card
   (`web/src/lib/goneDraft.ts`, `components/add/DraftCard.vue`) say so instead of
   "that draft is gone".
3. **A question brings the thread's memory** (`src/ava/ask/chat_memory.py:
   remembered_turns`), loaded after the gates let the person in: the questions
   and answers since the last "Topik baru", newest first, up to about 4,000
   tokens, each dated, earlier answers without their citations. They go to the
   model as earlier messages (`as_message_history`) and to the judge in front of
   the question (`for_the_judge`). With anything remembered, `ava/ask/answer.py: prepare`
   neither looks in the answer cache nor keeps the answer there.
4. **The answer is kept** just before its final event (`src/ava/api/chat.py:
   kept_answer`). A failed or abandoned answer leaves nothing.
5. **Each row is sealed** (`src/ava/ask/chat.py: keep_exchange, seal_body`) with
   the person's own data key, the one their receipts use, bound to the row's
   id. Deleting the person deletes their rows (the foreign keys cascade) and
   their key; `ava purge-deletions` also deletes rows older than 90 days
   (`forget_old_messages`).
6. **The web reads the thread** (`GET /api/chat` → `GET /v1/chat`,
   `src/ava/ask/chat_read.py: read_thread`): the newest 200 exchanges, then only those
   after the newest one it has seen. `web/src/lib/chat.ts: follow` asks every
   5 seconds while the page is in view; `catchUp` matches its own turns by
   request or draft id, so nothing shows twice. `web/src/lib/chatThread.ts`
   turns rows into turns and groups them by day for Riwayat.
7. **"Topik baru"** (`POST /api/chat/topics`, `/new` on the bot,
   `src/ava/api/chat.py: start_topic`) writes a marker row; memory starts after
   the newest one.
