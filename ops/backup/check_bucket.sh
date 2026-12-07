#!/usr/bin/env bash
# The restore drill's checks of the backups (D38, rule 10). Run on Arthur's machine, never
# on the server.
#
# Adapted from the tracker's ops/backup/check_bucket.sh (whatsapp-finance-tracker, main at
# f9482b5), with an optional endpoint for buckets outside AWS. A taken-over server can't
# delete an off-server backup, but it can rewrite what's on the server: a backup, or the
# deletion list with a shorter one. So this writes every owner that any copy of the list
# ever held into one file. The list only ever grows, so an owner in any copy is a real
# deletion. Where the copies come from:
# - a bucket (with Arthur's own S3 login: the server's key can't see old versions): every
#   version of the list. It then fails, naming them, if any backup has two versions.
#   Backup names carry the time they were made, so a second version means an overwrite;
# - a folder, the Mac's pulled copies (D44): every dated copy of the list. A pull never
#   replaces a file there (--ignore-existing), so there's no overwrite to look for.
#
# Usage: check_bucket.sh <bucket, or a folder path with a /> <file for the merged list>
#        [endpoint url]
set -euo pipefail
umask 077

USAGE="usage: check_bucket.sh <bucket or folder> <file for the merged list> [endpoint url]"
SOURCE="${1:?$USAGE}"
MERGED_LIST="${2:?$USAGE}"
ENDPOINT="${3:-}"
LIST_KEY="ava-deletions/deleted-owners.txt"

# Prints a text listing from `aws --output text` one value per line, without "None".
one_per_line() {
  tr '\t' '\n' | sed '/^None$/d;/^$/d'
}

check_folder() {
  local dated_copies=("$SOURCE"/ava-deletions/deleted-owners-*.txt)
  if [ ! -e "${dated_copies[0]}" ]; then
    echo "check_bucket: $SOURCE holds no copy of the deletion list: find it before restoring" >&2
    exit 1
  fi
  cat "${dated_copies[@]}" | sed '/^$/d' | sort -u > "$MERGED_LIST"
  echo "check_bucket: merged ${#dated_copies[@]} copies of the deletion list into $MERGED_LIST"
}

check_s3_bucket() {
  local s3api=(aws s3api) list_version_ids copy_number=0 version_id overwritten
  if [ -n "$ENDPOINT" ]; then s3api+=(--endpoint-url "$ENDPOINT"); fi
  list_version_ids="$("${s3api[@]}" list-object-versions --bucket "$SOURCE" --prefix "$LIST_KEY" \
    --query "Versions[?Key=='$LIST_KEY'].VersionId" --output text | one_per_line)"
  if [ -z "$list_version_ids" ]; then
    echo "check_bucket: $SOURCE holds no copy of $LIST_KEY: find the list before restoring" >&2
    exit 1
  fi

  # Not local: the trap runs after this function has returned.
  copies="$(mktemp -d)"
  trap 'rm -rf "$copies"' EXIT
  for version_id in $list_version_ids; do
    copy_number=$((copy_number + 1))
    "${s3api[@]}" get-object --bucket "$SOURCE" --key "$LIST_KEY" --version-id "$version_id" \
      "$copies/$copy_number" >/dev/null
  done
  cat "$copies"/* | sed '/^$/d' | sort -u > "$MERGED_LIST"
  echo "check_bucket: merged $copy_number copies of the deletion list into $MERGED_LIST"

  # The trailing slash keeps ava-deletions/ out of this listing.
  overwritten="$("${s3api[@]}" list-object-versions --bucket "$SOURCE" --prefix ava/ \
    --query 'Versions[].Key' --output text | one_per_line | sort | uniq -d)"
  if [ -n "$overwritten" ]; then
    echo "check_bucket: these backups were overwritten, so treat the server as compromised:" >&2
    echo "$overwritten" >&2
    exit 1
  fi
  echo "check_bucket: every backup has one copy"
}

# Bucket names can't hold a slash, so a slash means a folder.
case "$SOURCE" in
  */*) check_folder ;;
  *) check_s3_bucket ;;
esac
