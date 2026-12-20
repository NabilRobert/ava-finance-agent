# The flow of the first setup: four buttons after accepting (D43, D78)

Part of the [guide](../guide.md); its [glossary](../guide.md#glossary) explains the words.

```mermaid
flowchart LR
    approve["web: newcomer accepts<br/>routes_agreement.py: accept"] --> start["src/web/messengers.py: telegram_setup_starter<br/>first question on Telegram"]
    start --> steps["src/bot/setup.py: on_setup<br/>language → currency → time → zone"]
    steps --> save["PUT /v1/people/{id}/setup<br/>src/ava/people/setup.py: finish_setup"]
    visit["web: next visit<br/>App.vue → SetupScreen.vue"] --> save
```

1. **Accepting starts it.** Sign-up is open (D78), so a newcomer is let in the moment
   they accept. On the web (`src/web/routes_agreement.py: accept`) the first question
   goes to Telegram at once (`src/web/messengers.py: telegram_setup_starter`); on
   Telegram the welcome comes first and the setup is offered beside the next reply.
2. **Four steps, all buttons** (`src/bot/setup.py`): the language, the currency spent
   in, the summary's time (a few common times, or none) and the time zone (WIB, WITA,
   WIT, JST). Each tap edits the same message to the next question; the answers so far
   ride in the buttons' data, so the bot keeps nothing between taps. "Later" keeps what
   was answered. The last tap sends everything to `PUT /v1/people/{id}/setup`
   (`src/ava/api/setup.py` → `setup.py: finish_setup`), which also sets
   `users.setup_done_at`.
3. **Offered again until answered.** The person lookup says `needs_setup`
   (`setup.py: setup_state`): the bot offers the first question once per run beside the
   reply to a message (`src/bot/people.py: approved_user`), and the web shows
   `web/src/components/setup/SetupScreen.vue` before the pages (`App.vue`), with the
   same buttons and a time field, posting to `/api/setup`.
4. **A chosen language sticks.** It sets `users.language_chosen`, so Telegram's code
   no longer overwrites it (`src/ava/people/approvals.py: register_telegram_user`). The bot
   learns it from every lookup (`src/bot/language.py: remember_chosen`) and answers in it;
   a browser without its own language uses it (`web/src/lib/session.ts: loadMe`).
