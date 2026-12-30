# Agreement v11 (D139, D160)

[Back to the guide](../guide.md)

v11 is the agreement for paid plans. It is the first version since v5 that everyone accepts
again: a username, payments and proofs of transfer are new kinds of data, and v5's own rule
(D49) asks again for those.

## What changed, and why

The texts are `src/ava/agreement/texts/v11.*.md`, the Indonesian one binding.

- **No longer a free trial.** Yosan is a paid service with the first month free (D160). What
  a plan has is on the Paket page, so a changed limit needs no new agreement. Accounts from
  before v11 belong to test users, who don't pay.
- **An unpaid account.** After the free month or a paid plan come 3 extra days, then the
  account is frozen, and 30 days later it is deleted. v11 names the reminders, the last
  warning, and what stops the deletion. The numbers are `src/ava/plans/unpaid.py`'s
  (`GRACE_DAYS`, `FROZEN_FOR`) and `ENDS_SOON_DAYS` in `src/ava/plans/reminders.py`; a test
  checks that v11 says the same in every language.
- **The free month's fingerprint.** After an account is deleted, a keyed hash of its Telegram
  id, WhatsApp id, phone and email stays, so nobody gets a second free month.
- **Paid plans, a new section.** Paid by bank transfer, checked by the operator, never through
  Telegram (D140), never renewed by itself. Money goes back for a double or refused payment,
  and for full months left if Yosan stops for good. It is sent within 7 working days of the
  operator agreeing and having the account number (D146). Ava holds the one number,
  `plans/catalog.py: MONEY_BACK_WORKING_DAYS`, and gives it in GET /v1/plan for the Paket
  page and the chats to word; a test checks that v11 says the same in every language.
- **What is kept.** The username (D144), the payment and its sealed proof (D133), and the
  bell's notices (D142), each with how long. Also a contact number from people who sign up
  for a paid plan, so the operator can reach them when something goes wrong (D153): see
  [the contact number](contact-number.md).
- **What Yosan learns from words.** From an entry's name and from a question, it may keep a
  word and its meaning, for that person until they delete the account. Three people who
  agree on a word give it to everyone, without a name (D81, `MIN_PEOPLE` in
  `src/ava/entries/shared_words.py`; a test keeps the texts and the number together).
  Learning from entry names works today. Learning from questions isn't built yet.
- **What Yosan learns from the pattern of a question.** "When did I last buy [item]" may be
  kept, with a blank for anything that isn't one of Yosan's own words, so never a name, an
  amount or a date. Three people who use a pattern give it to everyone. Not built yet: it is
  in v11 so that building it later doesn't ask everyone to accept again.
  The Indonesian and English texts say this, the Japanese one doesn't, so nothing may be
  learned this way from someone who reads Yosan in Japanese.
- **Three promises that stopped being true.** The admin page never showed a photo or file: it
  now shows proofs of transfer. An email was only for codes and the welcome: it now also
  carries payment news and the plan's reminders. The operator never saw a phone number: now
  they see the one a person gives as their contact number.
- **A report may get a reply in the operator's own words.** v10 said "a short fixed reply".
  Today every reply but a sign-in report's reason is still a fixed one
  ([reports](reports.md)); v11 no longer says so, so that replies written by hand need no
  new agreement.
- **After an account is deleted.** The record of each approved payment stays 10 years, with
  the username and name, for the bookkeeping (D145). The proof goes.

## The flow: Sari, on v10, comes back after the release

1. She writes "kopi 20rb" to the bot. `src/ava/agreement/acceptance.py` finds no acceptance
   of `REQUIRED_VERSION` (11), so nothing is recorded yet.
   `src/ava/request/gates.py: check_people` refuses anyone who hasn't accepted it, also
   people without Telegram, whose web page may have been open since before the release.
2. The bot shows what changed, then the summary with its two buttons (`CHANGES[11]` and
   `SUMMARY` in `src/bot/agreement.py`; the points about paying, shared with WhatsApp, are in
   `src/bot/agreement_points.py`). WhatsApp does the same with "setuju"
   (`src/whatsapp/signing_up.py`), and the web with its card
   (`web/src/components/agreement/AgreementScreen.vue`).
3. She accepts, once for all her channels, and goes on as before.

```mermaid
flowchart LR
    A[Message or visit] --> B{Accepted v11?}
    B -->|no| C[Shown what changed]
    C -->|accepts| D[Yosan goes on]
    B -->|yes| D
```

Someone who declines keeps their data, and can still read v11 or delete the account.

**Nobody is told by `ava-bot tell-terms`.** That is for versions nobody has to accept: the
version it tells of is the newest such one (`told_version` in `src/ava/agreement/__init__.py`),
still v10, and only someone who has accepted `REQUIRED_VERSION` can be owed it.

**The email clause is version 3** (`src/ava/signin/email_terms.py`), as its uses grew. Whoever
adds an email accepts it on the page; someone who already has one accepts it inside v11.

**The date is the release day.** v11 and What's new say 31 December 2026. On deploy day,
change the three version lines and the release id in one commit if it's another day.
`test_v11s_date_is_the_same_in_every_language_and_in_whats_new` checks they agree.
