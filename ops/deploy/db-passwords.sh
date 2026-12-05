#!/bin/sh
# Gives each of Ava's database roles its password, from compose's environment
# (./.env), on the database's first start only. Never printed.
set -e
psql -v ON_ERROR_STOP=1 -U postgres -d ava \
    -v owner="$AVA_OWNER_PASSWORD" -v app="$AVA_APP_PASSWORD" -v pipeline="$AVA_PIPELINE_PASSWORD" <<'SQL'
ALTER ROLE ava_owner PASSWORD :'owner';
ALTER ROLE ava_app PASSWORD :'app';
ALTER ROLE ava_pipeline PASSWORD :'pipeline';
SQL
