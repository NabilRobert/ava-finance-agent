# A Yosan username, from the web screen to the chats (D144)

Everyone on agreement v11 chooses a Yosan username, such as `citra2`. The admin then knows
who someone is without reading their Telegram name. The web asks before the app opens; the
chats ask and never stop recording.

```mermaid
flowchart LR
  A[Web screen or chat word] --> B[Yosan checks and saves]
  B --> C[users.yosan_username]
  C --> D[The admin's line]
```

1. **The web asks.** After the agreement, `web/src/App.vue` shows
   `web/src/components/setup/UsernameScreen.vue` while `/api/me` says `needs_username`. Its
   box (`web/src/components/ui/UsernameField.vue`) checks as they type, after a short pause
   (`web/src/lib/useUsernameCheck.ts`), through `src/web/routes/usernames.py: check_username`,
   which allows 30 tries a minute, checks and saves together. Over that, the box says "too
   many tries" and keeps the name. If the screen can't load, it lets them in.
2. **Yosan saves.** `POST /v1/people/{id}/username` (`src/ava/api/usernames.py`) calls
   `src/ava/people/username_service.py: save_username`. In one transaction it locks the
   person's row, reads the name as typed (`src/ava/people/usernames.py: typed_username`),
   checks the format and the refused words (`is_refused`, which also reads 0, 1, 3, 4 and 5
   as the letters they pass for, so `y0san` is refused), counts the changes of the last
   30 days, and saves. Two saves of one name at once: the second hears "taken", with a free
   name (`suggested_username`).
3. **Telegram asks.** Every 10 minutes `src/bot/username_notices.py: send_username_notices`
   takes who is owed the question (`src/ava/people/username_notices.py: due_on_telegram`)
   and sends it, a second apart, with a "Use citra2" button. Sent, or the chat gone for
   good, marks them asked (`mark_asked`).
4. **WhatsApp asks.** Yosan never writes first there, so the next reply carries it, under the
   answer (`src/whatsapp/due_notices.py: _username_question`); the reply's receipt marks it
   asked.
5. **The word.** `username citra` (also `/username citra` on Telegram) is read by
   `src/ava/parsing/username_words.py: read_username_word`, before any open question, which
   stays open. `src/bot/username_chat.py: username_reply` saves it and puts Yosan's answer
   into words; the word alone says theirs. Telegram's button saves only while they have none
   (`button_reply`). A name still longer than 20 characters once trimmed, or one with more
   words after it, hears the length rule without being sent to save (`_too_long`).
6. **The admin sees it.** `src/ava/people/shown_names.py: shown_name_line` writes
   "Yosan: citra2 · Telegram: Citra @citra · #a1b2c3" for Pembayaran, the proof message and
   the bell (`web/src/lib/shownNames.ts` on the web). The username shows only once v11 is
   accepted.

## Changing it, and paying for Pribadi

- **Akun.** The first row (`web/src/components/account/UsernameRow.vue`) shows the name and
  how many changes are left in the 30 days, or the day the next one opens, and opens the
  same box to change it.
- **Paket.** A Pribadi sign-up needs a username, after the email
  (`src/ava/payments/requests.py: sign_up` refuses with `needs_username`). The page shows
  `web/src/components/plan/PlanNeedsUsername.vue`, filled with a free name, and goes on to
  the sign-up once it's saved. The chats say how to set one (`src/bot/plan_chat.py`).
- In all three places, a save that didn't set the name stays in the box until it changes
  (`useUsernameCheck: showRefusal`).

## Who is asked in the chats

Someone let in, not frozen, not leaving, done with the first setup, on v11, with no username.
Once, then a reminder each week (`ASK_AGAIN_AFTER`). Telegram if they have it, else WhatsApp,
never both. Setting one anywhere stops it. The reply to "setuju" never carries it.

## Where to change things

- **The rule** (length, characters, refused words): `src/ava/people/usernames.py`, and the
  web's `web/src/lib/usernames.ts` for the box's limits.
- **How often it can change:** `CHANGES_ALLOWED` and `CHANGE_WINDOW` in
  `src/ava/people/username_service.py`.
- **The chats' words:** `src/bot/username_lines.py`, for both chats. The web's are in
  `web/src/i18n/*/username.ts`.
- **How often the chats ask again:** `ASK_AGAIN_AFTER` in
  `src/ava/people/username_notices.py`.
