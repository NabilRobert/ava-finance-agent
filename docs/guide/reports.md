# The flow of a report: from "Laporkan / Usulkan" to a reply (D98, D159)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Someone tells Yosan about a problem, or suggests an idea, from the web, Telegram or
WhatsApp. The admin reads it on Admin → Reports and answers once: with a fixed reply, which
reaches the person in their own language, or in their own words, which arrive as typed
(D159). A sign-in code report's decision also carries the admin's typed reason (D97). No
model is called anywhere. Everything here is off until `REPORTS_ON` is set, which waits for agreement v8.

```mermaid
flowchart LR
    form["Web: header flag or Account row<br/>ReportDialog.vue"] --> webroute["POST /api/reports<br/>src/web/routes/reports.py: send_report"]
    tg["Telegram /lapor<br/>src/bot/reports.py"] --> client
    wa["WhatsApp lapor<br/>src/whatsapp/reporting.py"] --> client
    webroute --> ava
    client["src/ava_client/reports.py: send_report"] --> ava["POST /v1/people/{id}/reports<br/>src/ava/api/reports.py: send"]
    ava --> keep["send_report: sensitive check,<br/>row lock, 5 a day, insert"]
    keep --> alert["tell_admin, after the answer<br/>src/ava/reports/alert.py"]
    keep --> inbox["Admin → Reports<br/>ReportsPage.vue"]
    inbox --> reply["POST /api/admin/reports/{id}/reply<br/>src/ava/reports/inbox.py: answer_report"]
    reply --> told["Telegram now (web back end),<br/>or WhatsApp's next reply"]
```

1. **Asking.** On the web, the flag in the header (every signed-in page) or the row on
   Account opens `web/src/components/reports/ReportDialog.vue`: problem or idea, the text
   counted to 2,000, then Kirim. The page's path goes with it, never its query. On Telegram,
   `/lapor`, or "lapor" alone, asks with buttons, then waits for the text
   (`src/bot/reports.py`; the wait is in `bot/typed_waits.py`, so any tap ends it), then
   shows it back with Send and Cancel.
   "batal" typed at either step drops it (`reports.py: on_cancel_word`). Other text typed
   instead of Send is answered as usual and the report keeps waiting, so Send still sends
   it (`reports.py: IDLE_OR_REPORT_WAITING`, bug 135). The Send step isn't a typed wait,
   or the Send tap itself would end it. On WhatsApp, `lapor` asks for 1 or 2, then the
   text, then `ya` or `batal` (`src/whatsapp/reporting.py`). Each question stays open 10
   minutes (`whatsapp/chat_state.py: take_report_question`), and any other message closes
   it and is answered as usual.
2. **Sending.** The web back end adds the person's id from the session and the web channel
   (`src/web/routes/reports.py: send_report`); the chats call
   `src/ava_client/reports.py: send_report` with their own channel. Only someone let in
   reaches this: Ava's gates refuse the others (`src/ava/api/shared.py: refusal_of`). The
   chats' thanks also give the support email, for someone who needs an answer by email
   (`src/bot/support_lines.py`).
