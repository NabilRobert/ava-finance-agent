# Agreement v8 (D100)

[Back to the guide](../guide.md)

## What the person sees

A newcomer (on the web, Telegram or WhatsApp) sees "Terms & privacy, version 8" before
Yosan keeps anything. On the web that's a six-part summary card with the full text one tap
away, then "I agree" or "I don't agree". Someone already in Yosan on version 5, 6 or 7 is not
asked anything: they just see a "Terms, version 8" card in What's new the next time they
open the web.

### What's new in v8 compared with v7

v8 is v7 plus these changes (summarised, not quoted; Indonesian is the binding text,
English and Japanese are translations, all in `src/ava/agreement/texts/v8.*.md`):

- **Email on the web:** the email clauses now cover signing up with an email on the web,
  not only adding one on Account. The address is used for sign-in codes and one welcome
  email (D99). A web sign-up that connects no Telegram or WhatsApp within 7 days is
  deleted with its email.
- **Two new outside services named:** Resend also sends the welcome email; Cloudflare
  Turnstile (outside Indonesia) gets technical signals, including the IP address, when
  someone asks for an email code.
- **Reports:** reports and ideas sent from the web, /lapor or lapor, and a reported
  sign-in code (codes pause for a day, the operator answers in the chat), each deleted 90
  days after it's dealt with (D97, D98).
- **Data that was already kept, now named:** your chat with Yosan, sealed with your own key
  and kept 90 days (D37); and a "record of what Yosan did with each message, never what you
  wrote" (kind, steps, timings, cost, checks, rating), replacing v7's "records of use".
- **Open sign-up said plainly:** "open by invitation" is gone. Anyone can sign up, with
  daily limits on questions, receipts and files, and reports, and questions pause when the
  monthly AI budget runs short. The operator no longer "approves each person"; they can
  block someone, and approve new businesses. A business owner approves members.
