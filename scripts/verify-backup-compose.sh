#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
backup=${1:?Pass the backup path created by backup-compose.sh}
test -s "$backup"
db=restore_check_$(date +%s)_$$
pg() { docker compose exec -T db "$@"; }
pg createdb -U helpdesk "$db"
trap 'pg dropdb -U helpdesk "$db"' EXIT
pg pg_restore -U helpdesk --exit-on-error -d "$db" < "$backup"
pg psql -X -U helpdesk -d "$db" -c 'SELECT status, count(*) FROM tickets GROUP BY status ORDER BY status' \
   -c 'SELECT count(*) AS events FROM events'
