#!/usr/bin/env bash
# Nightly encrypted backup of Ava's database and attachment files (D38, rule 10), then the
# purge of old rows (rule 7), under one heartbeat.
#
# Adapted from the tracker's ops/backup/backup_tracker.sh (whatsapp-finance-tracker, main
# at f9482b5). The same rules:
# - nothing readable touches the disk: pg_dump and tar stream straight into age, and only
#   the encrypted output waits in a temporary folder until both have succeeded;
# - the age recipient comes from the settings file, so rotating the key is a config change;
#   the private key never comes near the server;
# - the server can't destroy the off-server copies. In bucket mode its key can't delete
#   (docs/backups.md) and the bucket's lifecycle rule expires old backups. In folder mode
#   (D44) the backups stay in BACKUP_DIR, this script removes the ones past 7 days, and
#   Arthur's Mac pulls a copy each day over a login the server never holds.
# The database and the files are dumped together (D18): rows and files belong to each
# other, and the files are sealed with keys that live in the database.
#
# Run by cron on the server as the account that runs Docker. Every secret comes from
# AVA_BACKUP_ENV at run time.
set -euo pipefail
umask 077

# shellcheck source=settings.sh
source "$(dirname "$0")/settings.sh"

start_heartbeat "$(optional BACKUP_HEALTHCHECK_URL)"
AGE_RECIPIENT="$(require AGE_RECIPIENT)"
choose_destination
require_app_image
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
COMPOSE=(docker compose -f "$DEPLOY_DIR/compose.prod.yaml")

# Uploads both halves, then the marker that says both are complete.
upload_to_bucket() {
  local remote=":s3:$S3_BUCKET/ava"
  rclone copyto "$work/db.age" "$remote/ava-db-$STAMP.dump.age"
  rclone copyto "$work/files.age" "$remote/ava-files-$STAMP.tar.age"
  printf '%s\n' "$STAMP" | rclone rcat "$remote/ava-complete-$STAMP"
}

# Moves both halves into place, then the marker, then removes backups past KEEP_MINUTES.
# The work folder sits inside BACKUP_DIR, so each move is a rename: a pull never sees half
# a file.
keep_in_folder() {
  local folder="$BACKUP_DIR/ava"
  mv "$work/db.age" "$folder/ava-db-$STAMP.dump.age"
  mv "$work/files.age" "$folder/ava-files-$STAMP.tar.age"
  printf '%s\n' "$STAMP" > "$work/marker"
  mv "$work/marker" "$folder/ava-complete-$STAMP"
  # Only here, after a complete backup, so failing nights never leave fewer good ones.
  find "$folder" -maxdepth 1 -type f -name 'ava-*' -mmin "+$KEEP_MINUTES" -delete
}

if [ -n "$BACKUP_DIR" ]; then
  mkdir -p "$BACKUP_DIR/ava"
  work="$(mktemp -d "$BACKUP_DIR/.work-XXXXXX")"
else
  work="$(mktemp -d)"
fi
# Replaces start_heartbeat's trap, so it does that trap's job too.
# shellcheck disable=SC2154  # rc is set inside the trap itself
trap 'rc=$?; rm -rf "$work"; if [ "$rc" -ne 0 ]; then ping_hc /fail; fi' EXIT

# age encrypts whatever arrives before end-of-file, so a pg_dump that dies halfway still
# makes a valid-looking file. Each is written to the work folder first; with pipefail a
# failed dump or tar stops the script here, before anything is kept or uploaded. pg_dump
# runs inside the db container as postgres over its local socket: no password on a command
# line.
"${COMPOSE[@]}" exec -T db pg_dump -U postgres --format=custom ava \
  | age -r "$AGE_RECIPIENT" > "$work/db.age"
"${AVA_RUN[@]}" tar -cf - -C /app/data/files . | age -r "$AGE_RECIPIENT" > "$work/files.age"
# The marker goes last: a restore uses only a stamp with a marker, and both halves of it.
if [ -n "$BACKUP_DIR" ]; then keep_in_folder; else upload_to_bucket; fi

# After the backup, so a failing purge never costs a night's backup; the script still fails.
"${AVA_RUN[@]}" ava purge

ping_hc ""
