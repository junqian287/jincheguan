import os
import shutil
import stat
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]


def test_check_backups_supports_bsd_stat(tmp_path: Path) -> None:
    project = tmp_path / "project"
    scripts_dir = project / "scripts"
    backup_dir = project / "backups"
    scripts_dir.mkdir(parents=True)
    backup_dir.mkdir()
    shutil.copy2(PROJECT_ROOT / "scripts" / "check_backups.sh", scripts_dir / "check_backups.sh")
    (project / ".env").write_text(f"BACKUP_DIR={backup_dir}\n", encoding="utf-8")
    (backup_dir / "postgres-20260611-095500.sql.gz").write_text("postgres", encoding="utf-8")
    (backup_dir / "minio-20260611-095500.tar.gz").write_text("minio", encoding="utf-8")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_stat = fake_bin / "stat"
    fake_stat.write_text(
        """#!/bin/sh
if [ "$1" = "-c" ]; then
  exit 1
fi
if [ "$1" = "-f" ] && [ "$2" = "%m" ]; then
  python3 -c 'import os, sys; print(int(os.path.getmtime(sys.argv[1])))' "$3"
  exit 0
fi
exit 2
""",
        encoding="utf-8",
    )
    fake_stat.chmod(fake_stat.stat().st_mode | stat.S_IXUSR)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}{os.pathsep}{env['PATH']}"
    result = subprocess.run(
        ["sh", str(scripts_dir / "check_backups.sh")],
        cwd=project,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0
    assert "postgres_latest=" in result.stdout
    assert "minio_latest=" in result.stdout


def test_check_backups_skips_minio_by_default_for_oss_deployments(tmp_path: Path) -> None:
    project = tmp_path / "project"
    scripts_dir = project / "scripts"
    backup_dir = project / "backups"
    scripts_dir.mkdir(parents=True)
    backup_dir.mkdir()
    shutil.copy2(PROJECT_ROOT / "scripts" / "check_backups.sh", scripts_dir / "check_backups.sh")
    (project / ".env").write_text(f"BACKUP_DIR={backup_dir}\n", encoding="utf-8")
    (backup_dir / "postgres-20260611-095500.sql.gz").write_text("postgres", encoding="utf-8")

    result = subprocess.run(
        ["sh", str(scripts_dir / "check_backups.sh")],
        cwd=project,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0
    assert "postgres_latest=" in result.stdout
    assert "minio_backup_skipped=1" in result.stdout


def test_check_backups_rejects_invalid_minio_check_mode(tmp_path: Path) -> None:
    project = tmp_path / "project"
    scripts_dir = project / "scripts"
    backup_dir = project / "backups"
    scripts_dir.mkdir(parents=True)
    backup_dir.mkdir()
    shutil.copy2(PROJECT_ROOT / "scripts" / "check_backups.sh", scripts_dir / "check_backups.sh")
    (project / ".env").write_text(
        f"BACKUP_DIR={backup_dir}\nCHECK_MINIO_BACKUPS=maybe\n",
        encoding="utf-8",
    )
    (backup_dir / "postgres-20260611-095500.sql.gz").write_text("postgres", encoding="utf-8")

    result = subprocess.run(
        ["sh", str(scripts_dir / "check_backups.sh")],
        cwd=project,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 1
    assert "CHECK_MINIO_BACKUPS must be auto, true, or false" in result.stderr
