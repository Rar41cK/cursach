#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p backups
file=$(mktemp "backups/helpdesk-$(date +%Y%m%d-%H%M%S)-XXXXXX")
trap 'if [[ -n ${file:-} ]]; then rm -f "$file"; fi' EXIT
docker compose exec -T db pg_dump -U helpdesk -Fc helpdesk > "$file"
test -s "$file"
mv "$file" "$file.dump"
printf '%s\n' "$file.dump"
file=
