# Plans and their limits (D129 to D131, D160)

Yosan has one plan, Pribadi, Rp40.000 a month. Gratis, the free plan, went with D160: the
first month of Pribadi is free instead, then 3 extra days, and after those an account with
nothing paid is unpaid (frozen for not paying, then deleted; see "Which plan" below). Test
users (`users.is_test_user`) are on Pribadi and never pay. A plan sets how many questions a
model answers for you and how many receipt photos you keep.

Plans begin on one day, `AVA_PLANS_START_ON`. Unset, or a day still to come, nothing
changes for anyone: the old limits apply, and the plan routes answer 404. The tests check
both cases for each limit. Blank, or only spaces, counts as unset; a mistyped date stops
start-up (`src/ava/plans/start_date.py`).

Once the day has passed, it never changes. To turn plans off, empty it; to turn them on
again, put the same day back. A later day would give everyone a new free month on top of
days already paid (bug 173), so any paid days that fell in the gap are given back by hand. Receipts
sent while the day was empty still count toward that month once it is back, since they are
counted from stored receipts; questions asked then don't, since only questions asked under a
plan are marked (bug 175, left as it is).

## The numbers

All in `src/ava/plans/catalog.py`, the one place the API, the pages and the chats read them.

| | Pribadi |
|---|---|
| Price a month | Rp40.000 (the first month free) |
| Questions a model answers | 300 a month, at most 30 a day; then 3 a day until the 1st |
| Receipt photos | 100 a month |
| One person's share of today's AI budget | half |

Two limits stay as they were for everyone: 10 questions in 10 minutes, and 50 MB of
receipts a day with the disk floor. While no plan applies, one person's share is a quarter.

## The flow: a question once plans have started

```mermaid
flowchart LR
    A[Question] --> B{Needs a model?}
    B -- no --> C[Answered, free]
    B -- yes --> D[Plan check, then the model]
```

1. **Which rule.** `ask/answer.py: _meet_daily_rule` calls `ask/plan_gate.py: plans_apply`.
   Before the start, or in a business made before it, the old 30-a-day rule counts every
   question, as before.
2. **Free answers.** Fixed lines, plain answers (D125), small talk and cached answers never
   count and never stop. A question about the plans themselves ("berapa harga paket?",
   "nomor rekening yosan") gets one fixed line pointing to Paket, read by code ahead of the
   router (`ask/routes.py: answer_by_code`, `ask/plan_answer.py`, D147).
