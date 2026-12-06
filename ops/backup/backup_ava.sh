#!/usr/bin/env bash
# Nightly encrypted backup of Ava's database and attachment files (D38, rule 10), then the
# purge of old rows (rule 7), under one heartbeat.
#
# Adapted from the tracker's ops/backup/backup_tracker.sh (whatsapp-finance-tracker, main
# at f9482b5). The same three rules:
# - nothing readable touches the disk: pg_dump and tar stream straight into age, and only
#   the encrypted output waits in a temporary folder until both have succeeded;
# - the age recipient comes from the settings file, so rotating the key is a config change;
#   the private key never comes near the server;
# - it never deletes anything in the bucket. Its key can't (docs/backups.md), so a taken-
#   over server can't destroy the backups; the bucket's lifecycle rule expires old ones.
# The database and the files are dumped together (D18): rows and files belong to each
# other, and the files are sealed with keys that live in the database.
#
# Run by cron on the server as the account that runs Docker. Every secret comes from
# AVA_BACKUP_ENV at run time.
set -euo pipefail
umask 077

source "$(dirname "$0")/settings.sh"

start_heartbeat "$(optional BACKUP_HEALTHCHECK_URL)"
AGE_RECIPIENT="$(require AGE_RECIPIENT)"
configure_s3
REMOTE=":s3:$S3_BUCKET/ava"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
COMPOSE=(docker compose -f "$DEPLOY_DIR/compose.prod.yaml")

# age encrypts whatever arrives before end-of-file, so a pg_dump that dies halfway still
# makes a valid-looking file. Each is written to a temporary folder first; with pipefail
# a failed dump or tar stops the script here, before anything is uploaded. pg_dump runs
# inside the db container as postgres over its local socket: no password on a command line.
work="$(mktemp -d)"
# Replaces start_heartbeat's trap, so it does that trap's job too.
trap 'rc=$?; rm -rf "$work"; if [ "$rc" -ne 0 ]; then ping_hc /fail; fi' EXIT
"${COMPOSE[@]}" exec -T db pg_dump -U postgres --format=custom ava \
  | age -r "$AGE_RECIPIENT" > "$work/db.age"
"${AVA_RUN[@]}" tar -cf - -C /app/data/files . | age -r "$AGE_RECIPIENT" > "$work/files.age"
rclone copyto "$work/db.age" "$REMOTE/ava-db-$STAMP.dump.age"
rclone copyto "$work/files.age" "$REMOTE/ava-files-$STAMP.tar.age"
# Last: the marker that says both halves of this night's backup are complete. A restore
# uses only a stamp with a marker, and both halves of the same stamp.
printf '%s\n' "$STAMP" | rclone rcat "$REMOTE/ava-complete-$STAMP"

# After the backup, so a failing purge never costs a night's backup; the script still fails.
"${AVA_RUN[@]}" ava purge

ping_hc ""
