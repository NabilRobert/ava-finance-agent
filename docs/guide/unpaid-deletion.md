# Deleting accounts that stay unpaid (D160)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

An account frozen for not paying is deleted after 30 days, if the person was warned in time.
Everything here is off until `AVA_UNPAID_DELETION_ON=true`, and does nothing at all while plans
are off.

```mermaid
flowchart LR
    A[Daily job] --> B{Allowed today?}
    B -- yes --> C[Ask again, locked]
    C -- still yes --> D[Delete, tell the admin]
```

## One account, day by day

Made-up example: free until 4 March 2027, extra days 5 to 7 March, frozen from 8 March.

1. **31 March, 7 days before.** The decision turns to "warn" and Yosan sends the
   [last warning](#the-last-warning). Once it has reached the person, `src/ava/plans/unpaid_facts.py: record_day_told` keeps the day it named (7 April)
   and when. A warning that never arrived is never written, so it can't count. When the
   wait had last [started over](#when-the-wait-starts-over) is kept with it: if it starts over
   again while the text is on its way, the two differ and the text doesn't count.
2. **Every day** `ava purge-deletions` runs with the owner's login
   (`src/ava/deletion/owner_jobs.py: run_deletions`). People who asked to leave go first, then
   `src/ava/deletion/unpaid_job.py: delete_unpaid_accounts` looks at everyone unpaid.
3. **The decision.** `src/ava/plans/unpaid_facts.py: unpaid_facts` reads the plan, when the
   wait last started over and the days told; `src/ava/plans/unpaid_decision.py: unpaid_decision` answers
   delete, warn or neither, with the reason. It is one pure function, so every rule is tested
   without a database.
4. **7 April.** `_delete_if_still_due` locks the person's row, reads everything again and asks
   again. Approving a payment takes the same lock, so a payment approved at that moment wins.
5. **The deletion** is the one /delete uses (`src/ava/deletion/owners.py: delete_owner_in`): rows,
   files, the data key, and the record of approved payments. It leaves a fingerprint that the
   free month was used (`src/ava/plans/free_month_list.py: keep_free_month_used`), so signing up
   again gives no second one. There are no 3 more days: the 30 days and the warning came before.
6. **The admin** gets one message with a tag, never a name
   (`src/ava/deletion/unpaid_alerts.py: deleted_alert`). It says when a business has no members
   left; the business itself stays.

## When nobody is deleted

| Case | What happens |
|---|---|
| Test user, or plans off | Never looked at |
| Paid again | Stays, also when it was approved while the job ran |
| A proof waits for the admin | Stays until it is decided; the admin hears once, on the day it would have gone |
| Proof turned down, or approval undone | At least 7 more days, and only a day told after that decision counts: they may have thought they had paid |
| Cancelled after sending a proof | The same, as cancelling hides the day it was turned down |
| No warning reached them | Stays frozen; the admin hears once, 7 days after it was due |
| Warned less than 7 days ago | Waits until the 7 days are over |
| More than 7 days past the named day | Warned again, with a new day |
| Paused at their own request (Freeze, D102) | Stays; the admin hears once. Unpaused, they are warned again first |
| Undid their own deletion, stopped being a test user, got a cut free month back, or plans came on again | Warned again first, and at least 7 more days |
| A backup was restored | Everyone is warned again first, and has at least 7 more days: a payment since the backup is gone from it |
| Dates that can't be right (ended before the first free month did; for someone whose free month was used before, before the day before plans start) | Stays; the admin hears once |
| The job has no `AVA_MASTER_KEY` | Everyone due stays, or they could have a second free month; the admin hears at every run |
| An error on that account | Stays and is tried again daily; the others go on, and the admin hears once |
| `AVA_PLANS_START_ON` wrong or changed | Nobody is deleted; the admin hears once which day to put back |
| `AVA_UNPAID_DELETION_ON` off | Stays; the admin hears once who would have gone, and no second warning is owed |

A reply that named the day counts as a warning too, but the last warning still goes out.

## When the wait starts over

Someone could be warned, then have a reason to think they are safe. When that reason ends, an
old warning no longer counts: they are warned again, and at least 7 more days pass (bugs 266,
283 and 293). `src/ava/plans/unpaid_facts.py: _restarted_at` takes the newest of:

- **a payment turned down**, an approval undone, or a request cancelled after its proof;
- **a hold that ended:** they undid their own deletion, the admin lifted their pause, they stopped
  being a test user, or the admin gave their cut free month back (it can be over already). The database itself writes `unpaid_holds_ended` (triggers in
  migration 0098), so a row changed by hand counts too;
- **plans switched on again**, or a wrong `AVA_PLANS_START_ON` put right;
- **a backup restored:** somebody may have paid since it was made.
  `ava deletions-reapply --yes` starts the wait over ([backups.md](../backups.md)).

The last two are for everyone at once, so they are one row, `everyones_wait`
(`src/ava/plans/everyones_wait.py`). `note_restarts` looks for both when Yosan's API starts and
at each run of the job, so a restore is noticed also when nobody typed the command. The row
keeps the ids of the Postgres server and of its own table. A restore makes the table anew, with
another id, while the row still holds the old one. A snapshot of the whole server keeps both
ids, so there only the command helps.

## The one day every text names

`src/ava/plans/named_days.py: named_days` gives the day to name, from the same decision the job
acts on. The frozen reply in both chats, Paket, the reminders and the admin's list all read it
there, so nobody is deleted before a day they were named.

- **The day can move later.** Until a warning has reached the person, the job keeps waiting for
  one, so the day named is always at least 7 days away: named again tomorrow, it is a day later.
- It gives **no day** while the deletion is held (a payment waits, say) or when the day has
  passed. The texts then say the account is deleted if it stays unpaid, without a date.
- A frozen reply counts as telling the day only once it was sent: the chat then calls
  `src/ava/api/deletion_day.py: deletion_day_told` with what the refusal carried.

**After a payment is turned down or an approval undone,** the message names the new day when the
account is frozen, and no day when it isn't (`named_days.py: deletion_day_if_frozen`). Telegram
hears it at once and the bell keeps it, both with the day of that moment; WhatsApp says it with
the next reply, with the day as it is then. The words are in `src/bot/frozen_lines.py:
still_frozen` and `web/src/lib/bell.ts: noteText`. No email is sent about either.

## The last warning

1. Every 10 minutes Yosan's loop calls `src/ava/plans/last_warning.py: write_last_warnings`. From
   08:00 where they live, it asks the decision above about everyone long unpaid, and writes a
   `before_deletion` reminder for those to warn today.
2. It goes out like every reminder ([plans.md](plans.md#reminders-when-a-plan-ends)): on
   Telegram, by email, and on WhatsApp with the next reply. The web shows it too, but a
   pop-up doesn't count as telling them.
3. Once a channel delivered it, `keep_warning_told` keeps the day it named and puts a copy in the
   bell. Blocking the bot, or an email Resend may not have taken, doesn't count.
4. If nobody could be reached that day, it is owed again the next day, with a day 7 days
   after that. After one that arrived there is no second, unless the wait starts over or
   more than 7 days pass after the day without a deletion.

None is written while the setting's start day isn't the one the job knows (below), or while a
payment waits, and a switched-off deletion sends the first one only.

## The day plans start can't be changed by mistake

Every unpaid day is counted from `AVA_PLANS_START_ON`, so a mistyped year would make people
overdue at once. `src/ava/deletion/start_day.py: is_start_day_right` keeps the day in the
table `kept_start_day`. While that day is ahead, the setting may move to today or later: a
day already past is taken for a typing mistake, and the admin is told. Once it has passed, the
setting has to say the same day, also after it was emptied for a while. A day that was
already more than 33 days past when the job first saw it isn't believed: the 3 extra days and
the 30 frozen ones, as no account can be due sooner than that after plans start. Freezing isn't
covered: putting the day back undoes it.

So the job has to see the day before plans start, or at most 33 days after. Later than that it
doubts the right day too, deletes nobody and tells the admin, and the row in `kept_start_day`
is set by hand: [deploy.md](../deploy.md#plans) has the command.

## Two caps, one run at a time

At most `MAX_UNPAID_DELETIONS_PER_DAY` (2) unpaid accounts go a day, the longest overdue
first. An account that stays uses none of it. People's own requests keep their own 2 a day
and their promised time: `src/ava/deletion/day_counts.py` keeps the two apart.

A cap is read once per run, so two runs at once would each use it whole. A run therefore holds
a database lock (`src/ava/deletion/one_run.py: only_deletions_run`); a second one deletes
nothing, says so and exits with an error.

## Where to change things

- When the last warning is owed and what counts as told: `src/ava/plans/last_warning.py`.
- The rules and the 7 days: `src/ava/plans/unpaid_decision.py` (`NOTICE`).
- The 30 days and the 3 extra days: `src/ava/plans/unpaid.py`.
- The daily cap: `src/ava/deletion/unpaid_job.py`.
- What the admin reads: `src/ava/deletion/unpaid_alerts.py`.
- The tables: `src/ava/content/unpaid_tables.py`.
