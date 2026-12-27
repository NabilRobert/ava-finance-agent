# Agreement v10 (D126)

[Back to the guide](../guide.md)

v10 changes two sentences of v9. Everything about who accepts what is as in
[agreement v8](agreement-v8.md) and [v9](agreement-v9.md): only newcomers accept, and people
on 5 to 9 aren't asked.

## What changed, and why

Both sentences sit in the "entries you save" item of the privacy part, in all three
languages (Indonesian binding, `src/ava/agreement/texts/v10.*.md`):

- **Drafts.** v9 said asset drafts stay until saved or dropped. From D127 the daily purge
  (`src/ava/deletion/retention.py: purge_expired`) deletes `holding_drafts` older than
  `DRAFT_RETENTION`, 7 days, like entry drafts. v10 says:
  > Entry and asset drafts you don't save or drop are deleted automatically after 7 days.
- **What a kept guess teaches.** When the model guessed a draft's category and the person
  saves it unchanged, Yosan keeps the entry's name with that category
  (`src/ava/entries/taught_words.py: learn_kept_guess`, called from
  `src/ava/entries/confirm.py`; D123). v9 only named "words you teach". v10 adds:
  > … and so is what Yosan learns from an entry's name when you save it with the category
  > Yosan guessed.

  It names what's learned from, not every save: a category from the word lists or the
  person's own categories teaches nothing, and neither does Lainnya. The rows belong to that
  person or business and go when the account is deleted (`src/ava/deletion/rows.py`).

**The date is provisional.** v10 and What's new say 4 January 2027 (`2027-01-04`), until
1.2's release day is fixed. On deploy day, check it's the day v10 goes live; if not, change
the three version lines and the release id in one commit. A test checks they agree.

Neither is a new kind of data or a new recipient, so v10 has `needs_acceptance=False`:
`CURRENT_VERSION` is 10 and `REQUIRED_VERSION` stays 5.

## Drafts made before the release

Migration 0076 moves every waiting asset draft's `created_at` to the moment it runs, so the
first purge after the deploy can't delete a draft that v9 promised to keep. Those drafts get
7 days from deploy day.

The notice can reach someone days later (at their next message, or their next web visit),
so it says this in the past tense and names no date: "Ones you already had on the day of
this update were given 7 more days from that day." It stays true on any day it's read.

## The flow: Sari, told v9, hears of v10 once

1. After the deploy, `ava-bot tell-terms --dry-run` prints "agreement v10, owed the
   notice:" with a count per chat and language.
2. `src/ava/agreement/chat_notice.py: _is_owed` counts Sari: her `terms_told_version` is 9,
   below 10. Someone never told v9 is owed v10 the same way.
3. The real run sends `src/ava/notices/texts/terms_changed/v10.<language>.md`: v9's six
   points, so someone who missed v9 still hears them, then v10's two.
4. On the web, What's new opens once with "Terms, version 10" (`web/src/lib/whatsNew.ts`).

```mermaid
flowchart LR
    A[Deploy v10 and 0076] --> B[Dry run counts who is owed]
    B --> C[Real run tells each person once]
    A --> D[What's new on the web]
```

The web's short summary (`web/src/i18n/<language>/agreement.ts`) mentions neither drafts
nor learning, so it reads the same for v10 (`SUMMARY_VERSION` in `AgreementScreen.vue`).

The real-data gate (`docs/real-data-gate.md`) stays signed on v9, the version live when it
was signed.
