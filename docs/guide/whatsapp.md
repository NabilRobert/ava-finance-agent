# The flow on WhatsApp: from "HUBUNGKAN 482913" to a saved entry (D69-D72)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

WhatsApp is a third way in, beside Telegram and the web. WAHA, a container that holds
Yosan's linked WhatsApp number, posts every message to the WhatsApp service
(`src/whatsapp/`), which answers through Ava's API like the bot does. Yosan only ever
replies: nothing is sent unless a person wrote first (W1).

```mermaid
flowchart LR
    phone["A person's WhatsApp"] --> waha["WAHA (GOWS)<br/>ops/deploy/compose.prod.yaml"]
    waha -- "signed POST /webhook" --> door["src/whatsapp/webhook.py: receive<br/>size, signature, age, seen"]
    door --> handle["src/whatsapp/conversation.py: handle"]
    handle --> ava["Ava's API<br/>src/ava/api/whatsapp.py, /v1/entries/drafts, /v1/questions"]
    handle --> door
    door -- "send_text, after an inbound message only" --> waha
    waha -- "session.status FAILED" --> watch["src/whatsapp/ban_watch.py<br/>alert the admin"]
```

1. **Connecting** (W3). On the web's Account page (`web/src/components/account/WhatsAppRow.vue`)
   or under Telegram's `/web` (`src/bot/whatsapp_connect.py`), "Connect WhatsApp" asks Ava
   for a code (`POST /v1/people/{id}/whatsapp/codes`, `src/ava/whatsapp/connect.py:
   create_connect_code`): 6 digits, 5 minutes, one use, kept as a keyed hash (HMAC-SHA256, bug 129). The answer
   carries a wa.me link that opens Yosan's chat with "HUBUNGKAN 482913" typed in; on a
   computer the row also draws it as a QR code for the phone to scan
   (`web/src/components/ui/QrCode.vue`, the `qrcode` library, loaded only then).
   The card (`web/src/components/signin/WhatsAppCodeCard.vue`) leads with Open WhatsApp,
   then three steps (open, send, reply YA), then the by-hand message (D111).
   **Finding the chat** (D111). Every wa.me link comes from `connect.py: chat_link(number,
   text)`. Ava returns the plain link as `chat_link` in `GET /v1/people/{id}/whatsapp` and in
   `GET /v1/whatsapp/chat`, which is about no one; the web passes that on publicly as
   `GET /api/whatsapp/chat` (`src/web/routes/whatsapp.py: read_chat`, cached 5 minutes).
   `web/src/lib/whatsapp.ts: useWhatsAppLinks` reads it and adds the page's greeting
   (`withTypedText`) for `components/signin/ChatOnWhatsApp.vue`, on the sign-in page's
   first screen (above Telegram, as most people new to Yosan come from WhatsApp; how to
   start folds open under the button, `whatsapp.chat.steps`) and the public About. Account's row shows Open chat once connected; the
   bot's /help and /web carry the link (`whatsapp_connect.py: whatsapp_too`). To change the
   greeting, edit `whatsapp.chat.greeting` in `web/src/i18n/{id,en,ja}/whatsapp.ts`.
   **Disconnecting and changing number** (D118). Account's row disconnects it
   (`src/ava/whatsapp/confirm.py: disconnect`), unless the person has no Telegram: then Ava
   answers 409 and the row offers Change number. A new code goes from the new phone, whose
   "YA" only holds the move (`confirm_connect` returns `MoveHeld`, the chat hears
   `move_held`); the WhatsApp connected now sends the same code, and `move.py: finish_move`
   lets the new number take over (bug 138). The row says so while `is_move_waiting`.
   Someone with Telegram is told there at once of every WhatsApp connected or replaced
   (`connecting.py: _connected` → `owner_notice.py: TelegramOwnerNotice`, bug 138d); its
   "Not me" (`bot/signin.py: on_not_me_whatsapp`) disconnects that WhatsApp
   (`ava/whatsapp/owner_telegram.py: disconnect_after_not_me`) and ends every session.
   An account with a WhatsApp gets no Connect Telegram token either
   (`ava/signin/chat_connect.py: create_connect_token`, bug 138c), since a Telegram would
   end the old number's say-so.
