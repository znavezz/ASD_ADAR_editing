"""Stop a judged full rebuild. Only --purge removes its worktree, evidence and database."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import socket
import subprocess

from scripts.verify import _db


def retire(name: str, *, purge: bool = False) -> None:
    """Require a finished run that owns its stack and matches its recorded verdict."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ValueError("expected one lowercase run name")
    main = _db.main_checkout()
    if socket.gethostname().split(".")[0] != _db.load_env(main / ".env")["ASD_DB_HOST"]:
        raise ValueError("run on the configured database host")
    settings = _db.config()
    run = Path(settings["VERIFY_ROOT"]) / name
    db = Path(settings["VERIFY_DB_LOCAL"]) / name
    code = run / "code"
    protected = [main]
    for path in (main / ".env", main / ".env.test"):
        if path.is_file() and (data := _db.load_env(path).get("DB_DIR")):
            protected.append((main / data).resolve())
    for directory in (run, db, code):
        if directory.resolve() != directory or not directory.is_dir() or directory.is_mount():
            raise ValueError(f"expected a dedicated, absolute directory without symlinks: {directory}")
        if any(directory.is_relative_to(p) or p.is_relative_to(directory) for p in protected):
            raise ValueError("path overlaps the main checkout or a protected database")
    if (db.is_relative_to(run) or run.is_relative_to(db)
            or not (run / "db").is_symlink() or (run / "db").readlink() != db):
        raise ValueError("run and database paths do not match the layout of a full rebuild")
    env_file = run / "verify.env"
    verdict_file = run / "verdict.json"
    started, done = run / "run.started", run / "run.done"
    if any(p.is_symlink() or not p.is_file() for p in (env_file, started, done, verdict_file)):
        raise ValueError("expected verify.env, run.started, run.done and verdict.json")
    if (started.stat().st_mtime_ns > done.stat().st_mtime_ns
            or not re.match(r"^exit=[0-9]+(\n|$)", done.read_text())):
        raise ValueError("the latest run has no exit status")
    project = f"asd_adar_verify_{name}"
    env = _db.load_env(env_file)
    if env.get("COMPOSE_PROJECT_NAME") != project or env.get("DB_DIR") != str(db):
        raise ValueError("this run does not own its stack")
    for other in run.parent.glob("*/verify.env"):
        if other != env_file:
            peer = _db.load_env(other)
            if peer.get("COMPOSE_PROJECT_NAME") == project or peer.get("DB_DIR") == str(db):
                raise ValueError("another run references this stack")

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=code, text=True).strip()

    if (not (code / ".git").is_file() or Path(git("rev-parse", "--show-toplevel")) != code
            or Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) != main / ".git"
            or git("branch", "--show-current") or git("status", "--porcelain")):
        raise ValueError("expected a clean detached worktree of this repository")
    verdict = json.loads(verdict_file.read_text())
    if (not isinstance(verdict, dict) or verdict.get("name") != name
            or verdict.get("sha") != git("rev-parse", "HEAD") or type(verdict.get("passed")) is not bool
            or verdict_file.stat().st_mtime_ns < done.stat().st_mtime_ns):
        raise ValueError("verdict does not match the finished run")

    subprocess.run(["docker", "compose", "-p", project, "--env-file", env_file,
                    "-f", code / "docker-compose.yml", "down"], cwd=code, check=True)
    if purge:
        subprocess.run(["git", "worktree", "remove", code], cwd=main, check=True)
        shutil.rmtree(db)
        shutil.rmtree(run)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--purge", action="store_true", help="delete the judged run and its database after stopping it")
    args = parser.parse_args()
    try:
        retire(args.name, purge=args.purge)
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"could not retire {args.name}: {exc}\n")


if __name__ == "__main__":
    main()
