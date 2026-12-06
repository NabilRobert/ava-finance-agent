#!/usr/bin/env bash
# Daily: purges the owners whose grace period is over (at most two, an alert each, D38
# rule 8), then copies the deletion list off the server (rule 9).
#
# Adapted from the tracker's ops/backup/export_deletions.sh (whatsapp-finance-tracker,
# main at f9482b5). A restore must not bring back anyone who left, and the likeliest
# reason to restore is losing the server, list and all. So the list also goes to the
# backup bucket, under ava-deletions/, which the lifecycle rule never reaches. It holds
# owner kinds and ids, nothing else. Like the backup, it never deletes from the bucket.
#
# `ava purge-deletions` sends its own alerts and writes the list as it finishes, so this
# only runs it and uploads. Run by cron as the account that runs Docker, with the same
# AVA_BACKUP_ENV as the backup. A failed run pings the heartbeat's /fail.
set -euo pipefail
umask 077

source "$(dirname "$0")/settings.sh"

start_heartbeat "$(optional DELETIONS_HEALTHCHECK_URL)"
configure_s3

# A failed purge still uploads the list, then fails the script at the end, so a list
# written before the failure is copied off.
purge_failed=0
"${AVA_RUN[@]}" ava purge-deletions || purge_failed=1
on_server="$("${AVA_RUN[@]}" cat /app/data/deletion-list/deleted-owners.txt | tr -d '\r')"

# Merge with the bucket's copy before uploading, so the upload can only add owners. A
# server rebuilt from an old backup has a short list, and the bucket may hold deletions it
# never saw. If the bucket can't be listed or read, the script stops rather than upload a
# list that could be shorter.
REMOTE_DIR=":s3:$S3_BUCKET/ava-deletions"
listing="$(rclone lsf "$REMOTE_DIR" --files-only --include deleted-owners.txt)"
in_bucket=""
if [ -n "$listing" ]; then in_bucket="$(rclone cat "$REMOTE_DIR/deleted-owners.txt" | sort -u)"; fi
merged="$(printf '%s\n%s\n' "$in_bucket" "$on_server" | sed '/^$/d' | sort -u)"
if [ "$merged" != "$in_bucket" ]; then
  printf '%s\n' "$merged" | rclone rcat "$REMOTE_DIR/deleted-owners.txt"
fi

if [ "$purge_failed" -ne 0 ]; then exit 1; fi
ping_hc ""
