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
MAX_POSTGRES_BACKUP_AGE_HOURS="${MAX_POSTGRES_BACKUP_AGE_HOURS:-30}"
MAX_MINIO_BACKUP_AGE_HOURS="${MAX_MINIO_BACKUP_AGE_HOURS:-30}"

check_latest() {
  label="$1"
  pattern="$2"
  max_age_hours="$3"

  latest="$(find "$BACKUP_DIR" -maxdepth 1 -type f -name "$pattern" | sort | tail -n 1)"
  if [ -z "$latest" ]; then
    echo "${label}_backup_missing=1"
    return 1
  fi

  age_seconds="$(( $(date +%s) - $(stat -c %Y "$latest") ))"
  max_age_seconds="$(( max_age_hours * 3600 ))"
  echo "${label}_latest=$latest"
  echo "${label}_age_hours=$(( age_seconds / 3600 ))"

  if [ "$age_seconds" -gt "$max_age_seconds" ]; then
    echo "${label}_backup_stale=1"
    return 1
  fi

  if [ -f "$latest.sha256" ]; then
    checksum_dir="$(dirname -- "$latest")"
    checksum_base="$(basename -- "$latest.sha256")"
    (cd "$checksum_dir" && sha256sum -c "$checksum_base")
  fi
}

status=0
check_latest "postgres" "postgres-*.sql.gz" "$MAX_POSTGRES_BACKUP_AGE_HOURS" || status=1
check_latest "minio" "minio-*.tar.gz" "$MAX_MINIO_BACKUP_AGE_HOURS" || status=1

exit "$status"
