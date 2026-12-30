# Paying for a plan (D132 to D134)

Someone pays for Pribadi by an ordinary transfer to one account. They send a photo of it,
the admin checks it, and the plan goes on. No payment company is involved, so a person
decides each payment.

It exists only while plans are on (`AVA_PLANS_START_ON`, D129). Before that day every
route of a person's answers 404. The admin's routes work, so the bank details can be
checked first.

## The flow: one month of Pribadi

```mermaid
flowchart LR
    A[Sign up] --> B[Transfer and proof]
    B --> C[Admin approves]
    C --> D[Plan is on]
```

1. **Sign up.** `api/payments.py: sign_up_for_plan` calls `payments/requests.py: sign_up`.
   It takes the person's turn (a lock on their row), then opens one request at the price in
   `plans/catalog.py`. It refuses when they have no email, no username or no
   [contact number](contact-number.md) (D153), when the bank details aren't set, and when a request is already open. A sign-up is for 1, 3, 6 or 12 months.
   Before all that, the gate every route has asks for agreement v11, which covers payments.
   `GET …/plan-request` lists those `choices` with their price. For someone on a paid plan or
   the free month it adds the days each would run, from the functions the approval uses
   (`payments/choices.py: choices_for`). When unpaid and in the extra days the days are null: they
   depend on the day of the approval.
2. **Transfer.** `GET …/plan-request` gives the account to pay to, only while there is
   something to pay: before a proof, or after a rejection.
3. **Proof.** `payments/proofs.py: add_proof` checks and shrinks the file as a receipt's is,
   seals it with the person's own key, and moves the request to the admin's list. The first
   proof of a try tells the admin (below).
4. **Decision.** `payments/decisions.py: approve` draws a five-digit code and writes the
   paid days (`payments/periods.py: first_day_from` picks the day they begin). `reject` keeps the reason the person reads, and they
   may send a new proof. Approving works without a proof too: the money in the bank is what
   counts.
5. **On.** `payments/activation.py: activate` moves those days to today when the code
   arrives, or the web's button is pressed. If neither happens, the days simply begin.

## The states

| State | Means | Goes to |
|---|---|---|
| `waiting_payment` | signed up, no proof yet | `proof_sent`, `approved`, `cancelled` |
| `proof_sent` | waits for the admin | `approved`, `rejected`, `cancelled` |
| `rejected` | the reason is shown; a new proof may come | `proof_sent`, `approved`, `cancelled` |
| `approved` | has a code, starts by itself on `starts_by` | `active`, `undone` |
| `active` | the paid days have begun, or follow the current plan | `undone` |
| `cancelled`, `undone` | closed; signing up again opens a new request | |

A person has at most one request in the first four states. The database holds that rule
(`payment_requests_one_open`), so two sign-ups at once still open one.

## Which days a payment opens

- They are counted in the person's time zone. One month from 10 March runs to 9 April, and
  one from 31 January to 28 February. Each further month begins the day after, so two
  months bought together are as long as one bought twice (`payments/periods.py:
  last_day_after`).
- When they begin without a code depends on the person's plan at the approval:

| Plan then | First paid day |
|---|---|
| unpaid (D160; Gratis before) | three days on, or today once the code is sent |
| Pribadi, paid or free | the day after it ends, so paying early loses nothing |
| in the extra days after it | today, so nobody who paid is left unpaid |

- **Plans switched off** (`AVA_PLANS_START_ON` emptied): an approval still follows on from the
  days already paid for, so none are lost when plans come back.
- The admin's list says the last day before Setujui is pressed (`ends_on_if_approved`). It
  asks the same function, so the two can't differ.
- **Starting by itself needs no job.** The days are in `paid_periods` from the approval on,
  and `plans/plan_on.py` reads them. `payments/requests.py: settle_started` only brings the
  request's state up to date, when somebody looks at it.
- **Batalkan** removes the days and moves later ones up, so a second payment isn't left
  behind a gap.

## Codes

A code works for the person it was made for and nobody else. Someone else's code gets the
same answer as a code that doesn't exist. No code ends in 0, so "paket 15000" is always a
parcel's price and never a code. Ten typed codes an hour are allowed; the button
needs no code and has no limit. Codes come from `secrets`, and are never in a log or in the
admin's list, which can still be searched by one.

## Proof files

- **Room:** three files per try, and 20 MB per person in any 24 hours over all their
  requests. A cancel starts a new try, so without the second limit one person could fill
  the disk. Past it the answer is `rate_limited`, and the chats say to try again tomorrow.
- They live in `payment-proofs/` inside the files folder, so the nightly backup has them.
- They aren't receipts: no receipt count, no export, no model.
- The file is written just before its row commits. If the commit fails, the file is
  removed. If the server stops in between, a sealed file no route can reach is left, and
  the next `ava purge` removes it (`payments/proof_files.py: purge_proofs`).
- `ava purge` also deletes proofs a year after the decision. The request stays, and so does
  the time of its first proof (`proof_sent_at`).
- Deleting a person deletes their requests, proofs and files, and a restore's second
  deletion does the same, because it runs the normal one.

## Income

`GET /v1/admin/payments/income` gives each month's payments and their sum, newest first.
`…/income.csv` is the same payments one per line, with who paid. Both are made from the lines
`payments/income.py: income_lines` reads, so they always agree.

- A payment belongs to the month it was approved in, on the admin's calendar (WIB).
- **Undone** isn't income: its days were taken back. It is in neither.
- **Dikembalikan** changes neither (D146): what went back is often the second transfer of a
  payment made twice, and the first one stayed. The CSV gives the day it was sent back. When all
  of the money went back, the admin presses Batalkan too.
