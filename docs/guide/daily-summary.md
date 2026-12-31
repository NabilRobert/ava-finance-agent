# The flow of the daily summary: one message a day, no model (D42)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

```mermaid
flowchart LR
    loop["src/bot/daily_summary.py: run_daily_summaries<br/>every minute"] --> due["GET /v1/daily-summaries/due<br/>src/ava/entries/daily_summary.py: due_summaries"]
    due --> send["summary_message → Telegram<br/>in the person's language"]
    send --> sent["POST /v1/daily-summaries/{id}/sent<br/>mark_sent"]
```

1. **The loop** (`src/bot/daily_summary.py: run_daily_summaries`) starts with the bot
   (`src/bot/app.py: _run`) and asks Yosan every minute which summaries are due. A
   failed round is logged and the next minute tries again. Yosan answers at most 200 at
   a time (`DUE_PER_REQUEST`), so `send_due_summaries` asks again until a page brings
   nothing it hasn't already tried that round: at 00:01, when most people are due at
   once, no single request comes near the bot's 60 s timeout.
2. **Who is due** (`src/ava/entries/daily_summary.py: due_summaries`): approved people on
   Telegram who accepted the terms, have the summary on, and whose chosen time
   (`users.summary_time`, default 00:01) has come in their own time zone.
   `covered_day` decides the day: a time before noon covers the day before, a time
   from noon on covers the day so far. `users.summary_sent_for` makes it go once.
   Nobody frozen gets one: neither by the admin (`not_frozen`) nor for not paying
   (`src/ava/plans/plan_on.py: is_frozen_for_not_paying`, D160). WhatsApp's is the same.
3. **The numbers** (`summary_of`, shared with WhatsApp's first-message summary): the person's own entries of that day, scoped with
   `scope_to`: totals per currency, the entry count and the top 3 spending categories.
   The index `ledger_entries_user_day` (migration 0042) finds that day's rows without
   reading anyone else's.
   A day with no entries still goes, as a short nudge.
4. **The message** (`summary_message`) is a fixed template from `src/bot/lines_*.py`
   (`summary_*`), in the language Telegram last gave for the person (`users.language`,
   kept by `approvals.py: register_telegram_user`). No model is called.
5. **The bot marks it sent** (`POST /v1/daily-summaries/{id}/sent`), also when Telegram
   can't reach the person for good (blocked, chat gone), so nobody is retried every minute.
   A network or server failure leaves that one summary for the next minute. Each person is
   sent on their own (`src/bot/delivery.py: deliver`), so one failure never stops the
   people after them. But Telegram saying to slow down, or refusing the bot itself (its
   token revoked), ends the round with nobody marked, since every send after it would fail
   the same way (bug 184). The holdings reminder and the lost-sheet message work the same way.
6. **Settings:** `/summary on|off` on Telegram, and the Account page's row
   (`web/src/components/account/DailySummaryRow.vue` → `/api/daily-summary` →
   `PUT /v1/people/{id}/daily-summary`) for on/off and the time.
7. **Preview:** the row's "Preview today" button asks `/api/daily-summary/preview`
   (`src/web/routes/account.py: daily_summary_preview`), which gets today so far from
   `GET /v1/people/{id}/daily-summary/preview` (`preview_summary`, after the read
   gates) and renders it with the bot's own `summary_message`, so it shows the real
   message's words.