2. **The code arrives.** WAHA posts the message. `webhook.py: receive` refuses anything over
   256 KB (413), unsigned (401) or wrongly signed (403) before reading it, drops events older
   than a day, and answers a redelivered message id once: `_reply_to` marks it seen before
   any await and forgets it if handling fails, so WAHA's retry after a 500 is answered.
   One person's messages are handled and replied to one at a time
   (`ChatState.one_at_a_time`, a lock that lives only while a message holds or waits for
   it). `waha.py: _read_message` reads only text and photos (stickers, contact cards and
   locations are dropped), and `identify` gives the chat's LID and, when WAHA knows it, the
   phone number.
3. **Claim, then "ya".** `conversation.py: handle` reads typed words first (`words.py:
   read_word`). "HUBUNGKAN <code>" goes to `connecting.py: claim`; the word with any digits counts, so a
   code a digit short or over is told a code's length and never drafted (bug 132), from
   anyone. A 6-digit code goes on to `POST /v1/whatsapp/claims`:
   the first chat to send a live code holds it, and Yosan asks back with the account masked
   ("@r***a", or "r***@gmail.com" for an account with no Telegram username), and with
   WhatsApp's clauses under it (D90). The claim keeps which version of the clauses it
   showed, not the phone. A chat may send 5 wrong codes an hour (`limits.py: ChatLimits`).
   "ya" → `POST /v1/whatsapp/confirmations` (`src/ava/whatsapp/confirm.py: confirm_connect`) writes
   `whatsapp_accounts`, keyed on the LID, with the phone, and records the clauses accepted
   in `feature_choices` (`src/ava/whatsapp/terms.py`). A phone already on another account is refused under either of its ids, its
   LID or its number (`ava/whatsapp/connect.py: is_on_another_account`, bugs 59 and 59b).
