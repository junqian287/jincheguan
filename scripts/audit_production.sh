#!/bin/sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"

cd "$PROJECT_ROOT"

errors=0
warnings=0

ok() {
  printf 'OK: %s\n' "$*"
}

warn() {
  warnings=$((warnings + 1))
  printf 'WARN: %s\n' "$*" >&2
}

fail() {
  errors=$((errors + 1))
  printf 'ERROR: %s\n' "$*" >&2
}

is_loopback_host() {
  case "$1" in
    127.0.0.1|::1|localhost)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

is_placeholder_value() {
  case "$1" in
    *'{{'*|*'}}'*)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

check_required_env_file() {
  if [ ! -f "$PROJECT_ROOT/.env" ]; then
    fail ".env not found in project root"
    return
  fi

  set -a
  # shellcheck disable=SC1091
  . "$PROJECT_ROOT/.env"
  set +a
  ok ".env loaded"
}

check_env_value() {
  if [ "${ENVIRONMENT:-}" = "production" ]; then
    ok "ENVIRONMENT=production"
  else
    fail "ENVIRONMENT should be production, current value is '${ENVIRONMENT:-unset}'"
  fi

  if [ "${AUTH_COOKIE_SECURE:-}" = "true" ]; then
    ok "AUTH_COOKIE_SECURE=true"
  else
    fail "AUTH_COOKIE_SECURE should be true in production"
  fi

  if [ "${TRUST_PROXY_HEADERS:-}" = "true" ]; then
    ok "TRUST_PROXY_HEADERS=true"
  else
    warn "TRUST_PROXY_HEADERS should usually be true behind Nginx"
  fi

  if [ "${PUBLIC_REGISTRATION_ENABLED:-}" = "false" ]; then
    ok "PUBLIC_REGISTRATION_ENABLED=false"
  else
    fail "PUBLIC_REGISTRATION_ENABLED must be false"
  fi

  if [ -n "${PLATFORM_ADMIN_USER_IDS:-}" ]; then
    ok "PLATFORM_ADMIN_USER_IDS is set"
  else
    fail "PLATFORM_ADMIN_USER_IDS is required"
  fi

  if [ "${AUTH_PROVIDER:-}" = "supabase" ]; then
    ok "AUTH_PROVIDER=supabase"
  else
    fail "AUTH_PROVIDER must be supabase in production"
  fi

  if is_placeholder_value "${SUPABASE_API_URL:-}" || is_placeholder_value "${SUPABASE_AUTH_URL:-}"; then
    fail "SUPABASE_API_URL or SUPABASE_AUTH_URL still contains a template placeholder"
  elif [ -n "${SUPABASE_API_URL:-}" ] || [ -n "${SUPABASE_AUTH_URL:-}" ]; then
    ok "Supabase Auth URL is configured"
  else
    fail "SUPABASE_API_URL or SUPABASE_AUTH_URL is required"
  fi

  if is_placeholder_value "${SUPABASE_ANON_KEY:-}"; then
    fail "SUPABASE_ANON_KEY still contains a template placeholder"
  elif [ -n "${SUPABASE_ANON_KEY:-}" ]; then
    ok "SUPABASE_ANON_KEY is configured"
  else
    fail "SUPABASE_ANON_KEY is required"
  fi

  if is_placeholder_value "${SUPABASE_SERVICE_ROLE_KEY:-}"; then
    fail "SUPABASE_SERVICE_ROLE_KEY still contains a template placeholder"
  elif [ -n "${SUPABASE_SERVICE_ROLE_KEY:-}" ]; then
    ok "SUPABASE_SERVICE_ROLE_KEY is configured"
  else
    fail "SUPABASE_SERVICE_ROLE_KEY is required"
  fi

  case "${CORS_ORIGINS:-}" in
    *localhost*|*127.0.0.1*)
      fail "CORS_ORIGINS should contain only the production HTTPS domain"
      ;;
    "")
      fail "CORS_ORIGINS is empty"
      ;;
    *)
      ok "CORS_ORIGINS does not include localhost"
      ;;
  esac
  if printf '%s' "${CORS_ORIGINS:-}" | grep -q '\*'; then
    fail "CORS_ORIGINS should not contain wildcard '*'"
  fi

  case "${NEXT_PUBLIC_API_BASE_URL:-}" in
    https://*)
      ok "NEXT_PUBLIC_API_BASE_URL uses HTTPS"
      ;;
    *)
      warn "NEXT_PUBLIC_API_BASE_URL should be the production HTTPS domain"
      ;;
  esac

  case "${S3_PUBLIC_ENDPOINT_URL:-}" in
    https://*)
      ok "S3_PUBLIC_ENDPOINT_URL uses HTTPS"
      ;;
    *)
      warn "S3_PUBLIC_ENDPOINT_URL should be the production HTTPS domain"
      ;;
  esac
}

