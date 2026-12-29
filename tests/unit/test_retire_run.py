"""Exercise teardown with a real temporary worktree and a fake Docker executable."""
import json
import os
from pathlib import Path
import socket
import subprocess

import pytest

from scripts.verify import _db, retire_run


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    main = tmp_path / "repo"
    run = tmp_path / "runs" / "trial"
    db = tmp_path / "databases" / "trial"
    run.mkdir(parents=True)
    db.mkdir(parents=True)
    (db / "data").write_text("throwaway")
    (run / "db").symlink_to(db)
    subprocess.run(["git", "init", "-q", str(main)], check=True)
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "fixture", "--allow-empty"], cwd=main, check=True)
    subprocess.run(["git", "worktree", "add", "-q", "--detach", str(run / "code")], cwd=main, check=True)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=main, text=True).strip()
    (main / ".env").write_text(f"ASD_DB_HOST={socket.gethostname().split('.')[0]}\n")
    (run / "verify.env").write_text(f"COMPOSE_PROJECT_NAME=asd_adar_verify_trial\nDB_DIR={db}\n")
    (run / "run.started").write_text("started\n")
    (run / "run.done").write_text("exit=0\n")
    (run / "verdict.json").write_text(json.dumps({"name": "trial", "sha": sha, "passed": True}))
    docker = tmp_path / "docker"
    docker.write_text('#!/bin/sh\necho "$*" >> "$VERIFY_ROOT/docker.log"\nexit "${FAIL:-0}"\n')
    docker.chmod(0o700)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    monkeypatch.setenv("VERIFY_CONF", str(tmp_path / "unused"))
    monkeypatch.setenv("VERIFY_ROOT", str(run.parent))
    monkeypatch.setenv("VERIFY_DB_LOCAL", str(db.parent))
    monkeypatch.setattr(_db, "main_checkout", lambda: main)
    return run


def test_stop_preserves_the_evidence_and_database(run: Path) -> None:
    retire_run.retire("trial")
    assert (run.parent / "docker.log").read_text().strip() == (
        f"compose -p asd_adar_verify_trial --env-file {run}/verify.env -f {run}/code/docker-compose.yml down"
    )
    assert (run / "db/data").is_file() and (run / "verdict.json").is_file()


def test_explicit_purge_removes_only_the_named_run(run: Path) -> None:
    other = run.parent / "other"
    other.mkdir()
    database = (run / "db").resolve()
    retire_run.retire("trial", purge=True)
    assert not database.exists() and not run.exists() and other.is_dir()
    listing = subprocess.check_output(["git", "worktree", "list"], cwd=_db.main_checkout(), text=True)
    assert str(run) not in listing


@pytest.mark.parametrize("case", ["unfinished", "unjudged", "wrong_sha", "shared", "wrong_host",
                                  "other_project", "foreign_link", "dirty", "traversal", "linked_run",
                                  "restarted", "empty_done", "stale_verdict", "protected_db"])
def test_refuse_before_touching_docker_or_data(run: Path, case: str) -> None:
    database = (run / "db").resolve()
    name = "trial"
    if case == "unfinished":
        (run / "run.done").unlink()
    elif case == "unjudged":
        (run / "verdict.json").unlink()
    elif case == "wrong_sha":
        (run / "verdict.json").write_text('{"name":"trial","passed":true,"sha":"other"}')
    elif case == "shared":
        (run.parent / "reuse").mkdir()
        (run.parent / "reuse/verify.env").write_text((run / "verify.env").read_text())
    elif case == "wrong_host":
        (_db.main_checkout() / ".env").write_text("ASD_DB_HOST=wrong-host.invalid\n")
    elif case == "other_project":
        (run / "verify.env").write_text(f"COMPOSE_PROJECT_NAME=other\nDB_DIR={database}\n")
    elif case == "foreign_link":
        (run / "db").unlink()
        (run / "db").symlink_to(database.parent)
    elif case == "dirty":
        (run / "code/untracked").touch()
    elif case == "traversal":
        name = "../runs/trial"
    elif case == "linked_run":
        run.rename(run.parent / "other")
        run.symlink_to(run.parent / "other")
    elif case == "restarted":
        later = (run / "run.done").stat().st_mtime + 60
        os.utime(run / "run.started", (later, later))
    elif case == "empty_done":
        (run / "run.done").write_text("")
        (run / "verdict.json").touch()
    elif case == "stale_verdict":
        os.utime(run / "verdict.json", (1, 1))
    elif case == "protected_db":
        with (_db.main_checkout() / ".env").open("a") as config:
            config.write(f"DB_DIR={database}\n")
    with pytest.raises(ValueError):
        retire_run.retire(name, purge=True)
    assert (database / "data").is_file() and run.exists()
    assert not (run.parent / "docker.log").exists()


def test_failed_stop_preserves_run(run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAIL", "1")
    with pytest.raises(subprocess.CalledProcessError):
        retire_run.retire("trial", purge=True)
    assert (run / "code").is_dir() and (run / "db/data").is_file()