4. **Who is writing.** Every other message asks `POST /v1/whatsapp/people`
   (`src/ava/whatsapp/connect.py: find_chat_owner`). A row keyed on the number
   (`<digits>@c.us`, from before chats needed a LID) is found only by that id: a message
   from a LID never takes it over (bug 125). The service's start re-keys such rows onto the
   LID WAHA names now; one whose number is another account's is left and flagged to the admin
   (`src/whatsapp/startup_rekey.py` → `src/ava/whatsapp/rekey.py`; counts in the log, Yosan
   ids for a flagged row);
   a "setuju" from the LID takes its row over too (`number_rows.py: adopt_number_row`).
   A chat WAHA names no LID for can't sign up or connect: it hears "wait, then send
   again" at most once in 10 minutes, and nothing is kept (D71, bug hunt 115). A pending person hears "still waiting", a declined one nothing,
   and someone owing a newer agreement is shown it in the chat to accept with "setuju".
   Someone whose deletion is pending hears how to undo it (`urungkan`).
   **Signing up in the chat** (D89, D110). A chat no account owns reaches
   `conversation.py: _not_connected`: a blocked chat and one past the strangers' share hear
   nothing. Otherwise `signing_up.py: guide_newcomer` answers in one message: what Yosan
   is, "not saved" when the message looked like an entry (`newcomer_guide.py:
   looks_like_an_entry`), what it costs once plans have a start day (`bot/offer_lines.py`,
   D160), the two ways in, then the summary. Within 10 minutes, while that
   summary still waits in the same language (`is_reminder_due`), the next replies are a
   short reminder instead. Words: `newcomer_lines.py`. The guide's language
   (`newcomer_guide.py: stranger_language`) is that of a word they typed, else of the web's
   "Chat on WhatsApp" greeting ("Hi Yosan", "こんにちは Yosan": `WEB_GREETINGS`, the web's
   `whatsapp.chat.greeting`, kept the same by `tests/repo/test_whatsapp_greetings_match_web.py`;
   bug 169), else of the summary shown, else Indonesian. The account and its first setup
   take the language of the summary "setuju" accepts. "setuju" (or "ya") opens an account,
   or a connect code links one. "setuju"
   sends the version it showed to `POST /v1/whatsapp/sign-ups`
   (`src/ava/whatsapp/signup.py: sign_up_chat`). One transaction makes the person (approved
   at once), their WhatsApp and their acceptance. A phone already on an account is sent to
   connect instead, and a code Ava still holds for the chat wins over signing up. The admin
   hears of the newcomer in Telegram with Block (`admin_notice.py`). "hapus data", "ya",
   "urungkan" and "ringkasan mati/nyala" do in the chat what /delete, /undo and the
   summary switch do (`commands.py`).
   **The web** (D118). "web" asks Ava for the same one-time link and code as Telegram's
   `/web` (`web_link.py: signin_link` → `POST /v1/people/{id}/signin-links`) and sends
   two messages: the link, then the code alone, so holding the second copies just the code.
   Spending the link queues the sign-in notice (`src/ava/api/signin.py: redeem_signin_link`).
   **The first setup** (D110). After "setuju" opens the account, `first_setup.start_setup`
   adds the language question to the "accepted" message and keeps a `SetupQuestion` in
   `ChatState.setting_up`. `handle` passes the next messages to `first_setup.reply_in_setup`
   (after the report check, before drafts): a number answers and is saved at once
   (`bot/setup.py: answers`, `AvaClient.save_setup`), then the currency question, then the
   time zone (Ava's `TIME_ZONE_CODES`, the currency's zone pre-picked by `CURRENCY_ZONES`
   and saved with the currency), then the welcome (`sign_up_lines.welcome`). A choice is its
   number, its list line or its label; a zone also answers to its offset ("GMT+7", "+7"; one no choice has is asked again) or its
   city in Latin letters (`zone_names.py`, built from Ava's `TIME_ZONES`). "nanti" or "batal" keeps the defaults (bug 133); an expense closes the
   setup and is recorded as usual; anything else gets the list again. Words:
   `setup_lines.py`; to add a step, extend `options_of`, `question_text` and `STEP_COUNT`.
   **Settings later** (D113). "pengaturan" (or "settings", "設定", "/settings") asks the
   same three questions again, each with its value now (`settings_change.py:
   start_settings`, from the person's `home_currency` and `time_zone` in Ava's answer).
   It keeps a `SetupQuestion` whose `current` holds those values, so
   `first_setup.reply_in_setup` leaves it to `settings_change.reply_in_settings`.
   "lewati" keeps a value, "batal" leaves; nothing is saved until the last answer, and then
   every answered value (not the kept ones, `SetupQuestion.kept`), through the same `AvaClient.save_setup`. An entry closes it with
   "nothing changed" above the entry's card (`close_for_entry`). Words: `settings_lines.py`.
   **A web sign-up's first chat** (D87, only with `WEB_SIGNUP_ON`). Someone who signed up
   on the web by email waits, pending, at Connect Telegram; "Connect WhatsApp" below it
   (`web/src/components/signin/ConnectWhatsAppOption.vue`) gets them a code though they
   aren't let in yet (`src/ava/whatsapp/first_chat.py: is_waiting_for_first_chat`). Their
   "ya" connects the chat and approves the account (`src/ava/whatsapp/confirm.py:
   confirm_connect`, `is_newcomer` in the answer), and the admin hears of them with Block.
   Their "web" and help point to the web's email sign-in instead. While the switch is on, a
   wrong or run-out code's reply also points to the Connect page for a new code.
5. **Yesterday's summary** (W6). A WhatsApp-only person's first message of the day brings
   yesterday's summary (`GET /v1/people/{id}/whatsapp/summary`, `first_message_summary`),
   marked sent as it's handed over. Someone with Telegram keeps Telegram's timed summary,
   and WhatsApp never repeats it. Someone who joined today gets none, and nobody gets one
   while answering the first setup, its last answer included (`reply.py:
   with_what_is_owed`, bug 155): it comes with the next message. The admin's fixes to a
   WhatsApp-only person's entries come with the next reply too
   (`GET /v1/people/{id}/whatsapp/notices`, `src/ava/api/whatsapp_notices.py`).
   So do the other notices Telegram people get at once, put in order by
   `src/whatsapp/due_notices.py: owed_notices`, set above the answer by `reply.py:
   with_what_is_owed`: a pause or its end (D117), replies to
   reports (D98), a password change (D92), a web sign-in (D117) and changed terms (D106).
   Reading them marks nothing: once every message of the reply was sent, the webhook calls
   `due_notices.py: mark_told`, which opens their "bukan saya" and sends Ava the receipt
   (`POST .../notices/told`). A reply that can't be sent leaves them for the next one (bug
   139). The message is answered first and the notices are shown above the
   answer; a notice the answer already says (the paused line) is left out. **"bukan saya"**
   answers the email, password and sign-in notices for a day (`not_me.py: answer_not_me`,
   `not_me_questions.py: NotMeQuestions`): it signs every browser out, removes the
   password too when a password notice is open, and the email with its password when an
   email notice is (bug 138b). With several open it does the strongest and says what it did.
   With none open (a restart or a day forgets the question) it signs nobody out and says
   no notice is waiting, then how to act on the web: "Sign out on every device", and
   "Remove" beside an email they don't know (`not_me.py: nothing_waiting`, bug 143). It
   never says nothing happened, since the notice may well have been sent. It closes only once Ava has acted, so
   WAHA's retry after a failure still works.