check_secret_value() {
  if is_placeholder_value "${POSTGRES_PASSWORD:-}"; then
    fail "POSTGRES_PASSWORD still contains a template placeholder"
  elif [ "${POSTGRES_PASSWORD:-erp_secret}" = "erp_secret" ]; then
    fail "POSTGRES_PASSWORD still uses the default value"
  elif [ "${#POSTGRES_PASSWORD}" -lt 24 ]; then
    warn "POSTGRES_PASSWORD is shorter than 24 characters"
  else
    ok "POSTGRES_PASSWORD is not the default"
  fi

  if is_placeholder_value "${MINIO_ROOT_USER:-}"; then
    fail "MINIO_ROOT_USER still contains a template placeholder"
  elif [ "${MINIO_ROOT_USER:-minioadmin}" = "minioadmin" ]; then
    fail "MINIO_ROOT_USER still uses the default value"
  else
    ok "MINIO_ROOT_USER is not the default"
  fi

  if is_placeholder_value "${MINIO_ROOT_PASSWORD:-}"; then
    fail "MINIO_ROOT_PASSWORD still contains a template placeholder"
  elif [ "${MINIO_ROOT_PASSWORD:-minioadmin}" = "minioadmin" ]; then
    fail "MINIO_ROOT_PASSWORD still uses the default value"
  elif [ "${#MINIO_ROOT_PASSWORD}" -lt 24 ]; then
    warn "MINIO_ROOT_PASSWORD is shorter than 24 characters"
  else
    ok "MINIO_ROOT_PASSWORD is not the default"
  fi

  if is_placeholder_value "${SECRET_KEY:-}"; then
    fail "SECRET_KEY still contains a template placeholder"
  elif [ "${SECRET_KEY:-change_me_in_production}" = "change_me_in_production" ]; then
    fail "SECRET_KEY still uses the default value"
  elif [ "${#SECRET_KEY}" -lt 32 ]; then
    fail "SECRET_KEY is shorter than 32 characters"
  else
    ok "SECRET_KEY length looks safe"
  fi

  if is_placeholder_value "${PII_FERNET_KEYS:-}"; then
    fail "PII_FERNET_KEYS still contains a template placeholder"
  elif [ -n "${PII_FERNET_KEYS:-}" ]; then
    ok "PII_FERNET_KEYS is configured"
  else
    warn "PII_FERNET_KEYS is empty; encrypted PII fields need a durable production key"
  fi

  if is_placeholder_value "${INITIAL_ADMIN_USERNAME:-}"; then
    fail "INITIAL_ADMIN_USERNAME still contains a template placeholder"
  elif [ -z "${INITIAL_ADMIN_USERNAME:-}" ]; then
    fail "INITIAL_ADMIN_USERNAME is empty; production must not reuse the local admin account"
  elif [ "${INITIAL_ADMIN_USERNAME}" = "admin" ]; then
    fail "INITIAL_ADMIN_USERNAME still uses the local default account"
  else
    ok "INITIAL_ADMIN_USERNAME is not the local default"
  fi

  if is_placeholder_value "${INITIAL_ADMIN_PASSWORD:-}"; then
    fail "INITIAL_ADMIN_PASSWORD still contains a template placeholder"
  elif [ -z "${INITIAL_ADMIN_PASSWORD:-}" ]; then
    fail "INITIAL_ADMIN_PASSWORD is empty; production migrations cannot rotate the default admin password"
  elif [ "${INITIAL_ADMIN_PASSWORD}" = "admin123" ]; then
    fail "INITIAL_ADMIN_PASSWORD still uses the local default password"
  elif [ "${#INITIAL_ADMIN_PASSWORD}" -lt 12 ]; then
    fail "INITIAL_ADMIN_PASSWORD is shorter than 12 characters"
  else
    ok "INITIAL_ADMIN_PASSWORD is not the local default"
  fi
}

