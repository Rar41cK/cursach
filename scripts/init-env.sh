#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -e .env ]]; then
  (umask 077; set -o noclobber
   printf 'POSTGRES_PASSWORD=%s\nUSER_PASSWORD=%s\nOPERATOR_PASSWORD=%s\n' \
     "$(openssl rand -hex 18)" "$(openssl rand -hex 8)" "$(openssl rand -hex 8)" > .env)
fi
printf 'Пароли учебных учётных записей сохранены в .env\n'
