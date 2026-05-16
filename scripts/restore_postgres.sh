#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
  echo "usage: $0 <backup-file.sql.gz|backup-file.sql>" >&2
  exit 1
fi

case "$1" in
  /*)
    input_file="$1"
    ;;
  *)
    input_file="$(pwd)/$1"
    ;;
esac

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"

if [ -f "$PROJECT_ROOT/.env" ]; then
  set -a
  . "$PROJECT_ROOT/.env"
  set +a
fi

cd "$PROJECT_ROOT"

POSTGRES_USER="${POSTGRES_USER:-erp}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-erp_secret}"
POSTGRES_DB="${POSTGRES_DB:-erp_db}"

if [ ! -f "$input_file" ]; then
  echo "backup file not found: $input_file" >&2
  exit 1
fi

if [ -f "$input_file.sha256" ]; then
  checksum_dir="$(dirname -- "$input_file")"
  checksum_base="$(basename -- "$input_file.sha256")"
  (cd "$checksum_dir" && sha256sum -c "$checksum_base")
fi

case "$input_file" in
  *.gz)
    gzip -t "$input_file"
    gzip -dc "$input_file"
    ;;
  *)
    cat "$input_file"
    ;;
esac | docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"

echo "restore_completed=$input_file"
