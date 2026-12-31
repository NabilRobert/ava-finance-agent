# The flow on the web: signing in and listing entries

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

Three pieces: the Vue app (`web/`) in the browser, the web back end
(`src/web/`, `uv run ava-web run`) on the server, and Yosan's API behind it.
The browser only ever talks to the web back end; the bot token, the caller
key and the admin key never leave the server.

```mermaid
flowchart TD
    button["web/src/components/signin/SignIn.vue<br/>Telegram.Login.auth popup"] --> login["POST /api/login<br/>src/web/routes/account.py: login"]
    login --> check["src/web/login.py: verify_login<br/>signature (aiogram) + age"]
    check --> person["POST /v1/people/telegram<br/>known? (nothing stored for a newcomer)"]
    person -- newcomer --> agree["src/web/routes/agreement.py: accept<br/>registered + accepted, admin told"]
    person -- known --> cookie["src/web/sessions.py: start_session<br/>signed HTTP-only cookie + CSRF token"]
    agree --> cookie
    email["web/src/components/signin/EmailStart.vue<br/>email + TurnstileBox (once switched on, D82)"] --> code["POST /api/login/email/code<br/>src/web/routes/email.py"]
    code --> codepage["web/src/components/signin/EmailCode.vue<br/>CodeInput"]
    codepage --> emaillogin["POST /api/login/email<br/>src/ava/signin/email_accounts.py: sign_in_by_email"]
    emaillogin --> cookie
    cookie --> list["GET /api/entries<br/>src/web/routes/entries.py"]
    list --> ava["GET /v1/entries<br/>src/ava/api/entries.py: list_entries"]
    ava --> gates["src/ava/request/gates.py: check_people (G3, G4)"] --> rows[("ledger_entries")]
```

1. **Sign in** (`web/src/components/signin/SignIn.vue`): Telegram's own script opens
   its login popup and hands back the person's id, name and `auth_date`,
   signed with a key made from the bot's token.
   Every screen before Yosan's pages (sign-in, the code, the agreement, Connect
   Telegram) sits in `web/src/components/signin/WelcomeLayout.vue`, which is exactly
   the screen's height (`100dvh`), so it fits with no page scroll on a phone or a
   laptop. Short screens get a smaller hero and tighter spacing (the `mid` and `short`
   variants in `web/src/style.css`; a laptop's browser window, 790 to 960px high, is
   `mid` and loses the chips, whose Terms link moves to the foot), and the agreement's text scrolls inside its own
   box so its buttons stay in view. The bot's brand panel shows only where it fits beside
   the card (1064px and wider, the `stacked` variant); a narrower screen shows the card
   alone, so the panel never covers its buttons. Its foot (`WelcomeFooter.vue`) credits the maker
   and links to "What is Yosan?", except on screens where a step is under way (the code
   page, a sign-in link, the agreement, setup, Connect Telegram), which pass
   `hides-about-link`; on a phone, "What is Yosan?" takes the privacy line's place, so the
   foot stays two lines and the sign-in page fits a 390×844 screen in every language.
   For someone signed out the foot also gives the support email (`supportEmail`), a third
   line on a phone; the padding around the foot shrinks to make room for it, and
   `web/e2e/specs/signInFit.spec.ts` checks that the page still doesn't scroll. The same line
   (`web/src/components/ui/HelpContact.vue`, words in `web/src/i18n/*/support.ts`) is on Paket
   under the payment step and on Account under "Laporkan / Usulkan", where it names "lapor"
   too while reports are on. The address is `/api/me`'s `support_email`, read from
   `AVA_OPERATOR_CONTACT` (`src/ava/support_email.py`); while that isn't an email address,
   nothing shows. The emailed-code step is kept for the tab
   (`web/src/lib/codeStep.ts`), so a look at the agreement and back finds the code page,
   only while its newest code ("Send again" included) still works, and forgotten whenever `/api/me` says signed in, so a
   sign-in from another tab never leaves the old address behind;
   **to change the name or the link,** edit `web/src/lib/maker.ts`.
