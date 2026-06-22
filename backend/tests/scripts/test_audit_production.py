import os
import shutil
import stat
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]


def test_audit_production_fails_when_pii_fernet_keys_missing(tmp_path: Path) -> None:
    project = tmp_path / "project"
    scripts_dir = project / "scripts"
    scripts_dir.mkdir(parents=True)
    shutil.copy2(PROJECT_ROOT / "scripts" / "audit_production.sh", scripts_dir / "audit_production.sh")
    (project / ".env").write_text(
        "\n".join(
            [
                "ENVIRONMENT=production",
                "AUTH_COOKIE_SECURE=true",
                "TRUST_PROXY_HEADERS=true",
                "PUBLIC_REGISTRATION_ENABLED=false",
                "PLATFORM_ADMIN_USER_IDS=4d7db27f-1fcb-4a7e-99a8-6a67e3e4c100",
                "AUTH_PROVIDER=supabase",
                "SUPABASE_API_URL=https://supabase.example.com",
                "SUPABASE_ANON_KEY=anon-key",
                "SUPABASE_SERVICE_ROLE_KEY=service-role-key",
                "CORS_ORIGINS=[\"https://erp.example.com\"]",
                "NEXT_PUBLIC_API_BASE_URL=",
                "S3_PUBLIC_ENDPOINT_URL=https://files.example.com",
                "DATABASE_URL=postgresql+asyncpg://erp:strong-prod-password@db.example.com:5432/erp_db",
                "S3_ENDPOINT_URL=https://oss.example.com",
                "S3_ACCESS_KEY=oss-access-key",
                "S3_SECRET_KEY=strong-oss-secret-value",
                "SECRET_KEY=strong-secret-key-with-at-least-32-chars",
                "PII_FERNET_KEYS=",
                "INITIAL_ADMIN_USERNAME=platform-admin",
                "INITIAL_ADMIN_PASSWORD=StrongAdminPass123",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_docker = fake_bin / "docker"
    fake_docker.write_text(
        """#!/bin/sh
case "$1" in
  compose)
    case "$*" in
      *" ps -a -q "*) echo "fake-container"; exit 0 ;;
    esac
    ;;
  inspect)
    case "$*" in
      *".State.Status"*) echo "running"; exit 0 ;;
      *".State.Health"*) echo "none"; exit 0 ;;
      *"HostConfig.PortBindings"*) echo "8000/tcp|127.0.0.1|8001"; exit 0 ;;
    esac
    ;;
esac
exit 0
""",
        encoding="utf-8",
    )
    fake_docker.chmod(fake_docker.stat().st_mode | stat.S_IXUSR)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}{os.pathsep}{env['PATH']}"
    result = subprocess.run(
        ["sh", str(scripts_dir / "audit_production.sh")],
        cwd=project,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    output = result.stdout + result.stderr
    assert result.returncode == 1
    assert "PII_FERNET_KEYS is required" in output
