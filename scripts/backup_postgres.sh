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
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-7}"
POSTGRES_USER="${POSTGRES_USER:-erp}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-erp_secret}"
POSTGRES_DB="${POSTGRES_DB:-erp_db}"
POSTGRES_BACKUP_MIN_BYTES="${POSTGRES_BACKUP_MIN_BYTES:-1024}"

umask 077
mkdir -p "$BACKUP_DIR"

timestamp="$(date +%Y%m%d-%H%M%S)"
output_file="$BACKUP_DIR/postgres-$timestamp.sql.gz"
checksum_file="$output_file.sha256"
metadata_file="$output_file.meta"
tmp_sql="$(mktemp "$BACKUP_DIR/.postgres-$timestamp.XXXXXX.sql")"
tmp_gz="$tmp_sql.gz"
tmp_meta="$tmp_sql.meta"

cleanup() {
  rm -f "$tmp_sql" "$tmp_gz"
  rm -f "$tmp_meta"
}
trap cleanup EXIT INT TERM

docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
  pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null

docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --no-privileges \
  > "$tmp_sql"

gzip -c "$tmp_sql" > "$tmp_gz"
gzip -t "$tmp_gz"

backup_bytes="$(wc -c < "$tmp_gz" | tr -d ' ')"
if [ "$backup_bytes" -lt "$POSTGRES_BACKUP_MIN_BYTES" ]; then
  echo "backup too small: $backup_bytes bytes" >&2
  exit 1
fi

mv "$tmp_gz" "$output_file"
(cd "$BACKUP_DIR" && sha256sum "$(basename -- "$output_file")" > "$(basename -- "$checksum_file")")

postgres_version="$(
  docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "show server_version;" \
    | tr -d '\r'
)"
table_count="$(
  docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*) from information_schema.tables where table_schema = 'public';" \
    | tr -d '[:space:]'
)"
alembic_version="$(
  docker compose exec -T -e PGPASSWORD="$POSTGRES_PASSWORD" db \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select version_num from alembic_version limit 1;" \
    2>/dev/null | tr -d '[:space:]' || true
)"

{
  echo "backup_type=postgres"
  echo "created_at=$(date -Iseconds)"
  echo "database=$POSTGRES_DB"
  echo "postgres_version=$postgres_version"
  echo "table_count=$table_count"
  echo "alembic_version=$alembic_version"
  echo "file=$(basename "$output_file")"
  echo "bytes=$backup_bytes"
  echo "sha256=$(cut -d ' ' -f 1 "$checksum_file")"
} > "$tmp_meta"
mv "$tmp_meta" "$metadata_file"

rm -f "$tmp_sql"
trap - EXIT INT TERM

find "$BACKUP_DIR" -type f -name 'postgres-*.sql.gz' -mtime +"$BACKUP_RETENTION_DAYS" -delete 2>/dev/null || true
find "$BACKUP_DIR" -type f -name 'postgres-*.sql.gz.sha256' -mtime +"$BACKUP_RETENTION_DAYS" -delete 2>/dev/null || true
find "$BACKUP_DIR" -type f -name 'postgres-*.sql.gz.meta' -mtime +"$BACKUP_RETENTION_DAYS" -delete 2>/dev/null || true

echo "backup_created=$output_file"
echo "checksum_created=$checksum_file"
echo "metadata_created=$metadata_file"
