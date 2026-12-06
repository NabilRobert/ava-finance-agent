# Shared by backup_ava.sh and export_deletions.sh: settings, the heartbeat, S3 and compose.
# Sourced, never run. Adapted from the tracker's ops/backup/settings.sh (whatsapp-finance-
# tracker, main at f9482b5), with an S3 endpoint added for buckets outside AWS (R2, B2).
# Every secret comes from AVA_BACKUP_ENV at run time.

ENV_FILE="${AVA_BACKUP_ENV:?set AVA_BACKUP_ENV to the backup settings file (backup.env.example)}"
DEPLOY_DIR="$(cd "$(dirname "$0")/../deploy" && pwd)"
# The `jobs` service: the only app container with the owner's login (compose.prod.yaml).
# --no-deps: the job needs only the database, which is already up; `migrate` stays put.
AVA_RUN=(docker compose -f "$DEPLOY_DIR/compose.prod.yaml" run --rm --no-deps -T jobs)

# Prints one setting, or stops the script if it's missing.
require() {
  local value
  value="$(grep "^$1=" "$ENV_FILE" | cut -d= -f2- || true)"
  if [ -z "$value" ]; then echo "$(basename "$0"): $1 is missing from $ENV_FILE" >&2; exit 1; fi
  printf '%s' "$value"
}

# Prints one setting, or nothing if it's missing.
optional() {
  grep "^$1=" "$ENV_FILE" | cut -d= -f2- || true
}

# Pings the heartbeat at a path ("", /start or /fail), with an optional message for its log.
ping_hc() {
  if [ -z "$HC_URL" ]; then return; fi
  if [ -n "${2:-}" ]; then
    curl -fsS -m 10 --retry 3 --data-raw "$2" "$HC_URL$1" >/dev/null || true
  else
    curl -fsS -m 10 --retry 3 "$HC_URL$1" >/dev/null || true
  fi
}

# Pings /start now and /fail if the script exits with an error; the script pings "" when done.
# Without a heartbeat address nothing is pinged, and a failure shows only in cron's mail.
start_heartbeat() {
  HC_URL="$1"
  trap 'rc=$?; if [ "$rc" -ne 0 ]; then ping_hc /fail; fi' EXIT
  ping_hc /start
}

# Points rclone at the backup bucket. Sets S3_BUCKET.
configure_s3() {
  S3_BUCKET="$(require S3_BUCKET)"
  RCLONE_S3_PROVIDER="$(optional S3_PROVIDER)"
  RCLONE_S3_PROVIDER="${RCLONE_S3_PROVIDER:-Other}"
  RCLONE_S3_ENDPOINT="$(optional S3_ENDPOINT)"
  RCLONE_S3_ACCESS_KEY_ID="$(require S3_ACCESS_KEY_ID)"
  RCLONE_S3_SECRET_ACCESS_KEY="$(require S3_SECRET_ACCESS_KEY)"
  RCLONE_S3_REGION="$(require S3_REGION)"
  export RCLONE_S3_PROVIDER RCLONE_S3_ENDPOINT RCLONE_S3_ACCESS_KEY_ID \
    RCLONE_S3_SECRET_ACCESS_KEY RCLONE_S3_REGION
  export RCLONE_S3_NO_CHECK_BUCKET=true  # The key can't create buckets.
}
