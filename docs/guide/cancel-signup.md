# Cancel sign-up and the email handover (D104)

[Back to the guide](../guide.md)

## What the person sees

Someone who signed up on the web with an email lands on **Connect Telegram**. It's a page
that waits until they link a chat. Before D104 the page had no way out. Now, under the
Telegram button, it has **Sign out**, which keeps the sign-up so they can carry on later,
and **Cancel sign-up**. Cancel asks "are you sure?" first, then ends the sign-up and frees
the email at once. The page also folds away a panel called "No Telegram on this device?"
with a QR code, Copy link, Open in Telegram Web, and a `/start …` message to send by
hand. And if the person later adds that same email to another Yosan account, proving it
with a code, the stuck sign-up is cancelled for them. That is the **email handover**.

## The flow

Synthetic example: **Sari** already uses Yosan through Telegram. On her laptop she signs up
on the web with `sari@example.com` by mistake. Ava opens a new pending account (call it
account **P**) holding that email. She can't connect her Telegram to P, because her
Telegram already has its own account and Yosan doesn't merge accounts (D73). So she cancels.

1. **The page.** `web/src/App.vue` shows `ConnectTelegram.vue` for a pending account with
   `has_telegram` false. On mount, `ConnectTelegram.vue: makeLink` asks for a one-time
   link (`lib/emailSignin.ts: connectTelegramLink`, which calls `POST /api/account/telegram`).
   At the bottom sits `<ConnectLeave @left="emit('left')" />`.
2. **The way out.** `web/src/components/signin/ConnectLeave.vue` shows two buttons, then a
   note (`email.connect.leave.note`, with `UNCONNECTED_DAYS` = 7 from `lib/emailSignin.ts`).
   The buttons come before the note so they stay on a small phone's screen (bug 115).
   Sari taps **Cancel sign-up**. That only sets `isConfirming`, so a `ConfirmBox` asks
   "Cancel this sign-up? … This can't be undone."
3. **Confirm.** She confirms. `ConnectLeave.vue: leave(cancelSignUp, …)` sets `isBusy`
   and calls `web/src/lib/session.ts: cancelSignUp`. That sends `DELETE /api/signup` with
   the session's CSRF token (`lib/api.ts: deleteJson` → `send` adds `X-CSRF-Token`).
4. **The web back end.** `src/web/routes/agreement.py: cancel_signup` takes `person: Change`.
   `Change` (`src/web/sessions.py: checked_change`) means "signed in, and the CSRF token
   matches". It forwards to Ava: `DELETE /v1/people/{P}/signup`.
5. **Ava's route.** `src/ava/api/chat_connect.py: cancel_unconnected_signup` opens one
   database transaction (`engine.begin()`) and calls
   `src/ava/signin/signup_cancel.py: cancel_signup(connection, P, now)`.
6. **Lock first, check second.** `cancel_signup` first calls `_lock_unconnected_signup`.
   It takes locks in this order, and only then decides:
   - a. `SELECT … FOR UPDATE` on P's row in `chat_connect_codes` (Telegram links);
   - b. `SELECT … FOR UPDATE` on P's row in `whatsapp_connect_codes` (WhatsApp codes);
   - c. `SELECT … FOR UPDATE OF users` on P's `users` row, but only if P is still
     `is_chatless_pending()` (pending, no `telegram_user_id`, no `whatsapp_accounts` row)
     **and** has an `account_emails` row.

   The codes are only locked here, not deleted, so a refusal changes nothing. P matches,
   so it returns True. (Why this order matters is under "Side paths: racing a chat".)
7. **What it removes.** Still in the same transaction, `cancel_signup`:
   - deletes P's row in `account_emails`, so `sari@example.com` is free at once;
   - deletes P's `chat_connect_codes` row, so a Telegram link opened earlier is dead;
   - deletes P's `whatsapp_connect_codes` row, the same for WhatsApp;
   - sets `users.signup_cancelled_at = now` (column added by migration
     `0064_signup_cancelled.py`);
   - calls `signin/web_sessions.py: end_sessions(P, session_cut_off(now))`. This sets
     `users.sessions_valid_after`, so every browser signed in as P is now signed out.

   It does **not** delete P's `users` row. Ava's own database login isn't allowed to
   delete people (migration 0019). The row stays as an empty shell until the purge.
