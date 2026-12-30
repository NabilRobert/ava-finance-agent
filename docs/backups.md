# Backups, the deletion list and the restore drill

D38, rules 9 and 10, adapted from the tracker's `ops/backup/` (whatsapp-finance-tracker,
`main` at f9482b5), and D44: the backups stay in a folder on the server, and Arthur's Mac
pulls a copy each day. Arthur runs every step here; nothing names the server.

## What runs, and where

| Script | Where | When | What it does |
|---|---|---|---|
| `ops/backup/backup_ava.sh` | the server, cron | nightly, 02:15 | `pg_dump` and a tar of the files volume, each streamed through `age` into a work folder inside `BACKUP_DIR`; only when both succeed are they moved into `BACKUP_DIR/ava/`, followed by an `ava-complete-<stamp>` marker. Then it removes backups older than 6 days, and runs `ava purge` |
| `ops/backup/export_deletions.sh` | the server, cron | daily, 02:45 | `ava purge-deletions` (at most two a day, an alert each), then merges the deletion list into `BACKUP_DIR/ava-deletions/deleted-owners.txt` |
| `ops/backup/pull_backups.sh` | Arthur's Mac, launchd | daily, at noon | pulls `ava/` into `~/YosanBackups/ava/` with `rsync --ignore-existing`; saves the deletion list as a new dated copy when it has changed; removes the Mac's backups older than 6 days; fails if no complete backup is under 2 days old |
| `ops/backup/check_bucket.sh` | Arthur's Mac | before a restore, and in the drill | merges every dated copy of the deletion list into one |
| `ops/backup/restore_drill.sh` | Arthur's Mac | monthly, and after changing the backup | restores the newest complete backup (both halves of the same night) into a throwaway Postgres, re-applies the deletion list, and checks nobody on it is left |

The rules they keep:

- **Nothing readable touches the disk.** The dump and the tar stream straight into
  `age`; only the encrypted output waits on disk, and only until both halves have
  succeeded. A dump that fails halfway is never kept, since `age` would happily encrypt
  half a dump. Only the public key (`AGE_RECIPIENT`) is on the server; the private key
  stays with Arthur.
- **The server can't destroy the off-server copy.** The Mac pulls; the server holds no
  login to the Mac. The pull only adds: `--ignore-existing`, so a backup rewritten on
  the server never replaces the Mac's copy (names carry the time they were made), and
  never `--delete`. The pull's key is no use for anything else either: the server's
  `authorized_keys` lets it only read the backup folder (`rrsync -ro`).
- **A restore can't undo a deletion.** The deletion list sits on its own volume, never
  in a backup. Its copy in `BACKUP_DIR` only grows: the script merges before writing,
  and stops if it can't read the old copy. The Mac keeps every version it has seen, each
  as a dated file, and never removes them (a few bytes per owner), so a list shortened
  on the server can't hide a deletion.
- **Backups are gone within 7 days** (N8's budget: 3 days' grace + 1 for the lake + 7
  for backups fits in 14). Both sides remove a backup once it is more than 6 days old,
  so 7 nights are kept and each goes on its seventh day. The Mac goes by the time the
  server made the file, which `rsync -a` keeps. The server removes only after a complete
  backup, the Mac only after a good pull, so neither throws away good copies while
  something is broken; the heartbeats say when it is.

## Setting it up (once)

