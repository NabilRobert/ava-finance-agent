# Agreement v9 (D121)

[Back to the guide](../guide.md)

v9 corrects v8: what deletion does to backups, how long drafts stay, which id stays after a
deletion, and what assets keep. Everything about who accepts what is as in
[agreement v8](agreement-v8.md): only newcomers accept, and people on 5 to 8 aren't asked.

## What changed, and why

v1 to v8 said that after a deletion "your encryption key is destroyed, so copies in backups
can't be read". That was never true while those backups lived:

- the nightly backup (`ops/backup/backup_ava.sh`) dumps the whole database, `owner_keys`
  included, so it keeps each owner's wrapped data key;
- `ledger_entries` keeps names and amounts in plain columns, not under the owner's key.

So a backup made before the deletion still holds a readable copy until it is removed on its
seventh day ([backups](../backups.md)). v9 says what is true, in all three languages
(Indonesian binding, `src/ava/agreement/texts/v9.*.md`):

> After that, your entries, photos, files and records are deleted from Yosan. Encrypted
> backups made before then may still hold a copy for up to 7 days, and only the operator
> can open them. If Yosan ever has to restore a backup, your data is deleted again.

Each part is something the code does: backups are encrypted with `age` to a key only the
operator holds; both the server and the Mac remove nights older than six days; and
`ava deletions-reapply` deletes a restored person again (`src/ava/deletion/restore_list.py`).

Three more lines now say what the code does:

- **Drafts:** entry drafts you don't save or drop go after 7 days
  (`src/ava/deletion/retention.py: DRAFT_RETENTION`); asset drafts stay until saved or
  dropped, since nothing purged `holding_drafts` in v9. From
  [v10](agreement-v10.md) they go after 7 days too (D126, D127).
- **The id after a deletion:** the metadata `deletions` row and the deletion list keep the
  account's random id and the time, no name or content. That is how a restore, and the
  pipeline's warehouse and lake, delete the person again
  (`src/ava/deletion/restore_list.py`, `src/pipeline/ingest/run.py`).
- **Assets:** what `holdings` keeps when assets are on (`src/ava/content/asset_tables.py`):
  name, kind (own kinds too), amounts and history, the note, and the purchase price, date
  and yearly growth if filled in.

Nothing new is kept or sent, so v9 has `needs_acceptance=False`: `CURRENT_VERSION` is 9 and
`REQUIRED_VERSION` stays 5.

## The flow: Sari, on v8, hears of it once

Sari (made up) accepted v8 on Telegram.

1. After the deploy, the operator runs `ava-bot tell-terms --dry-run` on the server.
   `src/bot/tell_terms.py: owed_counts` asks Ava's `GET /v1/terms-notice/counts`, and prints
   "agreement v9, owed the notice:" with a count per chat and language.
2. `src/ava/agreement/chat_notice.py: _is_owed` counts Sari: she accepted 5 or later, she
   hasn't accepted 9, and her `terms_told_version` is below 9. Someone already told v8 is
   owed v9's notice too.
3. The real run (`ava-bot tell-terms`, without `--dry-run`) sends her
   `src/ava/notices/texts/terms_changed/v9.<language>.md`. v8's notice was never sent, so
   v9's repeats its four points and adds a fifth, about backups. It lists the main
   changes, not every line.
4. On the web, What's new opens once with "Terms, version 9" (`web/src/lib/whatsNew.ts`,
   release `2026-12-27`). Nothing asks her to accept.

```mermaid
flowchart LR
    A[Deploy v9] --> B[Dry run counts who is owed]
    B --> C[Real run tells each person once]
    A --> D[What's new on the web]
```

A newcomer on Telegram, WhatsApp or the web is shown version 9 and accepts it, as in v8.

## The assets notice, version 2

The assets notice v1 said the operator never sees an asset's name or value, but an Ask
question about assets and its answer show on the admin page (bug 142). v2
(`src/ava/notices/texts/assets/v2.*.md`, `NOTICE_VERSION` in `src/ava/notices/assets.py`)
says so, and names the note. Telegram's /aset and the web's Assets page both show v2, since
both read `GET /v1/assets/notice`. Someone already on under v1 stays on: the switch reads
their newest choice (`src/ava/holdings/worth_store.py: is_switched_on`), not its version.
What's new tells them.

## The same claim elsewhere

The code's comments said the same thing (`src/ava/crypto.py`, `src/ava/deletion/owners.py`,
`rows.py`, `src/ava/content/tables.py`, `chat_tables.py`, `src/ava/sheet/sealing.py`), and so
did Ask's help page `src/ava/ask/help/personal.md`. They now say that a deleted key makes
the data unreadable in Yosan, and that a backup keeps its copy until it expires. At the
time, deploying meant rebuilding the help index (`ava index-help`) so Ask quoted the new
help text; since D124 the help tool reads the page whole, so the new text is used at once.

## Where to change things

- **The sentence:** a new version's texts and a line in `VERSIONS`
  (`src/ava/agreement/__init__.py`); never edit v9's files once published.
- **The chat notice:** `src/ava/notices/texts/terms_changed/v<version>.<language>.md`.
- **The web's summary:** `SUMMARY_VERSION` in
  `web/src/components/agreement/AgreementScreen.vue`; v8's summary is still true of v9.

## Glossary

| Term | Meaning |
|---|---|
| Correction | A version that changes wording but no data or recipient, so nobody already in is asked again (D49) |
| Crypto-shredding | Deleting an owner's data key, so their files left in Yosan can't be read. A backup keeps its own copy of the key until it expires |
| Changed-terms notice | The one chat message that tells people already in what changed (D106) |
