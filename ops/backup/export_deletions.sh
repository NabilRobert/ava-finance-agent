#!/usr/bin/env bash
# Daily: purges the owners whose grace period is over (at most two, an alert each, D38
# rule 8), then copies the deletion list off the server (rule 9).
#
# Adapted from the tracker's ops/backup/export_deletions.sh (whatsapp-finance-tracker,
# main at f9482b5). A restore must not bring back anyone who left, and the likeliest
# reason to restore is losing the server, list and all. So the list also goes beside the
# backups: to the bucket under ava-deletions/, which the lifecycle rule never reaches, or
# in folder mode (D44) to BACKUP_DIR/ava-deletions/, from where the Mac pulls a dated copy
# each day. It holds owner kinds and ids, nothing else. Either way the copy only grows.
#
# `ava purge-deletions` sends its own alerts and writes the list as it finishes, so this
# only runs it and copies. Run by cron as the account that runs Docker, with the same
# AVA_BACKUP_ENV as the backup. A failed run pings the heartbeat's /fail.
set -euo pipefail
umask 077

# shellcheck source=settings.sh
source "$(dirname "$0")/settings.sh"

start_heartbeat "$(optional DELETIONS_HEALTHCHECK_URL)"
choose_destination
require_app_image

# Merges with the bucket's copy before uploading, so the upload can only add owners. A
# server rebuilt from an old backup has a short list, and the bucket may hold deletions it
# never saw. If the bucket can't be listed or read, the script stops rather than upload a
# list that could be shorter.
merge_into_bucket() {
  local remote_dir=":s3:$S3_BUCKET/ava-deletions" listing in_bucket="" merged
  listing="$(rclone lsf "$remote_dir" --files-only --include deleted-owners.txt)"
  if [ -n "$listing" ]; then in_bucket="$(rclone cat "$remote_dir/deleted-owners.txt" | sort -u)"; fi
  merged="$(printf '%s\n%s\n' "$in_bucket" "$on_server" | sed '/^$/d' | sort -u)"
  if [ "$merged" != "$in_bucket" ]; then
    printf '%s\n' "$merged" | rclone rcat "$remote_dir/deleted-owners.txt"
  fi
}

# The same merge into the folder's copy. It's written even when empty, so the Mac's pull
# always finds a list, and replaced by a rename, so a pull never reads half of one.
merge_into_folder() {
  local list="$BACKUP_DIR/ava-deletions/deleted-owners.txt" in_folder="" merged
  mkdir -p "$BACKUP_DIR/ava-deletions"
  if [ -e "$list" ]; then in_folder="$(sort -u "$list")"; fi
  merged="$(printf '%s\n%s\n' "$in_folder" "$on_server" | sed '/^$/d' | sort -u)"
  if [ "$merged" != "$in_folder" ] || [ ! -e "$list" ]; then
    printf '%s\n' "$merged" > "$list.partial"
    mv "$list.partial" "$list"
  fi
}

# A failed purge still copies the list, then fails the script at the end, so a list
# written before the failure is copied off.
purge_failed=0
"${AVA_RUN[@]}" ava purge-deletions || purge_failed=1
on_server="$("${AVA_RUN[@]}" cat /app/data/deletion-list/deleted-owners.txt | tr -d '\r')"
if [ -n "$BACKUP_DIR" ]; then merge_into_folder; else merge_into_bucket; fi

if [ "$purge_failed" -ne 0 ]; then exit 1; fi
ping_hc ""
