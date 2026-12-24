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
   blocked, and nothing on the admin's own row. Each asks first (`ConfirmBox`); the two that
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
   matches (`POST /v1/admin/blocked-list/removals`).

Delete data, for someone who asked, is `request_deletion` with the usual 3 days, and Undo
is `DELETE /v1/admin/people/{id}/deletion`. For a blocked person it brings the deadline
forward instead, and Undo answers 409: Unblock is their way back. Undo also answers 409 for
a deletion the person asked for themselves; only their /undo takes that back.

## Freeze: pausing someone's data at their request (D102)

Agreement v8 lets a person "ask the operator to pause using your data". The admin's row
menu offers **Freeze** for an approved person (asking for a reason of up to 200 characters,
which only the admin sees) and **Unfreeze** for a frozen one; the row shows a Frozen chip,
the day and the reason (`web/src/lib/adminPeople.ts: actionsFor`,
`web/src/components/admin/ApprovedPeople.vue`).

1. **The web back end** (`src/web/routes/freezing.py`) forwards it with the admin's id, as
   Block does, then tells the person on Telegram once, in their language (the `frozen`
   and `unfrozen` lines in `src/bot/lines.py`). Someone without Telegram hears it as the
   reply to their next message.
2. **Ava** (`src/ava/api/people_list.py: freeze`, `unfreeze`) sets or clears
   `users.frozen_at` and `users.frozen_reason` (`src/ava/people/freezing.py`). Only an
   approved person other than the admin can be frozen (409 otherwise); Unfreeze clears both
   columns, so no history is kept. Block clears a Freeze too.
3. **The gate.** `check_people` (G3, `src/ava/request/gates.py`) takes the request's `use`:
   `"record"` (an entry, a receipt, a holding or an edit to one, a question, a new category
   or kind) is refused with `frozen` (403); `"read"` and `"correct"` (reading, changing or
   deleting entries, renaming or deleting a kind or category, settings, switching the
   sheet off, reports, export) go through. Every `refusal_of` call names its use; helpers
   take it as a `use` keyword. `tests/ava/request/test_freeze_sweep.py` reads Ava's routers
   and fails if a changing route isn't `"record"`, a listed correction or an on/off switch.
4. **The chats** answer `frozen` with the one paused line (`src/bot/handlers.py`,
   `src/bot/answers.py: refusal_line`, `src/bot/layout.py: gone_card`, `src/whatsapp/drafts.py`).
   **The web** shows a banner on every page and closes Add and Ask
   (`web/src/lib/pages.ts: mayOpen`), from `/api/me`'s `is_frozen`.
5. **The jobs** pass them by with `not_frozen`: no daily summary (nor WhatsApp's
   first-message one, `src/ava/whatsapp/people.py`), no sheet write (the
   sheet stays due for after Unfreeze), no price refresh, no sheet notice. The purges keep
   running: the 90-day ones as usual, and the 7-day clean-up never reaches a frozen account,
   which is always approved.
