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
COSCLI_BIN="${COSCLI_BIN:-coscli}"
COSCLI_CONFIG_PATH="${COSCLI_CONFIG_PATH:-$HOME/.cos.yaml}"
COSCLI_LOG_DIR="${COSCLI_LOG_DIR:-$BACKUP_DIR/coscli-logs}"
COS_UPLOAD_STATE_FILE="${COS_UPLOAD_STATE_FILE:-$BACKUP_DIR/.cos-uploaded.sha256}"
COS_BACKUP_BUCKET_ALIAS="${COS_BACKUP_BUCKET_ALIAS:-}"
COS_BACKUP_PREFIX="${COS_BACKUP_PREFIX:-jincheguan-erp/production/backups}"

if [ -z "$COS_BACKUP_BUCKET_ALIAS" ]; then
  echo "COS_BACKUP_BUCKET_ALIAS is required" >&2
  exit 1
fi

if ! command -v "$COSCLI_BIN" >/dev/null 2>&1; then
  echo "coscli not found: $COSCLI_BIN" >&2
  exit 1
fi

if [ ! -f "$COSCLI_CONFIG_PATH" ]; then
  echo "coscli config not found: $COSCLI_CONFIG_PATH" >&2
  exit 1
fi

if [ ! -d "$BACKUP_DIR" ]; then
  echo "backup dir not found: $BACKUP_DIR" >&2
  exit 1
fi

umask 077
mkdir -p "$COSCLI_LOG_DIR"
lock_dir="$BACKUP_DIR/.cos-upload.lock"
file_list=""
state_tmp=""
if ! mkdir "$lock_dir" 2>/dev/null; then
  echo "another COS backup upload is already running" >&2
  exit 1
fi

cleanup() {
  if [ -n "$file_list" ]; then
    rm -f "$file_list"
  fi
  if [ -n "$state_tmp" ]; then
    rm -f "$state_tmp"
  fi
  rmdir "$lock_dir" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

prefix="${COS_BACKUP_PREFIX#/}"
prefix="${prefix%/}"
uploaded=0
skipped=0
file_list="$(mktemp "$BACKUP_DIR/.cos-upload-list.XXXXXX")"
state_tmp="$(mktemp "$BACKUP_DIR/.cos-upload-state.XXXXXX")"
touch "$COS_UPLOAD_STATE_FILE"
cp "$COS_UPLOAD_STATE_FILE" "$state_tmp"

find "$BACKUP_DIR" -maxdepth 1 -type f \( \
  -name 'postgres-*.sql.gz' -o \
  -name 'postgres-*.sql.gz.sha256' -o \
  -name 'postgres-*.sql.gz.meta' -o \
  -name 'minio-*.tar.gz' \
\) | sort > "$file_list"

if [ ! -s "$file_list" ]; then
  echo "no backup files found in $BACKUP_DIR" >&2
  exit 1
fi

while IFS= read -r file; do
  base="$(basename -- "$file")"
  file_hash="$(sha256sum "$file" | awk '{ print $1 }')"
  state_line="$file_hash  $base"
  if grep -Fqx "$state_line" "$COS_UPLOAD_STATE_FILE"; then
    skipped=$((skipped + 1))
    echo "skipped=$base"
    continue
  fi

  if [ -n "$prefix" ]; then
    dest="cos://$COS_BACKUP_BUCKET_ALIAS/$prefix/$base"
  else
    dest="cos://$COS_BACKUP_BUCKET_ALIAS/$base"
  fi

  "$COSCLI_BIN" cp "$file" "$dest" \
    --config-path "$COSCLI_CONFIG_PATH" \
    --log-path "$COSCLI_LOG_DIR" \
    --fail-output-path "$COSCLI_LOG_DIR/failures" \
    --process-log-path "$COSCLI_LOG_DIR/process" \
    --err-retry-num 5
  uploaded=$((uploaded + 1))
  if ! grep -Fqx "$state_line" "$state_tmp"; then
    echo "$state_line" >> "$state_tmp"
  fi
  echo "uploaded=$dest"
done < "$file_list"

sort -u "$state_tmp" > "$COS_UPLOAD_STATE_FILE"

echo "uploaded_count=$uploaded"
echo "skipped_count=$skipped"