6. **The message itself.** A message over Ava's 4,096 characters is told it's too long
   (`conversation.py: _too_long`). Otherwise a typed word (`ya`, `ubah`, `batal`, `web`,
   `bantuan`, in id, en or ja, from the one table in `words.py`, with Telegram's commands as
   spellings: `/web`, `/new`, `/delete`), a photo, a number picking an amount, an entry or
   a question. **Help** (`help_list.py: help_text`, words in `help_lines.py`) lists every
   word, grouped, with its slash form, for "bantuan", "/help", "/start", "?" and any other
   message starting with "/", which never reaches Ask (`words.py: _command`). To add a word: add it to `Word` and `WORDS`,
   place it in `HELP_GROUPS`, describe it in `help_lines.py` for each language, and add it
   to the profile text in `docs/deploy.md` if people should find it there. Help's last line
   is the support email, when one is set (`src/bot/support_lines.py: help_line`). **Holdings**
   ("tabungan bca 15jt", typed or as a photo's caption) and "aset" are read before entries:
   see [assets on WhatsApp](assets-whatsapp.md) (`plain_message.py: answer_plain`, D119).
   An entry goes to `POST /v1/entries/drafts` with the `whatsapp` channel and
   comes back as the same card Telegram shows (`src/bot/layout.py: draft_card`), turned into
   WhatsApp's marks by `formatting.py: as_whatsapp`, with the typed words under it instead
   of buttons. "ya" confirms it (`drafts.py: save`); the entry's `source` is `whatsapp`.
   "ya" means only the newest draft, so a new entry that takes the place of an unsaved one
   starts its card, or a bare amount's name question, with one line naming the older draft
   and saying to send it again (`replaced_draft.py: noted`, D116; with a receipt photo, to
   send the photo again). The web can save or turn down the same draft, so the line goes
   out only when Ava says neither happened (`GET /v1/chat/drafts/{draft_id}`, a read); if
   Ava doesn't answer within 2 seconds, the card goes without it. The same draft shown
   again (a picked amount, an edit, a retry) gets no line and asks Ava nothing.
   A replaced holding's draft is dropped in Ava as well (`replaced_draft.py: _drop_in_ava`,
   bug 148), since no "ya" or "batal" can reach it any more.
   "ubah" keeps the draft and asks what to change, in the card's order (D109,
   `draft_editing.py: answer_draft_word`): "1 mcdonalds" renames it, "35rb" changes the
   amount, "3 makan" or "3 2" the category, and "kopi latte 25rb makan" all three, split by
   the amount (`edit_reading.py: read_edit`; "jadi" or "change it to" in front is dropped,
   `words.py: without_edit_filler`). Typed choice numbers go through
   `choice_numbers.py: read_choice_number`, which takes at most 3 digits. Each edit is Telegram's
   `PATCH /v1/entries/drafts/{id}`, and the card comes back to confirm. "batal" during an
   edit leaves the draft as it was; a category that doesn't exist is offered, and "ya"
   makes it. The edit stays open until "ya" or "batal", and the card says so after each
   change ("kirim ya untuk simpan").
   **A command with one wrong letter** (D158): "lapot" gets "Maksudmu “lapor”? Balas “lapor”
   untuk melaporkan masalah atau mengusulkan ide." (`plain_message.py: _typo_question`),
   and the same for "bantuan" and "pengaturan". It is the last step before Ask, never runs
   the command, and isn't asked while a draft waits for "ya". "/lapot" gets the help list,
   as every "/..." does. The lines are `src/bot/typo_lines.py`, shared with Telegram.
