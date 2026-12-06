#!/usr/bin/env bash
# The restore drill (D38, rule 10): proves the latest backup opens, loads and comes back
# without anyone who left. Run on Arthur's machine from the repo, never on the server: it
# needs the age private key, which never goes there.
#
# 1. check_bucket.sh merges every copy of the deletion list and checks no backup was
#    overwritten.
# 2. The newest database dump and files archive are decrypted into a temporary folder.
# 3. The dump is loaded into a throwaway Postgres on loopback, the files unpacked beside it.
# 4. `ava deletions-reapply --yes` deletes whoever the backup still holds; a second look
#    must find nobody back, or the drill fails.
# Everything is removed at the end, container and decrypted copies included.
#
# Usage: restore_drill.sh <bucket> <age identity file> [endpoint url]
set -euo pipefail
umask 077

USAGE="usage: restore_drill.sh <bucket> <age identity file> [endpoint url]"
BUCKET="${1:?$USAGE}"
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

work="$(mktemp -d)"
trap 'docker rm -f "$CONTAINER" >/dev/null 2>&1 || true; rm -rf "$work"' EXIT

"$HERE/check_bucket.sh" "$BUCKET" "$work/deleted-owners.txt" "$ENDPOINT"

# The newest night whose backup finished: backup_ava.sh writes its marker last.
newest_marker="$("${AWS[@]}" s3api list-objects-v2 --bucket "$BUCKET" --prefix "ava/ava-complete-" \
  --query 'Contents[].Key' --output text | tr '\t' '\n' | sed '/^None$/d;/^$/d' | sort | tail -1)"
if [ -z "$newest_marker" ]; then
  echo "restore_drill: no complete backup under ava/ in $BUCKET" >&2
  exit 1
fi
stamp="${newest_marker#ava/ava-complete-}"
db_key="ava/ava-db-$stamp.dump.age"
files_key="ava/ava-files-$stamp.tar.age"
echo "restore_drill: restoring $db_key and $files_key"
"${AWS[@]}" s3 cp "s3://$BUCKET/$db_key" - | age -d -i "$IDENTITY" > "$work/ava.dump"
mkdir "$work/files"
"${AWS[@]}" s3 cp "s3://$BUCKET/$files_key" - | age -d -i "$IDENTITY" | tar -xf - -C "$work/files"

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
second="$(reapply)"
echo "$second"
case "$second" in
  *"0 came back"*) echo "restore_drill: passed" ;;
  *) echo "restore_drill: the second re-apply still deleted someone: look at the list" >&2; exit 1 ;;
esac