3. **Keeping it.** `src/ava/reports/sending.py: send_report` refuses a text that looks like a
   card or account number (`parsing/sensitive.py: looks_sensitive`, the entries' own check),
   then locks the person's `users` row, so two reports at once can't both be the fifth, and
   counts today's from their own midnight (`limits/rate_limits.py: local_midnight`). The
   sixth is refused (429). The row gets Ava's `APP_VERSION` and the time.
4. **The alert.** After answering, Ava tells the admin on Telegram: the kind, the channel, a
   short tag and how many are new, never the text (`src/ava/reports/alert.py: alert_text`).
   It runs as a background task, so a slow Telegram never slows the answer, and a failure is
   logged by its type only.
5. **The inbox.** `web/src/pages/ReportsPage.vue` lists them newest first
   (`src/ava/reports/inbox.py: list_reports`), filtered by kind and status, and the sidebar
   counts the new ones (`count_new`). Each card (`ReportCard.vue`) changes the status (new,
   seen, done) or the private note (`change_report`). Done stamps `closed_at`; reopening
   clears it. Above the replies it says where the person will read one (`told_on`, worked
   out by `src/ava/reports/notices.py: told_on`): on Telegram whenever they have it, even
   for a report sent from WhatsApp; else with their next WhatsApp message; or nowhere, when
   no chat is connected.
6. **The reply.** The admin picks one of the replies that fit the kind
   (`src/ava/reports/vocabulary.py: REPLIES_FOR`). `answer_report` keeps it once (a second
   is 409), marks the report done (or seen, for "need more detail"), and says who to tell.
   Someone with Telegram is told at once by the web back end, through the bot
   (`src/web/routes/reports.py: _tell_person`), in their language
   (`src/bot/report_lines.py: reply_notice`), the admin's own report included. Someone on
   WhatsApp alone has it marked
   `whatsapp_due`, and their next message brings it (`src/ava/reports/notices.py:
   owed_replies`, shown by `whatsapp/due_notices.py: owed_notices`), marked told only
   once that reply was sent (`mark_replies_told`, bug 139).

**A reply in the admin's own words (D159).** The last choice on a problem or an idea, "Tulis
balasan sendiri", opens a box of 500 characters. It is the reply `custom`, with its text in
`reports.reason`; no fixed line and no "Alasan:" goes with it. The person reads the usual
heading, then the text as typed, line breaks included, in whichever language the admin wrote.
Yosan adds no formatting and Telegram shows none; WhatsApp itself draws `*word*` as bold,
which can't be switched off. `inbox.py: _problem_with` refuses it with no words
(`reason_needed`; spaces alone are a 422 from `ReplyBody`) and when it looks like a card or
account number (`sensitive_number`). The card says why, on the card it was about
(`web/src/lib/reports.ts: replyFailure`), and keeps what was typed.

**A sign-in code report (D97)** comes from the code email's report page instead
([web.md](web.md), "Report it"): kind `code`, channel `email`, the owner's description,
and the reported inbox's keyed hash (`reports.address_hash`), filed by
`src/ava/signin/code_reports.py: report_code`. Its person is the account the inbox was on
when the email went: only an inbox on an account gets a report link. It has no daily count: each one spends its email's one-time
token. The admin answers `approved` or `rejected` (`REPLIES_FOR[CODE]`), and both need a
reason (`REASONED_REPLIES`; `answer_report` refuses one without, and refuses a reason on
any other reply). The person reads the fixed line, then the reason as typed
(`report_lines.py: reply_notice`). Rejecting lifts the inbox's pause at once
(`code_reports.py: lift_pause`); approving leaves it to run out.

**The reference.** Every report gets one when it is kept: six letters and digits such as
`3F2A6C`, random, unique in `reports.reference` (`src/ava/reports/reference.py:
file_report`, which draws again on a clash). The alert, the card, the code report's thanks
page and every reply's heading show it as `#3F2A6C`, and Admin → Reports finds a report by
it (`?reference=`, read by `typed_reference`, so `#3f2a6c` works too).

7. **Forgetting.** `ava purge` deletes a report 90 days after it was done
   (`src/ava/deletion/retention.py: forget_closed_reports`). All of a person's reports go
   with their account: the rows cascade from `users`.

**The switch.** `REPORTS_ON` is read by Ava (`src/ava/settings.py`), the web
(`src/web/settings.py`, and `/api/me` says `reports`), the bot (`src/bot/settings.py`) and
WhatsApp (`src/whatsapp/settings.py`). Off, Ava's and the web's routes answer 404, the page
shows no flag or Reports item, the bot has no `/lapor`, and `lapor` on WhatsApp is an
ordinary message.

**Going back to a version before D159.** It doesn't know the reply `custom`. While such a
report is listed, Admin → Reports doesn't load there (the New filter still does). Someone on
WhatsApp with such a reply still waiting gets normal answers, but none of their waiting
notices. Nothing is lost: both work again once the newer version is back. To stay on the
older one, first move each text into its private note. The report then shows as not answered,
and a reply still waiting is not sent:

```sql
UPDATE reports
SET note = left(concat_ws(E'\n', note, reason), 1000),
    reply = NULL, replied_at = NULL, reason = NULL, whatsapp_due = false
WHERE reply = 'custom';
```
