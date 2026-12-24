# The welcome email after a web sign-up (D99)

[Back to the guide](../guide.md)

## What the person sees

A newcomer signs up on the web with an email: they type the code Yosan mailed them, then
accept the agreement. A few seconds later one more email arrives, "Welcome to Yosan", in
the same language and colours as the code email. It says the one step left: connect
Telegram (or WhatsApp, if Yosan has a number) within 7 days, or the account and its email
are deleted. It has a plain "Open Yosan" link and the usual footer, and nothing else.

All of this only happens while `WEB_SIGNUP_ON` is on. It is off by default.

## The flow

Example: Rina, a made-up newcomer, uses the web page in English with the FF4 theme. She has
already typed the right code, so the web's session cookie holds her proven address and the
language she was using (`en`).

1. **Rina presses Accept.** `web/src/components/agreement/AgreementScreen.vue: accept`
   calls `web/src/lib/agreement.ts: acceptAgreement`, which posts
   `{version, style}` to the web back end's `/api/agreement`. `style` is the theme the page
   shows (`preferences.ts: savedStyle`), here `ff4`. It is sent only so the welcome email
   can match the page.

2. **The web back end sees an email newcomer.** `src/web/routes/agreement.py: accept`
   finds no `user_id` in the session, but `src/web/sessions.py: proven_email` returns
   Rina's address (it is still inside `SIGNUP_WINDOW_SECONDS` and the switch is on). So it
   goes to `_sign_up_by_email`.

3. **The web asks Ava to open the account.** `_sign_up_by_email` posts to Ava's
   `POST /v1/email-signups` with the address, the agreement version, the language from the
   session (`SIGNUP_LANGUAGE`, saved when the code was typed), the `style`, and `proven_at`
   (when the code proved the inbox).

4. **Ava checks the request.** `src/ava/api/email_signup.py: sign_up` answers 404 if
   `is_web_signup_on` is off, and 409 (`stale_agreement`) if the version isn't current.
   The body model `EmailSignUpBody` accepts only `id`, `en` or `ja` as the language, and a
   `style` of at most `MAX_THEME_TYPED` (16) characters.

5. **One database transaction opens the account.** Inside `state.engine.begin()`:
   - `src/ava/deletion/blocked_list.py: is_blocked_email` checks the blocked list (a hit
     answers 410, like a used code).
   - `src/ava/signin/email_signup.py: sign_up_by_email` calls `_open_pending_account`,
     which writes a `users` row (status pending, language `en`) and an `account_emails` row
     (the address, its `email_key`, `verified_at`). Both go in under a savepoint, so if
     another tab won the race the half-made person is rolled back.
   - It then writes the acceptance (`agreement/acceptance.py: record_acceptance`, a row in
     `agreement_acceptances` with channel web) and the email clause
     (`signin/email_terms.py: accept_email_terms`, a `feature_choices` row).
   - It returns `SignedUp(person, is_new_account=True)`.

   The `async with` block ends here, so the transaction commits before anything else.

6. **The welcome is queued, not sent.** Back in `sign_up`, because `is_new_account` is
   true, it builds the email with `_welcome_email`: a `WelcomeEmail` (in
   `src/ava/signin/email_sender.py`) holding the address, the language, the theme from
   `email_themes.py: theme_named` (an unknown name falls back to `DEFAULT_THEME`, FF4), and
   `is_whatsapp_on` (true only when `state.whatsapp_number` is set, the same rule the web's
   WhatsApp row uses in `api/whatsapp.py`). It hands this to FastAPI's `BackgroundTasks`
   with `_send_welcome`, then answers with `signed_in_response`.

7. **Rina's browser gets a real session.** The web's `_sign_up_by_email` calls
   `start_session` and answers `{"status": "pending"}`. The page moves on to
   "Connect Telegram". Rina is not kept waiting for the email.

8. **After the answer has gone, the send runs.** `email_signup.py: _send_welcome` checks
   there is a sender, then calls `state.email_sender.send_welcome(email)`. On the server
   that is `src/ava/signin/resend_sender.py: ResendSender`, made by `sender_from` only when
   `RESEND_API_KEY` and `AVA_EMAIL_FROM` are both set.