3. **The plan check.** Just before a model runs, `ask/answer.py: _admit_to_model` calls
   `plan_gate.py: admit_model_answer`. It reads the plan (`plans/plan_on.py: plan_on`),
   takes the person's lock, counts (`plans/usage.py: ai_questions_used`), and asks
   `plans/allowance.py: allowance_today` how many are left today. Past them it refuses with
   `question_limit` (or `daily_limit` for Pribadi's 30) and the day they come back. Once
   Pribadi's 300 are used it gives 3 a day (`ai_questions_a_day_after`), but none more on the
   day that crossed 300. A question left mid-answer still counts; one Ava failed doesn't. It then writes a
   `model_questions` row, the count's marker.
4. **The budget.** `ensure_budget`, then `plans/plan_shares.py: ensure_shares`: the
   person's share.
5. **The reply.** A refusal goes back with `back_on`. Telegram and WhatsApp say the day with
   `bot/limit_lines.py`; the web with `ChatTurn.vue` and `lib/dates.ts: fullDate`.

Receipts work the same way in `entries/attach.py: _check_plan`, before the file is stored.
The entry is already saved, so a refusal costs only the photo. The categoriser's guesses
meet the same share (`entries/categories.py: _guess`); past it an entry goes in Lainnya.

## Which plan, on which day

`plans/plan_on.py: plan_on` works it out each time; nothing is switched on or off.

- **Test user:** `users.is_test_user`, set for everyone there at the deploy (migration 0095),
  and since then by the admin (see "Test users" below). Pribadi with no end, never charged,
  reminded, frozen or deleted.
- **Paid:** a `paid_periods` row covers today. The payments part writes them (D134).
- **Free month:** a month of Pribadi from the day one joined, or from the start for someone
  who joined before it. It is worked out from `users.created_at`, with no rows written.
  Once per person: someone whose identifiers had a free month before ends theirs on
  `users.free_month_ends_on` (see "The free month once" below).
- **Grace (the extra days):** 3 days of Pribadi after a paid stretch or the free month ends.
- **Unpaid:** otherwise. `unpaid` carries the day the account freezes for not paying and the
  day it is deleted (`plans/unpaid.py: unpaid_dates`), counted from the newest end however
  long ago, and `payment_waiting` says a payment waits (`check`: a proof the admin has yet to
  look at; `start`: approved, its days still to come on the person's own today, whatever the
  request reads, as nothing settles it to active until a page is read; bug 277), which holds
  off both. A proof turned down, an approval undone or a request cancelled after its proof
  (`plan_on.py: turned_down_at`, bug 278) moves the deletion to at least a week after that
  decision (`plans/unpaid_decision.py: unpaid_decision`).

An approval while frozen opens the account at once, with no code: an approved request holds
off the freeze like a waiting proof. Its paid days begin by themselves 3 days later, or on
the day the code comes (`payments/periods.py: first_day_from`).

## Test users

The admin gives or ends the status from a person's row menu on the Admin page (D161).

```mermaid
flowchart LR
    A[Row menu, confirm] --> B[Web back end]
    B --> C[Ava]
    C --> D[users.is_test_user]
```

1. **The menu.** `web/src/lib/adminPeople.ts: actionsFor` offers "Make a test user", or "End
   test user status" to someone who is one. Neither for a blocked person or the admin's own row.
2. **The web back end** (`src/web/routes/business.py: act_on_person` and `end_test_user`) checks
   it is the admin and passes their own id on.
3. **Ava** (`src/ava/api/people_test_user.py`) refuses the admin's own account (409), and
   `src/ava/people/mark_test_user.py` changes the one column, for an approved person only. Making
   someone a test user twice is a 409; ending what isn't there is a 404.
4. **What follows at once.** `plan_on` reads the column each time, so an account frozen for not
   paying opens everywhere. A reminder written before and not yet told reaches them nowhere
   (`plans/reminder_reads.py: still_true_reminders`); what is already in their bell stays.
5. **Ending it.** Their paid days and an open payment request were never touched, so they count
   again. Someone whose free month is over is frozen at once. The unpaid deletion doesn't count an
   older warning: it warns again and waits at least 7 more days (the trigger
   `users_unpaid_hold_lifted` in migration 0098).

The person is sent nothing: their Paket page says they are a test user.

## The free month once

```mermaid
flowchart LR
    A[Account deleted] --> B[free_month_fingerprints]
    C[Newcomer signs up] --> D{Matches?}
    B --> D
    D -->|yes| E[Extra days at once]
```

1. The daily purge deletes someone (`deletion/owners.py: delete_owner_in`). Just before, it
   calls `plans/free_month_list.py: keep_free_month_used`: if plans are on and they are not a
   test user, each identifier (Telegram id, WhatsApp id, phone, email's key) is kept as a
   keyed fingerprint in `free_month_fingerprints`, with the list's own key
   (`free_month_list_key`).
2. Whenever an identifier is added (Telegram's registration of a new account, Connect
   Telegram, WhatsApp's sign-up and connect, a web sign-up, adding an email),
   `note_if_free_month_used` fingerprints all of the person's identifiers. On a match it sets
   `users.free_month_ends_on` to the day before, once. It leaves someone alone who has paid
   days, or a proof waiting or approved: cutting their free month would leave unpaid days
   before what they paid for. It also leaves alone someone the admin gave the month to (below).
3. `plan_on` ends the free month there, so the 3 extra days start that day, but never
   before the day before its first day: a match stored while plans were off still leaves
   the extra days (`plan_on.py: _free_month_end`). A match after the month ended by itself
   cuts nothing. The reminder loop looks at a cut month that ends near today however long
   ago the person joined (`reminders.py: _people_near_an_end`, bug 279). Each reminder keeps plan_on's
   `is_free_month_used` on its row, so every channel reads the same answer.

### Someone caught wrongly

The admin can let somebody have the free month again (D161), from the Admin page's card "Free
month list", which shows only while plans are on.

1. They type a Telegram id, number, WhatsApp id or email
   (`web/src/lib/fingerprintList.ts: giveFreeMonthAgain`). The list holds only fingerprints, so
   the card can show a count and nothing else.
2. Ava (`src/ava/api/free_month_list.py: give_again`) reads it as the blocked list does and
   looks for the account it belongs to
   (`src/ava/plans/free_month_again.py: give_free_month_again`).
3. **With an account:** all its identifiers leave the list. In the same transaction
   `users.free_month_ends_on` is cleared, so the month ends a full month from its first day, and
   a reminder about the cut month is no longer told. `users.is_free_month_given` is set too: a
   chat from the deleted account may still be on the list, and connecting it later must not cut
   the month again (`note_if_free_month_used` leaves the person alone). Someone with paid days
   is marked the same way, and keeps both their days and their month as they are.
   It is the month from their first day, not a new one, so it may be over already: the answer
   carries its last day from `plan_on` and whether it has passed for them, and the card names
   it (`web/src/lib/fingerprintList.ts: outcomeOf`). To help someone that late, make them a
   test user.
4. **Without one:** only what was typed leaves the list. A fingerprint doesn't say whose it is,
   so the person's other identifiers stay, and connecting one later cuts the month again. The
   admin then types either, which marks the account.

Days are the person's own, in their time zone. A month runs to the day before the same
date next month, or to the end of a shorter month (31 January gives 28 February).

## Businesses

A business made before the start keeps its old limits, and use there counts toward
nobody's plan. In one made later, the asker's own plan applies, and it can't invite people
while Usaha is hidden (`invites_off`, D131): no new link, an older link can't be used to
join (`src/ava/plans/invites.py`), and a joiner already waiting can be declined but not let
in (`src/ava/api/people.py: decide_joiner`). The business list says `invites_open`, so the web
hides the invite button; Telegram, where links are opened, says the business can't take
new people yet. Deleting a business gives none of its use back.

## Where to change things

- A price or a limit: `src/ava/plans/catalog.py`, and nothing else.
- The words of a refusal: `src/bot/lines_*.py` (`question_limit`, `photo_limit`) and the web's
  `i18n/*/pages.ts` (`ask.refusals.question_limit`) and `records.ts` (`receipt.monthUsed`).
- Tanya's line for a plan question: `src/ava/ask/plan_lines.py` (web, chats, no known channel).
- What the model reads about plans: the "Plans" part of `src/ava/ask/help/personal.md`.
- How many a day, and after the month's: `src/ava/plans/allowance.py`, read from the catalogue.
- Who can be a test user: `src/ava/people/mark_test_user.py`; the words of its menu and confirms:
  the web's `i18n/*/adminPeople.ts`.
- Who gets the free month again, and what it changes: `src/ava/plans/free_month_again.py`.
- The grace: `GRACE` in `src/ava/plans/plan_on.py`.
- The days until freezing and deleting: `GRACE_DAYS` and `FROZEN_FOR` in `src/ava/plans/unpaid.py`.
- When a reminder is owed: `OWED_FROM` and `ENDS_SOON_DAYS` in `src/ava/plans/reminders.py`.
- When a plan's start is told: `src/ava/plans/plan_starts.py`.
- The week after a proof turned down: `NOTICE` in `src/ava/plans/unpaid_decision.py`.
- A reminder's words: `src/bot/ending_lines.py` for the chats, `src/ava/plans/plan_email_words.py`
  for the emails, the web's `i18n/*` for the pop-up.
- How many plan emails a day: `DAILY_PLAN_EMAILS` in `src/ava/plans/plan_emails.py`.

## The read for the Paket page

`GET /v1/plan?user_id=` (`api/plan.py: my_plan`) gives the plan today and until when, the
questions (this window and today) and receipts used and left with the day each comes back,
and every plan's numbers from the catalogue.

## Reminders when a plan ends

Someone whose Pribadi is ending hears it on their own clock, once a day (D137, D160): on
each of the 3 days before the last day (`ends_soon`), on the last day (`last_day`), on the
first two extra days (`extra_day`) and on the third (`last_extra_day`: it freezes tomorrow).
While frozen there is only the last warning before the deletion (`before_deletion`,
[its own guide](unpaid-deletion.md#the-last-warning)); the daily summary, a lost sheet's
notice, the username question and [announcements](announcements.md) stop too, by asking
`plan_on.py: is_frozen_for_not_paying` (bug 297). Each check costs about 5 ms per frozen
person, so 200 of them add about a second to each every-minute request. Gratis's "now on
Gratis" kind went with 0097. A plan that begins says so (`plan_started`, or `active_again` after a
freeze, `plans/plan_starts.py`): at once when an approval or a code starts it today, else
from 08:00 on its first day. `active_again` is said only by the approval, and only when this
try began on or after the first frozen day: its earliest proof since the last decision, or
the approval itself with none since (`plan_starts.py: opens_a_frozen_account`, worked out in
`approve` before the request is written over; bug 288). A proof sent in the extra days held
the freeze off, and a second photo of it changes nothing (bug 280). The loop and a code
always say `plan_started`. An account the approval opens gets one
email, `active_again`; its "approved" one is marked sent (`payments/decisions.py:
_skip_approved_email`, bug 281). Each channel tells it its own way (D138).

```mermaid
flowchart LR
    A[Ava's loop] --> B[plan_reminders row]
    B --> C[Chats and web]
    B --> D[Email]
```

1. Every 10 minutes Ava's loop (`plans/reminder_loop.py: run_plan_reminders`) asks
   `plans/reminders.py: write_owed_reminders` who is owed one now. From 08:00 on the day,
   it writes a row in `plan_reminders` (person, kind, last day, the day owed) and a copy in the bell
   (`bell/person_notices.py: add_notice`). A renewal paid or waiting for the admin means none.
2. Telegram: the bot asks `GET /v1/plan-reminders/telegram` every 10 minutes
   (`bot/ending_reminders.py`), sends the words of `bot/ending_lines.py: ending_text`, and
   says `POST /v1/plan-reminders/told`.
3. WhatsApp: the newest one owed today rides on the next reply, for someone without
   Telegram (`whatsapp/due_notices.py`, `plans/reminder_reads.py: owed_whatsapp_reminder`).
4. The web: `GET /v1/plan` carries `reminder` for a week; closing the pop-up says
   `POST /v1/plan/reminder-seen`. "Ends soon" and "last day" stop after the person's last
   day, so the grace never shows an end still to come (bug 191).
5. Email: after writing, the loop calls `plans/plan_emails.py: send_plan_emails`. It emails
   the approved payments, then the reminders owed today, to people who accepted agreement
   v11, at most 50 in 24 hours. The words (`plans/plan_email_words.py`) are the chats' own,
   with a link to the Paket page. Each email is claimed (its `emailed_at` set) before it goes.

Every read asks `plans/reminder_reads.py: still_true_reminders`, so a reminder a renewal
took back, or one for someone since made a test user, is told nowhere.