1. **The keys a restore needs, on Arthur's Mac.**

   ```bash
   age-keygen -o ~/.ava-backup-key.txt
   ```

   It prints the public key (`age1…`): that goes in `AGE_RECIPIENT` on the server. Put
   two things in the password manager:
   - the age private key (the file's contents). Without it no backup can be opened;
   - `AVA_MASTER_KEY`, from the server's `ops/deploy/.env`. It unlocks the owners' data
     keys, which seal every receipt file and Ask message. A restore without it brings
     back the database, but none of those can be read.
2. **The server.** Install `age`, and check `rrsync` is there (`which rrsync`; Ubuntu's
   `rsync` package has it since 22.04). Make the folder, and the settings file from
   `ops/backup/backup.env.example`:

   ```bash
   mkdir -p /home/ubuntu/backups/yosan && chmod 700 /home/ubuntu/backups/yosan
   cp ops/backup/backup.env.example ~/ava-backup.env && chmod 600 ~/ava-backup.env
   ```

   Set `BACKUP_DIR=/home/ubuntu/backups/yosan` and `AGE_RECIPIENT`; the `S3_*` keys stay
   empty. Both scripts run the `ava-app` image that a pull (or `up -d --build`) puts on the server, and stop if
   it's missing rather than let compose build it into the backup. Add both jobs to the crontab of the account that runs Docker, then run
   `backup_ava.sh` once by hand:

   ```text
   AVA_BACKUP_ENV=/path/to/ava-backup.env
   15 2 * * * /path/to/ava-pipeline/ops/backup/backup_ava.sh
   45 2 * * * /path/to/ava-pipeline/ops/backup/export_deletions.sh
   ```

3. **The pull key, on the Mac.** One key just for the pull, without a passphrase,
   since launchd has nobody to type one; the server limits what it can do instead:

   ```bash
   ssh-keygen -t ed25519 -N "" -C yosan-backup-pull -f ~/.ssh/yosan_backup_pull
   ```

   On the server, add its public half to `~/.ssh/authorized_keys` as one line:

   ```text
   command="rrsync -ro /home/ubuntu/backups/yosan",restrict ssh-ed25519 AAAA… yosan-backup-pull
   ```

   `rrsync -ro` roots it at that folder and allows only reads; `restrict` turns off
   shells, forwarding and terminals. The server's host key must already be in the Mac's
   `~/.ssh/known_hosts`, since the job can't accept a new one: `ssh` to the server once
   by hand if it isn't.
4. **The pull job, on the Mac.**

   ```bash
   cp ops/backup/pull.env.example ~/.yosan-pull.env && chmod 600 ~/.yosan-pull.env
   ```

   The pull needs GNU rsync (`brew install rsync`): the server's `rrsync` refuses
   the command macOS's own rsync (openrsync) sends. The job finds Homebrew's first
   on its `PATH`. Fill in `PULL_FROM` and `PULL_SSH_KEY`, then install the job and
   run it once:

   ```bash
   ops/backup/install_pull_job.sh ~/.yosan-pull.env
   launchctl kickstart -p "gui/$(id -u)/local.yosan.backup-pull"
   ```

   It logs to `~/Library/Logs/yosan-backup-pull.log`. launchd can't read scripts under
   `~/Desktop` without Full Disk Access, so the installer copies the two scripts it
   needs to `~/.yosan-pull`: run it again after changing them.
5. **The heartbeats (optional, free).** A healthchecks.io check for each of
   `BACKUP_HEALTHCHECK_URL`, `DELETIONS_HEALTHCHECK_URL` and `PULL_HEALTHCHECK_URL`,
   each with a one-day period. Without them a failed run shows only in cron's mail or
   the Mac's log.
6. **The first drill** (below), once the first pull has run.

## The restore drill

On Arthur's Mac, from the repo, with `age`, Docker and `uv`:

```bash
ops/backup/restore_drill.sh ~/YosanBackups ~/.ava-backup-key.txt
```

A path with a slash is a folder; a bare name is a bucket (below). The drill passes
when the newest complete backup decrypts and loads (after creating the server's roles,
which the row-level security policies name), the files unpack, and after
`ava deletions-reapply --yes` nobody on the merged list is left, and none of
the holdings deleted through a `holdings:` line (D57), nor a Google Sheet switched off
through a `sheet:` line: the second look exits 1 if anything is back. It removes its
container and the decrypted copies when it ends. It fails, and says why, if the folder
holds no copy of the deletion list, or the newest night with a marker is missing a half.

Tested on 2026-12-06 without the bucket, with migration 0021 in the dump: a backup
taken through `age`, one person deleted after it, the backup restored as the drill
does it into a throwaway Postgres. `ava deletions-reapply` without `--yes` showed that
person and deleted nobody; with `--yes` it deleted them; a second look found nobody
back, and the person who stayed was still there. On 2026-12-07 the first real pull
from the server and the drill on it passed. The first backup before it had failed the
drill: compose built the missing `jobs` image during the backup and its build log went
into the files archive, hence `require_app_image`. Earlier that day the drill ran in
folder mode as written above, on a real `age` backup of the local database and files
with two dated list copies, and passed; with the files half removed, it stopped and
said so. The scripts' folder mode and the pull are tested in
`tests/ops/test_backup_folder.py` and `tests/ops/test_backup_pull.py`; the SSH leg runs for the
first time in the first pull.

## Restoring for real

The commands run in `ops/deploy`.

1. **Pause what runs by itself.**
   - Comment out Yosan's three lines with `crontab -e` (`backup_ava.sh`,
     `export_deletions.sh` and `fetch-prices`), and on a new server don't add them yet. They
     run while Yosan is stopped too: the purge could delete people between steps 5 and 6, and
     a `run jobs` migrates first, also a database that is half loaded.
   - Turn the deletion for not paying off: empty `AVA_UNPAID_DELETION_ON` in
     `ops/deploy/.env`, on a new server too, and leave it off until step 8. The backup knows
     no payment made after it, but it does hold older warnings.
   - Stop Yosan, all but its database:

     ```bash
     docker compose -f compose.prod.yaml stop ava bot web whatsapp pipeline pipeline-code
     ```