8. **Back to the browser.** Ava answers 200 `{"status": "cancelled"}`
   (`api/account_models.py: SignUpCancelledResponse`). The web route clears this browser's
   cookie (`request.session.clear()`) and answers `{"status": "cancelled"}`.
9. **The page moves on.** `session.ts: cancelSignUp` calls `forgetThePerson()`.
   `ConnectLeave` emits `left`, `ConnectTelegram` passes it up, and `App.vue` runs
   `refresh`. `/api/me` now says signed out, so the sign-in page shows.
10. **The daily purge.** Later, `ava purge` runs `src/ava/deletion/retention.py:
    forget_sign_up_leftovers`, which calls `src/ava/deletion/unconnected.py:
    forget_unconnected_accounts`. It deletes every `users` row that is
    `is_chatless_pending()` and either stale (has an email, older than 7 days, no recent
    acceptance) **or** has `signup_cancelled_at` set. P goes now, without waiting 7 days.
    The purge uses the owner login, which may delete.

Sari can now sign up again with the same email, or add it to her real account (the
handover below would also have worked without cancelling first).

## Diagram

```mermaid
sequenceDiagram
    actor Sari
    participant Page as ConnectLeave.vue
    participant Web as web: agreement.py cancel_signup
    participant Ava as ava: chat_connect.py cancel_unconnected_signup
    participant Cancel as signup_cancel.py cancel_signup
    participant DB as Postgres
    participant Purge as unconnected.py (daily)

    Sari->>Page: Cancel sign-up, then confirm
    Page->>Web: DELETE /api/signup (X-CSRF-Token)
    Web->>Ava: DELETE /v1/people/{P}/signup
    Ava->>Cancel: cancel_signup(P, now) in one transaction
    Cancel->>DB: lock chat_connect_codes row (FOR UPDATE)
    Cancel->>DB: lock whatsapp_connect_codes row (FOR UPDATE)
    Cancel->>DB: lock users row if pending, no chat, has email
    DB-->>Cancel: found
    Cancel->>DB: delete email, both codes; set signup_cancelled_at; end sessions
    Cancel-->>Ava: True
    Ava-->>Web: 200 cancelled
    Web->>Web: clear this browser's cookie
    Web-->>Page: 200 cancelled
    Page->>Sari: emit left, App.vue refresh, sign-in page
    Purge->>DB: delete users rows marked cancelled (next run)
```

## Side paths

**The email handover (instead of cancelling).** Say Sari never cancels. Instead she signs
into her real (Telegram) account, opens Account, and adds `sari@example.com`.
`src/ava/api/account_email.py: add_email` spends the code first (`spend_code`); a wrong
code returns early and hands nothing over. Then it checks the blocked list, then calls
`_take_address`. That looks up who holds the address (`email_accounts.py: account_of`).
If another account holds it, it calls `cancel_signup(holder)`. For P that works (same
locks, same removals as step 7). For any other kind of holder it returns False and
changes nothing. Then `set_email` saves the address on Sari's real account. If the holder
was not cancellable, `set_email` finds the address still taken and the route answers 409
`TAKEN`, as before. All of it is one transaction, so a failure later rolls the cancel back
too. Why it's safe: the code proves Sari holds the inbox, and whoever holds the inbox could
sign into P anyway. An approved, declined or connected account never gives its address up.

**Racing a chat (bug 114).** Suppose Sari's friend's phone taps Yes in the bot for P at the
same moment as the cancel.
- Telegram's Yes (`src/ava/signin/chat_connect.py: confirm_connect`) first deletes the
  code (`_take_claimed`, which locks the code row), then updates the `users` row.
