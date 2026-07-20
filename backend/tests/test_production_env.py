import os
import subprocess
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]


def test_production_compose_preserves_literal_secret_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env.production"
    env_file.write_text(
        "\n".join(
            [
                "POSTGRES_PASSWORD=fake%percent!at@dollar$hash#equals=value",
                "JWT_SECRET='jwt$literal%secret@value#suffix'",
                'ADMIN_PASSWORD="admin$literal%secret@value#suffix"',
                "LLM_API_KEY=sk-a=b$c%20#fragment",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_docker = fake_bin / "docker"
    fake_docker.write_text(
        """#!/usr/bin/env bash
set -Eeuo pipefail
[[ "$POSTGRES_PASSWORD" == 'fake%percent!at@dollar$hash#equals=value' ]]
[[ "$JWT_SECRET" == 'jwt$literal%secret@value#suffix' ]]
[[ "$ADMIN_PASSWORD" == 'admin$literal%secret@value#suffix' ]]
[[ "$LLM_API_KEY" == 'sk-a=b$c%20#fragment' ]]
[[ "$1" == "compose" ]]
[[ "$2" == "--env-file" ]]
[[ "$3" == "/dev/null" ]]
printf 'literal environment preserved\n'
""",
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)

    environment = os.environ.copy()
    for key in ("POSTGRES_PASSWORD", "JWT_SECRET", "ADMIN_PASSWORD", "LLM_API_KEY"):
        environment.pop(key, None)
    environment["PATH"] = f"{fake_bin}:{environment['PATH']}"
    environment["ENV_FILE"] = str(env_file)

    result = subprocess.run(
        [str(ROOT_DIR / "scripts" / "production-compose.sh"), "config", "--quiet"],
        cwd=ROOT_DIR,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout == "literal environment preserved\n"


def test_production_compose_rejects_malformed_env_lines(tmp_path: Path) -> None:
    env_file = tmp_path / ".env.production"
    env_file.write_text("POSTGRES_PASSWORD=valid\nthis is not valid\n", encoding="utf-8")
    environment = os.environ.copy()
    environment["ENV_FILE"] = str(env_file)

    result = subprocess.run(
        [str(ROOT_DIR / "scripts" / "production-compose.sh"), "config", "--quiet"],
        cwd=ROOT_DIR,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "expected KEY=value" in result.stderr