2. Run `check_bucket.sh ~/YosanBackups merged-deletions.txt` on the Mac.
3. Pick a night with an `ava-complete-<stamp>` marker in `~/YosanBackups/ava/`, and
   decrypt that night's `ava-db-<stamp>…` and `ava-files-<stamp>…` with `age -d -i`.
4. On a new server, put the old `AVA_MASTER_KEY` from the password manager in
   `ops/deploy/.env` before starting anything: a new one can't open the restored data.
5. Load the dump, here `ava.dump`, into a database made anew. This deletes the one that is
   there, so be sure first that the dump is the right night's. On a new server the first line
   starts the database, which makes the logins with the passwords in `owner.env`:

   ```bash
   docker compose -f compose.prod.yaml up -d --wait db
   ```

   ```bash
   docker compose -f compose.prod.yaml exec -T db dropdb -U postgres --force ava
   ```

   ```bash
   docker compose -f compose.prod.yaml exec -T db createdb -U postgres -O ava_owner ava
   ```

   ```bash
   docker compose -f compose.prod.yaml exec -T db pg_restore -U postgres --exit-on-error -d ava < ava.dump
   ```

   The dump brings the tables' owner and each login's rights. Never use `--clean` over the old
   database instead (bug 296): with a backup from before a migration, newer tables still point
   at `users`, so its old rows stay and the next migration fails. Then unpack the files into
   the `ava-files` volume.
6. Put the deletion list in place: if the server's own list survived, merge it with
   `merged-deletions.txt` (`sort -u` of both) rather than overwrite it, then copy the
   result into the `ava-deletion-list` volume as `deleted-owners.txt`. Then look first:

   ```bash
   docker compose -f compose.prod.yaml run --rm jobs ava deletions-reapply
   ```

   It shows who on the list came back, and deletes nobody. It flags, by a short tag,
   anyone alive in the restored database with no deletion pending there. A genuine
   deletion asked for after that backup was taken looks like that; so does an id
   planted in the list by whoever took over the server. When the list is right, run
   it again with `--yes`, **also when nobody came back**: it starts everyone's wait before a
   deletion for not paying over (bug 293), and says so in its last line. Every older warning
   stops counting, so nobody goes without a new one and at least 7 more days. It also moves
   every deletion that waits to at least 3 days from now, people's holdings included, and says
   how many (bug 295): one that was undone after the backup is waiting again.

