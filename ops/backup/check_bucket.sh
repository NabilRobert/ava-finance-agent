#!/usr/bin/env bash
# The restore drill's checks of the bucket (D38, rule 10). Run on Arthur's machine with his
# own S3 login, never on the server: the server's key can't see old versions.
#
# Adapted from the tracker's ops/backup/check_bucket.sh (whatsapp-finance-tracker, main at
# f9482b5), with an optional endpoint for buckets outside AWS. A taken-over server can't
# delete a backup, but it can overwrite one, or overwrite the deletion list with a shorter
# one. Versioning keeps the old copies, so this:
# - writes every owner that any copy of the deletion list ever held into one file. The list
#   only ever grows, so an owner in any copy is a real deletion;
# - then fails, naming them, if any backup has two copies. Backup names carry the time they
#   were made, so a second copy means someone overwrote it.
#
# Usage: check_bucket.sh <bucket> <file for the merged list> [endpoint url]
set -euo pipefail
umask 077

USAGE="usage: check_bucket.sh <bucket> <file for the merged list> [endpoint url]"
BUCKET="${1:?$USAGE}"
MERGED_LIST="${2:?$USAGE}"
ENDPOINT="${3:-}"
LIST_KEY="ava-deletions/deleted-owners.txt"
S3API=(aws s3api)
if [ -n "$ENDPOINT" ]; then S3API+=(--endpoint-url "$ENDPOINT"); fi

# Prints a text listing from `aws --output text` one value per line, without "None".
one_per_line() {
  tr '\t' '\n' | sed '/^None$/d;/^$/d'
}

list_version_ids="$("${S3API[@]}" list-object-versions --bucket "$BUCKET" --prefix "$LIST_KEY" \
  --query "Versions[?Key=='$LIST_KEY'].VersionId" --output text | one_per_line)"
if [ -z "$list_version_ids" ]; then
  echo "check_bucket: $BUCKET holds no copy of $LIST_KEY: find the list before restoring" >&2
  exit 1
fi

copies="$(mktemp -d)"
trap 'rm -rf "$copies"' EXIT
copy_number=0
for version_id in $list_version_ids; do
  copy_number=$((copy_number + 1))
  "${S3API[@]}" get-object --bucket "$BUCKET" --key "$LIST_KEY" --version-id "$version_id" \
    "$copies/$copy_number" >/dev/null
done
cat "$copies"/* | sed '/^$/d' | sort -u > "$MERGED_LIST"
echo "check_bucket: merged $copy_number copies of the deletion list into $MERGED_LIST"

# The trailing slash keeps ava-deletions/ out of this listing.
overwritten="$("${S3API[@]}" list-object-versions --bucket "$BUCKET" --prefix ava/ \
  --query 'Versions[].Key' --output text | one_per_line | sort | uniq -d)"
if [ -n "$overwritten" ]; then
  echo "check_bucket: these backups were overwritten, so treat the server as compromised:" >&2
  echo "$overwritten" >&2
  exit 1
fi
echo "check_bucket: every backup has one copy"
