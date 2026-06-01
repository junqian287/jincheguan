# 自托管 Docker 部署（旧 MinIO 方案）

当前阿里云 ECS + RDS Supabase/PostgreSQL + OSS 部署请优先看 [deploy/aliyun/README.md](aliyun/README.md)。本文件保留给“单机自托管 PostgreSQL + MinIO”的旧部署形态，不代表当前阿里云生产推荐方案。

## Runtime Shape

- Docker Compose runs PostgreSQL, Redis, MinIO, FastAPI, and Next.js.
- Nginx exposes only `80` and `443`.
- Compose service ports bind to `127.0.0.1` so database, Redis, MinIO, API, and frontend are not directly public.
- Public traffic routes through one HTTPS domain:
  - `/` -> Next.js frontend
  - `/api/` -> FastAPI backend
  - `/erp-assets/` -> MinIO bucket path-style URLs

## Required Server Files

- `.env`: copy from `deploy/production.env.example` and replace placeholders.
- `/etc/nginx/sites-available/jincheguan`: render from `deploy/nginx/jincheguan.conf.template`.

## Start

```bash
docker compose --profile full up -d --build
docker compose --profile full ps
curl -f http://127.0.0.1:8001/health
```

## Production Audit

Run the read-only audit after changing `.env`, restarting services, or setting up a new server:

```bash
./scripts/audit_production.sh
```

The audit checks production env values, service health, host port bindings, recent PostgreSQL and MinIO backups, and backup cron entries. For the current Aliyun OSS deployment, uploaded assets are protected through OSS bucket settings rather than this MinIO backup check.

## First Login

Production must use a separate initial administrator from local development:

- Set `INITIAL_ADMIN_USERNAME` to a production-only account name, not `admin`.
- Set `INITIAL_ADMIN_PASSWORD` to a strong production-only password, not `admin123`.
- Set `PLATFORM_ADMIN_USER_IDS` to the platform operator user id list. The seeded initial admin keeps id `4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100`.
- If a production database still contains the local default password, migration `0058` rotates it before the backend starts. If these variables are missing, migration fails instead of allowing the default password online.
- Public self-registration is disabled. New customer companies must be opened from the platform admin page.

## Backup

```bash
./scripts/backup_postgres.sh
./scripts/backup_minio.sh
```

Both scripts auto-load `.env` from the project root. PostgreSQL backups alone do not include uploaded images or attachments. In this self-hosted MinIO shape, keep MinIO backups enabled too; in the current Aliyun shape, uploaded assets live in OSS and should be protected by OSS versioning/lifecycle/replication policy instead.

To keep an off-server copy for this legacy self-hosted shape, configure `coscli` with a least-privilege Tencent Cloud CAM key and then upload local backup files to COS:

```bash
./scripts/sync_backups_to_cos.sh
```

The upload script keeps `BACKUP_DIR/.cos-uploaded.sha256` locally and skips files that were already uploaded with the same content.

Required `.env` values:

```env
COSCLI_CONFIG_PATH=/home/ubuntu/.cos.yaml
COS_BACKUP_BUCKET_ALIAS=jincheguan-backup
COS_BACKUP_PREFIX=jincheguan/production/backups
```

Use a private COS bucket, enable versioning/lifecycle retention in Tencent Cloud, and grant the CAM key access only to this backup bucket.

Recommended cron entries:

```cron
15 2 * * * ubuntu cd /opt/jincheguan && ./scripts/backup_postgres.sh >> /opt/jincheguan/backups/backup.log 2>&1 && ./scripts/verify_postgres_backup.sh >> /opt/jincheguan/backups/backup.log 2>&1
35 2 * * * ubuntu cd /opt/jincheguan && ./scripts/backup_minio.sh >> /opt/jincheguan/backups/backup.log 2>&1
50 2 * * * ubuntu cd /opt/jincheguan && ./scripts/sync_backups_to_cos.sh >> /opt/jincheguan/backups/cos-upload.log 2>&1
```

## Certificate Renewal

When using Certbot with `certonly --webroot`, add a deploy hook so renewed certificates are loaded by Nginx:

```bash
sudo tee /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh >/dev/null <<'EOF'
#!/bin/sh
set -eu
systemctl reload nginx
EOF
sudo chmod 755 /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
sudo certbot renew --dry-run --no-random-sleep-on-renew
```

## Nginx Compression

The default Ubuntu Nginx config enables gzip only for HTML. Add text asset types so Next.js JavaScript/CSS and API JSON responses are compressed:

```nginx
gzip_vary on;
gzip_proxied any;
gzip_comp_level 5;
gzip_min_length 1024;
gzip_types
    text/plain
    text/css
    text/javascript
    application/javascript
    application/json
    application/xml
    application/rss+xml
    image/svg+xml;
```
