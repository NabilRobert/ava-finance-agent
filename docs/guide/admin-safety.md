# The flow of the admin's safety tools: from Block to the purge (D91)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

The admin blocks someone for abuse from the dashboard; a week later the daily purge deletes
them, unless the admin unblocks them first.

```mermaid
flowchart LR
    page["Admin page: row menu, confirm<br/>ApprovedPeople.vue, PersonActions.vue"] --> web["POST /api/admin/people/{id}/block<br/>src/web/routes_business.py: act_on_person"]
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
   `actor_user_id` (`src/web/routes_business.py: act_on_person`). Telegram's Block button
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