9. **The words are chosen.** `resend_sender.py: resend_welcome` calls
   `src/ava/signin/welcome_email.py: welcome_email_parts`. It picks Rina's words from
   `WELCOME_EMAILS["en"]`, and the footer's "What is Yosan?" words from the code email's
   `CODE_EMAILS["en"]` so the two footers match. `_step` fills in the chats ("Telegram",
   or "Telegram or WhatsApp") and the days from `UNCONNECTED_LIFETIME.days` (7, in
   `src/ava/deletion/unconnected.py`). It also builds the plain-text body, with the
   `**bold**` stars removed by `email_words.py: plain`.

10. **The HTML is built.** `src/ava/signin/email_html.py: welcome_email_html` fills
    `email_welcome_rows.html` with the step (bold words in the theme's ink colour, via
    `_bold_html`) and the "Open Yosan" link (`_link_html`, a plain underlined link to
    `AVA_WEB_URL`, never a button). `_framed` then puts those rows inside the shared
    `email_frame.html`: the logo, the headline with "Welcome" on a highlight
    (`_headline_html`), and the footer. Every word is HTML-escaped as it goes in.

11. **One POST to Resend.** `resend_welcome` returns a `ResendEmail`: `to`, `subject`,
    `text`, `html`, and one attachment, the theme's logo PNG
    (`email_html.py: logo_attachment`), shown inline through its content id. `ResendSender._send`
    adds the `from` address and posts it to Resend's emails API with a short timeout
    (`SEND_TIMEOUT`, 5 seconds, 3 to connect). `_act_on` reads the answer: 2xx means sent.

12. **Nothing else is written.** The welcome email leaves no row in the database: no "sent"
    flag, no log of the address. "Only once" comes from step 5 (only the request that
    opened the account has `is_new_account`), not from a stored marker.

## Diagram

```mermaid
sequenceDiagram
    participant Page as Web page (Vue)
    participant Web as Web back end
    participant Ava as Ava API
    participant DB as Postgres
    participant Resend

    Page->>Web: POST /api/agreement {version, style}
    Web->>Web: proven_email (session)
    Web->>Ava: POST /v1/email-signups {email, version, language, style, proven_at}
    Ava->>DB: begin transaction
    Ava->>DB: is_blocked_email?
    Ava->>DB: insert users + account_emails (savepoint)
    Ava->>DB: insert agreement_acceptances + feature_choices
    DB-->>Ava: commit
    Ava->>Ava: queue _send_welcome (is_new_account)
    Ava-->>Web: 200 signed-in person
    Web-->>Page: status, real session
    Ava->>Ava: welcome_email_parts + welcome_email_html
    Ava->>Resend: POST emails (text, html, logo)
    Resend-->>Ava: 2xx / 4xx / 5xx or timeout
    Ava->>Ava: log only, never retry
```

## Side paths

- **Email is off (no sender).** If `RESEND_API_KEY` or `AVA_EMAIL_FROM` is missing,
  `state.email_sender` is None and `_send_welcome` logs a warning and stops. In practice
  this is rare, since without a sender no code could have been sent in the first place.
- **Resend refuses (any 4xx, or no connection).** `_act_on` or `_send` raises
  `SendingRefused`. A 401 or 403 is logged as an error naming the settings to check;
  other 4xx are logged with Resend's error name only. `_send_welcome` catches it and logs
  a warning. The account stays open.
- **Resend is unsure (5xx, or a timeout after the request went).** `_send` logs a warning
  and returns as if sent. The email may or may not arrive. Nothing retries, because a
  retry could deliver twice and spend the small daily quota.
- **A bug in the sender.** Any other exception is caught in `_send_welcome` and logged by
  its type name alone, since its message could contain the address.
- **Double click, retry, or a second tab.** The second request loses the race in
  `_open_pending_account` (the `email_key` conflict), takes the "another tab" path in
  `sign_up_by_email`, and gets `is_new_account=False`. It signs in but sends no email.
- **A proof older than the account, or signed out everywhere since (bug 85).**
  `_is_fresh_since` fails, `sign_up_by_email` returns None, Ava answers 410, the web
  clears the session, and no email goes.
- **A blocked address.** 410 before anything is written, so no email.
- **The transaction rolls back.** The task is only added after the `async with` block
  ends, so a failed opening sends nothing.
- **Adding an email on Account (D92)** and the Telegram sign-up never call
  `send_welcome`; it is called only in `api/email_signup.py`.
- **The process stops right after answering.** `BackgroundTasks` run in memory, so a
  restart in that moment loses the email. Nothing records or re-sends it; this matches
  "nothing retries".
