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
MINIO_VOLUME_NAME="${MINIO_VOLUME_NAME:-}"

umask 077
mkdir -p "$BACKUP_DIR"

timestamp="$(date +%Y%m%d-%H%M%S)"
output_file="$BACKUP_DIR/minio-$timestamp.tar.gz"
container_id="$(docker compose ps -q minio)"
if [ -n "$container_id" ]; then
  mountpoint="$(
    docker inspect "$container_id" \
      --format '{{ range .Mounts }}{{ if eq .Destination "/data" }}{{ .Source }}{{ end }}{{ end }}'
  )"
else
  mountpoint=""
fi

if [ -z "$mountpoint" ] && [ -n "$MINIO_VOLUME_NAME" ]; then
  mountpoint="$(docker volume inspect "$MINIO_VOLUME_NAME" --format '{{ .Mountpoint }}')"
fi

if [ -z "$mountpoint" ] || ! sudo test -d "$mountpoint"; then
  echo "minio data mountpoint not found" >&2
  exit 1
fi

sudo tar -C "$mountpoint" -czf "$output_file" .
sudo chown "$(id -u):$(id -g)" "$output_file"

find "$BACKUP_DIR" -type f -name 'minio-*.tar.gz' -mtime +"$BACKUP_RETENTION_DAYS" -delete 2>/dev/null || true

echo "backup_created=$output_file"
