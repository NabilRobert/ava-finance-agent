#!/usr/bin/env bash
# Daily on Arthur's Mac (launchd, D44): pulls the server's backups and its deletion list
# over SSH into ~/YosanBackups, keeps 7 days of backups and every version of the list.
#
# This is the off-server copy. The server has no login to the Mac, so a taken-over server
# can't reach it, and the pull only ever adds:
# - --ignore-existing: backup names carry the time they were made, so a backup overwritten
#   on the server never replaces the good copy here. Never --delete;
# - the list is saved as a new dated copy whenever it changes, never over an old one, so a
#   shortened list on the server can't hide a deletion: check_bucket.sh merges every copy.
# The server side is a read-only rsync of one folder (rrsync -ro, docs/backups.md).
#
# Run by launchd from a copy that install_pull_job.sh makes, with AVA_BACKUP_ENV pointing at
# the pull settings (pull.env.example).
set -euo pipefail
umask 077

# shellcheck source=settings.sh
source "$(dirname "$0")/settings.sh"

# A complete backup must be newer than this, or the job fails: nightly backups have stopped.
FRESH_MINUTES=$((2 * 24 * 60))

start_heartbeat "$(optional PULL_HEALTHCHECK_URL)"
PULL_FROM="$(require PULL_FROM)"
PULL_SSH_KEY="$(require PULL_SSH_KEY)"
MAC_DIR="$(optional MAC_BACKUP_DIR)"
MAC_DIR="${MAC_DIR:-$HOME/YosanBackups}"
# BatchMode: launchd has nobody to type a passphrase or accept a new host key.
SSH="ssh -i $PULL_SSH_KEY -o IdentitiesOnly=yes -o BatchMode=yes"
PULL=(rsync -a --ignore-existing -e "$SSH")

# Saves the fetched list under today's date, unless a copy already says the same. A
# second change on the same day gets the time too, so no copy is ever replaced.
save_list_copy() {
  local fetched="$1" copy
  for copy in "$MAC_DIR"/ava-deletions/deleted-owners-*.txt; do
    if [ -e "$copy" ] && cmp -s "$fetched" "$copy"; then return; fi
  done
  copy="$MAC_DIR/ava-deletions/deleted-owners-$(date +%Y%m%d).txt"
  if [ -e "$copy" ]; then copy="${copy%.txt}-$(date +%H%M%S).txt"; fi
  cp "$fetched" "$copy"
}

mkdir -p "$MAC_DIR/ava" "$MAC_DIR/ava-deletions"
fetched="$(mktemp -d)"
# Replaces start_heartbeat's trap, so it does that trap's job too.
# shellcheck disable=SC2154  # rc is set inside the trap itself
trap 'rc=$?; rm -rf "$fetched"; if [ "$rc" -ne 0 ]; then ping_hc /fail; fi' EXIT

"${PULL[@]}" "${PULL_FROM}ava/" "$MAC_DIR/ava/"
"${PULL[@]}" "${PULL_FROM}ava-deletions/deleted-owners.txt" "$fetched/"
save_list_copy "$fetched/deleted-owners.txt"

# Only after a good pull: while the server is unreachable, maybe lost, every copy stays.
# rsync -a keeps each file's time from the server, so this matches the server's own rule.
find "$MAC_DIR/ava" -maxdepth 1 -type f -name 'ava-*' -mmin "+$KEEP_MINUTES" -delete

if [ -z "$(find "$MAC_DIR/ava" -maxdepth 1 -name 'ava-complete-*' -mmin "-$FRESH_MINUTES")" ]; then
  echo "pull_backups: no complete backup from the last 2 days: check the server's backup job" >&2
  exit 1
fi
ping_hc ""