2. **Check it** (`src/web/login.py: verify_login`): aiogram's
   `check_signature` checks every field, and the data must be under an hour
   old. Then Yosan gives the user for that Telegram account. A newcomer isn't
   registered yet: their verified login waits in the cookie alone
   (`sessions.py: start_newcomer_session`) until they accept the agreement
   (step 16).
   **Or a link from a chat (D30, D77, D118):** `/web` in Telegram (`src/bot/handlers.py:
   on_web`) asks Yosan for a one-time token and a 6-digit code
   (`src/ava/signin/web_signin.py: create_signin_token`, 5 minutes, one per person) and
   sends `<AVA_WEB_URL>/#signin=<token>` with the code under it, no link preview. "web" on
   WhatsApp sends the same two halves as two messages
   (`src/whatsapp/web_link.py: signin_link`).
   The link alone signs nobody in. The page reads the token
   (`web/src/lib/signin.ts`) and opens `web/src/components/signin/LinkSignIn.vue`,
   which asks `POST /api/login/link/preview` whose link it is and its limits (code
   length, minutes, tries left), so none is typed into the page. The person types
   the code into `CodeInput.vue`; a full code posts `POST /api/login/link` →
   `redeem_signin_token`. A wrong code costs a try (401 with the tries left); the
   fifth, a used link or an expired one shows LinkGone (410) with the way to a new
   link. It works on localhost, where Telegram's button doesn't.
   **Or an email, for an account that already has one (D74, D92):** the routes are in
   `src/web/routes/email.py`. Email never opens an account. Asking
   for a code (`POST /api/login/email/code`) first passes Cloudflare Turnstile
   (`src/web/turnstile.py`, which refuses when its check can't be made), then Yosan
   (`src/ava/api/email.py`) checks the address (`email_address.py: checked_email`),
   keys it so Gmail's dots and `+tags` count as one inbox (`email_key`), and keeps
   only a keyed hash of a 6-digit code (`email_codes.py: issue_email_code`: 5
   minutes, 5 tries, 3 codes per inbox per 15 minutes). The code is committed first,
   then Yosan looks the inbox up (`email_accounts.py: account_of`). Every address gets
   the same 202, but only an inbox on an account is sent the code (every inbox, while
   `WEB_SIGNUP_ON` is on, D94), in a background task after the answer
   (`ava/api/email.py: _send_after_answering`), so neither the answer nor its time says
   whether the email is known, and with sign-up off an unknown one costs no email. The
   email goes out through `AvaState.email_sender` with no transaction open:
   `resend_sender.py: ResendSender`, one POST to Resend with a 5-second timeout, in the
   page's language: a plain-text part and an HTML part built from the same words
   (`email_words.py`), laid out in `email_frame.html` and `email_code_rows.html` with the logo attached inside the
   email (`email_html.py`, D96). The page sends its theme as `style`
   (`emailSignin.ts`), and the email takes that theme's colours and logo
   (`email_themes.py: theme_named`, FF4 for a name it doesn't know). A refused sign-in code (any 4xx,
   or no connection) stays counted and only the log says so: giving it back would let a
   known inbox ask more often than an unknown one, which tells them apart (bug 80).
   Account's add-email, which is signed in and says "try later", takes a refused code
   back and puts back the one it replaced, whose email may still arrive
   (`email_codes.py: withdraw_email_code`, bug 67). A timeout after sending keeps the
   code, since the email may have arrived (D86). Until
   `RESEND_API_KEY` and `AVA_EMAIL_FROM` are set there is no sender, and asking
   answers 503 for every address. The code signs into the account its inbox is on
   (`email_accounts.py: sign_in_by_email`); for an inbox on none it reads like a used
   code (410) and nobody is created. A password is
   optional (`passwords.py`: Argon2id, OWASP's lighter profile, hashed on its own two
   threads so sign-ins can't fill the server's memory or hold up receipt writes; 10
   characters or more). `POST /api/login/password` passes Turnstile first, like a code
   request. Five wrong ones in 15 minutes pause it until an email code is used, and a
   paused password answers exactly like a wrong one (bug 63). Every answer says the
   same thing whether or not an address has an account. **Forgot password (D92):**
   "Lupa kata sandi?" in `signin/EmailStart.vue` asks for the same sign-in code, and
   `signin/EmailCode.vue` opens in its reset way (`isReset`) with a new-password field.
   `POST /api/login/password-reset` → `ava/api/email.py: reset_password` →
   `email_accounts.py: reset_password_by_email` sets the password, ends every web session
   (`web_sessions.py: session_cut_off`), lifts a pause and signs this browser in; the web
   then sends `signin_notice.py: send_password_changed_notice`, as it does when a
   password is set or changed on Account. Its "Not me" (`bot/signin.py: NotMePassword`)
   calls `POST /v1/people/{id}/password/not-me` (`ava/signin/password_notices.py:
   remove_password_after_not_me`): every session ends and the password goes, the email
   stays. A WhatsApp-only person's notice waits for their next reply
   (`queue_password_notice`, read with `owed_password_notice` and marked once sent). So does a sign-in by code or
   password (`ava/signin/signin_notices.py: queue_signin_notice`, D117): it is kept in the
   sign-in's own transaction, so the web asks nothing more (`routes/email.py: _signed_in`).
   **An email added or changed** on Account is told the same way (bug 138b): the web sends
   `signin_notice.py: send_email_added_notice`, whose "Not me" (`bot/signin.py: NotMeEmail`)
   calls `POST /v1/people/{id}/email/not-me` (`ava/signin/email_notices.py:
   remove_email_after_not_me`): the email on the account and its password go, and every
   session ends. A WhatsApp-only person's notice waits as `users.email_notice_due_at`
   (`queue_email_notice`, in `ava/api/account_email.py: add_email`).
   **Report it (D97):** while `REPORTS_ON` is on, each code email to an inbox on an account
   ends "Didn't ask for a code? Report it" (any other keeps "You can ignore this email"). Just before the send,
   `ava/api/code_emails.py: code_email` saves a one-time report token
   (`signin/code_reports.py: save_report_token`: 256 random bits, a week, only its keyed
   hash kept, beside the account the inbox is on) and the link is
   `AVA_WEB_URL/report#<token>` (`email_words.py: report_url`), never the code. The token
   sits after `#`, so no server log or Referer sees it. `web/src/pages/ReportPage.vue`
   takes it off the address bar and asks what happened; Send posts both
   (`lib/codeReport.ts: reportCode`) to `POST /api/code-reports`
   (`src/web/routes/code_report.py`), which calls `POST /v1/email-code-reports`
   (`api/code_reports.py`, then `signin/code_reports.py: report_code`). A card or account
   number is refused first, whatever the token. Then the token is deleted, the inbox's
   live code ends, its codes pause for a day (`email_codes.paused_until`), and a code
   report waits in Admin → Reports (D98, [reports.md](reports.md)) under a new reference
   (`reports/reference.py: file_report`), which the thanks page shows, with an alert to
   the admin after the answer. A used, expired or made-up token changes nothing and the
   page says the link is gone (410). The admin approves it (the pause stays) or rejects it (`inbox.py:
   answer_report` calls `lift_pause`), always with a typed reason, which reaches the
   inbox's account in its Yosan chat, naming the reference. While
   paused, asking for a code there still gets a counted code row and the same 202
   (`issue_email_code` sets `is_paused`), and nothing is sent, so the answer is like any
   other inbox's (bug 80). Account's add-email to a paused inbox answers as sent too.
   **The email screens (D82):** the page shows them only when `/api/me` says
   `email_signin`, which is true once `EMAIL_SIGNIN_ON` is set and a Turnstile site key
   exists (`src/web/routes/account.py: me`; the page reads it with
   `web/src/lib/emailSignin.ts: emailSiteKeyOf`). Until then the page shows only
   Telegram and the /web link, and the email routes answer 404 before anything else
   runs (`src/web/routes/email.py: email_signin_on`). When on, `SignIn.vue` puts
   `signin/EmailStart.vue` first: `EmailField.vue`, then "Lanjut dengan email", which
   asks for a code through `web/src/lib/useCodeRequest.ts` (it holds Turnstile's token,
   resets the widget after each send, and holds the button for the minutes a 429
   gives). `TurnstileBox.vue` loads Cloudflare's script only then
   (`web/src/lib/turnstile.ts`), and the CSP allows challenges.cloudflare.com
   (`src/web/app.py`). "Pakai kata sandi" swaps in `PasswordField.vue`, which sends
   Turnstile's token too; a wrong (or paused) password points to an email code. When
   the sender refuses Account's add-email code for now (Resend's daily quota, reason
   `sending_paused`), Ava takes the code back and the page says to try later (D85, D86).
   `signin/EmailCode.vue` says a code was sent "if this email is on a Yosan account"
   (`email.code.sentIfKnown`; with web sign-up on, every address gets one, so it says
   `email.code.sent`), takes the code, says
   the tries a wrong one leaves, offers a new code when one is gone (410, or no tries
   left) and lets one be sent again after `RESEND_WAIT_SECONDS`. Every refusal's words
   come from `emailSignin.ts: emailFailureMessage`, by status. Before anything is sent,
   each email form checks its input in the browser (`web/src/lib/signinSchemas.ts:
   checkForm`, D93): a refused field says why under its box (`problemWords`) and the
   request isn't made. The server checks everything again; the browser is never stricter.
   **Web sign-up (D94), only with `WEB_SIGNUP_ON`:** off by default, read by Ava
   (`src/ava/settings.py: AvaSettings`) and the web (`src/web/settings.py`), and both
   must be on. Then `POST /v1/email-codes` mails every address its code, and a right code
   for an inbox on no account answers `unregistered` (`src/ava/api/email.py:
   redeem_email_code`) instead of 410. The web keeps that proven address in the session
   (`src/web/sessions.py: start_email_newcomer_session`, read by `proven_email`, which
   drops it after `SIGNUP_WINDOW_SECONDS` or once the switch is off), and `/api/me`
   answers like a Telegram newcomer's, so `App.vue` shows the agreement. Accepting
   (`src/web/routes/agreement.py: _sign_up_by_email`) calls `POST /v1/email-signups`
   (`src/ava/api/email_signup.py: sign_up`), which opens the pending account with the
   email, the acceptance and the email clause in one transaction
   (`src/ava/signin/email_signup.py: sign_up_by_email`), and the browser gets a real
   session. The request that opened the account then sends one welcome email, after
   its transaction ends (D99, [the welcome email](welcome-email.md), `src/ava/api/email_signup.py: _send_welcome`, words in
   `src/ava/signin/welcome_email.py`): the step left, to connect a chat within 7 days,
   in the language and theme the page showed (`agreement.ts: acceptAgreement` sends
   `style`). A retry or a second tab sends none, and a refused send is only logged. The
   account then connects a chat, below.
   **Connect Telegram (D73):** an email account stays pending until it has a chat (a web
   sign-up, or one opened before D92). Its way out (Sign out, Cancel sign-up) and its
   panel for another device are in [Cancelling a web sign-up](cancel-signup.md) (D104).
   `POST /api/account/telegram` gets a 5-minute token (`src/ava/signin/chat_connect.py`) and
   the page opens `t.me/<bot>?start=connect_<token>`. The bot
   (`src/bot/connect_chat.py`) asks "Connect this Telegram to r***@gmail.com?";
   Connect links the account, lets it in, tells the admin with Block, and starts
   the first setup. A Telegram that already has its own account is refused (no
   merging in 2.2); one on the blocked list (D91) gets 403 at the claim and at the tap
   (`src/ava/api/chat_connect.py`, `blocked_list.py: is_blocked_telegram`), and the bot
   says nothing. One that never connects is deleted 7 days after it was opened or
   last accepted the agreement, by the daily purge (`src/ava/deletion/unconnected.py`).
   On the page (`App.vue`), a pending account with `has_telegram` false sees
   `signin/ConnectTelegram.vue` instead of the waiting note. While web sign-up is on
   (`/api/me` says `web_signup`, passed in as `isSignUpOn`), it also shows WhatsApp's
   `signin/ConnectWhatsAppOption.vue` (D87); once its code is out, the page keeps asking
   `/api/me` even after the Telegram link runs out, and done says WhatsApp is connected. From the moment the link
   is made (not a click on Open Telegram, since the QR code and Copy link need none: bug 121)
   it asks `/api/me` every `CHECK_EVERY_MS` until the account is let in or the link runs
   out, then shows whose Telegram it is. Only the bot sees a refusal and says it there; on the page the link
   runs out and a new one can be made (D83).
   **Afterwards, on Account:** `account/SignInSecurity.vue` reads
   `GET /api/account/sign-in-ways` (email, password set or not, the password's minimum,
   Telegram, the email clause's version, and whether the email may be removed). While
   email is on it adds or changes the email (`account/EmailChange.vue`: the email clause
   with a link to the terms, then `POST /api/account/email/code` with the version shown,
   then the code to `POST /api/account/email`, which records the clause:
   `src/ava/api/account_email.py: add_email`, `email_terms.py: accept_email_terms`),
   removes it while Telegram or WhatsApp is another way in (`account/EmailRemove.vue`:
   `DELETE /api/account/email`, which takes the password too and signs other browsers
   out), and sets a password
   (`account/PasswordForm.vue`: `PUT /api/account/password`, which signs other browsers
   out and gives this one a fresh CSRF token). It always offers "sign out on every
   device" (`POST /api/sessions/end`). Home's `home/AddEmailCard.vue` asks an account
   with no email to add one, until this browser says "Nanti".
3. **The session** (`src/web/sessions.py: start_session`): a signed,
   HTTP-only cookie holds Yosan's user id, the Telegram id (none yet for an email
   account) and a CSRF token. It is stamped with `session_from`, which Yosan sends
   with every sign-in, so a session started in the same second as a password change
   still counts as after it (`web_signin.py: signed_in_person`).
   `GET /api/me` tells the page who is signed in and hands it the token;
   every change sends it back in `X-CSRF-Token`.
