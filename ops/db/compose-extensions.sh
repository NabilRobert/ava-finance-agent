#!/bin/sh
# Creates the extensions inside the ava database (compose.yaml's init step).
set -e
psql -v ON_ERROR_STOP=1 -U postgres -d ava -f /dev/stdin <<'SQL'
CREATE EXTENSION IF NOT EXISTS vector;
SQL
