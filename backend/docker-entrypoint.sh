#!/bin/sh
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "[backend] applying database migrations..."
  alembic upgrade head
fi

echo "[backend] starting uvicorn..."
if [ "${UVICORN_RELOAD:-false}" = "true" ]; then
  exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
fi

if [ "${UVICORN_WORKERS:-1}" -gt 1 ]; then
  exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${UVICORN_WORKERS}"
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000