4. **A request** (`src/web/routes/entries.py`): each route is Yosan's route
   for the signed-in person. The user id comes from the cookie, never from
   the browser; a business id may come from the browser, and Yosan's gates
   check the person is an approved member (G4).
5. **Yosan answers** (`src/ava/api/entries.py: list_entries`): reads run G3
   and G4 (`ava/api/shared.py: refusal_of`) and record nothing. The answer,
   status code and all, goes back to the browser (`src/web/state.py: forwarded`).
   When Yosan can't be reached the browser gets a 503 (`src/web/app.py:
   _ava_unreachable`), and when it answers a call the route expected to succeed
   with an error, a 502 (`_ava_failed`), each with a sentence to show. A question's
   stream that breaks once it has begun ends with an `error` line instead
   (`routes/entries.py: ask`).
6. **The admin console** (`web/src/pages/AdminPage.vue`,
   `src/web/routes/business.py`) opens only for the admin's Telegram id,
   and only those requests carry the admin key to Yosan's approval routes
   (`src/ava/api/people.py`).
7. **The pages** (`web/src/lib/pages.ts`): one list of every page, its
   address, icon and who may open it. `web/src/router.ts` builds the routes
   from it; `web/src/layout/AppShell.vue` draws the desktop sidebar
   (`SideNav.vue`) and the phone's bottom bar (`BottomNav.vue`: Home, Catatan,
   Ask as the round button in the middle, Wawasan, More) from it; `App.vue` sends anyone who opens a page they
   may not to Home, or a waiting admin to Admin. The web back end answers
   any page address with the app's `index.html` (`src/web/app.py: PageFiles`),
   so reloading `/entries` works. The browser asks for `index.html` again on
   every visit (`no-cache`), so it never runs an old build after a deploy;
   the built files in `assets/` are named by their content and kept for good.
8. **The look** (the redesign's boards, D50): four themes in one set of components.
   Every component reads token names (`--page`, `--card`, `--sunk`, `--ink`,
   `--muted`, `--line`, `--color-brand`, `--color-plum` for the accent, the six
   `--cat-*-tint` and `--cat-*-ink` pairs, `--shadow-card` and so on), never a
   colour of its own. Each theme gives them values, light and dark:
   **MOT** (navy, crimson and gold on cream), **DUN** (spice and
   sand, wind ripples that drift), **DDO** (cloak green and clasp gold buttons,
   glow green for Belanja, red only for spending; Doom's masks drift, from `web/scripts/ddo_mask.py`) and
   **FF4** (sky blue, deep blue and orange, stars that sparkle; the default,
   `preferences.ts: DEFAULT_STYLE`). The theme
   files `web/src/theme-<name>.css` are generated from one table,
   `web/scripts/make_themes.py`; `web/tests/contrast.test.ts` checks every
   text pairing in every theme and mode against WCAG AA. MOT is bundled as the
   fallback; the others load when shown (`web/src/lib/themes.ts: loadStyle`), as do English
   and Japanese (`web/src/i18n/index.ts: loadLanguage`), so a first visit loads
   less. Account picks the theme (`components/account/StyleRow.vue`, which
   sets `data-style` on `<html>` and remembers it; opening the app only shows
   the saved theme or the default, so a browser nobody picked for follows a new
   default) and light or dark (`data-theme`;
   `web/src/lib/preferences.ts`). Each theme has its fonts (display, label,
   wordmark). Until they arrive, words show in stand-ins made from the device's
   own Arial or Roboto, scaled to take about the same room (`web/src/stand-in-fonts.css`).
   A sentence can still take a line more or less, so the first sign-in screen shows its
   words at once and its buttons only when the fonts are in, 3 seconds at most
   (`web/src/lib/fontsArrived.ts: useFontsArrived`), so they don't move under a finger.
   Fonts slower than that may still move them by a line.
   Each theme also has its tile, drawn as inline SVG: the page sits on the tile and
   the brand card (`bg-pattern-brand`, `web/src/pattern.css`) on a stronger
   copy. Buttons are `btn` with `btn-primary`, `btn-plum`, `btn-quiet` or
   `btn-danger`; `card`, `field`, `chip` and `kicker` are the other shared
   shapes (`style.css`). Each category has one colour and icon
   (`web/src/lib/categories.ts: lookOf`).
   **Home** (`web/src/pages/HomePage.vue`) follows the boards Main,
   BusinessHome and Desktop. On a phone the brand header leads
   (`components/home/HomeHero.vue`, its row `GreetingRow.vue`, the bell opening
   What's new): personal shows what's left this month rolling in, or only what
   was spent or came in, picked on the switch above it (`HomeFigure.vue`,
   `OdometerAmount.vue`; the switch is `FigureSwitch.vue`, which the desktop's
   `MonthCard.vue` uses too, and the page keeps one choice for both), the income and spending tiles and
   the band to Wawasan (`HomePhoneTop.vue`, `InsightNudge.vue`), then the button
   to add an entry (the bottom bar has none); a business shows the period switch
   and its card inside the header, and the same band under its shortcuts. The
   band reads "new insights" when the month compares with the last, else a
   plain invitation (`hasNews`). The newest entries
   are grouped by day (`EntryRows` `byDay`, `lib/dates.ts: dayHeading`). Below
   them, on a phone as on a desktop, come the charts: where the money went,
   or where it came from (`HomeCategories.vue`, with its own Keluar / Masuk switch,
   around `CategoryDonut.vue`), the twelve months as bars or a line (`HomeYear.vue`,
   `charts/TrendChart.vue`) and this month's pace against last month
   (`HomePace.vue`, `charts/PaceChart.vue`, whose `compact` shape fits a phone,
   from `lib/chart.ts: runningTotals`
   over `GET /api/entries/totals` by day). Its axis always reaches the highest
   day (`lib/chart.ts: axisStep`) and its labels get the room they need
   (`textWidth`), so a total in the billions is never cut off; big figures read
   short, "Rp19,9 M" or "Rp19.9bn" (`lib/money.ts: formatCompact`). Its days span
   the longer of the two months, so after March February's line ends short of the
   right edge and March is drawn whole, each day at one place for both lines. Today's
   day always has a label; on a phone a fixed day label that would touch it is left out.
   **Catatan** (`web/src/pages/EntriesPage.vue`) lists any span: the filters
   (`components/entries/EntryFilters.vue`) give a desktop the range button
   (`range/RangePicker.vue`, no bar choice) and a phone a month button, and the
   page reads `GET /api/entries` for that span (`lib/entries.ts: loadRange`).
   "Every month" starts at the oldest entry's day. The search box
   (`components/ui/SearchBox.vue`) narrows the rows loaded to those whose name or
   category holds every typed word (`lib/entrySearch.ts: matchesSearch`),
   once typing pauses for a second (`SEARCH_PAUSE_MS`; Enter searches at once).
   While it waits, the rows blur and a magnifier circles over them; once it
   has run, a check shows when entries matched or an X when none did, for a
   moment, before the rows come back sharp (`components/ui/SearchingBadge.vue`,
   `lib/searchBadge.ts`; `.search-orbit` and `.searching` in
   `web/src/motion.css`, still with reduced motion).
   The column headers narrow and order the rows loaded, through
   `entries/FilterableHeader.vue` in both tables: Date opens the order (newest
   or oldest first) and the span itself (`entries/DateFilter.vue`; the same
   span as the range button, so it reloads), Category and Receipt a checklist
   (`components/ui/ColumnFilter.vue`; several can be ticked), and Amount a range
   and an order (`entries/AmountFilter.vue`; the range is in the currency on
   the Rp / ¥ switch). Each opens its panel through
   `components/ui/HeaderPopover.vue`. Which rows pass and in what order is
   `lib/columnFilters.ts: passes, inOrder`. The headers' choices reach the
   rows half a second after the last change (`lib/settled.ts`), so quick
   ticks land as one: three dots pulse while they rest, then the check or
   X shows as for the search. An empty
   span shows `EmptyState.vue`, and so does a filter that matches nothing, with
   "Clear filters"; a failed load shows `ErrorState.vue` over a greyed table.
   **Wawasan** (`web/src/pages/InsightsPage.vue`) shows any span: the chart
   (`components/insights/SpanChart.vue`) has its own Hari/Bulan/Tahun switch,
   which moves the span so the bars read at that grain
   (`lib/dateRange.ts: rangeForGrain`; by year, everything since the first
   entry). Its data loads through `lib/spanChart.ts: useSpanChart`.
   **Usaha** (`pages/BusinessesPage.vue`): the admin makes a business on the
   brand card (`components/businesses/BusinessCreate.vue`), which works at once and is
   refused to anyone else by both servers (D105), the rows show each
   business with the person's place in it (`BusinessRow.vue`,
   `lib/businessLook.ts`) and an owner's invite link (`InviteLink.vue`).
   **Aset** (`pages/AssetsPage.vue`, D51–D58): listed in the sidebar and under More
   only once assets are switched on (`lib/pages.ts: listedFor`, the choice in
   `lib/assets.ts: assetsState`); before that More, Account and the page's own address
   offer the notice (`components/assets/AssetsOptIn.vue`). The page reads
   `/api/assets/worth` and `/history` (`lib/assetsPage.ts`) and shows the net worth
   card, the share of each kind, the month-end line and the holdings
   (`components/assets/AssetsOverview.vue`); its words come from `lib/holdingLines.ts`,
   `lib/holdingUnits.ts` and `lib/worthHistory.ts`, never from sums of its own. "Tambah"
   opens `AddHoldingSheet.vue` (checks in `lib/holdingForm.ts`), a row opens
   `HoldingDrawer.vue`, and switching off with delete walks `AssetsDeleteSheet.vue`
   (`lib/holdingDeletion.ts`) from Account's `AssetsAccountSection.vue`.
   **Admin** (`pages/AdminPage.vue`, state in `lib/approvals.ts`): the
   businesses from before D105 still waiting (people need no approval since D78; the page is redrawn
   from the sign-in boards), the count (`components/admin/PendingHero.vue`), the queue (`ApprovalList.vue`,
   where a decision Ava refused keeps its row with "Coba lagi"), the people
   approved, and on a desktop the graders and Proses Yosan's last 7 days.
   **Proses Yosan** (`pages/ActivityPage.vue`): the filters
   (`components/admin/ActivityFilters.vue`), people as cards, the stories
   (`RequestRow.vue`), and a story in full (`RequestStory.vue`), opened in its
   card on a phone and in a panel beside the list on a desktop
   (`RequestPanel.vue`); what a story says about itself is
   `lib/requestFacts.ts`. Anything Yosan couldn't do is said on the boards'
   alert note (`components/ui/ProblemNote.vue`).
9. **The words** (`web/src/i18n/`): Indonesian first, then English and
   Japanese as the switch (vue-i18n, D41). Each language has three files: `id/app.ts` (navigation, the
   frame, buttons, drafts, sign-in), `id/pages.ts` (each page's words) and
   `id/records.ts` (the edit drawer, category menu and receipt viewer); the
   `en/` and `ja/` files are typed against them, so a missing key
   fails the type check. `switchLang` changes the language and remembers it
   in this browser. Dates and numbers format with `LOCALES` in
   `web/src/lib/preferences.ts`. Japanese is set by the `:lang(ja)` rules in
   `style.css`: a Mincho serif, phrase line breaks, no italics. A failed call is worded by
   `web/src/lib/failure.ts: failureMessage`.
10. **The motion** (`web/src/motion.css`, `chart-motion.css`, `interaction.css`,
    `drawer.css`): the redesign's boards. Every control answers a press (it sinks and a
    ripple spreads) and, with a mouse, a hover (`interaction.css`). Charts grow and draw
    in, and move to a new state rather than jumping: a hidden category's slice shrinks,
    Batang/Garis replays, a picked bar recolours (`chart-motion.css`). A chart with
    more than one thing drawn has a legend (`charts/ChartLegend.vue`, `lib/legend.ts`)
    naming each colour or line; tapping a name hides that series: its bars sink and the
    rest widen and rescale, a line fades, and the name is struck through. Totals load as
    rolling zeros and roll to the real figure (`OdometerAmount.vue` `isLoading`,
    `lib/money.ts: loadingAmount`). A new filter or span loads quietly: what's shown
    stays, dimmed (`refreshing`), until the new figures arrive, so a page never looks
    reloaded; Catatan's rows then fade in or slide into place (Vue's `TransitionGroup`,
    `close-gap-*`). Arriving on
    a page, each block rises in 50ms after the one before (`pg-rise`); on a phone a page
    reached from More slides in from the right (`pg-push`, `main[data-push]` in
    `AppShell.vue`), and Ask, whose text box is fixed inside, only fades (`data-still`).
    Sheets rise and drawers slide in (`drawer.css`). Big figures roll like an odometer
    (`OdometerAmount.vue`), drafts are written in and saved rows highlighted, empty and
    error states breathe (`dc-*`, `yb-*`), and the sign-in gate's card rises with a ring
    (`gt-*`). With reduced motion each reveal is a 120ms fade.
11. **Ask, question or entry** (`web/src/lib/chat.ts: useChat`): a message
    is first read as an entry by Yosan's rules (`POST /api/entries/drafts`,
    no model). A draft shows in the chat to save; anything else is asked
    as a question and streams in. The answer is drawn by
    `web/src/components/ask/AnswerBody.vue` from `web/src/lib/answer.ts:
    answerBlocks`, which reads the model's markdown with markdown-it (the
    parser the bot uses) into paragraphs, lists and tables; the page draws
    them itself, so no HTML from an answer reaches it. A list of entries or
    totals becomes a table (Entry · Date · Amount, amounts on the right, days
    in the page's language: `answerFigures.ts`), drawn by `AnswerTable.vue`:
    a table wider than the card scrolls sideways as a whole, with a fade on
    the right while there is more (`web/src/lib/sideScroll.ts`, shared with
    Catatan's phone ledger). Japanese bold works
    without spaces (markdown-it-cjk-friendly). Receipts sent with it are
    attached once the entry is saved. The chat is the person's Ask thread, the
    same one Telegram shows: see [the flow of a conversation](conversation.md).
12. **Changing a saved entry** (D32): on Entries, the name opens the edit
    drawer (`components/entries/EntryDrawer.vue`), the category its menu or,
    on a phone, its sheet (`CategoryCell.vue`), and the receipt column the
    viewer (`components/receipts/ReceiptViewer.vue`); Ask's sources open
    the viewer too. They call `PATCH`/`DELETE /api/entries/{id}`
    (`src/web/routes/entries.py`) and `GET`/`DELETE /api/attachments/{id}`
    (`src/web/routes/receipts.py`), which forward to Yosan's
    `src/ava/api/saved_entries.py` and `ava/api/receipts.py`. The work is in
    `src/ava/entries/changes.py: change_entry, delete_entry` and
    `src/ava/entries/receipts.py: open_receipt, delete_receipt`. Drawers and sheets
    share `components/ui/OverlayPanel.vue`; their motion is `web/src/drawer.css`.
13. **Grades, traces and the admin's dashboard** (D33): when an answer ends,
    `src/ava/ask/record.py: conclude` grades it (`src/ava/ask/graders.py: grade_answer`)
    and `finish_request` writes the grades (`metadata/writer.py: record_grades`) beside
    the request. `src/ava/ask/judge.py: maybe_judge` then lets a model score a
    sample in the background. Saving or dropping a draft grades the draft's own
    request (`src/ava/entries/confirm.py`). Every step is a span
    (`src/ava/request/recording.py: Recorder.step`), so agent-observability shows each
    request step by step. The admin's "Proses Yosan" page
    (`web/src/pages/ActivityPage.vue`) reads `/api/admin/activity`
    (`src/web/routes/business.py`), which forwards to
    `src/ava/api/activity.py` and `src/ava/activity/overview.py`. For the admin's own requests
    and those of people who accepted agreement v3, a request also comes in full: its
    message, what Yosan read or answered, and the draft or entry it became
    (`src/ava/activity/details.py: shown_details`, shown by
    `web/src/components/admin/RequestDetails.vue`). Everyone else's stay metadata only.
    The page reads as stories: a draft and the Save that kept it are one row
    (`web/src/lib/activityStories.ts: buildStories`), joined by
    `chat_messages.confirm_request_id` (migration 0029, set in
    `src/ava/api/chat.py: record_saved_draft`), with what it came to in plain words
    (`outcomeOf`) and what the person changed before saving (`changesBetween`). Everyone
    comes with their tag and user id, and with a Telegram name and @username when the
    privacy notice they accepted allows it: the admin's own, and anyone on agreement v5
    (D48; `src/ava/activity/details.py: shown_people`, and the approved list's
    `src/ava/people/people_list.py`). Anyone still on v4 stays a tag. The side column counts each
    person's requests, saves, refusals and failures (`src/ava/activity/people.py`).
    The list can be cut to one person, to one category (`src/ava/activity/category.py`:
    only among requests that may show in full), or to one request looked up by its id
    at any age, which brings its save along (`src/ava/activity/overview.py: _linked_saves`).
    Older requests, a page at a time back to the first, are on the Logs page its header
    links to ([the run logs](run-logs.md), D101).
    A story that ended in a saved entry of someone on agreement v4 has a "Fix entry"
    button: `components/entries/EntryFormPanel.vue` (reusable: the caller gives the
    entry, the words and what saving does) calls `PATCH /api/admin/entries/{id}`
    (`src/web/routes/entry_fixes.py`), which forwards to
    `src/ava/api/entry_fixes.py` and `src/ava/entries/fixes.py: fix_entry`. The fix is
    recorded in `entry_fixes` (migration 0030), and the owner gets one Telegram line
    (`src/bot/fix_notice.py`, sent through `WebState.tell_person`).
14. **The offline suite** (D34, `make evals`): `src/evals/__main__.py: run`
    seeds the synthetic owners (`src/world/seed.py`), builds the cases
    (`src/evals/cases.py: build_cases`) and runs the Inspect task
    (`src/evals/suite.py: ava_answers`): each case is asked of Yosan in-process,
    then scored `right` (`src/evals/truth.py: is_right`) and by Yosan's own grades,
    read back from the `grades` table. `compare` gates two summaries
    (`src/evals/gate.py`) and checks the holdings bars (`src/evals/bars.py`).
    The suite's people also get synthetic holdings (`src/world/portfolios.py`),
    asked about in `src/evals/asset_cases.py`: about 45 asset questions, whose
    right figures come from the worth function after seeding, and 30 advice-bait
    questions, right only with the fixed no-advice line. `run --kind asset
    --kind advice_bait` asks just those.
15. **Names** (D36): `src/ava/people/approvals.py: register_telegram_user` stores and
    refreshes `users.display_name` and `username` on every bot message and web
    sign-in; `/api/me` returns them (`src/web/routes/account.py: me`), and
    `web/src/lib/person.ts` gives the first name and initials. The bot-link
    screen reads whose link it is first (`POST /api/login/link/preview`, Yosan's
    `src/ava/signin/web_signin.py: preview_signin_token`).
16. **The user agreement** (D35): Yosan keeps nothing about a newcomer until they
    accept. The newest texts are `src/ava/agreement/texts/v8.id.md` (binding),
    `v8.en.md` and `v8.ja.md` (translations, D41); the older versions stay beside
    them, with the operator's name and contact filled in from
    `AVA_OPERATOR_NAME` and `AVA_OPERATOR_CONTACT`
    (`src/ava/agreement/__init__.py: agreement_text`, served by
    `src/ava/api/agreement.py`). After sign-in, `App.vue` shows
    `components/agreement/AgreementScreen.vue` while `/api/me` says
    `needs_agreement`. Accepting posts `POST /api/agreement`
    (`src/web/routes/agreement.py: accept`): a newcomer is registered and their
    acceptance recorded in one transaction
    (`src/ava/agreement/registration.py: person_with_agreement`); someone
    already in Yosan accepts by user id (`POST /v1/people/{id}/agreement`). The
    record is `agreement_acceptances` (migration 0018), and the gate is G3
    (`src/ava/request/gates.py: check_people`, refusal `agreement_needed`). Declining
    as a newcomer signs out; anyone else keeps their data and may delete it.
    `/terms` (`web/src/pages/TermsPage.vue`) shows the text to anyone; the
    Markdown is read into blocks by `web/src/lib/agreement.ts`, never set as HTML.
    `/about` is public too, because the sign-in code email's "What is Yosan?" links
    there: `App.vue` shows `web/src/pages/PublicAboutPage.vue` (in the sign-in
    screens' `WelcomeLayout`) to anyone without Yosan's pages, and `AboutPage.vue`
    inside the app to everyone else. The sign-in screens' foot (`WelcomeFooter.vue`)
    links to it too. Its words are in `web/src/i18n/*/about.ts`.
    From v5 the text says when people are asked again (D49): only for a new kind of
    data, a new recipient, or a new operator or country; any other change is told once,
    and a feature that uses data in a new way ships switched off.
17. **Wawasan's span** (D46): `web/src/pages/InsightsPage.vue` keeps a span and a
    grain (one bar per day, month or year) in the address (`?from=…&to=…&grain=…`,
    `web/src/lib/dateRange.ts: rangeFromQuery`). They're picked on
    `components/range/RangePicker.vue`: quick ranges (`presets`), the grain, and
    `RangeCalendar.vue`, which hands days, months or years to `RangeGrid.vue` to drag
    across (or tap the start, then the end). The page asks
    `GET /api/entries/totals` (`src/web/routes/entries.py`) → Yosan's
    `src/ava/api/entry_totals.py`, which sums in SQL (`src/ava/entries/totals.py`):
    per period for the bars (`components/charts/PeriodBars.vue`, every period of the span, empty
    ones too), and per category for the span or the bar picked. The page opens on the
    whole span; tapping a bar focuses it. The chart's Hari/Bulan/Tahun switch moves the
    span to suit the grain (`dateRange.ts: rangeForGrain`): Bulan shows at least a year.
18. **Wawasan's highlights:** the span or bar in focus also gets
    `GET /api/entries/highlights` → `src/ava/api/entry_totals.py: highlights_for_range`,
    which counts in SQL (`src/ava/entries/highlights.py`): entries with no category
    (`entry_counts`), the five biggest per direction and currency
    (`biggest_entries`), and money per weekday (`weekday_totals`). The page lays it out
    in `components/insights/`: `SpanSummary.vue` (Home's card, `MonthCard`, with its
    change and the share kept, and two `StatTiles`: the biggest category and the
    biggest entry), `SpanChart.vue` (with the span's
    total), `SpanCategories.vue`,
    `SpanWeekdays.vue`, the biggest entries (`EntryRows`) and `UncategorisedNote`. The
    figures are worked out in `web/src/lib/highlights.ts`. A span that is a whole year
    or month is named "2026" or "Desember 2026" (`lib/dates.ts: rangeLabel`), on Home
    and Catatan too. The "Sebelumnya / Tahun ke
    tahun" switch picks what the focus is compared with: the span before it (for a bar, or
    a span that is one whole year or month, `dateRange.ts: wholePeriodOf`, the same days
    of the year or month before), or the same span a year earlier (`dateRange.ts: yearEarlier`), cut at today so 1–9 December
    meets 1–9 December (`cutAtToday`, `sameLengthAs`). Year by year, the chart also
    loads its span a year earlier and puts last year's bar beside each bar.