- **Legal checklist items:** who runs SumoPod and what is known about how long data is
  kept; a carve-out so "no guarantees" never limits the operator's own wrongdoing or the
  consumer-protection law (Law 8 of 1999); a new "How your data is protected" part
  (HTTPS, encrypted files, password hash only, data stored in Indonesia, one sign-in
  cookie); you answer for what you enter and upload; three more rights (download your
  entries, ask for a pause, know the AI's role); disputes go to a District Court in
  Jakarta after 30 days of talking.

### Who accepts what, when

| Person | Asked? | What they accept | Rows written |
|---|---|---|---|
| Newcomer on the web, by email | Yes, before the account opens | v8, with the email clause v2 inside it | `agreement_acceptances` (8, `web`) and `feature_choices` (`email`, on, 2, `web`) |
| Newcomer on the web, by Telegram login | Yes, before registering | v8 | `agreement_acceptances` (8, `web`) |
| Newcomer on Telegram | Yes, before registering | v8 (the bot's summary) | `agreement_acceptances` (8, `bot`) |
| Newcomer on WhatsApp | Yes, before the account opens | v8 and WhatsApp's clauses v1 | `agreement_acceptances` (8, `whatsapp`) and `feature_choices` (`whatsapp`, on, 1, `whatsapp`) |
| Existing person below 5 (v1 to v4) | Yes, on their next message or visit, told what v5 changed | v8 (always the current one, never v5) | a new `agreement_acceptances` row (8, channel); the old row stays |
| Existing person on 5, 6 or 7 | No | nothing; What's new on the web, once per browser | none. If they later add or change an email, `feature_choices` (`email`, 2) |

### The two constants

`src/ava/agreement/__init__.py` keeps `VERSIONS`, one `AgreementVersion(number,
needs_acceptance)` per version, oldest first. v8 is `AgreementVersion(8,
needs_acceptance=False)`.

- **`CURRENT_VERSION = VERSIONS[-1].number` = 8.** The newest text. It's what is *shown*
  and the only number anyone may *accept*: every accept route refuses another number with
  409 ("show it again").
- **`REQUIRED_VERSION = required_version(VERSIONS)` = 5.** The newest version marked
  `needs_acceptance=True`. It's what is *checked*: a person is let in when they have an
  acceptance row with `version >= 5`.

Because v6, v7 and v8 are all `needs_acceptance=False`, the bar stays at 5. This is the D49
rule ("re-acceptance is rare"): only a new kind of data, a new recipient, or a new operator
or country asks everyone again. D100's reasoning: everything new in v8 only applies to
someone who signs up with an email or sends a report, and they accept it at that moment.

## The flow: Rina, a newcomer on the web by email

Rina (made up) opens Yosan's web page while web sign-up is on.

1. **She proves her inbox.** `src/web/routes/email.py: send_code` checks Cloudflare
   Turnstile, then Ava mails a code. `sign_in_with_code` sends it to Ava's
   `/v1/email-codes/redeem`, which answers `unregistered` (no account has this inbox).
   `src/web/sessions.py: start_email_newcomer_session` puts her address and language in
   her cookie only. The database holds nothing of hers yet.
2. **The page asks who she is.** `web/src/App.vue` calls `/api/me`.
   `src/web/routes/account.py: _signed_in_person` finds `proven_email` (valid for
   `SIGNUP_WINDOW_SECONDS`, 30 minutes) and answers `unaccepted_newcomer`: status
   `unregistered`, `needs_agreement` true. App.vue shows `AgreementScreen` with
   `isNewcomer` true.
3. **The text is fetched.** `web/src/lib/agreement.ts: useAgreement` calls
   `GET /api/agreement` (`src/web/routes/agreement.py: agreement`), which forwards to
   Ava's `GET /v1/agreement` (`src/ava/api/agreement.py: current_agreement`).
   `agreement_text` reads `texts/v8.en.md` (`CURRENT_VERSION`) and fills in the operator's
   name and contact from the server's settings. Answer: `{version: 8, language, text}`.
4. **The summary card shows.** `AgreementScreen.vue` has `SUMMARY_VERSION = 8`. Because the
   fetched version matches, it shows `AgreementSummary.vue`: six parts (what Yosan is, is
   not, what not to send, what it keeps, who else handles it, how long), worded in
   `web/src/i18n/*/agreement.ts` under `agreement.summary`. "Read the full text" swaps in
   `AgreementText`. A newcomer gets no "what changed" line.
5. **She taps "I agree".** `agreement.ts: acceptAgreement(8)` posts
   `{version: 8, style}` to `/api/agreement`.
6. **The web back end picks the email path.** `src/web/routes/agreement.py: accept` sees
   no `user_id` in the session but a `proven_email`, so `_sign_up_by_email` sends Ava
   `POST /v1/email-signups` with her address, `agreement_version: 8`, her language, theme,
   and `proven_at` (when her code proved the inbox).
7. **Ava checks.** `src/ava/api/email_signup.py: sign_up` answers 404 if `WEB_SIGNUP_ON` is
   off, 409 if `agreement_version != CURRENT_VERSION`, and 410 if her email is on the
   blocked list. Then it opens one transaction.
8. **One transaction makes everything.** `src/ava/signin/email_signup.py: sign_up_by_email`:
   - `_open_pending_account` inserts a `users` row (`approval_status` pending) and an
     `account_emails` row (verified now), inside a savepoint so a lost race leaves nothing;
   - `src/ava/agreement/acceptance.py: record_acceptance` inserts into
     `agreement_acceptances`: `(user_id, version 8, channel 'web', accepted_at now)`, with
     `ON CONFLICT (user_id, version) DO NOTHING`, so the first acceptance is kept;
   - `src/ava/signin/email_terms.py: accept_email_terms` writes a `feature_choices` row
     through `src/ava/feature_choice.py: save_choice`: feature `email`, on, notice version
     2 (`NOTICE_VERSION`), channel `web`.
9. **After the commit.** Only the request that opened the account queues `_send_welcome`
   (D99) as a background task, so a rolled-back sign-up sends nothing. Ava answers with
   the signed-in person; the web's `start_session` gives her a real session.
10. **The page refreshes.** `/api/me` now asks Ava's `/v1/people/{id}/account`
    (`src/ava/api/account.py`), where `has_accepted` finds her row (8 >= 5), so
    `needs_agreement` is false. She's pending with no Telegram, so App.vue shows
    `ConnectTelegram` (with the WhatsApp option). Until a chat connects, gate G3 refuses
    her requests as `awaiting_approval`.

## Diagram

```mermaid
sequenceDiagram
    participant B as Browser (AgreementScreen.vue)
    participant W as Web back end (routes/agreement.py)
    participant A as Ava API
    participant D as Postgres
    B->>W: GET /api/agreement?language=en
    W->>A: GET /v1/agreement
    A-->>W: version 8, v8.en.md text with operator filled in
    W-->>B: version 8 (SUMMARY_VERSION matches: summary card)
    B->>W: POST /api/agreement {version: 8, style}
    W->>W: accept: no user_id, proven_email found
    W->>A: POST /v1/email-signups {email, agreement_version 8, proven_at}
    A->>A: sign_up: WEB_SIGNUP_ON? version == CURRENT_VERSION? not blocked?
    A->>D: BEGIN; users (pending) + account_emails (savepoint)
    A->>D: agreement_acceptances (user, 8, web)
    A->>D: feature_choices (email, on, 2, web); COMMIT
    A-->>W: signed-in person (welcome email queued after commit)
    W->>W: start_session (real cookie)
    W-->>B: {status: pending}
    B->>W: GET /api/me
    W->>A: GET /v1/people/{id}/account
    A->>D: EXISTS acceptance with version >= 5
    A-->>B: needs_agreement false: ConnectTelegram screen
```

## Side paths

### The other run: Budi, already in on v7, is not asked

Budi (made up) joined on Telegram when v7 was current, so he has one row: version 7.

1. He sends "kopi 25rb". `src/bot/people.py: approved_user` calls Ava's
   `POST /v1/people/telegram` with no `accepted_version`.
2. `src/ava/api/people_telegram.py: person_for_telegram` calls
   `src/ava/agreement/registration.py: person_with_agreement`. No acceptance is sent, so the
   stale-version check is skipped. He's found, so `has_accepted` runs
   `accepted_required_version`: "is there a row for him with `version >= REQUIRED_VERSION`
   (5)?" His 7 counts, so `needs_agreement` is false and the bot carries on.
3. His request reaches `src/ava/request/gates.py: check_people` (G3), which selects the
   same `accepted_required_version` and lets him through.
4. On the web, `/api/me` asks `GET /v1/people/telegram/{id}` (`find_person`), which also
   says `needs_agreement` false, so App.vue skips the agreement. `AppShell.vue` calls
   `web/src/lib/whatsNew.ts: showIfNew`: this browser hasn't seen release `2026-12-24`, so
   What's new opens with "Terms, version 8 ... There's nothing to accept again." Closing it
   saves the release id in the browser.
5. If he later adds an email on Account, `EmailChange.vue` shows the clause and sends
   `accepted_notice_version` 2; `src/ava/api/account_email.py: add_email` refuses any other
   number (409) and records `feature_choices` (`email`, 2). His agreement row stays 7.

### Other branches

- **The text changed while open:** every accept route compares the shown version with
  `CURRENT_VERSION` and answers 409 (`api/agreement.py: stale_agreement`).
  `AgreementScreen.vue: accept` catches 409, says "The terms were just updated", and
  reloads. The bot's `src/bot/buttons.py: on_accept` re-shows the summary;
  `src/ava/whatsapp/signup.py: sign_up_chat` raises `StaleAgreementError`.
- **Someone on v1 to v4:** `needs_agreement` is true. The bot's summary is headed "terms
  have changed" and `src/bot/agreement.py: newest_change(8)` walks down to `CHANGES[5]`;
  the web's `changeNote` walks down to `agreement.changes.v5`. They accept 8 (on the web,
  `POST /v1/people/{id}/agreement`, `api/agreement.py: accept_agreement`).
- **Newcomers elsewhere:** Telegram's accept button carries version 8 into
  `POST /v1/people/telegram` (`accepted_version`), which registers and records together.
  WhatsApp's "setuju" sends the version shown and WhatsApp's clause version to
  `sign_up_chat`, which records both.
- **Operator unset:** `agreement_text` raises `OperatorNotSetError`; `/v1/agreement`
  answers 503 and the bot says it isn't ready. Nobody can accept a text naming nobody.
- **Declining:** a newcomer is signed out and nothing was kept. Someone already in keeps
  their data and can read again or delete it.
- **Two tabs accept at once:** the second loses the savepoint race and signs into the
  account the first opened (if it's newer than the proof); only the first sends the
  welcome email.
- **No chat in 7 days:** `src/ava/deletion/unconnected.py` deletes the pending sign-up 7
  days after it opened or last accepted; acceptances cascade away with it.

## Safety rules

| Rule | Where (file: function) |
|---|---|
| Nothing is stored before acceptance | `src/ava/agreement/registration.py: person_with_agreement`; `src/web/sessions.py: start_email_newcomer_session` |
| Nobody accepts a text they weren't shown | `src/ava/api/agreement.py: stale_agreement`; `api/email_signup.py: sign_up`; `whatsapp/signup.py: sign_up_chat` |
| Let in only with an acceptance at or above `REQUIRED_VERSION` | `src/ava/agreement/acceptance.py: accepted_required_version`; `src/ava/request/gates.py: check_people` |
| The first acceptance of a version is never overwritten | `acceptance.py: record_acceptance` (`ON CONFLICT DO NOTHING`) |
| Account, email, acceptance and clause go in one transaction | `src/ava/signin/email_signup.py: sign_up_by_email` |
| The email clause is accepted in the version shown | `src/ava/api/account_email.py: _refuse_old_terms` |
| The agreement must name an operator | `src/ava/agreement/__init__.py: agreement_text` |
| The welcome email can't undo or leak a sign-up | `src/ava/api/email_signup.py: _send_welcome` |

## Where to change things

- **To publish v9:** add `texts/v9.{id,en,ja}.md` and one `AgreementVersion(9, ...)` line in
  `src/ava/agreement/__init__.py`. `needs_acceptance=True` raises `REQUIRED_VERSION` and
  everyone is asked again; `False` changes only `CURRENT_VERSION`.
- **To re-word the web's summary card:** `agreement.summary` in
  `web/src/i18n/{id,en,ja}/agreement.ts`, and `SUMMARY_VERSION` in
  `web/src/components/agreement/AgreementScreen.vue` together. If they differ, the page
  shows only the full text.
- **To tell existing people what changed:** a release in `web/src/lib/whatsNew.ts:
  RELEASES` and its words in `web/src/i18n/*/whatsnew.ts`; for a version that needs
  acceptance, `CHANGES` in `src/bot/agreement.py` and `agreement.changes.vN` on the web.
- **To change the email clause:** its text in the agreement files, its short line in
  `email.account.clause` (`web/src/i18n/*/email.ts`), and `NOTICE_VERSION` in
  `src/ava/signin/email_terms.py`.
- **To change the bot's summary:** `SUMMARY` in `src/bot/agreement.py`.

## Glossary

- **`CURRENT_VERSION`:** the newest agreement version, the one shown and the only one that
  can be accepted. `src/ava/agreement/__init__.py`.
- **`REQUIRED_VERSION`:** the newest version marked `needs_acceptance=True`; the gates let
  in anyone who accepted it or later. Same file.
- **`needs_acceptance`:** whether a version asks everyone already in to accept again (D49).
- **Email clause:** the email part of the agreement, accepted on its own (as a
  `feature_choices` row) when an existing account adds an email. Its `NOTICE_VERSION` is
  2 since v8. `src/ava/signin/email_terms.py`.
- **`feature_choices`:** one never-changed row per opt-in choice (feature, on or off,
  notice version, channel, time). `src/ava/feature_choice.py`.
- **Summary card:** the web's six-part reading aid for one agreement version, tied to it by
  `SUMMARY_VERSION`. `AgreementSummary.vue`.
- **What's new:** a dialog listing each release's changes, shown once per browser after an
  update. `web/src/lib/whatsNew.ts`.
- **Proven email:** an inbox a code proved, kept only in the newcomer's cookie for 30
  minutes until they accept. `src/web/sessions.py: proven_email`.
- **Savepoint:** a transaction inside a transaction that can be undone alone; here it
  undoes a half-made account when another tab won.
