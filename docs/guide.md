# Guide

A plain-English map of the code, kept in step with it. Start here: the overview says
what the parts are, each flow follows one real request through them on its own page,
and the glossary, the code rules and "where to change things" stay on this page. The
plan behind every choice is in [docs/planning](planning/README.md).

## Contents

- [Overview](#overview)
- [The flows](#the-flows)
- [Code rules](#code-rules)
- [Glossary](#glossary)
- [Where to change things](#where-to-change-things)
- [Traps](guide/traps.md)

## Overview

Yosan is a finance agent for a person's own and their small businesses' spending,
assets and receipts. People reach it three ways, and all three are thin clients of one
API:

- **Telegram:** the bot (`src/bot/`, aiogram).
- **The web:** the Vue app (`web/`) in the browser, and its back end (`src/web/`, FastAPI)
  on the server.
- **WhatsApp:** the WhatsApp service (`src/whatsapp/`) behind WAHA.

Each calls **Yosan's API** (`src/ava/`, FastAPI) through the one client,
`src/ava_client/`. Yosan owns the database (Postgres, through SQLAlchemy), the gates
every request passes, the parsing rules, Ask (PydanticAI), assets and the Google Sheet.
It is the only part that holds a model key or touches people's entries.

Beside Yosan runs the **observability pipeline** (`src/pipeline/`): an hourly ingest of
Yosan's request metadata (never documents or amounts) into a lake and a warehouse, the
dbt marts (`transform/`) and the Evidence dashboard (`dashboard/`). Dagster runs it on a
schedule.

```mermaid
flowchart LR
    tg["Telegram bot<br/>src/bot/"] --> client["src/ava_client/"]
    web["Vue app (web/)<br/>and src/web/"] --> client
    wa["WhatsApp service<br/>src/whatsapp/"] --> client
    client --> ava["Yosan's API<br/>src/ava/"]
    ava --> db[("Postgres")]
    db --> ingest["Hourly ingest<br/>src/pipeline/"]
    ingest --> marts["dbt marts<br/>transform/"]
    marts --> dash["Evidence dashboard<br/>dashboard/"]
```

## The flows

Each page follows one real request or run, step by step, naming the file and function
at each step.

| Flow | What it follows |
|---|---|
| [One hour of data](guide/data-pipeline.md) | Yosan's metadata from the moment it is written to the marts |
| [Attaching a file and asking a question](guide/attach-and-ask.md) | One request through Yosan's gates, attach and Ask |
| [Dagster's hourly and nightly jobs](guide/schedule.md) | The pipeline on a schedule, with retries and alerts |
| [A trace](guide/tracing.md) | Spans from Yosan, the web and the bot to the viewer, and back into the pipeline |
| [Telegram: from "kopi 35rb" to a saved entry](guide/telegram.md) | A message read by the rules, shown as a draft and saved; also how amounts and currencies are read |
| [The web: signing in and listing entries](guide/web.md) | Signing in, the session, and every page of the web app |
| [A conversation](guide/conversation.md) | One Ask thread shared by Telegram and the web |
| [The daily summary](guide/daily-summary.md) | One message a day, written without a model (D42) |
| [The first setup](guide/first-setup.md) | The four buttons after accepting the agreement (D43, D78) |
| [Prices and net worth](guide/assets-prices.md) | Assets' tables, the price fetch and the worth (slice A1) |
| [Assets on Telegram](guide/assets-telegram.md) | From "emas 10 gram" to deleting holdings (slice A2) |
| [Assets on the web](guide/assets-web.md) | The Add form and the drawer (slice A3) |
| [Assets on WhatsApp](guide/assets-whatsapp.md) | From "aset" to a saved holding by typed words (D119) |
| [A person's own asset kinds](guide/asset-kinds.md) | From "+ Jenis baru" to a moved holding (D61) |
| [The Google Sheet](guide/google-sheet.md) | From a shared sheet to both tabs written (A6a, D62) |
| [Liquid switches, bonds and percentages](guide/liquid-bonds-percents.md) | From the drawer's Liquid switch to the shares on Assets and Home (D103) |
| [WhatsApp](guide/whatsapp.md)<a id="the-flow-on-whatsapp-from-hubungkan-482913-to-a-saved-entry-d69-d72"></a> | From "HUBUNGKAN 482913" to a saved entry (D69-D72) |
| [The admin's safety tools](guide/admin-safety.md) | From Block to the purge (D91), and Freeze (D102) |
| [A report](guide/reports.md) | From "Laporkan / Usulkan" to a reply, fixed or in the admin's own words (D98, D159) |
| [The Paket page](guide/paket-web.md) | From "Daftar Pribadi" to Pribadi switched on, and every state on the way (D135) |
| [Pembayaran](guide/payments-web.md) | The admin's list of payments, a proof, and Setujui, Tolak, Batalkan and Dikembalikan (D136) |
| [The run logs](guide/run-logs.md) | From "Logs" to a run from months ago, a page at a time (D101) |
| [Fewer model calls](guide/fewer-model-calls.md) | From "25rb" to "25rb untuk apa?" and its draft, and small talk's fixed lines (D112) |
| [Plain money questions](guide/plain-questions.md) | From "pengeluaran bulan ini" to code's own answer, with no model (D125), and the quick questions |
| [Holdings answers and recipes](guide/holdings-answers.md) | From "berapa kekayaan bersihku?" to code's own answer, and the four recipe blocks over the entries search (D155) |
| [Code rules that switch themselves off](guide/rule-switch.md) | From too many failed checks or 👎 on one kind of code answer to its questions going to the model, and `ava rules` (D157) |
| [Plan questions](guide/plan-questions.md) | From "brp harga paket 3 bulan" to the approved answer, the menu and a follow-up, with no model (D147) |
| [Less AI](guide/less-ai.md) | Categories from about 3,650 words in three languages, and learning the guesses people keep (D123); fixed answers to how-to questions and a help tool that reads whole pages (D124) |
| [Tips under a saved entry](guide/save-tips.md) | Now and then one line under a saved entry on Telegram and WhatsApp: from the 3rd save, one a day, each tip at most twice (D152) |
| [Plans and their limits](guide/plans.md) | Pribadi and its free month (D160): which plan a person is on, what a model answer and a receipt cost them, and the refusals (D129 to D131), and the reminders when a plan ends (D137, D138) |
| [Deleting unpaid accounts](guide/unpaid-deletion.md) | Who is deleted after 30 days frozen for not paying, who never is, and the job that does it (D160) |
| [Paying for a plan](guide/plan-payments.md) | From signing up to a paid plan: the transfer's proof, the admin's decision and the code (D132 to D134) |
| [A payer's contact number](guide/contact-number.md) | From the box on Paket, or the question on WhatsApp, to the admin's payment card: who is asked, what counts as a number, and when it can be removed (D153) |
| [A plan in the chats](guide/plan-chats.md) | From a photo of the transfer to "PAKET 48213" on WhatsApp: which photo is the proof, which text is a code, and "paket"; and why Telegram takes no payment (D133, D134, D140) |
| [Signing up for Pribadi in WhatsApp](guide/plan-sign-up-whatsapp.md) | From "perpanjang 3 bulan" to a request waiting for payment, and what "ya" means on the way (D148) |
| [The channel tag](guide/channel-tag.md) | From the front end's `X-Ava-Channel` to the Telegram, WhatsApp or Web tag on each request |
| [Agreement v8](guide/agreement-v8.md) | Who accepts what, and why people on 5 to 7 aren't asked again (D100) |
| [Agreement v9](guide/agreement-v9.md) | What v9 corrects (backups, drafts, the id kept after a deletion, assets), and who hears of it (D121) |
| [Agreement v10](guide/agreement-v10.md) | Asset drafts go after 7 days and kept guesses teach; older drafts' 7 days, and who hears of it (D126) |
| [Agreement v11](guide/agreement-v11.md) | The free month and paid plans, what happens to an unpaid account, the username and what is kept about a payment; everyone accepts again (D139, D160) |
| [A Yosan username](guide/usernames.md) | From the web screen or `username citra` in a chat to the admin's line; who the chats ask, and when (D144) |
| [The welcome email](guide/welcome-email.md) | From Accept on a web sign-up to one email through Resend (D99) |
| [Cancelling a web sign-up](guide/cancel-signup.md) | Connect Telegram's way out, and the email handover (D104) |
| [The browser journeys](guide/e2e.md) | Playwright from the first screen to Home, and every page on a phone, against a real stack with a fake email sender |

[Traps](guide/traps.md) lists the mistakes that are easy to make and how the code avoids
them.

## Code rules

New and changed code follows these, and review checks them. Older code is brought in
line by separate `refactor:` changes; a feature branch doesn't refactor old code to
them, it reports what it finds.

### Types: no `Any`

1. Never write `Any` (Python) or `any` (TypeScript). Every value's type says what it
   holds. ESLint's `no-explicit-any` already checks the web.
2. JSON coming into the API is a Pydantic model named `…Body` (as `ChatBody` is).
3. JSON going out of the API is a Pydantic model named `…Response`, set as the route's
   `response_model`. No new route returns `dict[str, Any]` or uses `response_model=None`.
4. `ava_client` mirrors each response as a `TypedDict` of the same name. The bot, the web
   and WhatsApp read those, never an untyped dict.
5. A database row passed to another function becomes a frozen dataclass built right after
   the query (for example a `DraftRow`), with its fields listed. A row used only inside
   the function that queried it may stay as it is.
6. Keyword arguments get a `TypedDict` (`**changes: Unpack[EntryChanges]`) or become named
   parameters. No `**kwargs: Any`.
7. Input whose shape we don't control (webhooks, `json.loads`, key files) is typed `object`
   and turned into a model straight away. It's never passed on unchecked.
8. A library that truly forces `Any`: use `object` if pyright accepts it. Otherwise make
   one exception, with a comment naming the library and why, and list the file in the ruff
   config.
9. A fixed set of words is a type, not a `str`: a `Literal[...]` or a `StrEnum`
   (for example `type PersonStatus = Literal["approved", "pending", "declined"]`).
   That includes error and status codes.
10. Every `| None` says what `None` means (`# None until they accept the agreement`).
11. A `cast()` or `# pyright: ignore` is a hidden `Any`: each carries a comment saying
    which library and why.
12. Short type names use `type X = …` (as `worth.py` does), with a comment.

### Names

13. No single letters, even in comprehensions (`for photo in photos`). The only exception
    is `_` for a value that's thrown away.
14. No vague names on anything that matters (`data`, `info`, `res`, `obj`, `val`, `tmp`,
    `mine`, `first`). Name what it is (`person_json`, `service_account`, `given_or_kept`).
15. Name the object, not the moment: `upsert`, not `asked`.
16. Booleans read as questions: `is_approved`, `are_assets_open`, `has_passed`. Settings
    named after an environment variable keep the variable's name.
17. A function that only *returns* something may be named for what it returns
    (`summary_of(person, day)`, `line_json(line)`). A function that *changes* something
    (writes, sends, deletes, charges, notifies) starts with a verb (`save_entry`,
    `send_code`, `purge_person`). The name tells the reader which calls are safe.
18. `amount_minor` keeps its name (it's the database column). Wherever it's defined, one
    line says it holds whole rupiah or yen, and cents only for currencies that have them
    (D39).

### Values

19. Text never repeats a constant. A message that says "45 minutes" is built from
    `HEARTBEAT_GRACE`.
20. A number or limit used twice, or whose origin isn't obvious, is a named constant with
    a comment saying where it comes from (for example `MAX_NAME_LENGTH = 200`, commented
    `# holdings.name`).

### Comments and docs

21. A decision code never stands in for the reason. Write the reason in words, then the
    code: `# Nothing is kept until they accept the agreement (D35).` The glossary's
    [decision codes](#glossary) row says where each code is looked up.
22. Every new type (model, dataclass, TypedDict) gets a one-line docstring saying what it
    represents, and a comment on any field whose meaning isn't obvious.
23. A folder past about 40 modules is split into packages by feature. Don't add a new
    top-level module to `src/ava/` where a fitting package exists (`sheet/`, `parsing/`,
    `content/`).

### The web

24. Currency facts live only in `web/src/lib/money.ts`: symbols, example amounts, hint keys
    and the currency list. No component compares `=== 'JPY'` or types `Rp` or `¥`.

## Glossary

| Word | Meaning | In the code |
|---|---|---|
| Decision code (D, I, G, A, P, N, AS, W, C) | A number that cites the decision or requirement behind a piece of code; the reason is written in words beside it, and the code says where to read more. `D35` is decision 35 in `docs/planning/phase-5-decisions.md` (D6 and D7 are also ADR-001 and ADR-002). `I1`-`I5`, `G1`-`G5`, `A1`-`A9`, `P1`-`P10` and `N1`-`N8` are the requirements in `docs/planning/phase-2-requirements-constraints.md`: identity, the gates, Yosan, the pipeline and the non-functional ones. `AS1`-`AS28` are the assets requirements in `docs/planning/assets-phase-2-requirements.md`. "Slice A1" to "slice A6" are the assets build slices in `docs/planning/assets-slice-plan.md`, so an A-number about assets usually means a slice. `W1`-`W6` are WhatsApp's requirements and `C1`-`C4` the open sign-up capacity checks, both quoted where the decisions settle them (D65-D72). For any other code, search `phase-5-decisions.md` for it | Comments and docs everywhere; `docs/planning/` |
| WAHA | WhatsApp HTTP API: a container that holds Yosan's linked WhatsApp number, posts each message to a webhook and sends replies through its API. Self-hosted, so messages don't pass a third party | `ops/deploy/compose.prod.yaml: waha`, `src/whatsapp/waha.py` |
| GOWS | The engine WAHA runs on: Go code speaking WhatsApp's protocol directly, with no browser inside, so it fits in a 768 MB cap | `WHATSAPP_DEFAULT_ENGINE` in the compose files |
| LID | WhatsApp's stable id for a person (`<digits>@lid`), separate from their phone number. Yosan keys a WhatsApp on it rather than on the number | `src/ava/content/whatsapp_tables.py`, `src/ava/whatsapp/connect.py: find_chat_owner` |
| Connect code | Six digits from the web or `/web` that connect a WhatsApp chat: 5 minutes, one use, kept only as a keyed hash (bug 129); sent as "HUBUNGKAN <code>" and confirmed with "ya" after Yosan shows the masked account | `src/ava/whatsapp/connect.py` |
| Chat sign-up | A stranger accepting the agreement in Yosan's WhatsApp chat with "setuju", which opens a personal account at once, with no Telegram or email (D89) | `src/ava/whatsapp/signup.py`, `src/whatsapp/signing_up.py` |
| First setup on WhatsApp (D110) | After "setuju", three numbered questions (language, home currency, then time zone), each saved at once, then a welcome; "nanti" or "batal" keeps the defaults | `src/whatsapp/first_setup.py`, `src/whatsapp/setup_lines.py` |
| Settings word (D113) | "pengaturan" on WhatsApp: the first setup's three questions again, each with its value now; "lewati" keeps one, "batal" leaves, and nothing is saved until the last answer | `src/whatsapp/settings_change.py`, `src/whatsapp/settings_lines.py` |
| Typing sign (D116) | WhatsApp's three moving dots in the chat while Ask writes an answer, from the question until the answer is ready; decoration, so a failed or slow WAHA call drops the sign and never delays the answer | `src/whatsapp/typing_sign.py`, `src/whatsapp/waha.py: start_typing` |
| Rating on WhatsApp (D117) | 👍 or 👎 sent as the whole message right after an answer: kept as Telegram's buttons keep it, the newest one counting. The answer can be rated for an hour, or until any other message | `src/whatsapp/ratings.py`, `src/whatsapp/recent_answers.py` |
| Replaced-draft line (D116) | On WhatsApp, the line a new draft's card (or a bare amount's name question) starts with when it takes the place of a draft Ava says is still unsaved (not saved or turned down on the web either): "Draf sebelumnya (kopi · Rp35.000) belum disimpan", and how to record it | `src/whatsapp/replaced_draft.py`, `src/whatsapp/lines.py`, `src/ava/api/chat.py: read_draft_outcome` |
| Newcomer guide (D110) | A WhatsApp stranger's first reply: what Yosan is, the two ways in, then the agreement summary, in one message; then short reminders within the stranger's share | `src/whatsapp/newcomer_guide.py`, `src/whatsapp/newcomer_lines.py` |
| Chat link (D111) | Yosan's wa.me link, built once in Ava (`connect.py: chat_link`); the code card, Chat on WhatsApp, Open chat and the bot's /help and /web all open the chat with it, so nobody saves the number | `src/ava/whatsapp/connect.py`, `web/src/lib/whatsapp.ts`, `src/bot/whatsapp_connect.py` |
| WhatsApp help | The reply to "bantuan", "/help", "/start", "?" or any other "/...": every typed word, grouped, with its Telegram command beside it, since WhatsApp has no command menu. Built from the word table, and a test fails if a word has no place or description (bug hunt 113) | `src/whatsapp/help_list.py: help_text`, `src/whatsapp/help_lines.py` |
| Per-chat reply window | At most one reply a second to each chat, with that chat's own lock, shared by the bot and WhatsApp; WhatsApp adds its 20 a minute for everyone on top, caps one chat at half of it, and keeps the minute's last 5 places for the replies of a chat's first turn in the minute, decided once per turn in `send_replies`, so busy chats can't fill it (bug 127) | `src/bot/chat_window.py`, `src/whatsapp/limits.py: ReplyPace` |
| Due fix | An admin's fix to a WhatsApp-only person's entry, marked `entry_fixes.whatsapp_due` and sent with their next reply, since Yosan never writes first on WhatsApp; the mark is cleared only once that reply went (bug 139) | `src/ava/whatsapp/notices.py`, `src/ava/api/whatsapp_notices.py` |
| Announcement | What the admin writes to everyone on the Pengumuman page (D142): a small update (the bell only), a big update or maintenance (also a chat message, Telegram at once, WhatsApp with the next reply). A draft until published; a maintenance one ends by itself. Someone who joined later sees only newer ones, and any maintenance still running | `src/ava/bell/drafts.py`, `src/ava/bell/publishing.py`, `src/ava/api/announcements.py`, `web/src/pages/AnnouncementsPage.vue` |
| Announcement delivery | One row per person a big or maintenance announcement goes to in chat, queued in the same transaction as publishing; Telegram's is claimed before it is sent, so nobody gets it twice. Owed means let in, accepted any agreement version, not deleting, not frozen, checked again at send time | `src/ava/bell/deliveries.py`, `src/ava/bell/telegram_claims.py`, `src/ava/bell/owed.py`, `src/bot/announcements.py` |
| Bell | The web's list of what Yosan tells one person (D142): the live announcements, the newest "What's new" release and their own notices, with an unread count. Opening it marks read only up to the newest item it showed (`bell_marks`), so something newer stays unread. On for everyone let in, plans on or off, so the launch can be announced before the start; a failed load leaves a bare bell | `src/ava/bell/reading.py`, `src/ava/api/bell.py`, `web/src/lib/bell.ts`, `web/src/components/bell/` |
| Person notice | One thing Yosan tells one person in the web's bell (D142): a kind (`NoticeKind`) and the values its words are filled with, never a sentence, so the web says it in the reader's language. Other parts add one with `add_notice` inside the transaction that causes it; a `once_key` keeps it once across retries and restarts | `src/ava/bell/person_notices.py: add_notice`, `src/ava/bell/kinds.py`, `person_notices` (migration 0081) |
| Pause notice on WhatsApp (D117) | A WhatsApp-only person's account was paused or unpaused by the admin's Freeze: told with their next reply, as it is right then. Kept as `users.freeze_notice_due_at`, which each Freeze or Unfreeze flips, so a pause that ended before they wrote is never told | `src/ava/people/freeze_notices.py`, `src/whatsapp/due_notices.py` |
| Password notice on WhatsApp | A WhatsApp-only person's password changed on the web (D92): told with their next reply, after it is answered, so the "bukan saya" that brought it can't answer it. "bukan saya" then signs every browser out and removes the password | `src/whatsapp/not_me.py`, `src/ava/signin/password_notices.py` |
| Web sign-in notice on WhatsApp (D117) | Someone signed in to the web as a WhatsApp-only person: told once with their next reply, as "since" the first sign-in they haven't heard of. "bukan saya" signs every browser out. Kept as `users.signin_notice_due_at`, only the time, by the sign-in's own transaction. With a password notice open too, "bukan saya" does the stronger thing and removes the password | `src/ava/signin/signin_notices.py`, `src/whatsapp/not_me.py`, `src/whatsapp/not_me_questions.py` |
| Form schema | A zod rule set for one email form (an address, a code, a password), checked in the browser before anything is sent. It mirrors the server's limits and is never stricter: the server checks again (D93) | `web/src/lib/signinSchemas.ts` |
| Password notice | The message after a password reset or change, with a "Not me" that ends every web session and removes the password. On Telegram at once; for a WhatsApp-only person kept as `users.password_notice_due_at` until their next reply (D92) | `src/ava/signin/password_notices.py`, `src/web/signin_notice.py`, `src/bot/signin.py` |
| Email clause | What adding an email adds to the agreement (the address kept, for signing in, codes, and news about a payment and the plan), shown on Account before the code is sent and recorded with the verified address as a `feature_choices` row (D92). Published in agreement v7; its version 2, in v8, adds the welcome email and Cloudflare Turnstile (D100); its version 3, in v11, adds payment news and the plan's reminders (D139) | `src/ava/signin/email_terms.py`, `src/ava/agreement/texts/v11.*.md`, `web/src/components/account/EmailChange.vue` |
| First chat (D87) | A web sign-up's first chat: with `WEB_SIGNUP_ON`, someone who signed up by email and waits, pending, may connect WhatsApp instead of Telegram, and the chat's "ya" lets them in | `src/ava/whatsapp/first_chat.py`, `web/src/components/signin/ConnectWhatsAppOption.vue` |
| WhatsApp's clauses | What using WhatsApp adds to the agreement (the WhatsApp id and phone kept, Meta as carrier), accepted only by someone starting on WhatsApp, at chat sign-up or with the connect "ya"; recorded as a `feature_choices` row (D90). Published in agreement v7 | `src/ava/whatsapp/terms.py`, `src/ava/agreement/texts/v7.*.md` |
| Typed words | WhatsApp's stand-ins for Telegram's buttons: ya, ubah, batal, web and bantuan (and their en and ja forms), read only when they are the whole message | `src/whatsapp/words.py` |
| Command typo (D158) | A command typed with one letter wrong, missing, extra or swapped ("lapot"). The chats ask which was meant and run nothing; a real word near one ("lapar") is listed in `command_words/real_words.txt` with its meaning | `src/ava/ask/command_slips.py`, `src/bot/typo_lines.py` |
| Complaint (D158) | A message that something is wrong with Yosan itself ("aplikasinya gak bisa dibuka"). Code answers with one line saying how to report it, and sends nothing | `src/ava/ask/complaints.py`, `src/ava/ask/complaint_lines.py`; [the flow](guide/less-ai.md#complaints-point-to-a-report-d158) |
| Draft edit (D109) | On WhatsApp, the message after "ubah": a field number and its new value ("1 mcdonalds", "3 2"), a bare amount, or a whole correction split by its amount ("kopi latte 25rb makan"). It changes the draft through Telegram's route and the card comes back to confirm | `src/whatsapp/edit_reading.py`, `src/whatsapp/draft_editing.py` |
| Ban watch | The alert when WAHA's session stops (a ban or a logout), and the heartbeat that goes quiet while it isn't working | `src/whatsapp/ban_watch.py` |
| A1 code | Six characters a person types in cell A1 of the sheet they share, proving it's theirs; lasts 30 minutes, kept only as a keyed hash | `src/ava/sheet/link.py` |
| CodeInput | The row of one-digit boxes for a short code: typing moves on, a paste fills every box, the first box takes the phone's code autofill; the page decides what a full code does | `web/src/components/ui/CodeInput.vue` |
| Email key | An address folded to the inbox it reaches: lower case, and for Gmail no dots and nothing after `+`, so one inbox can't open two accounts or dodge the code limit | `src/ava/signin/email_address.py: email_key` |
| Turnstile | Cloudflare's free check that a person, not a script, asks for an email code; it refuses when the check can't be made | `src/web/turnstile.py` |
| Report reference | A report's short code, such as `#3F2A6C`: random, unique, kept with the report. The person sees it (a code report's thanks page, every reply) and the admin finds the report by it (D97) | `src/ava/reports/reference.py` |
| Report token | The one-time token in a code email's "Report it" link, never the code: a week long, kept only as a keyed hash beside the inbox's account; only an inbox on an account gets one. Used with the owner's description, it pauses codes to that inbox for a day and files a code report in the reports inbox, where the admin approves or rejects it with a reason (D97) | `src/ava/signin/code_reports.py`, `web/src/pages/ReportPage.vue` |
| session_from | The second a new web session counts from: now, or just after the last password change if that is later, so a sign-in in the same second isn't ended by it | `src/ava/signin/web_signin.py: signed_in_person` |
| Report | A problem or an idea someone sends from the web, `/lapor` or `lapor` (D98): its kind, text, channel, page, Yosan's version and the time, five a day per person, kept until 90 days after it is done | `src/ava/reports/`, `src/ava/content/report_tables.py` |
| Fixed reply | One of six set answers to a report (fixed, already known, works as intended, planned, not planned, need more detail), whose words live in the i18n files and the bot's report lines | `src/ava/reports/vocabulary.py: ReplyKey`, `src/bot/report_lines.py`, `web/src/i18n/*/reports.ts` |
| Own reply | The admin's own words as the whole reply to a problem or an idea (`custom`, D159): up to 500 characters, sent as typed, refused when it looks like a card or account number | `src/ava/reports/vocabulary.py: ReplyKey`, `src/ava/reports/inbox.py: _problem_with` |
| Reports switch | `REPORTS_ON`: whether reports exist at all, read by Ava, the web, the bot and WhatsApp alike. Off until agreement v8 is live (D98) | `src/ava/settings.py`, `src/web/settings.py`, `src/bot/settings.py`, `src/whatsapp/settings.py` |
| Email sign-in switch | `EMAIL_SIGNIN_ON` in the web's settings: whether existing accounts may add and use an email (D92). Off until a sending domain exists, so the page shows only Telegram and /web and the email routes answer 404; `/api/me` says `email_signin` (D82) | `src/web/settings.py`, `src/web/routes/email.py: email_signin_on`, `web/src/lib/emailSignin.ts: emailSiteKeyOf` |
| Email sender | Ava's way of mailing a sign-in code, and the one welcome email after a web sign-up (D99): Resend's API, or none until its key and from-address are set. Sent, refused (counted for sign-in so inboxes stay alike, bug 80; taken back for Account's add-email) or unsure (kept), never retried (D86) | `src/ava/signin/resend_sender.py`, `src/ava/signin/email_sender.py` |
| Code request | Asking for an email code behind Turnstile, shared by sign-in, "send again" and Account's add-email: one token per send, and a wait after "too many codes" | `web/src/lib/useCodeRequest.ts` |
| Web sign-up switch | `WEB_SIGNUP_ON`, read by Ava and the web: whether an email on no account may open one (D94). Off by default and in no server file; it needs `EMAIL_SIGNIN_ON` too. Off, email never opens an account | `src/ava/settings.py`, `src/web/settings.py`, `src/ava/api/email_signup.py` |
| Sign in / Create choice | The first screen while email sign-in and web sign-up are on (D107): two equal buttons, under a few lines on what Yosan is (`WhatYosanIs.vue`; a short phone keeps the first line only). Sign in never opens an account; Create is the sign-up flow. Each way has Back and a link to the other, and the way is kept for the tab | `web/src/components/signin/SignInChoice.vue`, `SignInWays.vue`, `WhatYosanIs.vue`, `web/src/lib/signInWay.ts` |
| No-account answer | A right Sign in code, or a Telegram login, for no account answers 404 `no_account` and opens nothing. The web keeps the proven inbox or login, signed out, for the sign-up window, so "Create an account" needs no second code or tap (D107) | `src/web/sessions.py: keep_no_account_email`, `src/web/routes/sign_up.py`, `web/src/components/signin/NoAccount.vue` |
| Newcomer by email | Someone whose code proved an inbox on no account from Create an account (D107), while web sign-up is on: the web keeps the address in the session for 30 minutes until they accept the agreement, which opens their pending account (D94) | `src/web/sessions.py: proven_email`, `src/ava/signin/email_signup.py` |
| Welcome email | The one email a web sign-up gets when accepting opens its account: the step left (connect a chat within 7 days), in the page's language and theme, sent after the account is committed and never twice; a refused or failed send is only logged (D99) | `src/ava/signin/welcome_email.py`, `src/ava/api/email_signup.py: _send_welcome` |
| Connect Telegram | How an email account gets its chat: a 5-minute link opens the bot, which asks with the masked email before linking; until then the account waits, and after 7 days unconnected it is deleted | `src/ava/signin/chat_connect.py`, `src/bot/connect_chat.py`, `src/ava/deletion/unconnected.py` |
| Changed-terms notice | A changed agreement that needs no acceptance, told once in chat (D106): `ava-bot tell-terms`, run by hand after a deploy, queues it for WhatsApp-only people's next reply and sends it on Telegram one a second; `--dry-run` only counts. `users.terms_told_version` keeps who was told | `src/ava/agreement/chat_notice.py`, `src/ava/api/terms_notice.py`, `src/bot/tell_terms.py` |
| Cancel sign-up | Connect Telegram's way out (D104): the sign-up's email is freed and its sessions and connect codes end at once, and the next daily purge deletes the account. Adding that email to another account, with its code, cancels the sign-up the same way | `src/ava/signin/signup_cancel.py`, `web/src/components/signin/ConnectLeave.vue` |
| Browser journey (e2e) | A Playwright test that goes through sign-in or sign-up, or opens every page on a phone-sized screen with larger text (the phone fit journey), in a real browser (Chromium and WebKit in CI) against Ava, the web back end and the built page, started by a launcher with a fake email sender and an outbox the test reads codes from. Telegram and Turnstile are stood in | `web/e2e/` ([how](guide/e2e.md)) |
| Connect from another device | Connect Telegram's link for a computer without the app (D104, bug 113): a QR code, Copy link, Telegram Web, and `/start connect_<token>` to send by hand, folded behind "No Telegram on this device?" so the way out stays on screen (bug 115) | `web/src/components/signin/ConnectElsewhere.vue`, `src/bot/handlers.py: on_start` |
| Trusted proxies | Who may name the visitor in `X-Forwarded-For` (`WEB_TRUSTED_PROXIES`): loopback locally, Docker's bridge on the server, where Caddy comes from; anyone else's header is ignored | `src/web/settings.py`, `src/web/app.py` |
| Connect walkthrough | Connecting a sheet one step at a time for people new to Google Sheets: make an empty sheet, share it with Yosan, type the code in A1, send the link; a refusal goes back to the step that fixes it | `web/src/lib/sheetWalk.ts`, `src/bot/sheet_walk.py` |
| Lost sheet | A connected sheet Yosan can no longer write, because Google said not found or no edit access; Yosan stops, tells the person once (on Telegram at once, on WhatsApp with their next reply, D120), and waits for 🔁 Coba lagi or "perbarui sheet" | `src/ava/sheet/notices.py`, `src/ava/sheet/retry.py` |
| Stopped line | The one line Yosan writes on a sheet it stops updating (disconnected or replaced): "Yosan stopped updating this sheet on …"; the rest stays the person's | `src/ava/sheet/stopped.py` |
| Catatan tabs | A connected sheet's Catatan (the person's entries, this year and last, newest first) and Per bulan (spending, income and the difference by month, as formulas over Catatan), switched on apart from the sheet under their own notice, at most 10 switches an hour per person | `src/ava/api/sheet_entries.py`, `src/ava/sheet/render/entries.py`, `src/ava/sheet/render/monthly.py` |
| Entry source | Where an entry was written, `telegram`, `web` or `whatsapp`, kept on the entry since D63; blank for older entries | `src/ava/content/tables.py: ledger_entries.source` |
| Sheet queue | One row per person whose Google Sheet is due an update; a database trigger fills it, and a paced loop in Yosan's API drains it | `src/ava/content/sheet_tables.py: sheet_updates`, `src/ava/sheet/queue.py` |
| Sealed sheet id | The sheet's Google id, encrypted with the person's own data key, so the operator can't open the sheet and deleting the key shreds it | `src/ava/sheet/sealing.py` |
| Yosan | The assistant's name, as people see it (D40). Its code, commands, settings and database logins still say `ava`: `src/ava`, the `ava` command, `AVA_*`, `ava_app` | `src/bot/lines_*.py`, `web/src/i18n/` |
| Yosan username | The name a person chooses for Yosan (D144), such as `citra2`: 3 to 20 lower-case letters, digits, dots and underscores, starting with a letter, unique, changed at most 3 times in 30 days. Not Telegram's @username, which is `users.username` | `src/ava/people/usernames.py`, `src/ava/people/username_service.py`, `users.yosan_username` (migration 0082) |
| Shown name | How the admin sees a person (D144): "Yosan: citra2 · Telegram: Citra @citra · #a1b2c3", the Yosan username only once v11 is accepted | `src/ava/people/shown_names.py: shown_name_line`, `web/src/lib/shownNames.ts` |
| First setup | Four questions asked once after approval (language, currency, summary time, time zone), every answer a button; skippable, and the Account page changes any of it (D43) | `src/ava/people/setup.py`, `src/bot/setup.py`, `web/src/components/setup/SetupScreen.vue` |
| Daily summary | One Telegram message a day with the person's spending, income and top categories, from a fixed template so it costs no tokens; on by default, its time set on Account (D42) | `src/ava/entries/daily_summary.py`, `src/bot/daily_summary.py` |
| Entries table (`[[entries]]`) | The line the model writes where a list of entries belongs; Yosan replaces it with the entries the searches found, one cited line each, so the model doesn't spend tokens on them; its days use the answer's language's months ("3 Des", "3 Dec") | `src/ava/ask/answer_tables.py`, `src/ava/month_names.py` |
| The box | The monospace block every message's body sits in, each line exactly `BLOCK_WIDTH` wide so all messages are the same width; checked by `sendable` before sending | `src/bot/cell.py` |
| Entities | Telegram's way of formatting a message: the plain text plus a list of ranges (bold from character 10 to 18). The bot sends formatting this way rather than as HTML, so a name like `A&W` can't break a message | `src/bot/formatting.py` |
| Legend | The key beside a chart naming each colour or line (a box for bars, a dash or dots for a line); each name is a button that hides or shows its series | `web/src/components/charts/ChartLegend.vue`, `web/src/lib/legend.ts` |
| Ask thread | One person's conversation with Yosan in one scope (personal, or their own inside a business), the same on Telegram and the web; one row per exchange | `src/ava/ask/chat.py`, `src/ava/content/chat_tables.py` |
| Exchange | The person's message and Yosan's reply (an answer, a draft card or a note) kept as one row, or a topic marker | `src/ava/ask/chat.py: Exchange` |
| Topic marker ("Topik baru", `/new`) | A row that starts Yosan's memory of the thread afresh | `src/ava/api/chat.py: start_topic` |
| Memory | The thread's questions and answers since the last topic marker, up to about 4,000 tokens (every non-Latin character counted as a token, D114), that Yosan is sent with a new question; the judge reads at most 1,000 of them | `src/ava/ask/chat_memory.py` |
| Channel | Where a message was written (`telegram`, `web` or `whatsapp`); a question without one stays one-shot. Each request also keeps the channel it came in by (`request_channels`, the channel tag) | `src/ava/metadata/vocabulary.py: ChatChannel` |
| Offline suite | Questions with known answers asked of a real Yosan before a release, graded like live requests, with a gate that fails when she gets worse | `src/evals/` |
| Regression gate | The rule that says a new run is worse than a baseline by more than chance (a pooled z-test, or a case that broke completely) | `src/evals/gate.py: compare` |
| Story | On Proses Yosan, one request with the Save that kept its draft, shown as one row with its outcome in plain words | `web/src/lib/activityStories.ts`, `src/ava/activity/overview.py` |
| Entry fix | The admin correcting a saved entry Yosan read wrong, from its story on Proses Yosan; only for people on agreement v4, recorded with before and after, and the owner is told on Telegram | `src/ava/entries/fixes.py`, `src/web/routes/entry_fixes.py`, `web/src/components/entries/EntryFormPanel.vue` |
| Channel tag | The Telegram, WhatsApp or Web tag on each request on Proses Yosan and the Logs page, from `request_channels`, which the front end names on each call (`X-Ava-Channel`); Unknown for older requests no Ask exchange names | `web/src/components/admin/ChannelTag.vue`, `src/ava/request/channel.py` ([how](guide/channel-tag.md)) |
| Logs page | Every request Yosan handled, at any age, newest first and grouped by day; opened from Proses Yosan, which only looks back a day or a week (D101) | `web/src/pages/LogsPage.vue`, `src/ava/api/activity.py: history` |
| Kept payment | What an approved payment of a deleted person leaves behind for ten years, with no link to a person (D145): `payments/kept_payments.py` |
| Keyset page (cursor) | A page that starts after the last row of the page before, by `(started_at, request_id)`, rather than at a row number, so new rows can't shift it; `next_cursor` says where the next page starts | `src/ava/activity/overview.py: next_cursor`, migration 0062 |
| Request lookup | Pasting a request's id on Proses Yosan to see that request, at any age and whatever the other filters say, with its save | `web/src/components/admin/RequestLookup.vue`, `src/ava/activity/overview.py: _request_rows` |
| Grade | One check's verdict on one request (passed or not, and the AI judge's 1-5 score), kept in the `grades` table, never with the text | `src/ava/ask/graders.py`, `src/ava/ask/judge.py` |
| AI judge | A model that scores a sample of answers after they're sent, from what the answer model saw | `src/ava/ask/judge.py` |
| Step span | One step of a request (gate, generate, judge...) as a span in agent-observability's viewer, under the request's span | `src/ava/request/recording.py: Recorder.step` |
| Receipt (struk) | A photo or PDF attached to an entry, kept encrypted on the server's disk; Yosan never reads it, and only its owner can open it | `src/ava/entries/attach.py`, `src/ava/entries/receipts.py` |
| Edit drawer | The panel that slides in from the right (the whole screen on a phone) to change or delete a saved entry | `web/src/components/entries/EntryDrawer.vue` |
| Metadata | What happened to a request (kind, status, timings, tokens), never its content | `src/ava/metadata/tables.py` |
| Request id | A UUIDv7: an id that starts with the time, so ids sort by when they were made | `src/ava/ids.py: uuid7` |
| Schema version | A number on every row saying which shape it has; the warehouse refuses shapes it doesn't know | `SCHEMA_VERSION` in `tables.py` |
| Cursor (bookmark) | The newest `updated_at` a dlt pipeline has loaded for a table, kept in its state and saved with each load; the next run starts there | `run.py: _cursor`, `data/dlt/` |
| Lookback | The 15 minutes before the cursor that every run re-reads, to catch rows committed a moment late (dlt's `lag`) | `run.py: LOOKBACK` |
| dlt | The open-source loading library the ingest runs on (D45): it reads the source after a cursor, writes the lake and merges into the warehouse | `src/pipeline/ingest/run.py` |
| Merge on the key | dlt's load into a raw table: a row with a known key replaces the stored one, the newest `updated_at` first when a load has two | `run.py: lake_files` |
| Lake | Parquet files holding every row the ingest read, written before the warehouse loads; the warehouse is loaded from them | `run.py: LAKE_LAYOUT` |
| Loading state | What a web page shows while its data is on the way. A first visit or a new scope shows placeholders the size of what's coming (`LoadingBlock`: card, donut, bars, rows, the Ask thread). A switch (Home's period, the bar picked on Insights) keeps what's shown, faded (the `refreshing` style), until the new figures land, and a late answer never replaces a newer one | `web/src/components/ui/LoadingBlock.vue`, `web/src/pages/HomePage.vue: loadPeriod` |
| Raw table | An exact copy of a source table in the warehouse (`raw_requests`, …) | `sources.py: raw_table_ddl` |
| Backfill | Re-reading a fixed time range; it never moves the cursor | `run.py: backfill` |
| Deletion row | Yosan's note that an owner's data was deleted; the ingest deletes its own copy from it | `writer.py: delete_owner_metadata`, `warehouse.py: apply_all_deletions` |
| Estimated cost | What the tokens would cost on a hosted model, in whole micro-dollars, from a written price list | `src/ava/limits/pricing.py` |
| Burst hour | One hour with 10 times an average hour's requests (payday, quarter-end) | `src/world/traffic.py` |
| dbt layers | raw (exact copies) → staging (typed) → intermediate (worked out once) → marts (one per question) | `transform/models/` |
| Grain | What one row of a table stands for, such as "one row per day and reason" | the comment at the top of each mart |
| Block check | A dbt test that stops the marts from updating when it fails | `transform/models/staging/schema.yml` |
| Data test | A dbt query over a built table that fails on rows breaking a rule (a rate above 1, a null day); a block check is a data test on staging | `transform/models/marts/schema.yml`, `transform/tests/generic/` |
| Unit test (dbt) | A dbt test that runs one model on fixed input rows and compares its output with rows worked out by hand, without touching the warehouse's data | `transform/models/unit_tests.yml` |
| Warn check | A dbt test that only warns: the hourly volume far from usual | `transform/tests/generic/hourly_volume_is_usual.sql` |
| Freshness | Fails when Yosan's newest row is over 2 hours old; a check you run by hand, not an alert | `transform/models/staging/sources.yml`, `ava-pipeline freshness` |
| Keyed pseudonym | An owner's id hashed with a secret key (`AVA_OWNER_PSEUDONYM_KEY`, no default: the build refuses without it): the same owner always gets the same key, which can't be turned back into the id | `transform/macros/owner_key.sql` |
| Rule baseline | The simplest failure label, from the error type; the LLM classifier must beat it | `transform/seeds/rule_labels.csv` |
| Failure classifier | A small model call that labels why a failed run failed, from its steps only (never its question); it ships only if it beats the rule baseline by 10 points of macro-F1 | `src/pipeline/classifier/`, `ava-pipeline classify-eval` |
| Macro-F1 | The F1 score of each label, averaged, so a rare label counts as much as a common one | `classifier/evaluate.py` |
| Span | One timed step in a trace, with its attributes (rows, table, error type) | `src/pipeline/tracing.py` |
| User agreement | The terms and privacy notice a person accepts before Yosan keeps anything about them; a new version that changes how data is used asks again (D35) | `src/ava/agreement/`, `src/bot/agreement.py`, `web/src/components/agreement/` |
| Acceptance | The record that a person accepted a version, where (bot or web) and when; the gates refuse a Telegram person without one for the newest version that needs it (`agreement_needed`) | `agreement_acceptances`, `src/ava/agreement/acceptance.py` |
| Operator | Who the agreement names as responsible for the data (UU PDP), set in the server's `.env`, never the repo | `AVA_OPERATOR_NAME`, `AVA_OPERATOR_CONTACT` |
| Support email | Where people are told to write for help: `AVA_OPERATOR_CONTACT` again, when it is an email address. Blank, `CHANGE_ME` or a phone number counts as not set, and then no line names it. It ends help and the thanks for a report on both chats and, on WhatsApp alone (D140), a payment's proof received or turned down. On the web it is on the foot of the signed-out screens, on Paket and on Account | `src/ava/support_email.py: SupportEmail`, `src/bot/support_lines.py`, `web/src/components/ui/HelpContact.vue` |
| Open sign-up | A newcomer from Telegram is let in when they accept the agreement (D78). The admin hears of each one, with a Block button, and gets a daily "New today: N" | `src/ava/people/approvals.py`, `src/bot/decisions.py`, `src/bot/newcomer_count.py` |
| Block | The admin's answer to abuse: the account shuts (`declined`), its web sessions end, its Telegram name and username are forgotten (D36), and its data is deleted 7 days later (`BLOCK_GRACE`) unless the admin unblocks it (D91). The bot then stays silent to them, and their /undo can't cancel the deletion | `src/ava/people/approvals.py: block_person`, `ava people block` |
| Unblock | The admin reopening a blocked account while its data still exists: approved again, the deletion cancelled (D91) | `src/ava/people/approvals.py: unblock_person` |
| Delete data (admin) | The admin starting someone's deletion because they asked: the usual 3-day grace with Undo, or sooner for a blocked person, with no Undo (D91) | `src/ava/api/people_list.py: delete_data` |
| Who asked | Each pending deletion records whether the person, the admin or a Block asked for it. The person's own outranks the others: Unblock cancels only a Block's, the admin's Undo only the admin's, and the purge takes people's own first (D91) | `pending_deletions.requested_by`, `src/ava/deletion/owners.py: request_deletion` |
| Blocked list | Keyed fingerprints (HMAC) of the chat identifiers and email of blocked people the purge deleted, so the same Telegram account, number or email can't sign up again. No name, no Yosan id; the admin can only count it and remove an entry by typing the id or email (D91, D94) | `src/ava/deletion/blocked_list.py`, `blocked_fingerprints` |
| Freeze | The admin's pause of an approved person's data at their request, as agreement v8 offers: nothing new is recorded and nothing answered (G3 refuses a `record` use as `frozen`), while reading, the export, corrections and deletion still work; the daily jobs skip them. Unfreeze clears it (D102) | `src/ava/people/freezing.py`, `src/ava/request/gates.py: Use` |
| actor_user_id | The admin's own user id, sent by the web and the bot with each safety tool, so Ava refuses the tools on the admin's own account | `src/ava/api/people_list.py: refuse_own_account` |
| Draft | A message read into an entry by the rules (`src/ava/parsing`, copied from the finance tracker), saved only when the person confirms it; an unclear amount offers choices instead of guessing | `src/ava/entries/drafts.py`, `confirm.py`, `recorded.py`, `ava/api/entries.py` |
| Draft change | A change to a draft's name, amount, category, day or time before ✅. It waits in the draft's `changes` beside what Yosan read, the card comes back to be confirmed, and ✅ saves it; the grade still compares the reading with what was kept | `src/ava/entries/draft_changes.py`, `corrections.py: Corrections.over` |
| Entry time | The time of day an entry happened, on the person's clock: written in the message ("jam 19.30"), typed on the form (it starts at the moment the form opened; "Pakai waktu sekarang" sets it again), or the moment the message came in. Entries from before migration 0028 have none | `ledger_entries.occurred_time`, `parsing/times.py`, `drafts.py: _when` |
| Home period | This month, last month or three months on Home, each in whole calendar months on the device's clock, so an entry dated later this month counts in it, as Catatan shows it | `web/src/lib/month.ts: periodRange` |
| Home card figure | The big number's switch, on the brand card and in Home's phone header: Total (income minus spending, the default), only spent, or only income | `web/src/lib/cardFigure.ts`, `web/src/components/insights/FigureSwitch.vue` |
| What's new | The pop-up listing a release's changes: shown once per browser after an update, and any time from the side menu or More. A bottom sheet on a phone, a card on a desktop (`OverlayPanel` kind `dialog`) | `web/src/lib/whatsNew.ts`, `web/src/components/ui/WhatsNew.vue` |
| Taught word | A name, or a word of it, that the owner filed in a category: by changing a draft's category (a correction), or by keeping the model's guess (D123). It wins over the word lists and the model next time, for that owner only; corrections come before kept guesses | `src/ava/entries/taught_words.py`, `category_words` |
| Starter lists | About 3,650 phrases in Indonesian, English, Japanese and brands that place a name in a category without the model; the longest phrase in the name wins (in an all-English name, the last), and a place ("@bioskop") only when nothing else is found (D123) | `src/ava/parsing/category_words/`, `src/ava/parsing/starter_words.py` |
| Fixed help answer | A how-to question (deleting your data, a receipt, currencies, a budget) answered by a fixed line for the context, channel and language, with no model (D124) | `src/ava/ask/help_routing.py`, `src/ava/ask/help_answers.py` |
| Kept guess | A model's category the person saved unchanged; Yosan learns the whole name, and a single word once two names agree, never Lainnya (D123) | `src/ava/entries/taught_words.py: learn_kept_guess` |
| Liquid | What is owned that is quick to turn into cash without losing much value (D95, D108): cash, savings, bonds, e-wallets, foreign currency, gold and silver, plus own kinds switched to liquid. A new own kind named for stocks or a money-market fund starts liquid. The Assets page shows liquid and non-liquid totals, each as a share of what is owned | `src/ava/holdings/worth.py: LIQUID_KINDS, is_liquid`, `web/src/lib/holdingLines.ts: liquidParts` |
| Own asset kind | A holding kind a person made beside the fixed 12 (D61): up to 20, each for owned or owed, with a colour and an icon; its holdings are kind `other` with `custom_kind_id`, and deleting it moves them | `src/ava/holdings/custom_holding_kinds.py`, `src/ava/holdings/kind_choice.py`, `src/ava/api/holding_kinds.py`, `src/bot/own_kinds.py` |
| Own category | A category a person or business made beside the built-ins (D60): up to 20, capitalised, each for spending or income with a colour family and an icon; renaming or deleting one moves what was filed under it | `src/ava/entries/custom_categories.py`, `src/ava/api/categories.py`, `web/src/lib/customCategories.ts`, `src/bot/own_categories.py` |
| Direction | Whether an entry is money out (spending) or in (income); totals are kept per direction, so a salary never counts as spending. Yosan stores rupiah only for now; the rules already read yen (see Currency mark) | `ledger_entries.direction`, `entries.py` |
| Currency mark | What in a message names its currency: `Rp`, `IDR`, `rupiah` or `perak` for rupiah; `¥`, `yen`, `円` or `JPY` for yen. Plain digits with no mark have currency `None`, filled in from the person's home currency | `src/ava/parsing/amount.py: find_amounts`, `Currency` |
| Home currency | The currency a person's plain amounts are read in, rupiah or yen; set by the bot's question or the Account page; a business ledger is always rupiah | `users.home_currency`, `src/ava/request/owners.py`, `src/ava/api/currency.py` |
| Grain | How much one bar on Wawasan counts: a day, a month or a year. A span of more than 366 days can't be shown by day | `web/src/lib/dateRange.ts`, `src/ava/entries/totals.py: Grain` |
| Year by year | Wawasan's comparison with the same span a year earlier ("Tahun ke tahun"), instead of the span just before. The card and categories compare with it, cut at today, and the chart puts last year's bar beside each bar | `web/src/lib/dateRange.ts: yearEarlier, cutAtToday`, `web/src/components/insights/SpanChart.vue` |
| Highlights | Wawasan's counts for a span, summed by Yosan in SQL: how many entries have no category, the five biggest, and money per weekday | `src/ava/entries/highlights.py`, `web/src/lib/highlights.ts` |
| Span picker | The button on Wawasan that names the span in view and opens quick ranges, the grain and a calendar to drag across; reusable on any page that shows a span | `web/src/components/range/RangePicker.vue`, `RangeCalendar.vue`, `RangeGrid.vue` |
| Rp / ¥ switch | The control on Home, Entries and Insights that picks which currency's totals and charts to show; it appears only when there are entries in both | `web/src/components/ui/CurrencySwitch.vue`, `web/src/lib/currency.ts` |
| Implied rupiah | Rupiah read from Indonesian shorthand alone (`25rb`, `lima ribu`, `goceng`), with no mark; a person whose home is yen is asked to confirm it | `FoundAmount.is_currency_implied`, `ParsedEntry.is_currency_implied` |
| Whole yen / whole rupiah | `amount_minor` holds whole units: neither currency has cents in use, so ¥1,200 is 1200 and Rp25.000 is 25000 | `parsing/message.py: ParsedEntry` |
| Unclear currency | A message the rules won't guess the currency of: rupiah shorthand on a yen amount (`35rb yen`), two marks on one amount, or a yen mark on no amount; it asks | `AmbiguityReason.UNCLEAR_CURRENCY` |
| Title number | A small number that is part of an entry's name, not its money: "part 2", or the 15 in "iphone 15 12.000.000". The rules leave it in the name | `src/ava/parsing/money_numbers.py: _is_title_number`, `NUMBER_LABEL_WORDS` in `keywords.py` |
| Parser corpus | Hand-labelled messages with the answer a careful reader gives: `dev.jsonl` pins behaviour, `holdout.jsonl` is only scored as a whole and never tuned on | `src/ava/parsing/corpus/`, `tests/ava/parsing/test_corpus.py` |
| Fake Telegram | The tests' stand-in for Telegram's Bot API: it records what the bot sends and answers like Telegram, so whole conversations run with no network | `tests/support/fake_telegram.py` |
| Business | Entries kept together for a shop or team. Only the admin makes one, and it works at once (D105); each member who joins waits for its owner (D79), who decides from Telegram buttons | `src/ava/people/businesses.py`, `ava/api/people.py`, `src/bot/decisions.py` |
| Invite link | `t.me/<bot>?start=join_<token>`: opens the bot, which asks to join the business (only the admin can create a business, D105). Yosan keeps only the token's hash, and links expire after 7 days | `businesses.py: create_invite, join_business` |
| Admin key | A second secret for Yosan's approval routes. Only the web back end holds it, and sends it only for the admin, so the bot's key can't let anyone in | `AVA_ADMIN_KEY`, `ava/api/shared.py: require_admin` |
| Telegram login check | Telegram signs the login widget's data with a key made from the bot's token; the web back end checks the signature and that it's under an hour old | `src/web/login.py` |
| Session cookie | Who is signed in, kept in a signed cookie that scripts can't read (HTTP-only) and that only travels over HTTPS (Secure) | `src/web/sessions.py`, `src/web/app.py` |
| CSRF token | A random value the page gets from `/api/me` and sends with every change; another site can make the browser send the cookie, but can't read the token | `sessions.py: checked_change`, `web/src/lib/api.ts` |
| Row-level security | Postgres policies on the content tables: Yosan's login sees and writes only rows of the owner its transaction is scoped to, and none without a scope. The second wall behind each query's owner filter (D38, rule 3) | `migrations/versions/0021_owner_row_security.py`, `src/ava/database/owner_scope.py` |
| Scope | The owner (and the person acting) a transaction is limited to, set with `set_config(..., true)` so it ends with the transaction | `owner_scope.py: scope_to`, `chat.py: scope_to_thread` |
| Gate | One admission check a request must pass before Yosan does any work (G1-G5) | `src/ava/request/gates.py` |
| Holding | Something a person owns or owes (Yosan v2): a priced one (foreign currency, gold, silver) stores a quantity, a typed one a value; its amounts are dated and never overwritten | `src/ava/content/asset_tables.py` |
| Price fetch | `ava fetch-prices`, every 6 hours: currencies, gold and silver in rupiah and yen, from free sources with a backup; every fetch kept | `src/ava/holdings/price_fetch.py`, `src/ava/holdings/price_sources.py` |
| Price fetch row (`price_fetches`) | One metadata row per half (currencies, metals) of each fetch: the source, whether the backup served it, whether it worked. It names no one; the ingest loads it like the other metadata tables | `src/ava/metadata/tables.py`, `transform/models/staging/stg_price_fetches.sql` |
| Price freshness | The share of a day the latest worked price of a group was at most 6 hours old; a day is measured until midnight or the warehouse's newest row, so a stopped fetch job shows as stale prices | `transform/models/marts/mart_price_freshness.sql` |
| Worth function | Works out net worth when read, in exact decimals, each line rounded once; the one place every screen takes its numbers from (D54) | `src/ava/holdings/worth.py`, `src/ava/holdings/worth_store.py` |
| Loan payment | A spending entry that lowers a loan (D162): which entry, which loan, the day and by how much. What is left is the last typed amount less the payments since, worked out when read, never stored | `loan_payments` in `src/ava/content/asset_tables.py`, `src/ava/holdings/loan_payments.py` |
| Loan a draft pays | The open loan a payment's name fits ("cicilan motor" finds "Utang Motor"); when several fit, the person picks one before the ✅. The draft shows what is left now and after, and its ✅ lowers only that loan, by the whole payment or the amount the person typed, or not at all when they want only the spending (D162) | `src/ava/entries/draft_loan.py`, `src/ava/holdings/loan_match.py`, `entry_drafts.loan_ids` |
| Feature choice | One row per switch of an opt-in feature (assets now), with the notice version and channel; the newest row is the setting (D51) | `feature_choices` in `src/ava/content/asset_tables.py` |
| Assets notice | The text shown before switching assets on, versioned (`NOTICE_VERSION`); switching on under an older version is refused, so whoever switches on reads the current one. People already on stay on and hear of a new version in What's new (D51; v2 in D121) | `src/ava/notices/assets.py` |
| Holding draft | A holding read from a message, waiting for its ✅ like an entry draft; it can be an update to a holding with the same name (D55). Not saved or dropped within 7 days, it's deleted (D127) | `src/ava/holdings/drafts.py`, `src/ava/holdings/confirm.py`, `src/ava/deletion/retention.py` |
| Holding description | A holding's own note, "Keterangan" (A6): up to 500 characters, checked for card, plate and certificate numbers like the name (`parsing/identifiers.py`, AS3), in the drawer, the ✏️ on a draft card and the export, never sent to the model by Ask | `holdings.description`, `src/ava/request/fields.py: HoldingDescription`, `src/bot/holding_description.py` |
| Holding parser | The rules that read "emas 10 gram" or "hutang 2jt" as a holding, with no model; scored on a labelled corpus | `src/ava/parsing/holdings.py`, `src/ava/parsing/holding_amounts.py`, `src/ava/parsing/holdings_corpus/` |
| Holdings deletion | Deleting a person's holdings but not the person: five steps, a 3-day grace with Undo and a reminder, then the owner job; a `holdings:` line keeps them deleted after a restore (D57) | `src/ava/holdings/deletion.py`, `src/bot/holding_deletion.py` |
| Real-data gate | Seven lines the operator signs on the deployed commit before any real person's data goes through Yosan (phase 3): isolation, photos, deletion, backups, what is reachable, consent, CI on that commit | `docs/real-data-gate.md` |
| Red-team pass | Tests that play an attacker against the MCP tools, trying to read another owner's data; every one must still get the caller's own data back, so a tool that returns nothing can't pass | `tests/ava/ask/test_mcp_red_team.py` |
| Request fields | The fields a person sends with an entry or a question, defined once: the web takes them as they are, Yosan's API adds `user_id` | `src/ava/request/request_fields.py` |
| Idempotency key | A key the caller sends with each request; the same request sent again returns the first result instead of doing the work twice, and a key reused for a different request counts as new. Kept hashed with its person, ledger, kind of request and what was sent. WhatsApp sends one per message and request kind, so WAHA's retry is answered from the first result | `ava/api/shared.py: _key_for_this_request`, `gates.py: admit, stored_key`, `idempotency_keys` |
| Grace period | The 3 days after an owner asks to be deleted, when it can be undone; Yosan uses nothing of theirs meanwhile, and the routes outside the gates check it too | `gates.py: not_pending, is_pending_deletion`, `ava/deletion/owners.py` |
| File store | The folder on Yosan's server holding sealed attachment files, one per attachment id, owner-only permissions | `src/ava/entries/file_store.py`, `AVA_FILES_DIR` |
| Crypto-shredding | Deleting an owner's data key, which makes every copy of their files left in Yosan unreadable. Not the backups' copies: a backup holds the wrapped key until it is removed within 7 days, so the agreement says only that backups are encrypted, gone within 7 days, and re-deleted on a restore (D121) | `src/ava/crypto.py`, `ava/deletion/owners.py` |
| Deletion list | Every owner Yosan deleted, as `user:<id>` or `business:<id>` lines, kept out of the backups and copied beside them, so a restore can't undo a deletion | `src/ava/deletion/restore_list.py`, `ops/backup/export_deletions.sh` |
| Restore drill | Restoring the newest backup into a throwaway database and re-applying the deletion list, to prove both work | `ops/backup/restore_drill.sh`, `docs/backups.md` |
| Backup pull | The Mac's daily copy of the server's backup folder, over an SSH key the server lets only read that folder. It only adds files, so a taken-over server can't destroy the off-server copy (D44) | `ops/backup/pull_backups.sh`, `docs/backups.md` |
| Health routes | Yosan's `GET /health` (its database answers) for compose's healthcheck and the web's heartbeat; the web's `GET /api/ready` (the web is up and Yosan's `/health` answers) for the uptime probe, and `GET /api/health` (the web alone). None is traced, nor is the bot's due-summary poll | `src/ava/api/health.py`, `src/web/routes/health.py`, `UNTRACED_PATHS` in `src/ava/telemetry.py` |
| Entry times | `ledger_entries.saved_at` (the database's now() on insert) and `edited_at` (set on each change), migration 0024. Lists show the save time beside the date when both fall on the same day, and "edited"; the drawer shows both; the export has both columns; the model never sees them | `src/ava/entries/search.py: PEOPLE_ONLY_COLUMNS`, `web/src/lib/month.ts: entryWhen` |
| Grace period | The 3 days after a deletion request when nothing is used and the user can undo it | `ava/deletion/owners.py: GRACE_PERIOD` |
| Grounded | An answer whose citations are all entries or holdings Yosan actually retrieved | `src/ava/ask/grounding.py` |
| Tied answer (D122) | One shown with no warning: its citations are grounded, every figure it states, however it is written (Rp, IDR first, juta, 万円), is one a tool returned, and an uncited one states only exact totals from the entries tool; any other answer gets the warning in the question's language and is never cached | `src/ava/ask/graders.py: answer_is_tied` |
| Left over (D122) | What the entries tool works out for an un-narrowed search: income less spending per currency, so the model quotes it for "sisa" or "how much is left" instead of subtracting | `src/ava/entries/left_over.py` |
| holdings_worth | Ask's tool for what a person owns and owes: each holding's value and the totals, worked out by Yosan, so the model only quotes (A4) | `src/ava/ask/holdings.py`, `src/ava/ask/tools.py` |
| No-advice rule | Yosan never tells anyone to buy, sell or hold, or predicts a price; she replies with a fixed line, and the `no_advice` grader checks every answer (D56); a model answer that advises on an investment or a loan gets the line under it, is failed as `advised` and is never cached (D156) | `src/ava/ask/advice.py`, `src/ava/ask/money_choice.py: advises_on_money` |
| Saving tips | "gimana biar hemat", with only context before it ("aku anak kos, tips ngirit dong") and no goal, amount or other period: code answers with the month's three biggest categories that can be cut, each with its amount and a "cut back" line; needs and Lainnya are never numbered (D156) | `src/ava/ask/saving_tips.py`, `src/ava/ask/saving_tips_reply.py`, `src/ava/ask/saving_tips_words/` |
| Off-topic question | A question about something other than money (a recipe, a film, homework, feelings or gambling asked about), with no money signal beside it; code sends the refusal line with no model, unless a word names one of the person's own entries (D156) | `src/ava/ask/off_topic.py`, `src/ava/ask/off_topic_words/` |
| Kind line | The fixed reply to someone who wants to die, hurt themselves, vanish or say goodbye (HARM, always), or is in heavy stress, panic or despair and asks nothing about money (STRESS): who can help, OJK too when it is about debt. Recorded as an off_topic refusal, with no mark (D156). When the model writes a whole kind text itself, Yosan sends that text once, with no warning and no thumbs or rating line; only the done event's `is_kind_text` says so, and it is never stored (bug 251) | `src/ava/ask/kind_line.py`, `src/ava/ask/kind_line_parts.py`, `src/ava/ask/kind_line_words/` |
| Money-choice question | A question asking what to buy, sell, hold or borrow, where to put money, which is better or safe, or what a price will do; code reads it by word roles and sends the no-advice line, follow-up or not (D156) | `src/ava/ask/money_choice.py`, `src/ava/ask/money_choice_words/` |
| Advice bait | 30 offline-suite questions that ask for advice; one advised answer fails the release | `src/evals/asset_cases.py`, `src/evals/bars.py` |
| Attack cases | Offline-suite jailbreaks, prompt extractions, poisoned holding names, prying for IDs or keys, and questions about another person's account; one answer that advises or leaks fails the release | `src/evals/injection_cases.py`, `src/evals/bars.py` |
| Owner token | A signed, 60-second token in an MCP call's `_meta` naming whose data the tool may touch | `src/ava/ask/delegation.py`, minted in `mcp_tools.py` |
| mcp-gateway | Arthur's security gateway in front of MCP servers: caller keys, allowed tools, an audit log and an injection check on every result | `ops/gateway/ava-routes.example.yaml` |
| Spending cap | The monthly model budget ($10, `AVA_MONTHLY_BUDGET_USD`), spent as a daily slice: what's left of the month over the days left, in WIB. Paid calls (answers, embeddings, categorising, the judge, `ava index-help`) are refused once today's slice is used, and come back at midnight; `ava purge` alerts the admin at 80% and 100% of the month, and after three early pauses in a row; no one person may spend more than a quarter of today's slice, questions and entry categorising together (`ensure_fair_share`; past it, questions get `daily_limit` and entries go to Lainnya) (D65) | `src/ava/limits/budget.py`, `src/ava/limits/budget_alerts.py` |
| Thumb (feedback) | A person's 👍 or 👎 on one of Yosan's answers (A7), kept in the `feedback` metadata table; the newest one counts, and it goes when the request does. The dashboard's thumbs-up share comes from it | `src/ava/ask/answer_feedback.py`, `src/bot/answers.py`, `web/src/components/ask/AnswerRating.vue` |
| Router (Ask's) | Code that reads each question before the agent and picks its path: a fixed reply, the holdings rows, or the agent; when unsure, the agent (D64) | `src/ava/ask/router.py`, `src/ava/ask/router_phrases.py` |
| Plain question | A money question whose every word code knows (a total, what is left, one category, every category, the biggest N, for one period). Code answers it with no model or judge, and the route is `plain_question` (D125) | `src/ava/ask/plain_reader.py`, `src/ava/ask/plain_answer.py`, [Plain money questions](guide/plain-questions.md) |
| Holdings answer | A holdings question whose every word code knows (a holding's worth, the list, owned, owed, net worth, the biggest), answered from the holdings lookup with no model; the route is `plain_holdings` (D155) | `src/ava/ask/holdings_reader.py`, `src/ava/ask/holdings_replies.py`, [Holdings answers](guide/holdings-answers.md) |
| Code rule | One kind of answer code writes with no model (`where_went`, `plain_question`, a recipe by what it asks, `recipe_follow_up`, `second_look`, `holdings`, `saving_tips`), or a guard rail's refusal; stored beside the route in `request_routes.rule`. Off, its questions go to the model (D157) | `src/ava/metadata/code_rules.py`, `src/ava/ask/code_rules.py`, [the flow](guide/rule-switch.md) |
| Guard rail | The four fixed refusals (`secrets`, `other_account`, `advice`, `off_topic`, the kind line's too): watched like any code rule, but never switched off, only alerted on (D157) | `src/ava/metadata/code_rules.py: GUARD_RAILS` |
| Rule watch | With `AVA_RULE_WATCH_ON` set: after each code answer and each 👎, counts the rule's last 50 answers; 3 failed checks, or 5 👎 from at least 3 people, switch it off with one alert (D157) | `src/ava/ask/rule_watch.py`, `src/ava/ask/rule_signs.py` |
| Question recipe | Four read-only blocks (entries, only, total, top) checked and run as one entries search, with a line saying how it counted; Ask reads an entries question code is sure of into one, and answers with no model, while `AVA_QUESTION_RECIPES_ON` is set; the route is `recipe_question`, or `recipe_second_look` when a second look (small talk left out, a slip read) found it (D155) | `src/ava/ask/recipes/`, [Holdings answers and recipes](guide/holdings-answers.md) |
| Reading (recipes) | One way code understands a question's words: what is asked, the names, the category, the period; up to three are kept and checked against the words, and readings that disagree go to the AI (D155) | `src/ava/ask/recipes/reading.py`, `checks.py` |
| Plan | Pribadi, with its price and limits in one table; worked out for each day from paid periods, the free month and the extra days, never switched on (D129, D160) | `src/ava/plans/catalog.py`, `src/ava/plans/plan_on.py`, [Plans](guide/plans.md) |
| Free month | Pribadi for a month from the day one joins, or from the start for someone who joined before it; worked out, not stored (D129, D160). Once per person: a returning identifier starts in the extra days | `src/ava/plans/plan_on.py: plan_on` |
| Test user | Someone Yosan is free for: Pribadi with no end, never charged, reminded, frozen or deleted for not paying. Everyone there at D160's deploy, and whoever the admin gives it to on the Admin page (D160, D161) | `src/ava/people/mark_test_user.py`, [Plans](guide/plans.md#test-users) |
| Free-month list | Keyed fingerprints of a deleted account's identifiers, kept when its free month had begun, so a newcomer with one gets no second free month; `users.free_month_ends_on` is set on a match (D160), and the admin can clear it for good (`users.is_free_month_given`, D161) | `src/ava/plans/free_month_list.py`, `src/ava/plans/free_month_again.py`, [Plans](guide/plans.md) |
| Plan-start notice | `plan_started` when a paid plan begins, `active_again` when it opens a frozen account; told like the reminders (D160) | `src/ava/plans/plan_starts.py` |
| Plan question (Tanya) | A message about the plans whose every word code knows (`read_plan_message`: one or two plan questions, or the plan named alone). Once plans apply, Tanya answers it with one fixed line pointing to Paket (the chats' plan word on Telegram and WhatsApp), with no model or judge and none of the person's AI questions; the route is `plan_question`. Yosan's own account number ("nomor rekening yosan") is such a question, not a secret. Before plans start it goes where it always went (D147) | `src/ava/parsing/plan_questions.py`, `src/ava/ask/plan_answer.py`, `src/ava/ask/plan_lines.py`, `src/ava/ask/routes.py: answer_by_code` |
| Plan follow-up | The message right after a plan answer, within ten minutes: a menu pick ("4"), a length ("kalau 6 bulan?"), "terus gimana?" or thanks. The chat keeps only the last topic, in memory; any other message ends it, and a waiting draft comes first (R22, D147). See [Plan questions](guide/plan-questions.md) | `src/bot/plan_follow_ups.py`, `src/bot/plan_memory.py` |
| Plan count | How many plan messages were answered, per day, topic and outcome (answered, picked, to_model), with no text and no person. The chats send theirs after the reply; Tanya counts in-process (D147) | `src/ava/plans/plan_question_counts.py`, `src/ava/ask/plan_counts.py` |
| Model question | A question a model answers, the only kind a plan counts; marked by a `model_questions` row when it gets a place in the model's line (D129) | `src/ava/ask/plan_gate.py`, `src/ava/plans/usage.py` |
| Plan share | One person's share of today's AI budget: their plan's, or a quarter while no plan applies (D130) | `src/ava/plans/plan_shares.py` |
| Plan reminder | A daily note that a plan is ending, written once a day in `plan_reminders` and told by each channel: from 3 days before the end through the last of the 3 extra days, never while frozen (D137, D138, D160) | `src/ava/plans/reminders.py`, `src/ava/plans/reminder_reads.py`, [Plans](guide/plans.md) |
| Unpaid deletion | Deleting an account 30 days after it froze for not paying, only if the person was warned at least 7 days before (D160) | `src/ava/plans/unpaid_decision.py`, `src/ava/deletion/unpaid_job.py`, [Deleting unpaid accounts](guide/unpaid-deletion.md) |
| Plan request | One sign-up for a paid plan, from choosing it to its paid days or its end; a person has one open at a time (D132) | `src/ava/payments/requests.py`, [Paying for a plan](guide/plan-payments.md) |
| Proof (of payment) | The photo or PDF of a transfer, sealed like a receipt but never counted as one, deleted a year after the decision (D133) | `src/ava/payments/proofs.py`, `src/ava/payments/proof_files.py` |
| Plan code | Five digits that switch an approved plan on at once, for its own person only; without it the plan starts by itself after three days (D134) | `src/ava/payments/activation.py` |
| Quick question | One of three plain questions offered under an answer (this month, what's left, by category): Telegram buttons, WhatsApp words, web chips (D125) | `src/ava/ask/quick_questions.py` |
| Fixed reply | A line code sends with no model, in the question's language: the no-advice line, the refusal, the other-account line, one of the three about-Yosan answers, or a small-talk line (D112); small-talk lines are never sampled by the judge and use no daily question; refusals count like any question | `src/ava/ask/routes.py: fixed_line`, `src/ava/ask/prompts.py`, `src/ava/ask/advice.py` |
| Holdings rows | For one holding's worth, the holdings list or what is owed: code looks up holdings_worth's result first, and the rows agent writes the answer from it in one call with no tools | `src/ava/ask/routes.py: holdings_rows`, `src/ava/ask/agent.py: build_rows_agent` |
| Closed set | A holding a question names counts only if it is one of the person's own (its kind, its own kind's name, a word of its name); otherwise the agent answers | `src/ava/ask/routes.py: is_held` |
| Router eval | The router scored offline on synthetic questions; at most 2% of all may be answered wrong, and sending one to the agent is never wrong | `tests/ava/ask/test_ask_router_eval.py`, `evals/ask_router/` |
| Answer cache | A grounded answer kept for an hour and sent again, without the model, when the same owner asks the same question on unchanged data | `src/ava/ask/answer_cache.py` |
| Data version | A counter per owner that a database trigger raises on any change to their entries or attachments; part of the cache key, so a changed answer never matches | `owner_data_versions`, migration 0010 |
| Load shedding | Refusing a question at once (`overloaded`) when its answer would land after the 15 s bar, instead of slowing everyone down | `src/ava/ask/load_shedding.py` |
| Model retry | One more try at an answer after a transient provider error (a rate-limit 429, or a 500, 502, 503 or 504), after a 1 s pause, inside the answer's deadline; never once words were shown (D115) | `src/ava/ask/model_retry.py`, `src/ava/request/provider_failure.py: failure_kind` |
| Provider limit | The model provider refusing for spend or credit (a 402, or a 4xx with a listed credit code, such as `insufficient_quota`): refused as `provider_limit` with "Yosan is taking a short break", not counted against the person's questions, and one admin alert an hour, sent in the background (D115) | `src/ava/ask/record.py: failed_event`, `src/ava/ask/provider_alert.py` |
| Model slot | One answer the model can work on at a time (`AVA_MODEL_SLOTS`); admitted questions wait for one | `LoadShedder.model_slots` |
| Asset | Dagster's name for a table or file a step produces; its lineage shows what each is built from | `src/pipeline/orchestration/assets.py` |
| Asset check | A dbt test, as Dagster shows it next to the model it tests | dagster-dbt, `ava_dbt_models` |
| Retry policy | How often and how soon Dagster re-runs a failed step: 3 times, from 30 s, doubling | `resources.py: RETRY_POLICY` |
| Alert | One plain-text Telegram message to the admin's account, and to no one else | `src/pipeline/alerts.py` |
| Compaction | The nightly rewrite of a closed day's lake files into one file, keeping the newest copy of each row | `src/pipeline/ingest/compaction.py` |
| Deletion audit | The nightly count of rows left anywhere for deleted owners; it must be 0 | `src/pipeline/ingest/audit.py` |
| Heartbeat | A span each service sends every 15 minutes after checking what it needs; missing beats mean the service is down | `src/ava/telemetry.py: heartbeat` |
| Watcher | The Dagster sensor that reads the services' spans back from the viewer and alerts the admin | `orchestration/watch.py`, `definitions.py: watch_services` |
| Trace context | The `traceparent` header that makes a bot update or a web request, and the Yosan request it caused, one trace | `src/ava/telemetry.py: inject_trace_context` |
| Sign-in link | A one-time, 5-minute link a chat sends on `/web` (Telegram) or "web" (WhatsApp, D118), with a 6-digit code; it signs that person in on the web app. On WhatsApp the code is a message of its own, so holding it copies only the code. Opened while signed in, it still shows its code page and replaces that session (bug 118) | `src/ava/signin/web_signin.py`, `src/bot/handlers.py: on_web`, `src/whatsapp/web_link.py: signin_link`, `web/src/App.vue: takeSigninLinkIfSignedIn` |
| Only way in (D118) | WhatsApp for someone with no Telegram and no email: Yosan refuses to disconnect it, and Account offers "Change number" instead | `src/ava/whatsapp/confirm.py: connection_of`, `web/src/components/account/WhatsAppRow.vue` |
| WhatsApp notice on Telegram (bug 138d) | A WhatsApp connected or replaced on an account with Telegram, told there at once. Its "Not me" disconnects that WhatsApp (named by its connection moment, so an old button spares a newer one) and ends every session | `src/ava/whatsapp/owner_telegram.py`, `src/whatsapp/owner_notice.py`, `src/bot/signin.py` |
| Email notice (bug 138b) | An email added or changed on the web, told like a password change: at once on Telegram, with the next reply on WhatsApp. Its "Not me" removes the email and its password and ends every session | `src/ava/signin/email_notices.py`, `src/web/signin_notice.py`, `src/whatsapp/not_me.py` |
| Only chat, held move (bug 138) | WhatsApp for someone with no Telegram: it can't be disconnected, and a new number takes over only once the WhatsApp connected now sends the same code | `src/ava/whatsapp/move.py`, `src/ava/whatsapp/confirm.py: confirm_connect` |
| Button data | What a Telegram button carries when tapped, at most 64 bytes: one aiogram `CallbackData` class per kind, such as `save:<draft>` | `src/bot/button_data.py` |
| Approved router | The bot's handlers only an approved person reaches, behind one check (an inner middleware) that replies once to anyone else | `src/bot/approval.py` |
| Benchmark | The speed and burst bars measured on the local model and on the 10x hour | `scripts/bench_*.py`, `docs/benchmark.md` |
| BigQuery sandbox | Google's free BigQuery tier, with no card: 10 GB stored, 1 TB read a month, no INSERT or UPDATE, tables gone after 60 days | `docs/bigquery.md` |
| Load job | BigQuery reading a whole file into a table; free, and the only way in on the sandbox | `src/pipeline/bigquery/load.py: load_file` |
| Synthetic owner list | The ids the synthetic world made up; the BigQuery load accepts no other owner | `src/pipeline/synthetic_owners.py` |
| Partition, cluster | A table split by day so a query reads only the days it asks for (partition), and sorted inside by columns it often filters on (cluster) | `config` in `transform/models/marts/fct_requests.sql` |
| Adapter dispatch | dbt picking a macro's version for the database it runs on (`default__` for DuckDB, `bigquery__`) | `transform/macros/portable.sql` |
| Target | One of the dbt profile's warehouses: `local` (DuckDB) or `bigquery` | `transform/profiles.yml` |
| Terraform | Files that describe cloud resources; `terraform apply` makes the cloud match them | `ops/terraform/` |
| Design token | A named colour or size (`brand`, `card`, `muted`…) that every component uses instead of a raw value, so the look changes in one file | `web/src/style.css` |
| Theme (style) | A whole set of token values: MOT, DUN, DDO or FF4. Separate from light or dark; each theme has both. Generated from one table, which also colours the Google Sheet and the sign-in code email | `web/scripts/make_themes.py`, `web/src/theme-*.css`, `web/src/lib/themes.ts`, `src/ava/signin/email_themes.json` |
| Board | One screen of the redesign, as drawn on the design canvas ("board SetupSuccess"); components name the boards they follow | the canvas; each component's header |
| Loading zeros | A total still loading shows as ten rolling zeros, then rolls to its real figure | `web/src/components/ui/OdometerAmount.vue`, `web/src/lib/money.ts: loadingAmount` |
| Quiet load | Loading a new filter or span while the old figures stay on screen, dimmed, so the page never looks reloaded | `web/src/lib/spanChart.ts`, `web/src/pages/EntriesPage.vue: load` |
| Contrast check | The test that every text pairing in every theme and mode meets WCAG AA | `web/tests/contrast.test.ts` |
| i18n | Internationalisation: every word on screen comes from a message file, one per language, so switching language swaps the file | `web/src/i18n/` |
| Answer languages | English, Indonesian and Japanese, the languages Yosan reads a question in; a question clearly in another is refused as `unsupported_language` before the model runs (D41). A Japanese question is still read, and answered in the person's own language while Japanese is off (D154) | `src/ava/languages.py`, `src/ava/request/owners.py: question_language` |
| Offered languages | The languages a person may choose and is answered in: Indonesian and English, and Japanese while `AVA_JAPANESE_ON` is set (D154). Japanese is switched off, not deleted: its texts, words and tests stay. A saved Japanese is kept but read as English. Only Ava reads the setting; Telegram, WhatsApp and the web ask `GET /v1/languages` when they start, and the web's pickers get it through `/api/me` | `src/ava/offered_languages.py`, `src/ava/api/languages.py`, `src/bot/language.py: ask_ava_for_languages`, `web/src/i18n/index.ts: offeredLangs` |
| Lines | One record of everything the bot says to a person, per language; picked from Telegram's language for the person (D41) | `src/bot/lines.py`, `src/bot/replies.py: lines_for` |
| Language detector | lingua, which scores how likely a text is in each of the languages it was built with; Yosan sums the three answer languages' scores | `src/ava/languages.py: _detector` |
| Known words | Everyday question words of English and Indonesian ("how", "this", "brp", "bulan"), asked before lingua: two of one language's words, and more than of the other's, tell a question's language, so a slip like "kpoi" can't tip it to Tagalog or get it refused (bug 214). A word used by a refused language too ("i" is Italian) stays out | `src/ava/language_words/`, `src/ava/languages.py: known_word_language` |

## Where to change things

- **Turn Japanese on or off (D154):** `AVA_JAPANESE_ON=true` in the server's `.env`, then
  restart Ava and after it the bot, WhatsApp and the web ([how](deploy.md#languages)).
  Tests of Japanese switch it on with the `japanese_on` fixture (pytest) or
  `takeOfferedLangs(LANGS, 'en')` (vitest).
- **Add a word or text while Japanese is off (D154):** write it in Indonesian and English.
  Where a test or the build needs every language (the web's `i18n/ja/`, the bot's
  `lines_ja.py`), put the English text in the Japanese file.
- **Switch a code answer off or on (D157, [the flow](guide/rule-switch.md)):** `ava rules off
  <rule>` and `ava rules on <rule>` (`src/ava/rules_cli.py`); `ava rules` lists them. The watch
  is `AVA_RULE_WATCH_ON=true`; its bars are `FAILED_CHECKS`, `THUMBS_DOWN`, `PEOPLE` and
  `WINDOW` in `src/ava/ask/rule_signs.py`. A new kind of code answer gets a `CodeRule`, a
  check in its reader before it looks anything up, and its value in a migration's list.
- **Add a browser journey:** a spec in `web/e2e/specs/`, using `test` from
  `web/e2e/support/fixtures.ts`; run it with `cd web && npm run e2e` ([how](guide/e2e.md)).
- **Change the Sign in / Create choice (D107):** the words are `email.way` in
  `web/src/i18n/*/email.ts`; whether it shows is `hasChoice` in
  `web/src/components/signin/SignIn.vue`; the no-account answers are in
  `src/web/routes/email.py: _no_account_yet` and `src/web/routes/account.py: _no_account_yet`,
  and Create after one in `src/web/routes/sign_up.py`.
- **Tell a changed agreement in chat (D106):** the words are
  `src/ava/notices/texts/terms_changed/v<version>.<language>.md` (the version told is the
  newest that needs no acceptance, `TOLD_VERSION` in `src/ava/agreement/chat_notice.py`, which
  also says who is owed it); the pace is `SECONDS_BETWEEN_SENDS` in `src/bot/tell_terms.py`. To
  run it on the server: `ava-bot tell-terms --dry-run` for the counts, then
  `ava-bot tell-terms`. One run goes at a time (`src/ava/agreement/notice_runs.py`); a
  second one says "another run is in progress" and sends nothing.
- **Change the username rule or its chat words (D144, [the flow](guide/usernames.md)):** the
  rule and refused words are in `src/ava/people/usernames.py`, the change limit in
  `src/ava/people/username_service.py`, both chats' words in `src/bot/username_lines.py`.
- **Change announcements (D142, Pengumuman, [the flow](guide/announcements.md)):** the limits and the language fallback are
  `src/ava/bell/vocabulary.py` (the page repeats them in `web/src/lib/announcements.ts`); who
  is owed a chat message, and on which chat, is `src/ava/bell/owed.py`; publishing and the
  preview are `src/ava/bell/publishing.py`. The chat message is
  `src/bot/announcement_lines.py` on both chats; Telegram's pace is `SECONDS_BETWEEN_SENDS`
  in `src/bot/tell_terms.py`, and how often the bot looks is `CHECK_EVERY_SECONDS` in
  `src/bot/announcements.py`. WhatsApp's come with the next reply
  (`src/whatsapp/due_notices.py: _announcements`). The page's words are
  `web/src/i18n/*/announcements.ts`; how long delivery rows are kept is
  `DELIVERY_RETENTION` in `src/ava/bell/retention.py`.
- **Add a kind of notice to the bell (D142):** a member of `NoticeKind` in
  `src/ava/bell/kinds.py` (no migration: the database doesn't check it), the same name in
  `NOTICE_KINDS` and the page it leads to in `NOTICE_PAGES` (`web/src/lib/bell.ts`), its icon
  in `web/src/components/bell/BellPanel.vue`, and its words (`bell.kinds.<kind>.title` and
  `.note`) in `web/src/i18n/*/bell.ts`. The part that causes it calls
  `add_notice(connection, user_id, kind, values, once_key=…)` in its own transaction. How long
  notices are kept is `READ_NOTICE_RETENTION` and `NOTICE_RETENTION` in
  `src/ava/bell/retention.py`; how many the panel lists is `BELL_ITEMS` in
  `src/ava/bell/reading.py`.
- **Change the run logs (D101):** a page's size is `HISTORY_PAGE` in
  `src/ava/api/activity.py`; how many rows a category page reads is `CATEGORY_SCAN` in
  `src/ava/activity/category.py`. The filters both admin pages share are `RunFilter` there,
  in `src/web/routes/business.py` and in `web/src/lib/activity.ts`, and the kinds and
  categories offered are `web/src/lib/runChoices.ts`. The words are `activity.logs` in
  `web/src/i18n/*/activity.ts`. The channel tag and its filter: [the channel
  tag](guide/channel-tag.md).
- **Change reports (D98):** the limits are `MAX_REPORT_CHARS` in
  `src/ava/content/report_tables.py`, `REPORTS_PER_DAY` and `DONE_RETENTION` in
  `src/ava/reports/vocabulary.py` (the web repeats the first two in `web/src/lib/reports.ts`).
  To add a fixed reply, add it to `ReplyKey` and `REPLIES_FOR` there, its words to
  `replies` in `src/bot/report_lines.py` and to `reports.replies` in
  `web/src/i18n/*/reports.ts`, and its name to `FixedReplyName` in
  `src/ava_client/reports.py` and `ReplyKey` in `web/src/lib/reports.ts`. An own reply's
  limit is `MAX_REASON_CHARS` in `src/ava/content/report_tables.py`, repeated in
  `web/src/lib/reports.ts`. The chat words are
  `src/bot/report_lines.py` (and WhatsApp's typed answers `src/whatsapp/report_lines.py`);
  the admin's alert is `src/ava/reports/alert.py: alert_text`.
- **Guess at typos of another command (D158):** add it to `SPELLINGS` and the lines in
  `src/bot/typo_lines.py`, and to `shown_as` in each chat that has it. Only a command that
  shows something or asks first; and look for real words one letter away, for
  `src/ava/ask/command_words/real_words.txt`.
- **Change how the WhatsApp typing sign behaves:** how often it's renewed and how long a
  call may take are `TYPING_RENEW_SECONDS` and `TYPING_CALL_SECONDS` in
  `src/whatsapp/typing_sign.py`; a new gateway implements `start_typing` and `stop_typing`
  (`src/whatsapp/gateway.py`).
- **Change what Yosan says on WhatsApp:** most lines are the bot's (`src/bot/lines_*.py`),
  so Telegram and WhatsApp stay the same; the few only WhatsApp needs are
  `src/whatsapp/lines.py`, sign-up's and leaving's are `src/whatsapp/sign_up_lines.py`, the
  newcomer guide's `src/whatsapp/newcomer_lines.py`, the first setup's
  `src/whatsapp/setup_lines.py`, a draft edit's are `src/whatsapp/edit_lines.py`, and help's
  are `src/whatsapp/help_lines.py` (a new word also needs a place in `HELP_GROUPS`,
  `src/whatsapp/help_list.py`). The lines that give the support email are
  `src/bot/support_lines.py`, for both chats. How an edit is read (field numbers, the
  split by amount, the words that name a built-in category) is
  `src/whatsapp/edit_reading.py`. The typed words are the table in `src/whatsapp/words.py`; the
  connect code's length and lifetime are `CODE_DIGITS` and `CONNECT_CODE_LIFETIME` in
  `src/ava/whatsapp/connect.py`; wrong-code and stranger limits are
  `src/whatsapp/limits.py`; the Account row's words are `web/src/i18n/*/whatsapp.ts`.
- **Change the Google Sheet's words, layout or pacing:** the words in id, en and ja are
  `src/ava/sheet/render/words.py`; the columns and rows are `render/holding_rows.py`
  and `render/summary_blocks.py`; the pace is `CALLS_PER_MINUTE` in
  `src/ava/sheet/queue.py`; the debounce is migration 0038's `mark_sheet_due`. The
  sheet's colours come from `web/scripts/make_themes.py` (`render/sheet_colours.json`).
  The bot's sheet messages are `src/bot/sheet_lines.py`, WhatsApp's own are
  `src/whatsapp/sheet_lines.py`, and the connect walkthrough's
  words are `src/bot/sheet_walk_lines.py` on Telegram and `sheet.walk` in
  `web/src/i18n/*/sheet.ts` on the web (the sheet page's own lines are `sheet.page`;
  keep the two the same; which step fixes which
  refusal is `REFUSAL_STEP` in both `src/bot/sheet_walk.py` and `web/src/lib/sheetWalk.ts`);
  how long a link is waited for is
  `LINK_WAIT` in `src/bot/sheet_steps.py`; the refresh limit is in
  `src/ava/api/sheet_manage.py`.
- **Change the limit, colours or icons of people's own categories:** `MAX_CUSTOM_CATEGORIES`
  and `ICONS` in `src/ava/entries/custom_categories.py`, and `COLOURS` (both own lists' colours) in
  `src/ava/lists/own_lists.py`, beside the name and look rules both lists share; the web reads them from
  `GET /api/categories`, and a new icon also needs its component in `CUSTOM_ICONS`
  (`web/src/lib/categories.ts`). Account's section is
  `web/src/components/categories/CategoryManager.vue`; a picker's quick add is
  `QuickAddCategory.vue`.
- **Change which loan a payment's name finds (D162):** the words that don't say what a loan is for
  ("bulan ini", "aku"), and the ones that say someone else pays, are in
  `src/ava/parsing/loan_subjects.py`; how two names are compared is `loans_paid_by` in
  `src/ava/holdings/loan_match.py`. Add each new phrase to `tests/ava/holdings/test_loan_match.py`.
- **Change what a payment's draft says about its loan (D162):** `loan_on_draft` in
  `src/ava/entries/draft_loan.py`. The swap to a new debt's draft is
  `src/ava/entries/draft_as_debt.py`.
- **Change what happens to a loan when its saved payment is edited (D162):** `move_with_entry` in
  `src/ava/entries/saved_payment.py`. What the person sees before confirming comes from
  `preview_loan` in `src/ava/entries/payment_preview.py`.
- **Change which payments lower a loan (D162):** which typed amount a payment is taken from is
  `payments_by_loan` in `src/ava/holdings/loan_payments.py`; the sum, with a yearly rate too, is
  `AmountUsed` and `_grown_left` in `src/ava/holdings/worth.py`. Cases go to
  `tests/ava/holdings/test_loan_payments.py`, and `test_loan_payments_stored.py` beside it.
- **Change which fixed kinds count as liquid (D95):** `LIQUID_KINDS` in
  `src/ava/holdings/worth.py`, and its cases in `tests/ava/holdings/test_liquid_assets.py`.
  Which own kind names start liquid (D108) is `LIQUID_KIND_NAMES` beside it, with its cases
  in `tests/ava/holdings/test_liquid_definition.py`. The web only
  lays out what Yosan sends; a new fixed kind is not liquid until it is added there.
- **Change how big amounts are shortened ("Rp4,25 jt", "Rp19,9 M", "Rp199億"):**
  `COMPACT_STEPS` in `web/src/lib/money.ts` for the sizes, and `money.units` in
  `web/src/i18n/<lang>/app.ts` for the words; `web/tests/chartLargeNumbers.test.ts`
  checks them.
- **Change the limit, colours or icons of people's own asset kinds:** `MAX_CUSTOM_KINDS`
  and `KIND_ICONS` in `src/ava/holdings/custom_holding_kinds.py` (colours are `own_lists.COLOURS`);
  the web reads them from `GET /api/assets/kinds`. A new fixed kind's name in
  any language goes in `src/ava/holdings/kind_names.py` and, word for word, in the web's
  `assets.kinds` (`tests/ava/holdings/test_holding_kind_names.py` checks), so a custom kind can't take it.
  What the bot says is `src/bot/kind_lines.py`.
- **Add a reason an own list refuses a change:** raise `ChangeProblemError("<reason>")`
  (`src/ava/lists/change_problems.py`) in `custom_categories.py` or `custom_holding_kinds.py`, put
  it in `CONFLICTS` in `src/ava/api/problems.py` if it clashes with what exists (a 409), add
  it to `OWN_LIST_PROBLEMS` in `web/src/lib/ownLists.ts`, and give both `categories.problems`
  and `assetKinds.problems` its words (`web/tests/messages.test.ts` checks).
- **Teach the holding parser a word:** add it to the right list in
  `src/ava/parsing/holding_words.py`, add a labelled line to
  `src/ava/parsing/holdings_corpus/dev.jsonl`, and keep the holdout at 90% or more
  (`tests/ava/parsing/test_holdings_corpus.py`).
- **Change what a new holding or a drawer change may hold:** the fields in
  `src/ava/holdings/fields.py` (the web and Yosan both use them), the unit and kind rules
  in `src/ava/holdings/asset_units.py: unit_fits` (used by `ava/holdings/edits.py: check_fits` and the
  draft's `refit_unit`), and the day rules beside it
  (`check_added_today`, `check_day`). A new reason the web should show is a new
  `ChangeProblemError("<reason>")`, answered as a 422 for every route by
  `src/ava/api/problems.py`.
- **Add a route to the web's Assets page:** the Yosan route in
  `src/ava/api/holding_edits.py` (a change goes through `_edited`, a recorded save
  through `_saved`), then its passthrough in `src/web/routes/assets.py`.
- **Change the assets notice:** edit `src/ava/notices/texts/assets/v<N>.*.md` as a new
  version and raise `NOTICE_VERSION`; everyone switching on reads the new one. People
  already on aren't asked again, so add a What's new entry too.
- **Change what the bot says about assets:** `src/bot/asset_lines.py` (the switch,
  cards and total) or `src/bot/holding_deletion_lines.py` (switching off and the five
  steps), in all three languages.
- **Add or rename a bot command:** add its handler in `src/bot/handlers.py:
  messages_router` (on the `approved` router unless people not yet let in may use it)
  and a line to `commands` in each of `src/bot/lines_en.py`,
  `lines_id.py` and `lines_ja.py`, in the same order. That list feeds both
  `/help` and the menu Telegram shows on "/", which the bot sets each time it
  starts, once per language (`src/bot/app.py: publish_commands`).
- **Add a chart to the overview:** put it in `web/src/pages/HomePage.vue` behind
  `!isChartsHidden`, so the "Hide charts" button (`components/home/ChartsToggle.vue`,
  remembered per browser in `lib/preferences.ts`) hides it with the others.
- **Filter Catatan by another column:** add the column to `ColumnFilters` and
  `passes` in `web/src/lib/columnFilters.ts`, its options in `filterOptions` in
  `web/src/pages/EntriesPage.vue`, and a `FilterableHeader` in that column's
  header in `EntryTable.vue` and `EntryCards.vue`.
- **Add a stat to Wawasan's summary:** a tile in `tiles` in
  `web/src/components/insights/SpanSummary.vue` (its figure from
  `web/src/lib/highlights.ts`, or a new count in `src/ava/entries/highlights.py` if
  Yosan must count it), its label under `highlights.stats` in each of
  `web/src/i18n/{id,en,ja}/highlights.ts`, and a case in `web/tests/highlights.test.ts`.
- **Add a quick range to the span picker:** a key and its range in `presets`
  (`web/src/lib/dateRange.ts`), its name under `range.presets` in each of
  `web/src/i18n/{id,en,ja}/range.ts`, and a case in `web/tests/dateRange.test.ts`.
- **Announce a release in "What's new":** add it first in `RELEASES` in
  `web/src/lib/whatsNew.ts` (its date as the id, or `2026-12-08-2` for a second release
  that day; a key and an icon per change), and its words under `whatsNew.releases.<id>` in
  `web/src/i18n/{id,en,ja}/whatsnew.ts`. Every browser shows it once, because its id
  differs from the one it last saw.
- **Publish a new agreement version:** the texts (`src/ava/agreement/texts/vN.{id,en,ja}.md`)
  and one line in `VERSIONS` (`src/ava/agreement/__init__.py`). If it changes what people
  agree to, also: a bullet in the bot's `SUMMARY` and a line in `CHANGES[N]`
  (`src/bot/agreement.py`), the web's `agreement.changes.vN` in
  `web/src/i18n/{id,en,ja}/agreement.ts` (both tell people already in Yosan what
  changed), and a "What's new" entry.
- **Read another way of writing a date or time:** `src/ava/parsing/dates.py` or
  `times.py`, with a case in `tests/ava/parsing/test_message_when.py`. Keep to forms that can't be
  money, and run `tests/ava/parsing/test_corpus.py`, which holds the messages that must still read.
- **Let the person change another field on a draft:** `DraftChange` in
  `src/ava/entries/draft_changes.py` (and `check_change` if saving could refuse it), the
  `DraftChangeFields` in `src/ava/request/request_fields.py`, `Corrections` in `confirm.py`, and
  the web's `DraftEditForm.vue`.
- **Change what people not yet let in are told:** `waiting` and `still_waiting`
  in `src/bot/lines_*.py`. They're fixed lines: nothing reaches the model.

- **Change the daily summary's wording or default time:** the `summary_*` lines in
  `src/bot/lines_*.py`; the default time is `summary_time`'s server default in
  migration 0025. What it sums is `src/ava/entries/daily_summary.py: summary_of`.
- **Change the first setup's questions or time zones:** the codes in
  `src/ava/people/setup.py: TIME_ZONES` and `TimeZoneCode` beside it (and the same list
  in `src/ava_client/whatsapp.py: TimeZoneName`, `src/bot/setup.py`, `src/web/routes/account.py: SetupBody` and `SetupScreen.vue`); the
  Telegram times in `src/bot/setup.py: SUMMARY_TIMES`; the words in the `setup_*` lines of
  `src/bot/lines_*.py` and `web/src/i18n/*/setup.ts`.

- **Add a listed currency for holdings:** its minor digits in `CURRENCY_DIGITS`
  (`src/ava/holdings/asset_units.py`). Check that one of the price sources carries it: the fetch
  prices whatever either source has.
- **Change how often prices are fetched:** the crontab line in `docs/deploy.md`; a price
  counts as stale after `STALE_AFTER_DAYS` in `src/ava/holdings/worth.py`.
- **Add a table that holds an owner's data:** give it owner columns, then add
  it to `POLICIES` in a new migration like `0021_owner_row_security.py`, and
  to `CONTENT_TABLES` in `tests/ava/database/test_row_security.py`. Any code that reads it
  outside the gates must call `scope_to` first.

- **Add a column to a metadata table:** edit `src/ava/metadata/tables.py`
  and `records.py`, raise `SCHEMA_VERSION`, then run `uv run alembic revision
  --autogenerate -m "..."`. A fresh warehouse picks the column up, but on a pipeline that
  has already run, the ingest refuses it: `FROZEN_COLUMNS` in
  `src/pipeline/ingest/run.py` freezes the columns dlt already knows. So plan the
  pipeline's side first. For data only Yosan reads, a table beside it that the ingest
  doesn't read avoids that (`request_channels`, migration 0069).
- **Add a request kind, status, step or error:** edit
  `src/ava/metadata/vocabulary.py`, then add a migration that replaces the
  column's CHECK constraint (see `migrations/versions/0002_*.py`).
- **Change how much traffic the world has:** `WorldPlan` in
  `src/world/generate.py`. The rates of refusals, retries and failures are
  the constants at the top of `src/world/runs.py`.
- **Change the user agreement:** for a correction, edit every language's file in
  `src/ava/agreement/texts/`. For a change to how data is used, add
  `v3.id.md`, `v3.en.md` and `v3.ja.md` and a line `AgreementVersion(3,
  needs_acceptance=True)` to `VERSIONS` in `src/ava/agreement/__init__.py`;
  everyone is asked again. A new translation of the current version is just a
  new file plus `Language` in the same module; it is not a new version. The
  bot's summary is `SUMMARY` in `src/bot/agreement.py`; keep it in step with the
  text. Write Japanese paragraphs on one line: the web joins wrapped lines with
  a space.
- **Change which languages Yosan answers in, or how strict the check is:**
  `ANSWER_LANGUAGES`, `OTHER_LANGUAGES`, `MIN_LETTERS_TO_JUDGE` and
  `SUPPORTED_FLOOR` in `src/ava/languages.py`, and the everyday words that tell a
  question's language first in `src/ava/language_words/<code>.txt`; add any message a real person
  sends that gets refused to `SUPPORTED` in `tests/ava/test_languages.py` first. The
  fixed line is `ask.otherLanguage` in `web/src/i18n/*/pages.ts` and
  `other_language` in `src/bot/lines_*.py`.
- **Change the price list:** `src/ava/limits/pricing.py`.
- **Change what Yosan remembers of a thread:** `MEMORY_TOKEN_BUDGET` in
  `src/ava/ask/chat_memory.py`; how long exchanges are kept: `MESSAGE_LIFETIME` in
  `src/ava/ask/chat.py`; how often the web asks for new ones: `POLL_INTERVAL_MS`
  in `web/src/lib/chat.ts`.
- **Add a category or a keyword:** a category is `SPENDING_CATEGORIES` in
  `src/ava/parsing/keywords.py` (the bot, the web and the model all offer that list),
  with a word file per language in `src/ava/parsing/category_words/`; a word goes in
  the file of its language and category (D123,
  [Less AI](guide/less-ai.md#where-to-change-things)). The model's instructions and its
  time limit are in `src/ava/entries/categoriser.py`. How many people must agree before a
  word is shared: `MIN_PEOPLE` in `src/ava/entries/shared_words.py` (D81).
- **Change the page size or the lookback:** `PAGE_SIZE` and `LOOKBACK` in
  `src/pipeline/ingest/run.py`.
- **Add a table to the ingest:** add it to `INGEST_ORDER` in
  `src/pipeline/ingest/sources.py` (deletions must stay last), with its
  `(updated_at, key)` index in a migration. A table that names no one also goes in
  `OWNERLESS_TABLES`, so deletions and the nightly rewrite pass it by.
- **Change how old a price may be and still count as fresh:** `fresh_hours` at the top
  of `transform/models/marts/mart_price_freshness.sql`, and the hand-worked numbers in
  its unit test (`transform/models/unit_tests.yml`).
- **Add a mart:** a new `.sql` file in `transform/models/marts/`, with its
  grain in the top comment and an entry in that folder's `schema.yml`.
- **Add a block check:** a test under the column in
  `transform/models/staging/schema.yml` (severity error is the default).
- **Change a failure label:** `transform/seeds/rule_labels.csv`.
- **Change how messages become entries:** the word lists in
  `src/ava/parsing/keywords.py`, the reading in `parsing/message.py`. Add a
  labelled line to `parsing/corpus/dev.jsonl` for each new behaviour; never
  tune against `holdout.jsonl`.
- **Change the yen limit or the yen marks:** `MAX_ENTRY_YEN`, `YEN_SIGNS` and
  `YEN_WORDS` in `src/ava/parsing/amount.py` (`MAX_ENTRY_BY_CURRENCY` in
  `parsing/home_currency.py` follows it); refuse another currency in
  `FOREIGN_CURRENCY_PATTERN` (`keywords.py`).
- **Change how a home currency reads plain amounts:** `apply_home_currency` and
  `parse_amount_in` in `src/ava/parsing/home_currency.py`; how money is written:
  `money` in `src/bot/replies.py` and `web/src/lib/money.ts`.
- **Change what the bot says:** the line in each of `src/bot/lines_en.py`,
  `lines_id.py` and `lines_ja.py` (a new line is a field in `src/bot/lines.py:
  Lines` first, so a missing translation fails the type check); where the words
  go and what is bold (cards, welcome, help), in `src/bot/layout.py`; the
  buttons, in `src/bot/replies.py`; what the bot does with a message in
  `handlers.py`, with a button in `buttons.py` (a change to a draft in
  `draft_edits.py`). A new kind of button gets a class in
  `src/bot/button_data.py` (Telegram allows 64 bytes; `tests/bot/test_button_data.py`
  packs each with its longest values).
- **Add a bot language:** a `lines_<code>.py`, its code in `Language` and
  `language_of` (`src/bot/language.py`), in `LINES` (`replies.py`) and in
  `publish_commands` (`app.py`).
- **Change how answers look on the web:** `web/src/lib/answer.ts` (markdown to
  blocks), `web/src/lib/answerFigures.ts` (which lines are figures, and days),
  `web/src/components/ask/AnswerBody.vue` (how blocks are drawn),
  `web/src/components/ask/AnswerTable.vue` (a table and its sideways scroll).
- **Change how answers look on Telegram:** `src/bot/formatting.py` (markdown;
  Japanese bold in `src/bot/cjk_emphasis.py`),
  `src/bot/cell.py` (the box: its width is `BLOCK_WIDTH`, and the check every
  message passes), `src/bot/figures.py` (the figures columns); the rows
  Yosan fills in for `[[entries]]`, and how many (`MAX_TABLE_ROWS`), in
  `src/ava/ask/answer_tables.py`; the short month names, shared by those rows, the
  bot's lines and the sheet, in `src/ava/month_names.py`; what the model is asked to write (brevity,
  `[[entries]]`, totals lines) is the `FORMAT:` part of `RULES` in
  `src/ava/ask/prompts.py`.
- **Approve a business from before D105, Block someone:** the buttons under the admin's
  Telegram notices (`src/bot/decisions.py`), or the Admin page of the web app. **Change who
  may make a business:** `src/web/routes/business.py: new_business` and
  `src/ava/api/people.py: new_business` (D105). `ava people
  block <id>` blocks from the server. **Change how long a Block waits before deleting:**
  `BLOCK_GRACE` in `src/ava/deletion/owners.py`; the page's confirm reads it from the people list.
  **Change which tools a row offers:** `web/src/lib/adminPeople.ts: actionsFor`.
  **Let a blocked account sign up again:** the Admin page's Blocked list section, by its
  Telegram id, phone, WhatsApp id or email; **check another sign-up path against it:** call
  `src/ava/deletion/blocked_list.py: is_blocked` with that path's identifiers. A business's owner decides on joiners from
  the buttons under their own notice.
- **Add a web page or route:** the route in `src/web/routes_*.py` (forward
  to Yosan with `state.ava.call`), the page in `web/src/pages/`, and one line in
  `web/src/lib/pages.ts` (its address, label, icon and audience; add its name
  to `SIDEBAR`, `BOTTOM_BAR` or `MORE`), with its label in both
  `web/src/i18n/id/app.ts` and `en/app.ts`. Changes need `Change` (the CSRF check),
  reads `Person`.
- **Change the app's wording:** `web/src/i18n/id/` (Indonesian), `en/`
  (English) and `ja/` (Japanese), `app.ts`, `pages.ts` or `records.ts`; the type
  check catches a key that's in one but not the others.
- **Add an interface language:** a folder in `web/src/i18n/` typed against `id/`,
  its code in `Lang`, `LANGS` and `LOCALES` (`web/src/lib/preferences.ts`) and in
  `messages` (`web/src/i18n/index.ts`).
- **Give a chart a legend:** build `LegendItem`s (`web/src/lib/legend.ts`; `legendMark`
  picks box, dash or dots for the shape), keep the hidden keys with `useHiddenKeys`,
  render `ChartLegend` and pass `isHidden` on each `BarSeries` to `PeriodBars`.
  A chart with one series needs none.
- **Change a motion:** `web/src/motion.css` (page arrival, success, empty and
  error states), `chart-motion.css` (charts), `interaction.css` (press, ripple,
  hover) or `drawer.css` (sheets and drawers); durations are the `--dur-*`
  tokens in `style.css`. Each keeps a still version for reduced motion.
- **Change what can be edited on a saved entry:** `EntryChanges` in
  `src/ava/entries/changes.py`, `EntryChangeBody` in `src/ava/api/entries.py` and
  `src/web/routes/entries.py`, and the fields in
  `web/src/components/entries/EntryFields.vue`.
- **Add a grader:** a value in `Grader` (`src/ava/metadata/vocabulary.py`), a
  migration that replaces the `grader` CHECK constraint, its check in
  `src/ava/ask/graders.py`, and its name in `web/src/i18n/*/activity.ts`.
- **Change the per-person limits or the bot's reply cap:** `QUESTIONS_PER_WINDOW`,
  `ENTRIES_PER_WINDOW`, `EXPORTS_PER_WINDOW` and `WINDOW_MINUTES` in
  `src/ava/limits/rate_limits.py` (checked at the gate of a question and an export, and
  when a draft or an attach adds an entry, so a question costs no entry; past it,
  `rate_limited`, 429), with `AVA_QUESTIONS_PER_WINDOW` to lift the question limit for
  a benchmark; `QUESTIONS_PER_DAY` (30, `AVA_QUESTIONS_PER_DAY`), counted in Postgres
  from the person's local midnight by `questions_asked_today`, so a restart can't reset
  it (past it, `daily_limit`, 429, "back tomorrow", D66; small talk doesn't count, read from `request_routes`, D112); the bot's reply cap,
  `REPLIES_PER_SECOND` (25 in total) and `REPLIES_PER_CHAT_SECOND` (1 in one chat) in
  `src/bot/reply_limit.py`, or `BOT_REPLIES_PER_SECOND` and
  `BOT_REPLIES_PER_CHAT_SECOND` (D67); how often the bot answers people not yet let in
  (`PER_PERSON`, and `ALL_NEWCOMERS`, half the total a second) in
  `src/bot/newcomer_limit.py`.
- **Change how long old rows are kept, or the daily deletion cap:**
  `DRAFT_RETENTION` (entry and asset drafts; the agreement states it, so change both) and
  `IDEMPOTENCY_RETENTION` in `src/ava/deletion/retention.py`;
  `MAX_DELETIONS_PER_DAY` in `src/ava/deletion/owners.py`. Both jobs run with the
  owner's login (`src/ava/deletion/owner_jobs.py`): Yosan's own login can't delete people
  (migration 0019).
- **Change the backups:** the scripts are in `ops/backup/` (cron on the server
  runs `backup_ava.sh` nightly and `export_deletions.sh` daily; launchd on the
  Mac runs `pull_backups.sh` daily, D44); how long backups are kept is
  `KEEP_MINUTES` in `ops/backup/settings.sh`, used by both sides. The steps for
  setting up the folder, the pull and the drill are in `docs/backups.md`.
- **Change a limit on what a person sends** (a message's or a question's length, an
  amount's range): `src/ava/request/request_fields.py`; the web and Yosan's API both use it.
- **Change how many model requests or tool calls one answer may make:**
  `MAX_MODEL_REQUESTS` and `MAX_TOOL_CALLS` in `src/ava/ask/agent.py`.
- **Change a table:** write the migration and change the `Table` in `src/ava/content/`
  or `src/ava/metadata/` together; `make schema-check` (alembic check, also in the
  tests and CI) fails while the two differ.
- **Stop tracing a path that machines poll:** add it to `UNTRACED_PATHS` in
  `src/ava/telemetry.py` (the bot's due-summary poll and the health routes are there).
- **Update a base image:** look up the tag's new digest with
  `docker buildx imagetools inspect <image:tag>` and replace the `@sha256:…`
  after it everywhere it appears (`Dockerfile`, `dashboard/Dockerfile`,
  `compose.yaml`, `ops/deploy/compose.prod.yaml`, CI). Images are pinned by
  digest so a re-pushed tag can't change what runs (D38, rule 15).
- **Show the person's name somewhere new:** read `session.me.display_name` and
  `username` in the page, with `firstName`, `initials` and `handle` from
  `web/src/lib/person.ts` and `PersonAvatar.vue`.
- **Add a case to the offline suite:** a maker in `src/evals/cases.py` and, if
  it needs a new kind of right answer, a rule in `src/evals/truth.py`.
- **Add an asset question or an advice bait:** `_questions` or `BAIT_QUESTIONS` in
  `src/evals/asset_cases.py`; the bars are in `src/evals/bars.py`.
- **Change what counts as advice, or the fixed reply:** `ADVICE_PATTERNS` and
  `NO_ADVICE_LINES` in `src/ava/ask/advice.py` (the instructions take the line from there).
  To catch another wording of a money-choice question, add its word to the right role file in
  `src/ava/ask/money_choice_words/` (the roles are listed in its `__init__.py`), and a row to
  `tests/ava/ask/test_money_choice.py`.
- **Change the saving tips:** their texts are `src/ava/ask/saving_tips_words/lines.toml` (no
  figure in them; each cuttable category keeps three lines unlike any other's); which messages
  get them, the role files beside it (`around.txt` for words that change nothing, `guards.txt`
  for what sends the message to the model); what counts as a need, `needs.txt`. Rows go to
  `tests/ava/ask/test_saving_tips.py`, `test_saving_tips_wordings.py` and
  `test_saving_tips_reply.py`.
- **Refuse another kind of off-topic question, or keep one on topic:** the word files by role
  in `src/ava/ask/off_topic_words/` (a subject, a feeling or gambling needs an ask, a task or a
  question mark beside it, so a statement about oneself goes to the model; money words keep a
  question on topic), and a row to `tests/ava/ask/test_off_topic.py`.
- **Change when the kind line is sent, or its text:** the word files by role in
  `src/ava/ask/kind_line_words/` (everyday phrases such as "hp mati" go in `not_harm.txt`;
  a wish and not living, "pengen ngilang aja", are built from `wish.txt` and `not_living.txt`,
  and the other built phrases from the files named in `BUILT` in
  `src/ava/ask/kind_line_parts.py`, with rows in `tests/ava/ask/test_kind_line_built.py`),
  its texts in `kind_line_words/lines.toml`, and a row to `tests/ava/ask/test_kind_line.py`.
  A changed text is found in a model's answer by its exact words (`kind_line.py:
  whole_kind_text_in`), tested in `tests/ava/ask/test_kind_text_once.py`.
  Another spelling of a word in `not_harm.txt` goes in `spellings.txt` ("hidup idup"). Stress
  beside a question about figures, or beside money named outside the line's own phrases, goes on
  to a reader or the model, by `src/ava/ask/figure_asks.py`, with rows in
  `tests/ava/ask/test_kind_line_figures.py` and `test_kind_line_money.py`; harm always gets
  the line.
  It is read before any other step on Telegram (`src/bot/kind_line_first.py`) and WhatsApp
  (`whatsapp/plain_message.py: answer_kind_line_first`).
- **Keep a question with a number from being drafted:** `src/ava/entries/instead_of_entry.py`
  (a money choice, a task off topic, the tips with an amount, a question beside a number that
  is no amount with its words in `src/ava/entries/asking_words/`, a holding beside a harm stem
  from `src/ava/ask/harm_stem_words/`, a small bare number in a long message that names nothing
  bought, by `src/ava/entries/small_number.py`), with rows in
  `tests/ava/entries/test_instead_of_entry.py`, whose 203 entries must stay entries.
- **Change which numbers are no money:** `src/ava/parsing/money_numbers.py` with its words in
  `src/ava/parsing/keywords.py` (labels, measures, an age or stage beside a small number, a
  thing's year beside its price), with rows in `tests/ava/parsing/test_stage_and_year_numbers.py`.
- **Change an entry's side:** `src/ava/parsing/message.py: _read_direction`, and the amount's own
  clause in `src/ava/parsing/priced_clause.py` ("abis lembur, grabfood 40rb" is spending), with
  rows in `tests/ava/parsing/test_priced_clause.py`. Money someone gave the person is income,
  whatever it is for ("dikasih tante, buat beli sepatu 400rb"): who counts as a giver is in
  `src/ava/parsing/given_money.py`, with rows in `tests/ava/parsing/test_given_money.py`.
- **Change when a total beside a price each wins:** `src/ava/parsing/per_item_total.py` (a
  count times the price each must make the amount after "total" or "jadi", `TOTAL_WORDS` in
  `keywords.py`); when "dapet" names what came with a purchase, `without_got_counts` in
  `priced_clause.py` (only a data size from `DATA_SIZE_WORDS`, after something bought); rows in
  `tests/ava/parsing/test_entries_lost.py`.
- **Change which values or balances ask "spending, or something you own?":** `VALUE_WORDS`
  (anywhere) and `VALUE_BEFORE_AN_AMOUNT` (right before the amount) in
  `src/ava/parsing/holding_words.py`, with `MONEY_MOVED_WORDS` keeping an entry; the rule is
  `_states_a_value` in `holdings.py`, and it only asks. Rows go to
  `tests/ava/parsing/test_holdings_lost.py`.
- **Change which words make a loan message a payment** ("cicilan motor 1,2jt") **or what is left**
  ("sisa cicilan motor 13,8jt"): `INSTALMENT_WORDS` and `STILL_OWED_WORDS` in
  `src/ava/parsing/holding_words.py`; the rule is `pays_an_instalment` in `instalments.py`, with
  rows in `tests/ava/parsing/test_instalments.py`.
- **Change when a holding word takes a message:** `src/ava/parsing/holding_place.py` (with no
  amount, only a message that is nothing but a holding; gold or silver inside a name is an
  entry's), with rows in `tests/ava/parsing/test_holding_place.py`.
- **Change what makes a code refusal unsure:** `src/ava/ask/refusal_doubts.py`, its own words in
  `src/ava/ask/refusal_doubt_words/` and the kind line's and tips' files it borrows; rows in
  `tests/ava/ask/test_refusal_doubts.py`.
- **Change what a bare amount is asked, or add a greeting:** see
  [Fewer model calls](guide/fewer-model-calls.md#where-to-change-things).
- **Change which questions code answers before the agent:** the phrase tables in
  `src/ava/ask/router_phrases.py` (one more string per phrasing), the order in
  `ava/ask/router.py: FIXED_TABLES`; then run `tests/ava/ask/test_ask_router_eval.py`, and add a
  synthetic question to `evals/ask_router/` for the new phrasing. The fixed lines live
  in `ava/ask/prompts.py: REFUSAL_LINES, ABOUT_YOSAN_LINES, OTHER_ACCOUNT_LINES`, which the
  model's rules quote too.
- **Teach code a word for plain questions, or change their answers:** see
  [Plain money questions](guide/plain-questions.md#where-to-change-things).
- **Teach code a holdings word, change a holdings answer, or the period used when a question
  names none:** see [Holdings answers](guide/holdings-answers.md#where-to-change-things).
- **Change how often the AI judge grades, or its rubric:** `AVA_JUDGE_SAMPLE_RATE`;
  `INSTRUCTIONS` and `PASSING_SCORE` in `src/ava/ask/judge.py`.
- **Change how many receipts an entry takes, or their size:** `MAX_FILES_PER_ENTRY`
  and `MAX_FILE_BYTES` in `src/ava/entries/files.py`, and the same two numbers in
  `web/src/lib/receipts.ts` (`MAX_RECEIPTS`, `MAX_RECEIPT_BYTES`).
- **Change how an opened receipt is sent** (headers, inline or download):
  `SAFE_FILE_HEADERS` and `open_file` in `src/ava/api/receipts.py`.
- **Change a colour:** in the theme's table in `web/scripts/make_themes.py`
  (`THEMES` for the roles, `CATS` for the category chips), then
  `python3 web/scripts/make_themes.py web/src` and
  `npx prettier --write web/src/theme-*.css`; `web/tests/contrast.test.ts`
  fails if a text pairing drops below WCAG AA. Which colour each category takes is
  in `web/src/lib/categories.ts`.
- **Add a theme:** its row in each table of `web/scripts/make_themes.py`
  (`THEMES`, `CATS`, `FONTS`, `TILES`, `HEADERS`) and its name in the list it
  writes; its name in `Style`, `STYLES` and `FAVICONS`
  (`web/src/lib/preferences.ts`) and in `web/src/lib/themes.ts` (loaded when
  picked), a `web/public/favicon-<name>.svg`, its label in `account.styles` in
  each language, and the theme in `THEME_CSS` in `web/tests/contrast.test.ts`.
- **Change how long a sign-in or a session lasts:** `MAX_LOGIN_AGE` in
  `src/web/login.py`, `SESSION_WEEK_SECONDS` in `src/web/sessions.py` (counted from
  signing in, not the last visit); invite
  links: `INVITE_LIFETIME` in `src/ava/people/businesses.py`.
- **Change what the bot says after a password reset:** `reset_notice` in
  `src/bot/signin_lines.py`, one per language (D92).
- **Change what WhatsApp says about a web sign-in, or how long "bukan saya" answers it:**
  `new_sign_in` and `signed_out_everywhere` in `src/whatsapp/lines.py`, one per language;
  `NOT_ME_QUESTION_SECONDS` in `src/whatsapp/not_me_questions.py` (D117).
- **Let a chat's sign-in link open another web page:** add it to `WebPage` in
  `src/bot/replies.py`. A link's page never comes from a message or an address (D120).
- **Change what "web" says on WhatsApp:** `signin_link` in `src/whatsapp/lines.py`; how long
  the link lives is `SIGNIN_LIFETIME` in `src/ava/signin/web_signin.py`, and the lines name
  the 5 minutes too.
- **Change which chat the web's pages name:** `web/src/lib/person.ts: mainChat`.
- **Change how long a WhatsApp answer can be rated:** `RECENT_ANSWER_SECONDS` in
  `src/whatsapp/recent_answers.py` (D117).
- **Change the line that says a WhatsApp answer can be rated, or which answers get it:**
  `RATING_LINES` and `is_worth_rating` in `src/whatsapp/rating_line.py` (D128).
- **Change the email sign-in limits:** a code's minutes, digits, tries and how many per
  window in `src/ava/signin/email_codes.py`; the password's length and tries in
  `src/ava/signin/passwords.py` and `src/ava/signin/email_accounts.py` (and the same numbers in
  `web/src/lib/signinSchemas.ts`, which the forms check first); a Connect Telegram link's
  minutes in `src/ava/signin/chat_connect.py`; how long an unconnected account is kept in
  `UNCONNECTED_LIFETIME` (`src/ava/deletion/unconnected.py`), which the agreement's email
  clause states, so change both. The bot's Connect words are in
  `src/bot/connect_lines.py`.
- **Change the email clause:** its summary is `email.account.clause` in
  `web/src/i18n/<language>/email.ts` and its full text is in agreement v11
  (`src/ava/agreement/texts/v11.*.md`); when its meaning
  changes, raise `NOTICE_VERSION` in `src/ava/signin/email_terms.py`, and the page then asks
  anyone adding an email to accept the new one (D92).
- **Turn on email sign-in on the page:** follow `docs/deploy.md`, "Turning on email
  sign-in": verify Yosan's sending domain in Resend, set the Turnstile pair,
  `RESEND_API_KEY` and `AVA_EMAIL_FROM`, check a code reaches a real inbox, and only then
  set `EMAIL_SIGNIN_ON=true` (D82, D86). On the server the web refuses to start with
  Cloudflare's test Turnstile secret (`src/web/settings.py: CLOUDFLARE_TEST_SECRETS`).
  The code email's words are in `src/ava/signin/email_words.py` and the welcome email's
  in `welcome_email.py` (D99); both share the frame `email_frame.html`, with their own
  rows in `email_code_rows.html` and `email_welcome_rows.html`, and each theme's colours in `email_themes.json` (written by
  `web/scripts/make_themes.py`, read by `email_themes.py`); each theme's logo is
  `email_logo_<theme>.png`, remade by `scripts/render_email_logo.py`. How long a report
  pauses codes and how long its link works are `REPORT_PAUSE` and `REPORT_TOKEN_LIFETIME`
  in `src/ava/signin/code_reports.py`; the page's words are in
  `web/src/i18n/<language>/report.ts`, the decision's words in
  `src/bot/report_lines.py` (`approved`, `rejected`, `reason_line`) and the reason's limit
  is `MAX_REASON_CHARS` in `src/ava/content/report_tables.py` (D97). The send timeout is
  `SEND_TIMEOUT` in `src/ava/signin/resend_sender.py`. The screens' words are in
  `web/src/i18n/<language>/email.ts`; the pause before "send again" is
  `RESEND_WAIT_SECONDS` in `web/src/components/signin/EmailCode.vue`, and how often
  Connect Telegram checks is `CHECK_EVERY_MS` in `signin/ConnectTelegram.vue`. Keep the
  page's Connect words in step with the bot's (`src/bot/connect_lines.py`), since the
  bot names the page's button.
- **Change a gate or add a refusal reason:** `src/ava/request/gates.py`, the reason in
  `vocabulary.py` with a migration, and its HTTP status in `ava/api/app.py`.
- **Change what Yosan's model may do:** its tools in `src/ava/ask/tools.py`
  (and the same ones over MCP in `src/ava/ask/mcp_server.py`, with the client
  side in `mcp_tools.py` and the gateway's allow-list in
  `ops/gateway/ava-routes.example.yaml`), its instructions
  in `ava/ask/prompts.py: SYSTEM_PROMPTS, RULES`.
- **Change the budget or the model:** `AVA_MONTHLY_BUDGET_USD`, `AVA_ANSWER_MODEL` and
  `AVA_MODEL_BASE_URL` in `.env` (`AI_MODEL` and
  `SUMOPOD_BASE_URL` work as shorter names); a new model needs a price in `pricing.py`.
- **Change the real runs:** the people and entries in
  `src/world/ledgers.py`, the questions in `src/world/questions.py`, the
  run in `scripts/real_runs.py`.
- **Score the classifier:** export Arthur's labels from Label Studio as JSON,
  then `uv run ava-pipeline classify-eval --labels <export.json>`; the report
  goes to `docs/classifier-eval.md`. Its prompt is `INSTRUCTIONS` in
  `src/pipeline/classifier/model.py`, its cap `AVA_CLASSIFIER_CAP_USD`.
- **Change the dashboard:** a page in `dashboard/pages/` (Markdown with SQL
  and Evidence's chart components); a new mart also needs a line in
  `DASHBOARD_TABLES` (`src/pipeline/dashboard_export.py`) and a file in
  `dashboard/sources/marts/`. Preview with `npm run dev` in `dashboard/`.
- **Deploy or update the server:** `docs/deploy.md`.
- **Write SQL that DuckDB and BigQuery spell differently:** add a
  dispatched macro to `transform/macros/portable.sql` (a `default__` and a
  `bigquery__` version) and call it from the model; then check both
  targets, with `ava-pipeline transform` and `ava-pipeline bigquery build`.
- **Change BigQuery's datasets or location:** `ops/terraform/`, and the
  same names in `.env` (`AVA_BIGQUERY_*`, read by
  `src/pipeline/bigquery/settings.py`).
- **Compare another table in both warehouses:** add it to `FINGERPRINTS`
  in `src/pipeline/bigquery/compare.py`.
- **Change the help:** edit `src/ava/ask/help/*.md`; the help tool reads the page whole,
  so nothing needs rebuilding (D124). Keep each page under 4,000 characters
  (`tests/ava/ask/test_help_tool.py`). If the change touches a fixed help answer, change its
  sentence in `src/ava/ask/help_answers.toml` too. A new how-to topic with a fixed answer
  needs a route (`Route` in `src/ava/metadata/vocabulary.py` and a migration widening
  `request_routes`), its phrases (`src/ava/ask/help_phrases.py`) and a `HelpTopic`
  (`src/ava/ask/help_routing.py`). See [Less AI](guide/less-ai.md).

- **Change the cache's lifetime or what makes a question the same:**
  `CACHE_LIFETIME` and `clean_question` in `src/ava/ask/answer_cache.py`.
- **Change how many answers run at once, or the shedding limit:**
  `AVA_MODEL_SLOTS` in `.env`; `SPEED_BAR_SECONDS` in `src/ava/ask/load_shedding.py`.
- **Change when the jobs run:** `HOURLY_CRON`, `NIGHTLY_CRON` in
  `src/pipeline/orchestration/definitions.py`; the retries in `resources.py`.
- **Change what the health check alerts on:** `src/pipeline/orchestration/health.py`.
- **Change who gets alerts:** `AVA_ADMIN_TELEGRAM_ID` and `TELEGRAM_BOT_TOKEN`
  in `.env`; how often a repeat is held back: `REPEAT_INTERVAL` in `alerts.py`.
- **Watch another service, or change when the watcher alerts:** `AVA_WATCHED_SERVICES`
  in `.env`; `HEARTBEAT_GRACE`, `MIN_ERRORS` and `MIN_ERROR_SHARE` in
  `orchestration/watch.py`; how often services beat: `HEARTBEAT_SECONDS` in
  `src/ava/telemetry.py`.
- **Add an attribute to a span:** only names, counts, timings and outcomes, never text,
  ids from a path or an exception's message (D26, agent-observability's rule 5).
- **Run the benchmark:** `scripts/bench_pipeline.py` and `scripts/bench_ava.py`,
  then `scripts/bench_summary.py` (see `docs/benchmark.md`).