check_service_state() {
  service="$1"
  cid="$(docker compose ps -a -q "$service" 2>/dev/null || true)"
  if [ -z "$cid" ]; then
    fail "compose service '$service' has no container"
    return
  fi

  state="$(docker inspect "$cid" --format '{{.State.Status}}' 2>/dev/null || true)"
  health="$(docker inspect "$cid" --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' 2>/dev/null || true)"

  if [ "$state" = "running" ]; then
    if [ "$health" = "healthy" ] || [ "$health" = "none" ]; then
      ok "service '$service' is running ($health)"
    else
      warn "service '$service' is running but health is '$health'"
    fi
  else
    fail "service '$service' is not running; state is '$state'"
  fi
}

check_port_bindings() {
  service="$1"
  cid="$(docker compose ps -a -q "$service" 2>/dev/null || true)"
  if [ -z "$cid" ]; then
    return
  fi

  bindings="$(
    docker inspect "$cid" \
      --format '{{range $port, $items := .HostConfig.PortBindings}}{{range $items}}{{printf "%s|%s|%s\n" $port .HostIp .HostPort}}{{end}}{{end}}' \
      2>/dev/null || true
  )"

  if [ -z "$bindings" ]; then
    warn "service '$service' has no host port bindings"
    return
  fi

  while IFS='|' read -r container_port host_ip host_port; do
    [ -n "$container_port" ] || continue
    if is_loopback_host "$host_ip"; then
      ok "service '$service' binds $container_port to $host_ip:$host_port"
    else
      fail "service '$service' binds $container_port to '${host_ip:-all interfaces}':$host_port"
    fi
  done <<EOF_BINDINGS
$bindings
EOF_BINDINGS
}

check_recent_backup() {
  pattern="$1"
  label="$2"
  backup_dir="${BACKUP_DIR:-./backups}"

  if [ ! -d "$backup_dir" ]; then
    fail "backup directory '$backup_dir' does not exist"
    return
  fi

  if find "$backup_dir" -maxdepth 1 -type f -name "$pattern" -mtime -2 2>/dev/null | grep -q .; then
    ok "recent $label backup exists in $backup_dir"
  else
    warn "no $label backup newer than 48 hours found in $backup_dir"
  fi
}

check_backup_cron() {
  cron="$(crontab -l 2>/dev/null || true)"
  if printf '%s\n' "$cron" | grep -q 'backup_postgres.sh'; then
    ok "crontab includes backup_postgres.sh"
  else
    warn "current user's crontab does not include backup_postgres.sh"
  fi

  if printf '%s\n' "$cron" | grep -q 'backup_minio.sh'; then
    ok "crontab includes backup_minio.sh"
  else
    warn "current user's crontab does not include backup_minio.sh"
  fi
}

check_required_env_file
check_env_value
check_secret_value

for service in db redis minio backend frontend; do
  check_service_state "$service"
done

for service in db redis minio backend frontend; do
  check_port_bindings "$service"
done

check_recent_backup 'postgres-*.sql.gz' "PostgreSQL"
check_recent_backup 'minio-*.tar.gz' "MinIO"
check_backup_cron

printf '\nsummary: errors=%s warnings=%s\n' "$errors" "$warnings"

if [ "$errors" -gt 0 ]; then
  exit 1
fi
