# The flow of the admin's safety tools: from Block to the purge (D91)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

The admin blocks someone for abuse from the dashboard; a week later the daily purge deletes
them, unless the admin unblocks them first.

```mermaid
flowchart LR
    page["Admin page: row menu, confirm<br/>ApprovedPeople.vue, PersonActions.vue"] --> web["POST /api/admin/people/{id}/block<br/>src/web/routes/business.py: act_on_person"]
    tg["Telegram Block button<br/>src/bot/decisions.py: on_block"] --> ava
    web --> ava["POST /v1/admin/people/{id}/block<br/>src/ava/api/people_list.py: block"]
    ava --> block["block_person: declined, sessions ended,<br/>name gone, deletion due in 7 days"]
    block --> unblock["Unblock within 7 days<br/>unblock_person: approved, deletion cancelled"]
    block --> purge["ava purge-deletions, daily, 2 a day<br/>src/ava/deletion/owners.py: purge_due_deletions"]
```

1. **The row.** The Admin page lists everyone approved or blocked
   (`src/ava/people/people_list.py: listed_people`), with a filter and each person's deletion day.
   A row's menu offers what fits them (`web/src/lib/adminPeople.ts: actionsFor`): Block and
   Delete data, Undo while a deletion is pending, Unblock and "delete sooner" for someone
   blocked, and nothing on the admin's own row. Making someone a test user, or ending it, is in
   the same menu ([Plans](plans.md#test-users), D161). Each asks first (`ConfirmBox`); the two that
   delete want the person's tag typed.
2. **The web back end** forwards it with the admin key and the admin's own user id as
   `actor_user_id` (`src/web/routes/business.py: act_on_person`). Telegram's Block button
   does the same from the bot (`src/bot/decisions.py: on_block`).
3. **Ava** refuses any tool aimed at `actor_user_id` (409). Block runs
   `src/ava/people/approvals.py: block_person`: the account is declined, its web sessions end, its
   name goes, and `src/ava/deletion/owners.py: request_deletion` makes the deletion due
   `BLOCK_GRACE` later (an earlier one is kept). The route logs the Yosan id and answers
   with the deadline, which Telegram's answer repeats.
4. **The blocked person hears nothing.** The bot ignores a declined person, and
   `cancel_deletion` refuses while they're declined, so their /undo can't cancel it.
5. **Unblock** (`unblock_person`) sets them approved and cancels the deletion while they
   still exist. It cancels only what the Block scheduled, never a deletion the person or
   the admin asked for (`pending_deletions.requested_by`). Otherwise the daily purge
   deletes them when the week is up, within its cap of two a day, which takes people's own
   requests first, then the admin's, then Blocks' (`src/ava/deletion/owners.py: _due`). Each deletion first locks the pending row and skips it if it was
   cancelled meanwhile (`src/ava/deletion/owners.py: delete_owner_if_due`).
6. **The blocked list.** In the transaction that deletes a blocked person, the purge first
   keeps keyed fingerprints of their Telegram id, WhatsApp id, phone and email
   (`src/ava/deletion/blocked_list.py: list_if_blocked`, table `blocked_fingerprints`). Telegram's
   registration (`src/ava/agreement/registration.py: person_with_agreement`) answers a match
   as declined without registering anyone, so the bot stays silent; WhatsApp asks
   `is_blocked_whatsapp`; a web sign-up by email, and adding an email to an account, ask `is_blocked_email` (D94). The
   dashboard's Blocked list section shows a count and removes the entry a typed id or email
   matches (`POST /v1/admin/blocked-list/removals`). Its card,
   `web/src/components/admin/FingerprintList.vue`, is also the free-month list's ([Plans](plans.md#someone-caught-wrongly)).

Delete data, for someone who asked, is `request_deletion` with the usual 3 days, and Undo
is `DELETE /v1/admin/people/{id}/deletion`. For a blocked person it brings the deadline
forward instead, and Undo answers 409: Unblock is their way back. Undo also answers 409 for
a deletion the person asked for themselves; only their /undo takes that back.

## Freeze: pausing someone's data at their request (D102)


### What the person sees

The admin opens the Admin page, picks a person's row menu and presses **Freeze**. A
confirm box asks for a reason, which only the admin sees. The row then shows a "Frozen"
chip with the day and the reason. The frozen person gets one Telegram message saying
their account is paused. After that, anything that would record or ask gets the same
"paused" line in the chat. On the web they see a banner on every page, and Add and Ask
are closed. Reading, downloading, correcting and deleting still work. **Unfreeze** ends
it and sends one more message.

This is the pause that agreement v8 promises: "ask the operator to pause using your
data. While it's paused, Yosan can't record or answer for you"
(`src/ava/agreement/texts/v8.en.md`). The same text says you can still
read, correct, download or delete, and that 90-day chat deletion keeps running. Block
(D91) can't be that pause, because Block shuts the account, ends its sessions, forgets
the name and deletes the data later.

### The flow

Example: the admin freezes a synthetic person, "Rina" (Telegram, English). Rina then
types `kopi 25000` to the bot. Later the daily summary job runs.

**Part A: the admin presses Freeze**

1. `web/src/lib/adminPeople.ts: actionsFor` decides which buttons Rina's row offers. For
   an approved person who isn't the admin, that is `freeze` (or `unfreeze` once
   `frozen_at` is set), then `block` and `delete`. The admin's own row offers nothing.
2. `web/src/components/admin/ApprovedPeople.vue: confirm` runs when the admin confirms.
   Freeze is in `REASONED_ACTIONS`, so the confirm box (`ui/ConfirmBox.vue`) asks for a
   note of up to `MAX_FREEZE_REASON = 200` characters. A counter under the field shows
   how many are used; past the limit it turns red and says why Freeze waits
   (`adminPeople.reasonTooLong`). The admin types "asked to pause while travelling". The component emits `act` with the reason.
3. `web/src/pages/AdminPage.vue: act` calls `lib/adminPeople.ts: sendAction`, which posts
   `{ reason }` to `/api/admin/people/<Rina's id>/freeze`. Afterwards it reloads the
   list, so the row shows what Ava now holds.
4. `src/web/routes/freezing.py: freeze` is the web back end. `admin_only` refuses anyone
   but the admin (403). `FreezeChoice` checks the reason is 1 to 200 characters. It adds
   the admin's own Yosan id as `actor_user_id` and forwards the call to Ava with the
   admin key (`admin_headers`). This router is registered before `business.py`
   (`src/web/app.py`), because business's `/{action}` route would otherwise
   catch these paths.
5. `src/ava/api/people_list.py: freeze` is Ava's side. `refuse_own_account` refuses the
   admin's own account (409). `FreezeAction` strips spaces, so a reason of only spaces
   fails (422).
6. `src/ava/people/freezing.py: freeze_person` runs one `UPDATE users`. It only matches
   if Rina is `approved` and `frozen_at` is still empty. It sets `frozen_at = now` and
   `frozen_reason = "asked to pause while travelling"`, and returns her Telegram id and
   language. No match (pending, blocked, already frozen, unknown) means `None`, and the
   route answers 409. Ava logs "the admin froze <id>", and that log line is the only
   history (D102 chose not to add a history table).
7. The columns come from `migrations/versions/0063_account_freeze.py`. It adds
   `users.frozen_at` (timestamp, empty while not frozen) and `users.frozen_reason`
   (up to 200 characters). A CHECK (`users_frozen_reason_needs_freeze`) makes sure a
   reason can't exist without a freeze. It also adds `frozen` to the allowed values of
   `requests.refusal_reason`.
8. Back in `src/web/routes/freezing.py: _tell_person`, the web back end picks the
   `frozen` line in Rina's language (`bot/replies.py: lines_in`) and sends it on
   Telegram (`src/web/messengers.py: telegram_teller`). If sending fails, it is only
   logged, so the Freeze still counts. The admin's reason is never sent. Someone whose
   only chat is WhatsApp hears it from there with their next reply (D117).

**Part B: Rina tries to record an entry on Telegram**

9. `src/bot/people.py: approved_user` looks Rina up in Ava on every message. A Freeze
   doesn't change her status: she is still approved and signed in.
10. `src/bot/handlers.py: on_text` first tries `bot/assets.py: offer_holding`.
    `kopi 25000` names no holding, so it goes on to `entry_from_text`, which calls
    `ava_client: AvaClient.draft` (`POST /v1/entries/drafts`).
11. `src/ava/api/entries.py: draft_from_message` calls
    `src/ava/entries/drafts.py: draft_entry`, which runs
    `src/ava/request/recorded.py: recorded_request`.
12. `src/ava/request/gates.py: admit` runs the gates G1 to G5 (the checks every request
    passes before Ava does any work). Everything through `admit` records or asks, so it
    calls `check_people(..., "record")`.
13. `src/ava/request/gates.py: check_people` (G3) reads Rina's row. She is approved and
    has accepted the agreement, but `frozen_at` is set and the use is `"record"`, so it
    raises `RefusedError(RefusalReason.FROZEN)`. The categoriser and the
    model are never called.
14. `src/ava/request/recorded.py: refused` saves a request row with status `refused` and
    reason `frozen` (this is why migration 0063 changed the CHECK). It returns
    `{"status": "refused", "reason": "frozen"}`. `api/shared.py: result_response` sends it
    as HTTP 403 (`REFUSAL_STATUS`). The text isn't kept in the chat thread, because
    `api/chat.py: keep_draft_exchange` only keeps drafts and their notes.
15. `src/bot/handlers.py: _reply_to_draft` sees `bot/frozen.py: read_frozen` finds a freeze and
    replies with its line, here `lines.frozen`, the paused line. In English
    (`src/bot/lines_en.py`): "Your account is paused, as you asked: Yosan isn't recording
    or answering for you. Your data is kept, and you can still see it, download it or
    delete it."

**Part C: the daily summary passes Rina by**

16. `src/bot/daily_summary.py: run_daily_summaries` runs beside the bot, once a minute
    (`CHECK_EVERY_SECONDS = 60`). It calls Ava's `GET /v1/daily-summaries/due`
    (`src/ava/api/summaries.py: due`).
17. `src/ava/entries/daily_summary.py: due_summaries` selects people whose summary is
    due. Its WHERE clause includes `not_frozen(users.c.user_id)`, beside
    `not_pending`. So Rina isn't in the list, and nothing is sent.
18. `src/ava/people/freezing.py: not_frozen` builds "no row in an aliased copy of `users`
    has this id with `frozen_at` set". The alias matters: without it, a query that
    already reads `users` would compare the column with itself.
19. `summary_sent_for` isn't moved on while she is frozen. After Unfreeze, the next round
    sends only the latest day's summary, not the missed ones (`covered_day`).

**Unfreeze** is the same path in reverse: `web/src/lib/adminPeople.ts: sendAction`
posts to `/api/admin/people/<id>/unfreeze`, then `src/ava/api/people_list.py: unfreeze`
and `src/ava/people/freezing.py: unfreeze_person` clear both columns (404 if she wasn't
frozen). Then `_tell_person` sends the `unfrozen` line.

### Diagram

```mermaid
sequenceDiagram
    actor Admin
    participant AdminPage as Web: AdminPage.vue
    participant WebAPI as Web back end: routes/freezing.py
    participant Ava as Ava: people_list.py / freezing.py
    participant DB as Postgres users / requests
    participant TG as Telegram
    actor Rina
    participant Bot as Bot: handlers.py
    participant Gate as Ava: gates.py check_people
    participant Job as Bot: run_daily_summaries

    Admin->>AdminPage: Freeze, reason "asked to pause while travelling"
    AdminPage->>WebAPI: POST /api/admin/people/{id}/freeze {reason}
    WebAPI->>Ava: POST /v1/admin/people/{id}/freeze {actor_user_id, reason}
    Ava->>DB: UPDATE users SET frozen_at, frozen_reason (approved, not frozen)
    Ava-->>WebAPI: {status: frozen, telegram_user_id, language}
    WebAPI->>TG: the "frozen" line (no reason)
    TG-->>Rina: Your account is paused...
    Rina->>Bot: kopi 25000
    Bot->>Ava: POST /v1/entries/drafts
    Ava->>Gate: admit -> check_people(use="record")
    Gate->>DB: read approval_status, frozen_at
    Gate-->>Ava: RefusedError(FROZEN)
    Ava->>DB: requests row: refused, reason frozen
    Ava-->>Bot: 403 {status: refused, reason: frozen}
    Bot-->>Rina: the paused line
    Job->>Ava: GET /v1/daily-summaries/due
    Ava->>DB: due_summaries ... AND not_frozen(user_id)
    Ava-->>Job: list without Rina
```

### Side paths

- **The three uses.** `src/ava/request/gates.py`: `type Use = Literal["read",
  "correct", "record"]`. Every caller of `check_people` or `api/shared.py: refusal_of`
  must say which one, so no route is left open by a default.
  - `read` looks and changes nothing: listing entries, monthly totals, holdings and
    worth, the assets choice, the holdings-deletion page, the spreadsheet export
    (`api/exports.py`), chat history. Always allowed while frozen.
  - `correct` changes or removes what she already has, or withdraws a use: fixing a
    saved entry (`entries/fixes.py`), discarding an unsaved draft, editing or deleting a
    holding, renaming or deleting a category or holding kind, asking for or undoing the
    holdings deletion, switching the sheet off, the assets switch, a report to the
    operator (`api/reports.py`). Always allowed.
  - `record` adds something new or reaches the model: a new entry draft (text, photo, web
    form), confirming or changing a draft, receipts (`entries/attach.py`), a question
    (`ask/answer.py`), a new holding or kind or category, an answer's thumbs rating
    (`api/feedback.py`), switching the sheet on, the sheet's manual refresh, `/new`.
    Refused as `frozen` (403).
- **The sweep test.** `tests/ava/request/test_freeze_sweep.py` reads every route in
  `api/app.py: ROUTERS` and fails if a changing route isn't `record`, a listed
  `CORRECTIONS` entry, or a listed route with two uses (`TWO_USES`): an on/off switch, or a
  payer's number, whose first is `record` and whose change is `correct` (D153). A new route can't quietly stay open.
- **Order of the G3 checks.** Pending gives `awaiting_approval`, then not approved gives
  `unknown_user`, then a missing agreement gives `agreement_needed`, and only then
  `frozen`. A frozen person who still owes a new agreement sees the agreement first.
- **A card shown before the Freeze.** Tapping ✅ on an old draft card goes through
  `admit`, gets `frozen`, and `src/bot/layout.py: gone_card` shows the paused line.
  Holdings, kinds, categories and the sheet buttons do the same (`bot/assets.py`,
  `bot/own_kinds.py`, `bot/own_categories.py`, `bot/sheet*.py`). A thumbs tap shows it
  as an alert (`bot/answers.py: on_rate`). A question's refusal goes through
  `bot/answers.py: refusal_line`.
- **WhatsApp.** `src/whatsapp/drafts.py: _why_not` says the same line
  (`Frozen.line`), and questions use the same `refusal_line` (D69). A
  WhatsApp-only person gets the paused and unpaused lines with their next reply, since
  Yosan never writes first there: `src/ava/people/freeze_notices.py: flip_freeze_notice`
  marks `users.freeze_notice_due_at`, and a pause that ended before they wrote cancels
  itself. When the reply is already the refusal, the notice isn't said a second time
  (`src/whatsapp/due_notices.py: without_repeats`, D117).
- **The web banner.** `/api/me` carries `is_frozen` (`src/web/routes/account.py`, from
  Ava's `api/account.py` or `api/people_telegram.py`). `web/src/App.vue` passes it to the
  viewer. `web/src/layout/AppShell.vue` shows a `NoteBox` with `shell.frozen` (the same
  words as the chat line) on every page. `web/src/lib/pages.ts: mayOpen` and
  `isPathOpen` hide `CLOSED_WHILE_FROZEN = ['add', 'ask']` from the navigation, Home's
  shortcuts and the Entries page's add button.
- **A tab opened before the Freeze** (bug 106). The first refusal shows the paused words
  (`web/src/lib/failure.ts: failureMessage`, `lib/chat.ts`). `lib/session.ts:
  catchUpOnFreeze` then reloads `/api/me`, so the banner appears.
- **Other jobs that skip a frozen person** (all use `not_frozen` or `frozen_at IS NULL`):
  - sheet writes: `src/ava/sheet/queue.py: _due_now`. The sheet stays due and is
    written after Unfreeze.
  - the refresh after a price fetch: `src/ava/sheet/queue.py: queue_refresh`, called by
    `holdings/price_fetch.py: run_fetch_prices` (`ava fetch-prices`, every 6 hours). The
    fetch itself is global and still runs.
  - lost-sheet notices: `src/ava/sheet/notices.py: lost_to_tell`. The notice waits.
  - WhatsApp's first-message summary: `src/ava/whatsapp/people.py:
    first_message_summary`.
- **What keeps running.** The 90-day purges (`ava purge`) have no freeze check, as v8
  promises. Nothing is scheduled for deletion by a Freeze. The holdings-deletion reminder
  (`ava/holdings/deletion.py: due_reminders`) still goes out, because that deletion is
  something she asked for.
- **Block clears a Freeze.** `src/ava/people/approvals.py: block_person` sets
  `frozen_at` and `frozen_reason` to None. A blocked person can't be frozen,
  because `freeze_person` needs `approved`.
- **Migration rollback.** `0063` downgrade turns `frozen` refusals into
  `awaiting_approval`, so the older CHECK still holds.

### Safety rules

| Rule | Where (file: function) |
|---|---|
| Only the admin can freeze or unfreeze | `src/web/routes/freezing.py: freeze` (`admin_only`); Ava router `dependencies=[Depends(admin_only)]` in `src/ava/api/people_list.py` |
| The admin can't freeze their own account | `src/ava/api/people_list.py: refuse_own_account`; `web/src/lib/adminPeople.ts: actionsFor` (no buttons on `is_you`) |
| Only an approved, not-yet-frozen person can be frozen | `src/ava/people/freezing.py: freeze_person` (WHERE clause) |
| The reason is 1 to 200 characters and never reaches the person | `src/web/routes/freezing.py: FreezeChoice`; `src/ava/api/people_list.py: FreezeAction`; `_tell_person` sends only the fixed line |
| A reason can't exist without a freeze | `migrations/versions/0063_account_freeze.py` (`users_frozen_reason_needs_freeze`) |
| Every route says its use; only `record` is refused | `src/ava/request/gates.py: check_people`, `Use`; `tests/ava/request/test_freeze_sweep.py` |
| Anything through `admit` counts as `record` | `src/ava/request/gates.py: admit` |
| Daily jobs skip a frozen person | `src/ava/people/freezing.py: not_frozen`, used in `entries/daily_summary.py: due_summaries`, `sheet/queue.py: _due_now`, `queue_refresh`, `sheet/notices.py: lost_to_tell` |
| Purges keep running | no freeze check in the purge code (by design, D102) |
| Unfreeze keeps no history | `src/ava/people/freezing.py: unfreeze_person` clears both columns |
| A failed Telegram notice doesn't undo the Freeze | `src/web/messengers.py: telegram_teller` |

### Where to change things

- To change what the person is told, edit `frozen` and `unfrozen` in
  `src/bot/lines_en.py`, `lines_id.py`, `lines_ja.py`, and `shell.frozen` in
  `web/src/i18n/<language>/app.ts` for the web banner.
- To change whether a route works while frozen, change the `use` it passes to
  `refusal_of` or `check_people`. If it becomes allowed, add it to `CORRECTIONS` in
  `tests/ava/request/test_freeze_sweep.py`.
- To make another job skip frozen people, add `not_frozen(<user id column>)` to its
  query (`src/ava/people/freezing.py`). That is the admin's Freeze only: for someone frozen for
  not paying (D160), ask `src/ava/plans/plan_on.py: is_frozen_for_not_paying` as well.
- To change which web pages close, edit `CLOSED_WHILE_FROZEN` in `web/src/lib/pages.ts`.
- To change the reason limit, change `FROZEN_REASON_MAX` (`src/ava/content/tables.py`),
  `MAX_REASON_CHARS` (`src/web/routes/freezing.py`), `MAX_FREEZE_REASON`
  (`web/src/lib/adminPeople.ts`), and the column needs a new migration.
- To change who can be frozen, edit the WHERE in `freezing.py: freeze_person` and
  `actionsFor` in `web/src/lib/adminPeople.ts`.
- Admin-side words (Freeze, Unfreeze, the confirm, "Frozen since"): `web/src/i18n/<language>/adminPeople.ts`.

### Glossary

- **Freeze**: the admin's pause of an approved person's data, at their request. Nothing
  new is recorded or answered; everything they have is kept. Lives in
  `src/ava/people/freezing.py`.
- **Use** (`read`, `correct`, `record`): what a request does with the person's data.
  Only `record` is refused while frozen. `src/ava/request/gates.py: Use`.
- **G3**: the third admission gate, `check_people`. It checks the person exists, is
  approved, has accepted the agreement, and now, isn't frozen for a `record` use.
- **`not_frozen`**: a small SQL condition that the daily jobs add to their queries so a
  frozen person is left out. `src/ava/people/freezing.py`.
- **The paused line**: the one fixed reply (`Lines.frozen`) the chats give a frozen
  person for anything that would record or ask. It is also the Freeze notice.
- **Sweep test**: a test that reads all of Ava's routes and fails if a changing route
  could let a frozen person record. `tests/ava/request/test_freeze_sweep.py`.
