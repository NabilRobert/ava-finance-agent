#!/usr/bin/env bash
# The restore drill (D38, rule 10): proves the latest backup opens, loads and comes back
# without anyone who left. Run on Arthur's machine from the repo, never on the server: it
# needs the age private key, which never goes there.
#
# 1. check_bucket.sh merges every copy of the deletion list (and, for a bucket, checks no
#    backup was overwritten).
# 2. The newest database dump and files archive are decrypted into a temporary folder.
# 3. The dump is loaded into a throwaway Postgres on loopback, the files unpacked beside it.
# 4. `ava deletions-reapply --yes` deletes whoever the backup still holds, and any deleted
#    holdings it brought back; a second look, which exits 1 if anything is back, must find
#    nothing, or the drill fails.
# Everything is removed at the end, container and decrypted copies included.
#
# The backups come from a bucket, or from a folder: the Mac's pulled copies (D44), given as
# a path with a slash, such as ~/YosanBackups.
#
# Usage: restore_drill.sh <bucket or folder> <age identity file> [endpoint url]
set -euo pipefail
umask 077

USAGE="usage: restore_drill.sh <bucket or folder> <age identity file> [endpoint url]"
SOURCE="${1:?$USAGE}"
IDENTITY="${2:?$USAGE}"
ENDPOINT="${3:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
# The same image as the server's database (ops/deploy/compose.prod.yaml).
POSTGRES_IMAGE="pgvector/pgvector:pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f"
CONTAINER="ava-restore-drill"
PORT=55499  # loopback only; away from the local stack's 55450
AWS=(aws)
if [ -n "$ENDPOINT" ]; then AWS+=(--endpoint-url "$ENDPOINT"); fi

# Bucket names can't hold a slash, so a slash means a folder.
is_folder() {
  case "$SOURCE" in */*) return 0 ;; *) return 1 ;; esac
}

# Prints the stamp of the newest night whose backup finished: backup_ava.sh writes its
# marker last.
newest_stamp() {
  local marker
  if is_folder; then
    marker="$(find "$SOURCE/ava" -maxdepth 1 -name 'ava-complete-*' | sort | tail -1)"
  else
    marker="$("${AWS[@]}" s3api list-objects-v2 --bucket "$SOURCE" --prefix "ava/ava-complete-" \
      --query 'Contents[].Key' --output text | tr '\t' '\n' | sed '/^None$/d;/^$/d' | sort | tail -1)"
  fi
  marker="${marker##*/}"
  printf '%s' "${marker#ava-complete-}"
}

# Prints one backup file, still encrypted.
read_backup() {
  if is_folder; then
    cat "$SOURCE/ava/$1"
  else
    "${AWS[@]}" s3 cp "s3://$SOURCE/ava/$1" -
  fi
}

work="$(mktemp -d)"
trap 'docker rm -f "$CONTAINER" >/dev/null 2>&1 || true; rm -rf "$work"' EXIT

"$HERE/check_bucket.sh" "$SOURCE" "$work/deleted-owners.txt" "$ENDPOINT"

stamp="$(newest_stamp)"
if [ -z "$stamp" ]; then
  echo "restore_drill: no complete backup under ava/ in $SOURCE" >&2
  exit 1
fi
db_name="ava-db-$stamp.dump.age"
files_name="ava-files-$stamp.tar.age"
if is_folder && { [ ! -e "$SOURCE/ava/$db_name" ] || [ ! -e "$SOURCE/ava/$files_name" ]; }; then
  echo "restore_drill: the backup of $stamp has a marker but is missing a half: look first" >&2
  exit 1
fi
echo "restore_drill: restoring $db_name and $files_name"
read_backup "$db_name" | age -d -i "$IDENTITY" > "$work/ava.dump"
mkdir "$work/files"
read_backup "$files_name" | age -d -i "$IDENTITY" | tar -xf - -C "$work/files"

docker run -d --name "$CONTAINER" -e POSTGRES_PASSWORD=drill \
  -p "127.0.0.1:$PORT:5432" "$POSTGRES_IMAGE" >/dev/null
until docker exec "$CONTAINER" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1; do sleep 1; done
# The server's roles, so the row-level security policies (granted to ava_app) restore.
docker exec -i "$CONTAINER" psql -q -v ON_ERROR_STOP=1 -U postgres < "$REPO/ops/db/roles.sql"
docker exec "$CONTAINER" createdb -U postgres ava
docker exec -i "$CONTAINER" pg_restore -U postgres --no-owner --no-privileges --exit-on-error \
  -d ava < "$work/ava.dump"
echo "restore_drill: loaded; $(find "$work/files" -type f | wc -l | tr -d ' ') attachment files"

reapply() {
  (cd "$REPO" && AVA_MIGRATOR_DATABASE_URL="postgresql+asyncpg://postgres:drill@127.0.0.1:$PORT/ava" \
    AVA_DELETION_LIST="$work/deleted-owners.txt" AVA_FILES_DIR="$work/files" \
    uv run --frozen ava deletions-reapply "$@")
}
reapply --yes  # a throwaway copy: nobody to check with
if second="$(reapply)"; then
  echo "$second"
  echo "restore_drill: passed"
else
  echo "$second"
  echo "restore_drill: someone, or someone's deleted holdings, came back: look at the list" >&2
  exit 1
fi
