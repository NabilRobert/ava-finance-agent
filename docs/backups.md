# Backups, the deletion list and the restore drill

D38, rules 9 and 10, adapted from the tracker's `ops/backup/` (whatsapp-finance-tracker,
`main` at f9482b5). Arthur runs every step here; nothing names the server or the bucket.

## What runs, and where

| Script | Where | When | What it does |
|---|---|---|---|
| `ops/backup/backup_ava.sh` | the server, cron | nightly | `pg_dump` and a tar of the files volume, each streamed through `age` into a temporary file; only when both succeed are they uploaded under `ava/`, followed by an `ava-complete-<stamp>` marker; then `ava purge` |
| `ops/backup/export_deletions.sh` | the server, cron | daily | `ava purge-deletions` (at most two a day, an alert each), then merges the deletion list into the bucket's copy under `ava-deletions/` |
| `ops/backup/check_bucket.sh` | Arthur's machine | before a restore, and in the drill | merges every version of the deletion list; fails if any backup was overwritten |
| `ops/backup/restore_drill.sh` | Arthur's machine | monthly, and after changing the backup | restores the newest complete backup (both halves of the same night) into a throwaway Postgres, re-applies the deletion list, and checks nobody on it is left |

The rules they keep:

- **Nothing readable touches the server's disk or the bucket.** The dump and the tar
  stream straight into `age`; only the encrypted output waits on disk, and only until
  both halves have succeeded. A dump that fails halfway is never uploaded, since `age`
  would happily encrypt half a dump. Only the public key (`AGE_RECIPIENT`) is on the server;
  the private key stays with Arthur.
- **The server can't delete a backup.** Its key can write and read, never delete, and
  can't change the bucket's rules. Old backups go by the bucket's lifecycle rule.
- **A restore can't undo a deletion.** The deletion list sits on its own volume, never
  in a backup, and a copy goes to the bucket. The copy only grows: the script merges
  before uploading, and stops if it can't read the bucket's copy.
- **Backups are gone within 7 days** (N8's budget: 3 days' grace + 1 for the lake + 7
  for backups fits in 14). The lifecycle rule (`s3-lifecycle.json`) marks a backup
  expired after 4 days and removes the expired copy 3 days later. S3 runs lifecycle
  rules once a day, so allow up to two days more: still inside 14.

## Setting it up (once)

1. **The key pair, on Arthur's machine.**

   ```bash
   age-keygen -o ~/.ava-backup-key.txt
   ```

   It prints the public key (`age1…`): that goes in `AGE_RECIPIENT`. Keep the key file
   off the server, plus one offline copy. Without it no backup can be opened.
2. **The bucket.** The setup the tracker uses is the one tested: AWS S3. Make a new
   bucket for Yosan, turn **versioning** on, block public access, and add the lifecycle
   rule:

   ```bash
   aws s3api put-bucket-lifecycle-configuration --bucket BUCKET_NAME --lifecycle-configuration file://ops/backup/s3-lifecycle.json
   ```

3. **The server's key.** Make an IAM user with only `s3-backup-key-policy.json`
   (replace `BUCKET_NAME`), and an access key for it. It can't delete, change
   versioning or change the lifecycle rule.

   Other S3-compatible buckets work with the scripts (set `S3_PROVIDER` and
   `S3_ENDPOINT`), but only if a key can be made that can't delete. Cloudflare R2's
   object read and write tokens can delete, so R2 doesn't meet rule 10 alone. A
   Backblaze B2 key without `deleteFiles` still has `writeFiles`, which can hide a
   file, and B2's lifecycle then deletes hidden files, so look at Object Lock first.
4. **The server.** Install `age` and `rclone` if they aren't there. Copy
   `ops/backup/backup.env.example` outside the repo, `chmod 600` it, and fill it in.
   Add both jobs to the crontab of the account that runs Docker:

   ```text
   AVA_BACKUP_ENV=/path/to/ava-backup.env
   15 2 * * * /path/to/ava-pipeline/ops/backup/backup_ava.sh
   45 2 * * * /path/to/ava-pipeline/ops/backup/export_deletions.sh
   ```

   The heartbeat addresses are optional; without them a failed run shows only in
   cron's mail.
5. **The first drill** (below), once the first backup is in the bucket.

## The restore drill

On Arthur's machine, from the repo, with the AWS CLI signed in as Arthur (not the
server's key, which can't see old versions), `age`, Docker and `uv`:

```bash
ops/backup/restore_drill.sh BUCKET_NAME ~/.ava-backup-key.txt
```

It passes when the newest complete backup decrypts and loads (after creating the
server's roles, which the row-level security policies name), the files unpack, and
after `ava deletions-reapply --yes` nobody on the list is left. It removes its container and the decrypted
copies when it ends. It fails, and says why, if the deletion list is missing from the
bucket or a backup has two copies (someone overwrote it: treat the server as
compromised).

Tested on 2026-12-06 without the bucket, with migration 0021 in the dump: a backup
taken through `age`, one person deleted after it, the backup restored as the drill
does it into a throwaway Postgres. `ava deletions-reapply` without `--yes` showed that
person and deleted nobody; with `--yes` it deleted them; a second look found nobody
back, and the person who stayed was still there. The S3 parts (`rclone`, the AWS CLI, the key policy) run for
the first time in the first drill.

## Restoring for real

1. Stop Yosan: `docker compose -f compose.prod.yaml stop ava bot web pipeline`.
2. Run `check_bucket.sh BUCKET_NAME merged-deletions.txt` on Arthur's machine. If it
   fails on an overwritten backup, stop and look before restoring anything.
3. Pick a night with an `ava-complete-<stamp>` marker, then download and decrypt that
   night's `ava-db-<stamp>…` and `ava-files-<stamp>…` with `age -d -i`.
4. Load the dump into the server's database (`pg_restore --clean`, as `postgres`) and
   unpack the files into the `ava-files` volume.
5. Put the deletion list in place: if the server's own list survived, merge it with
   `merged-deletions.txt` (`sort -u` of both) rather than overwrite it, then copy the
   result into the `ava-deletion-list` volume as `deleted-owners.txt`. Then look first:

   ```bash
   docker compose -f compose.prod.yaml run --rm jobs ava deletions-reapply
   ```

   It shows who on the list came back, and deletes nobody. It flags, by a short tag,
   anyone alive in the restored database with no deletion pending there. A genuine
   deletion asked for after that backup was taken looks like that; so does an id
   planted in the list by whoever took over the server. When the list is right, run
   it again with `--yes`.

6. Start everything again. Each owner deleted again counts as deleted today, so that
   day's `purge-deletions` may find its cap of two used and wait a day.

The one gap: an owner deleted after the last list copy and before the server was lost
isn't on any list. Owners are deleted only by the daily job, which copies the list
right after, so the gap is the seconds between the two.

## Known limits

- **Row-level security stops a forgotten filter, not a taken-over Yosan.** Yosan's own
  login can still scope itself to any owner. What it can't do is delete a person, a
  business or a data key (migration 0019), and it never holds the owner's login or the
  database passwords: those are in `owner.env`, read only by the database, `migrate`
  and `jobs`.
- **An overwrite is visible only for 3 days.** The server's key can't delete, but it
  can write a new copy over a backup; the old copy then expires as noncurrent after 3
  days. `check_bucket.sh` sees the second copy only inside that window. The tracker
  has the same limit; S3 Object Lock would close it, at the cost of a fixed retention.
- **The database and the files are taken a few seconds apart.** A receipt added in
  between is in one and not the other; the export and the viewer already treat a row
  without its file as missing.
