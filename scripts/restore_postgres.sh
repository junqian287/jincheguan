#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
  echo "usage: $0 <backup-file.sql.gz|backup-file.sql>" >&2
  exit 1
fi

input_file="$1"
POSTGRES_USER="${POSTGRES_USER:-erp}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-erp_secret}"
POSTGRES_DB="${POSTGRES_DB:-erp_db}"

if [ ! -f "$input_file" ]; then
  echo "backup file not found: $input_file" >&2
  exit 1
fi

case "$input_file" in
  *.gz)
    gzip -dc "$input_file"
    ;;
  *)
    cat "$input_file"
    ;;
esac | docker compose exec -T db sh -lc \
  "PGPASSWORD='$POSTGRES_PASSWORD' psql -v ON_ERROR_STOP=1 -U '$POSTGRES_USER' -d '$POSTGRES_DB'"

echo "restore_completed=$input_file"
