# An announcement, from the admin to everyone (D142)

The admin writes on the Pengumuman page; Yosan keeps it, the bell shows it, and the chats
carry the big ones.

```mermaid
flowchart LR
  A[Pengumuman page] --> B[Yosan keeps it]
  B --> C[The bell]
  B --> D[Telegram and WhatsApp]
```

1. **Write.** The admin writes a draft on `web/src/pages/AnnouncementsPage.vue`. The web
   passes it on (`src/web/routes/announcements.py: new_announcement`), and Yosan keeps it
   as a draft that reaches nobody (`src/ava/bell/drafts.py: create_draft`).
2. **Preview.** The page asks where it would go
   (`src/ava/bell/publishing.py: preview_of`): how many on each chat, and which text each
   reader's language gets (`src/ava/bell/vocabulary.py: shown_language`).
3. **Publish.** Terbitkan sends the draft's `updated_at` as the preview showed it.
   `src/ava/bell/publishing.py: publish` refuses a draft changed since, then, in one
   transaction, marks it published and, for big and maintenance, queues one chat delivery
   per owed person (`src/ava/bell/owed.py`). People frozen for not paying are left out, of
   the preview's counts too (`frozen_for_not_paying`, D160); their bell still lists it. If
   anything fails, nothing is kept.
4. **The bell.** Everyone's next `/api/bell` lists it
   (`src/ava/bell/reading.py: bell_of`), from when they joined, plus any maintenance still
   running; `web/src/components/bell/BellAnnouncement.vue` draws it.
5. **Telegram.** Every minute `src/bot/announcements.py: send_announcements` takes the
   waiting ones (`src/ava/bell/deliveries.py: telegram_due`) and sends one a second. Each
   person is claimed first (`src/ava/bell/telegram_claims.py: claim`), so Yosan failing
   after a send can't make it go twice. A chat gone for good is marked gone; Telegram
   saying to slow down, or refusing the bot itself, gives the message back and ends the
   round; a network failure mid-send keeps the claim and ends it too
   (`src/bot/delivery.py: deliver` sorts the answer). Someone frozen or deleting
   since, or a taken-down one, can't be claimed. Someone frozen for not paying gets it once
   they have paid, if it is still up.
6. **WhatsApp.** Yosan never writes first there, so the person's next message brings it
   (`src/whatsapp/due_notices.py: _announcements`), and the reply's receipt marks it told.
7. **Take down.** Turunkan (`src/ava/bell/publishing.py: take_down`) takes it out of the
   bell; chat messages not yet sent are dropped, and sent ones can't be taken back.