- WhatsApp's YA (`src/ava/whatsapp/confirm.py: confirm_connect`) also deletes the code
  first, then adds `whatsapp_accounts` and approves the user (`first_chat.py: let_in`).
- The cancel takes the same order: code first, then user. So whichever starts second
  simply waits in line. If the Yes is first, the cancel waits on the code row. When the
  Yes commits, the cancel's `FOR UPDATE` on `users` sees the new row (now approved, with a
  chat), no longer matches, and the cancel answers 409 `NOT_A_SIGNUP`. If the cancel is
  first, the Yes waits on the code. The cancel deletes the code, so the Yes finds nothing
  and refuses (`Refusal.GONE`, 410; the bot says the link is gone).
- If the cancel locked the user first and the code second, each side would hold what the
  other wants: a deadlock. Postgres would then kill one of them, a 500.
- Belt and braces: Telegram's Yes updates only `WHERE signup_cancelled_at IS NULL`. On a
  marked row it gets no row back and answers GONE (`chat_connect.py: confirm_connect`).

**Sign out instead.** `ConnectLeave`'s Sign out calls `session.ts: signOut`. The sign-up
stays. Signing in again with the email returns to Connect Telegram, until the 7-day purge.

**A second tab.** `ConnectTelegram.vue: checkConnected` asks `/api/me` every
`CHECK_EVERY_MS` (3000 ms) once the link was opened. If it says signed out (cancelled or
signed out elsewhere, bug 116), it stops its timers and emits `left`.

**Refusals.** Cancelling an approved, declined or chat-connected account: Ava answers 409
`NOT_A_SIGNUP`, the web forwards it (`web/state.py: forwarded`), the session stays, and
the page shows `email.connect.leave.cancelFailed`. An older pending account with no email
(from before Telegram sign-in) is never cancellable: `_lock_unconnected_signup` needs an
email.

**The connect page's other options** (`web/src/components/signin/ConnectElsewhere.vue`,
bug 113). All shown only while the link works, folded behind "No Telegram on this
device?" (closed at first, so the way out fits on screen, bug 115):
- **QR code** (`ui/QrCode.vue`): the same `t.me/<bot>?start=connect_<token>` link, drawn
  in the browser by the `qrcode` package as an SVG `data:` image. Never an online QR
  service, since the link carries a sign-in token. Drawn only once the panel is opened,
  and not at all on a phone screen (`lib/screen.ts: isPhoneScreen`, under 768px).
- **Copy link**: copies the same link, to open on a phone.
- **Open in Telegram Web**: `https://web.telegram.org/a/#?tgaddr=<encoded
  tg://resolve?domain=<bot>&start=connect_<token>>`. Telegram Web "A" passes the start
  payload through to its Start button. For a laptop with no Telegram app.
- **`/start connect_<token>` by hand**: shown with a copy button. The bot's
  `src/bot/handlers.py: on_start` reads typed text exactly like the link: it strips
  `CONNECT_PREFIX` (`"connect_"`) and calls `src/bot/connect_chat.py: ask_to_connect`,
  which claims the token and asks "Connect this Telegram to s***@example.com?".

## Safety rules

