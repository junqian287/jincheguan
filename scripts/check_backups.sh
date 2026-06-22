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
CHECK_MINIO_BACKUPS="${CHECK_MINIO_BACKUPS:-auto}"

file_mtime_epoch() {
  if stat -c %Y "$1" >/dev/null 2>&1; then
    stat -c %Y "$1"
  else
    stat -f %m "$1"
  fi
}

sha256_check() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum -c "$1"
  else
    shasum -a 256 -c "$1"
  fi
}

should_check_minio_backup() {
  case "$CHECK_MINIO_BACKUPS" in
    true)
      return 0
      ;;
    false)
      return 1
      ;;
    auto)
      if [ "${AUDIT_DEPLOYMENT_MODE:-}" = "self-hosted" ]; then
        return 0
      fi
      if [ -d "$BACKUP_DIR" ] && find "$BACKUP_DIR" -maxdepth 1 -type f -name 'minio-*.tar.gz' 2>/dev/null | grep -q .; then
        return 0
      fi
      return 1
      ;;
    *)
      echo "CHECK_MINIO_BACKUPS must be auto, true, or false" >&2
      return 2
      ;;
  esac
}

check_latest() {
  label="$1"
  pattern="$2"
  max_age_hours="$3"

  if [ ! -d "$BACKUP_DIR" ]; then
    echo "${label}_backup_missing=1"
    return 1
  fi

  latest="$(find "$BACKUP_DIR" -maxdepth 1 -type f -name "$pattern" 2>/dev/null | sort | tail -n 1)"
  if [ -z "$latest" ]; then
    echo "${label}_backup_missing=1"
    return 1
  fi

  age_seconds="$(( $(date +%s) - $(file_mtime_epoch "$latest") ))"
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
    (cd "$checksum_dir" && sha256_check "$checksum_base")
  fi
}

status=0
check_latest "postgres" "postgres-*.sql.gz" "$MAX_POSTGRES_BACKUP_AGE_HOURS" || status=1
if should_check_minio_backup; then
  check_latest "minio" "minio-*.tar.gz" "$MAX_MINIO_BACKUP_AGE_HOURS" || status=1
else
  minio_decision_status="$?"
  if [ "$minio_decision_status" -eq 2 ]; then
    status=1
  else
    echo "minio_backup_skipped=1"
  fi
fi

exit "$status"
