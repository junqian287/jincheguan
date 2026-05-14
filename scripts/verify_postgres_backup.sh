#!/bin/sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"

if [ -f "$PROJECT_ROOT/.env" ]; then
  set -a
  . "$PROJECT_ROOT/.env"
  set +a
fi

cd "$PROJECT_ROOT"

BACKUP_DIR="${BACKUP_DIR:-./backups}"
POSTGRES_USER="${POSTGRES_USER:-erp}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-erp_secret}"

if [ "$#" -gt 1 ]; then
  echo "usage: $0 [backup-file.sql.gz|backup-file.sql]" >&2
  exit 1
fi

if [ "$#" -eq 1 ]; then
  case "$1" in
    /*)
      input_file="$1"
      ;;
    *)
      input_file="$(pwd)/$1"
      ;;
  esac
else
  input_file="$(find "$BACKUP_DIR" -maxdepth 1 -type f -name 'postgres-*.sql.gz' | sort | tail -n 1)"
fi

if [ -z "${input_file:-}" ] || [ ! -f "$input_file" ]; then
  echo "backup file not found: ${input_file:-<latest>}" >&2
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
    ;;
esac

verify_db="verify_restore_$(date +%Y%m%d_%H%M%S)_$$"

cleanup() {
  docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
    dropdb --if-exists -U "$POSTGRES_USER" "$verify_db" >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
  createdb -U "$POSTGRES_USER" "$verify_db"

case "$input_file" in
  *.gz)
    gzip -dc "$input_file"
    ;;
  *)
    cat "$input_file"
    ;;
esac | docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
  psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$verify_db" >/dev/null

table_count="$(
  docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
    psql -U "$POSTGRES_USER" -d "$verify_db" -tAc "select count(*) from information_schema.tables where table_schema = 'public';" \
    | tr -d '[:space:]'
)"

if [ "${table_count:-0}" -le 0 ]; then
  echo "restore verification failed: no public tables restored" >&2
  exit 1
fi

alembic_version="$(
  docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
    psql -U "$POSTGRES_USER" -d "$verify_db" -tAc "select version_num from alembic_version limit 1;" \
    2>/dev/null | tr -d '[:space:]' || true
)"

echo "backup_verified=$input_file"
echo "restored_table_count=$table_count"
echo "restored_alembic_version=$alembic_version"