| Rule | Where (file: function) |
| --- | --- |
| Only a pending account with an email and no Telegram or WhatsApp can be cancelled | `src/ava/signin/signup_cancel.py: _lock_unconnected_signup`, `is_chatless_pending` |
| Lock codes before the user row, the same order as both Yes paths, so no deadlock | `signup_cancel.py: _lock_unconnected_signup` |
| Decide only after the locks, so a Yes that commits first wins | `signup_cancel.py: _lock_unconnected_signup` (`with_for_update(of=users)`) |
| A refused cancel changes nothing (codes only locked, not deleted) | `signup_cancel.py: cancel_signup` returns early |
| Old links can't let the shell in: both connect codes are deleted | `signup_cancel.py: cancel_signup` |
| Telegram's Yes never links a cancelled row | `src/ava/signin/chat_connect.py: confirm_connect` |
| Cancel needs a signed-in session and the CSRF token | `src/web/routes/agreement.py: cancel_signup` (`Change`), `src/web/sessions.py: checked_change` |
| Every browser of the sign-up is signed out | `signup_cancel.py: cancel_signup` → `web_sessions.py: end_sessions` |
| Handover only after the code is spent, in one transaction | `src/ava/api/account_email.py: add_email`, `_take_address` |
| A connected, approved or declined account keeps its address (409) | `account_email.py: _take_address` → `email_accounts.py: set_email` |
| Ava's login can't delete people; the purge (owner login) does | `src/ava/deletion/unconnected.py: forget_unconnected_accounts` |
| Older chatless pending accounts with no email are never purged | `unconnected.py: forget_unconnected_accounts` (`is_stale` needs an email; only a cancel sets the mark) |
| The QR code is drawn locally, never by an online service | `web/src/components/ui/QrCode.vue` |

## Where to change things

- To change who may cancel: edit `src/ava/signin/signup_cancel.py: is_chatless_pending`
  and `_lock_unconnected_signup`. The purge shares `is_chatless_pending`, so check
  `src/ava/deletion/unconnected.py` too.
- To change what a cancel removes: edit `signup_cancel.py: cancel_signup`. Keep any new
  lock in the same order (codes, then user).
- To change the handover: edit `src/ava/api/account_email.py: _take_address`.
- To change the 7-day wait for unconnected sign-ups: edit `UNCONNECTED_LIFETIME` in
  `src/ava/deletion/unconnected.py`, and `UNCONNECTED_DAYS` in `web/src/lib/emailSignin.ts`
  (the page's copy of the number).
- To change the buttons or their words: `web/src/components/signin/ConnectLeave.vue`, and
  `email.connect.leave` in `web/src/i18n/{id,en,ja}/email.ts`.
- To change the other-device options: `web/src/components/signin/ConnectElsewhere.vue`
  (Telegram Web's address is the constant `TELEGRAM_WEB`), words in
  `email.connect.elsewhere`.
- To change the cancel's web route or what this browser does after: `src/web/routes/agreement.py:
  cancel_signup`, `web/src/lib/session.ts: cancelSignUp`.

## Glossary

- **Unconnected web sign-up**: an account opened on the web by email that hasn't linked a
  Telegram or WhatsApp yet. It stays `pending` and can't use Yosan. Checked by
  `signup_cancel.py: is_chatless_pending` plus an email.
- **Cancel sign-up**: Connect Telegram's button that ends such a sign-up now. The email,
  connect codes and sessions go at once; the account row goes at the next purge.
  `signup_cancel.py: cancel_signup`.
- **`signup_cancelled_at`**: the mark a cancel leaves on `users`, so the purge knows to
  delete the row. None for every other account. Migration `0064_signup_cancelled.py`.
- **Email handover**: adding an address that an unconnected sign-up holds, to another
  account, after its code proves the inbox. The sign-up is cancelled and the address moves.
  `account_email.py: _take_address`.
- **Row lock (`SELECT … FOR UPDATE`)**: Postgres holds a row so no other transaction can
  change it until this one ends. Others wanting it wait in line.
- **Deadlock**: two transactions each hold a lock the other needs, so neither can go on.
  Postgres notices and kills one. Taking locks in the same order everywhere prevents it.
- **Connect code**: the one-time Telegram link token (`chat_connect_codes`, 5 minutes) or
  WhatsApp code (`whatsapp_connect_codes`) that lets a chat claim an account.
- **`/start connect_<token>`**: what Telegram sends the bot when the link opens it. Typed
  by hand, the bot treats it the same. `bot/handlers.py: on_start`.
- **Telegram Web A**: Telegram's browser version at `web.telegram.org/a/`, which accepts a
  `tg://` address after `#?tgaddr=`.