- **WhatsApp named, then sign-up switched off (known limit in D99).** An email that names
  WhatsApp can point at a chat that no longer finishes the step; Telegram still does.

## Safety rules

| Rule | Where (file: function) |
|---|---|
| Only while web sign-up is on (404 otherwise) | `src/ava/api/email_signup.py: sign_up` |
| Sent only by the request that opened the account | `src/ava/signin/email_signup.py: sign_up_by_email` (`is_new_account`) |
| Queued only after the transaction committed | `src/ava/api/email_signup.py: sign_up` (after `async with`) |
| A failed send never undoes the account or raises a 500 | `src/ava/api/email_signup.py: _send_welcome` |
| The address is never logged; only error types and Resend's error name | `_send_welcome`; `src/ava/signin/resend_sender.py: _send`, `_act_on`, `_name` |
| Nothing retries | `src/ava/signin/resend_sender.py: _send` |
| Every inserted word is HTML-escaped | `src/ava/signin/email_html.py: _bold_html`, `_link_html`, `_headline_html`, `_framed` |
| No code, no report link, no button; only two links (web app and about page) | `src/ava/signin/welcome_email.py: welcome_email_parts`; `email_welcome_rows.html` |
| Unknown theme falls back to the default | `src/ava/signin/email_themes.py: theme_named` |
| WhatsApp named only while Yosan has a number | `src/ava/api/email_signup.py: _welcome_email` |
| The fake sender can't be turned on by a setting | `src/ava/signin/email_sender.py: FakeEmailSender` (tests pass it in) |

## Where to change things

- **To change the words** (any language), edit `WELCOME_EMAILS` in
  `src/ava/signin/welcome_email.py`. `**double stars**` make words bold.
- **To add a language,** add it to `Language` in `src/ava/agreement/__init__.py` and give it
  an entry in `WELCOME_EMAILS` (and `CODE_EMAILS`). There is no fallback; a test
  (`tests/ava/signin/test_welcome_email_html.py`) checks none is missing.
- **To change the layout of the middle,** edit `src/ava/signin/email_welcome_rows.html`.
  To change the logo, headline or footer for both emails, edit `email_frame.html`.
- **To change the colours,** edit the web's themes and regenerate `email_themes.json`
  (`web/scripts/make_themes.py`).
- **To change how many days are named,** change `UNCONNECTED_LIFETIME` in
  `src/ava/deletion/unconnected.py`. That also changes when the purge deletes accounts, and
  the agreement text says 7 days, so it needs an agreement change too.
- **To change the link target,** set `AVA_WEB_URL` (server setting).
- **To change the timeout,** edit `SEND_TIMEOUT` in `src/ava/signin/resend_sender.py`
  (shared with the code email).
- **Tests:** `tests/ava/signin/test_welcome_email.py` (when it is sent) and
  `tests/ava/signin/test_welcome_email_html.py` (what it says and looks like).

## Glossary

- **Welcome email:** the one email a web sign-up gets when accepting opens its account
  (`src/ava/signin/welcome_email.py`).
- **`is_new_account`:** a true/false on `SignedUp` saying whether this exact request
  created the account. Only then is the welcome sent
  (`src/ava/signin/email_signup.py`).
- **Background task:** FastAPI's `BackgroundTasks`, work that runs after the answer has
  been sent to the caller, in the same process (`api/email_signup.py: sign_up`).
- **Savepoint:** a "mini transaction" inside the main one, which can be rolled back alone.
  Used so a lost race leaves no half-made person (`_open_pending_account`).
- **Resend:** the email service that actually delivers Yosan's emails, through one HTTP
  POST per email (`src/ava/signin/resend_sender.py`).
- **`SendingRefused`:** the error a sender raises when the email surely did not go
  (`src/ava/signin/email_sender.py`).
- **CID attachment:** an image sent inside the email and shown by its content id
  (`cid:yosan-logo`), so the email needs no image from our server
  (`email_html.py: logo_attachment`).
- **Frame and rows:** the shared outer layout (`email_frame.html`) and each email's own
  middle part (`email_welcome_rows.html`), filled by Python's `string.Template`.
- **Theme (`style`):** the web page's look (MOT, DUN, DDO, FF4), as a `SheetTheme`
  (`src/ava/content/sheet_tables.py`). The page sends it as `style`.
