#!/usr/bin/env bash
# Nightly encrypted backup of Ava's database and attachment files (D38, rule 10), then the
# purge of old rows (rule 7), under one heartbeat.
#
# Adapted from the tracker's ops/backup/backup_tracker.sh (whatsapp-finance-tracker, main
# at f9482b5). The same three rules:
# - nothing readable touches the disk: pg_dump and tar stream straight into age;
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

# pipefail makes a pg_dump or tar failure fail the whole line, so a truncated dump is
# never uploaded. pg_dump runs inside the db container as postgres over its local socket,
# so no password is on a command line.
"${COMPOSE[@]}" exec -T db pg_dump -U postgres --format=custom ava \
  | age -r "$AGE_RECIPIENT" | rclone rcat "$REMOTE/ava-db-$STAMP.dump.age"
"${AVA_RUN[@]}" tar -cf - -C /app/data/files . \
  | age -r "$AGE_RECIPIENT" | rclone rcat "$REMOTE/ava-files-$STAMP.tar.age"

# After the backup, so a failing purge never costs a night's backup; the script still fails.
"${AVA_RUN[@]}" ava purge

ping_hc ""