7. Start everything again, and put the three crontab lines back. Each owner deleted again
   counts as deleted today, so that day's `purge-deletions` may find its cap of two used and
   wait a day.
8. Check by hand what happened since the backup:
   - **within 3 days, the waiting deletions and the blocked people** ("Being deleted" and
     "Blocked" on the admin page): an Undo or an Unblock from after the backup is gone, so
     someone may be deleted or shut out who shouldn't be. Only the person can undo a deletion
     they asked for themselves, so ask them. Holdings deletions aren't on that page; those
     people are reminded the day before;
   - **the payments:** compare the bank's transfers with the payments on the admin page, and
     put right what is missing;
   - pauses and test users changed since then, which are gone too.

   Only then set `AVA_UNPAID_DELETION_ON=true` again and restart `ava`.

If step 6 is forgotten, the deletion job and Yosan's start notice the restore themselves and
start the wait over ([how](guide/unpaid-deletion.md#when-the-wait-starts-over)). That gives the
time to check the payments; it doesn't bring one back, and it moves no other deletion.

**A snapshot of the whole server or its disk** looks to Yosan like the same database, so it
can't notice that restore by itself: steps 6 and 8 are needed there every time.

The one gap: an owner deleted after the Mac's last pull and before the server was lost
isn't on any list the Mac holds. If the server's disk survives, its
`BACKUP_DIR/ava-deletions/` copy closes it; otherwise the gap is up to a day.

## Known limits

- **The off-server copy needs the Mac on at some point each day.** A Mac asleep at noon
  pulls when it wakes; one switched off skips that day. The server keeps 7 nights, so
  only a Mac off for over a week loses backups.
- **A copy on the server can be rewritten; the Mac's can't.** A taken-over server can
  replace a backup before the Mac has pulled it, and the Mac would then hold the
  replacement. Once pulled, a backup is never replaced. The drill shows whether the
  newest night opens and loads.
- **Removal waits while something is broken.** Neither side removes a backup while its
  job is failing, so a deleted owner's rows can outlive 7 days in old backups until it
  is fixed. The heartbeats alert, and N8's budget leaves 3 days of slack.
- **Both copies on one Mac.** Losing the server and the Mac together loses the backups.
  Time Machine, if it's on, covers `~/YosanBackups` too.
- **Row-level security stops a forgotten filter, not a taken-over Yosan.** Yosan's own
  login can still scope itself to any owner. What it can't do is delete a person, a
  business or a data key (migration 0019), and it never holds the owner's login or the
  database passwords: those are in `owner.env`, read only by the database, `migrate`
  and `jobs`.
- **The database and the files are taken a few seconds apart.** A receipt added in
  between is in one and not the other; the export and the viewer already treat a row
  without its file as missing.

## The bucket mode (not in use)

The scripts still back up to an S3 bucket when `BACKUP_DIR` is empty and the `S3_*`
keys are set: the first design (D38), unused since D44 because no bucket could be had
without a card. Its setup, if it's ever wanted:

1. A versioned bucket with public access blocked, and the lifecycle rule:
   `aws s3api put-bucket-lifecycle-configuration --bucket BUCKET_NAME --lifecycle-configuration file://ops/backup/s3-lifecycle.json`.
   It marks a backup expired after 4 days and removes the expired copy 3 days later.
2. For the server, an IAM user with only `s3-backup-key-policy.json` (replace
   `BUCKET_NAME`) and an access key for it. It can't delete, change versioning or
   change the lifecycle rule. Cloudflare R2's read and write tokens can delete, so R2
   doesn't meet rule 10 alone; a Backblaze B2 key without `deleteFiles` can still hide
   a file, which B2's lifecycle then deletes, so look at Object Lock first.
3. `check_bucket.sh BUCKET_NAME merged.txt` and `restore_drill.sh BUCKET_NAME key.txt`
   take the bucket's name, with Arthur's own AWS login (the server's key can't see old
   versions). In this mode the check also fails if any backup has two versions, which
   means someone overwrote it; it can see that only for the 3 days before the old
   version expires.
