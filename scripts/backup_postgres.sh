#!/bin/sh
set -eu

BACKUP_DIR="${BACKUP_DIR:-./backups}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-7}"
POSTGRES_USER="${POSTGRES_USER:-erp}"
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-erp_secret}"
POSTGRES_DB="${POSTGRES_DB:-erp_db}"

mkdir -p "$BACKUP_DIR"

timestamp="$(date +%Y%m%d-%H%M%S)"
output_file="$BACKUP_DIR/postgres-$timestamp.sql.gz"

docker compose exec -T db sh -lc \
  "PGPASSWORD='$POSTGRES_PASSWORD' pg_dump -U '$POSTGRES_USER' -d '$POSTGRES_DB' --clean --if-exists --no-owner --no-privileges" \
  | gzip > "$output_file"

find "$BACKUP_DIR" -type f -name 'postgres-*.sql.gz' -mtime +"$BACKUP_RETENTION_DAYS" -delete 2>/dev/null || true

echo "backup_created=$output_file"