7. **Photos.** A photo with a caption drafts its entry from the caption; the caption is
   never read as a word, so a receipt captioned "simpan" doesn't save the open draft
   (`conversation.py: handle`, bug 131), and a caption that is no entry asks for one
   (`drafts.py: photo_entry`), as Telegram's `on_photo` does. The photo stays in
   WAHA until "ya": then `waha.py: download_media` fetches it under Ava's file limit and
   `POST /v1/attachments` seals it, as on Telegram. A photo never reaches a model.
8. **Questions** go to Ask with the `whatsapp` channel (`answers.py: answer`), so they join
   the same thread the web and Telegram show. Ava's per-person limits hold as everywhere.
   Each question and draft carries the message's own Idempotency-Key
   (`gateway.py: IncomingMessage.request_key`, a hash of the message id per request kind),
   so Ava answers a retried message with its first answer and no model runs twice.
   "topik baru" or "/new" starts a new topic (`commands.py: start_new_topic`), as /new.
   While Ava writes, the chat shows WhatsApp's three moving dots (`typing_sign.py: typing_in`, D116): WAHA's
   `startTyping`, renewed every 10 seconds, then `stopTyping` once the answer is ready. Each
   call is tried once and given 2 seconds; a failure loses the sign, never the answer.
   **👍 or 👎** as the whole message right after an answer rates it, in any skin tone
   (`ratings.py: rate_last_answer`, D117), through the route Telegram's buttons use
   (`POST /v1/questions/{request_id}/feedback`). `recent_answers.py: RecentAnswers` keeps
   each chat's last answer for an hour; any other message forgets it, so a thumb never rates
   an older one. A thumb sent as a reply quoting a message rates nothing (`gateway.py:
   IncomingMessage.is_quoting`, bug 140): Yosan can't tell which answer was quoted. With
   nothing to rate, it gets the fixed reply for a message with no words. An answer shown with
   the ⚠️ warning is rated like any other (bug 150); one Ava no longer has for them gets
   `rating_gone`, "Jawaban ini sudah tidak bisa dinilai.", and is forgotten.
   **A complaint about Yosan** (D158) skips the plan reader (`plain_message.py:
   draft_or_question`) and gets Ask's line pointing to "lapor"
   ([how it's read](less-ai.md#complaints-point-to-a-report-d158)). A thumb after it rates
   nothing (`answers.py: Question.is_complaint`).
   **The day's first answer says so** (`rating_line.py: with_rating_line`, D128): "Jawabannya
   membantu? Kirim 👍 atau 👎" is its last paragraph. `is_worth_rating` leaves it out under
   small talk, a refusal, a complaint's line and an answer sent before. The day is the
   person's own, which Ava sends as `today` with every lookup of the chat's person.
9. **Replies.** `handle` returns a `Reply` (`reply.py`): its texts, and the notices among
   them, marked told once all the texts went. Only `webhook.py: _reply_to` sends them, each after
   room under WhatsApp's own pace: 1 a second in each chat (the bot's window,
   `src/bot/chat_window.py`), then 20 a minute for everyone together
   (`src/whatsapp/limits.py: ReplyPace`; Telegram's faster limits, D67, don't apply). A test
   (`tests/whatsapp/test_whatsapp_text.py`) checks no other file calls `send_text`.
10. **The ban watch** (W2). A `session.status` event of FAILED, STOPPED or SCAN_QR_CODE alerts the admin
    through `src/pipeline/alerts.py`, once per status every 4 hours. The service's heartbeat
    checks WAHA's session is WORKING, so a WAHA that dies without a word goes quiet and the
    watcher alerts on that. On start the service refuses to run beside a WAHA that answers
    without its API key (`app.py: require_locked_waha`). It waits up to 30 seconds for
    WAHA to listen first, since compose starts the two together.