- Names follow the list's rule (`people/shown_names.py`). The CSV keeps the Yosan username and
  Telegram's @username in columns of their own; a deleted account has only the first.
- A deleted account's payments still count (below). In the CSV they have no tag, and the day of
  the deletion in `deleted_on`.

## After the account is deleted

An approved payment leaves a record in `kept_payments` when its person is really deleted
(D145): the days, the code, the amount, and the username and name they had. The operator has
to be able to show what came in. `payments/kept_payments.py: keep_payments_of` writes it in the
same transaction that deletes the payment.

- Nothing in it leads back to a person's row, so someone who signs up again isn't connected.
- A payment never approved, or undone, leaves nothing. Neither does a deletion taken back in
  its grace period. The proofs still go.
- The name stays only for someone who accepted agreement v11 or newer (`name_stays`). The
  username is Yosan's own (D144), not Telegram's.
- **A blocked person** is deleted a week after the Block, which clears names at once. It leaves
  the name of someone whose records will hold it, and no message of theirs changes it.
- **The delete question** tells someone who paid that the record stays, on Telegram, WhatsApp
  and the web (`GET /v1/deletions/user/{id}`: `keeps_payment_records`). Nobody else sees a
  change.
- Deleting again after a restored backup adds nothing twice.
- Only the admin's income reads it. `ava purge` removes a record ten years after the approval
  (`RECORD_RETENTION`).
- Its code is never given to anyone else.

## The admin hears of a proof

The first proof since the sign-up or a rejection tells the admin (`payments/proof_alert.py`).
Another file for the same try tells nobody.

- **One Telegram message,** after the person has their answer: who pays, the length, the
  amount and a link to Pembayaran. Never the proof or the bank details. If it can't be sent,
  the upload still counts.
- **Who pays** follows the list's own rule (`people/shown_names.py`): the Yosan username,
  Telegram's name and @username, each when the agreement they accepted lets the admin see it,
  and always the tag. Without any name: the tag and the channel. As the message can hold a name, it is never logged. A server with
  no `TELEGRAM_BOT_TOKEN` or `AVA_ADMIN_TELEGRAM_ID` logs only that nothing was sent.
- **The admin's bell** gets a notice in the same transaction as the proof.
- **The menu's badge** asks `GET /v1/admin/payments/waiting-proofs` for one number.

## Someone's own payments

`GET /v1/people/{user_id}/plan-payments` gives a person their payments, newest first, 20 to a
page (`payments/own_payments.py`). Each says when it was made, paid and decided, its days, its
code and its proofs.

- A sign-up cancelled before any proof was sent isn't listed: nothing was paid.
- `standing` means the same as in the admin's list, but by the person's own day.
- `proof_sent_at` null: approved without a proof. `proofs_removed`: one was sent, and its
  year is over.
- `…/{request_id}/proofs/{proof_id}` opens one. The query checks the person, the request and
  the proof together, so someone else's is a 404. The admin's route gives the same answer
  (`api/proof_answer.py`).
- It never holds the bank details.

## The bank details

`BANK_NUMBER`, `BANK_NAME` and `BANK_PROVIDER` are in the server's `.env` and nowhere else.
All three count, or none does; blank and `CHANGE_ME` mean not set. `payments/bank.py` is the
only place that reads them. They are `SecretStr`, so printing the settings hides them, and
answers that hold them are never cached.

Every app service reads the same `.env`, so `compose.prod.yaml` blanks the three names
(`x-no-bank-details`) for all of them but `ava`. A test fails when a new service forgets.

## The admin's list

`GET /v1/admin/payments` lists requests, newest first, 50 to a page. `view=waiting` is who
waits for Setujui. `view=all` is everyone, and takes `status` and `when` too. `channel` and
`q` work in both. What is chosen must all hold, and it is all in one query
(`payments/admin_filters.py: conditions`), so pages follow on.

| `status` | Who |
|---|---|
| `active` | on, and today is one of its paid days |
| `inactive` | cancelled, undone, or over with no later paid days |
| `waiting_payment`, `proof_sent`, `rejected`, `approved` | in that state |

| `when` | Who |
|---|---|
| `begun` | the first paid day is today or in the 6 days before |
| `ends_week` | the last paid day is today or in the next 7 days |
| `ends_month` | the last paid day is in this calendar month, past days too |

- Both `ends_` choices leave out anyone who has renewed.
- A renewal bought early is on, but its days are still to come. It is neither active nor
  inactive, and shows when no status is chosen.
- Each item's `standing` says it: `active`, `upcoming` or `ended`; null unless it is on.
- Today, the week and the month are Jakarta's.

## Where to change things

- The price, or the lengths sold: `plans/catalog.py` (`SIGN_UP_MONTHS`). The database
  takes 1 to 12 months (`MAX_MONTHS` in `content/payment_tables.py`).
- When an approved plan starts by itself: `periods.py: WAIT_FOR_THE_CODE`.
- How many proofs fit in one try: `requests.py: MAX_PROOFS_PER_TRY`. How much in a day:
  `PROOF_BYTES_PER_DAY`, beside it.
- How many sign-ups a person has in 24 hours, cancelled ones included: `SIGN_UPS_PER_DAY`,
  there too. Cancelling has no limit.
- How long proofs are kept: `proof_files.py: PROOF_RETENTION`. A deleted account's payment
  records: `kept_payments.py: RECORD_RETENTION`.
- What the admin's list shows: `payments/admin_list.py`. What narrows it, and each choice's
  meaning: `payments/admin_filters.py`.
- A new reason for a refusal: `payments/vocabulary.py: RequestProblem`, then its words on
  the web and in the chats.
