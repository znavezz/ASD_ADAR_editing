"""The documented entry points must actually start.

`scripts/run_pipeline.py` was unrunnable for the whole of the directory
reorganisation: it imports `helpers`, which moved into `pipeline/`, and nothing
put that directory on `sys.path` outside pytest's own conftest. Parse checks and
the rest of the suite all passed, because nothing invoked the script. These tests
invoke it.
"""
import re
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLISHED = "asd_adar_postgres"   # the container both scripts protect unless told otherwise


def _run(*args):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), *args],
        capture_output=True, text=True, cwd=ROOT, timeout=180,
    )


def test_runner_starts_and_reports_its_options():
    """--help must succeed, which requires every module-level import to resolve."""
    r = _run("--help")
    assert r.returncode == 0, f"entry point does not start:\n{r.stderr}"
    assert "--env-file" in r.stdout
    assert "--start_from" in r.stdout


def test_runner_refuses_a_missing_env_file():
    """The env file names the database written to, so a bad one must stop the run."""
    r = _run("--env-file", "does-not-exist.env")
    assert r.returncode != 0
    assert "env file not found" in (r.stderr + r.stdout)


def test_reset_db_script_is_valid_shell():
    r = subprocess.run(["bash", "-n", str(ROOT / "reset_db.sh")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_reset_db_exports_its_environment():
    """The env file must reach child processes, not just the shell.

    `docker compose` does not see unexported shell variables; it reads ./.env
    itself. Sourcing .env.test without exporting truncated the test database while
    resolving COMPOSE_PROJECT_NAME to the production project, so `docker compose
    down` targeted the wrong stack. `set -a` around the source is what prevents it.
    """
    text = (ROOT / "reset_db.sh").read_text()
    source_at = text.index('source "$ENV_FILE"')
    assert "set -a" in text[:source_at], "env file is sourced without being exported"
    assert "set +a" in text[source_at:], "allexport is never turned back off"


def test_shell_entry_points_are_executable():
    """A script the README invokes as ./name must carry the executable bit in git.

    reset_db.sh was committed 100644, so the documented `./reset_db.sh` failed with
    Permission denied in every fresh clone. The bit lives in the index, not just on
    disk, so chmod alone does not fix it for anyone else.
    """
    import stat
    for rel in ("reset_db.sh", "figures/Lit_Search/06_mode_b_audit_runner_ver2.sh"):
        mode = (ROOT / rel).stat().st_mode
        assert mode & stat.S_IXUSR, f"{rel} is not executable"


def _names_the_published_database(tmp_path):
    """An env file of the test's own that names the published container and this host, with
    every directory under `tmp_path`, and a `docker` that only records what it is asked.

    The two tests below used to pass the real `.env`. They passed because the guard refused,
    so the only thing between the test and a full teardown of the published database was the
    code under test. Here a guard that failed could empty a temporary folder and nothing else.
    """
    bin_dir, log = tmp_path / "bin", tmp_path / "docker.log"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(f'#!/bin/bash\necho "$*" >> "{log}"\nexit 0\n')
    (bin_dir / "docker").chmod(0o755)
    log.write_text("")
    kept = {}
    for key, name in (("WORK_DIR", "work"), ("DB_DIR", "db"), ("POSTGRES_DIR", "db/postgres"), ("OUTPUT_DIR", "out")):
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
        kept[key] = tmp_path / name / "kept.txt"
        kept[key].write_text("x")
    lines = {"POSTGRES_DOCKER_CONTAINER": PUBLISHED, "POSTGRES_DB": "published", "POSTGRES_USER": "u",
             "HASURA_DOCKER_CONTAINER": "published_hasura", "ASD_DB_HOST": socket.gethostname().split(".")[0],
             **{key: path.parent for key, path in kept.items()}}
    env_file = tmp_path / "published.env"
    env_file.write_text("".join(f"{k}={v}\n" for k, v in lines.items()))
    # nothing of the caller's shell reaches the script: no opt-in, no other stack's directories
    environment = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)}
    return env_file, environment, log, list(kept.values())


def test_reset_refuses_the_published_database(tmp_path):
    """Naming the published database must not be enough to delete it.

    --before 1 is a full teardown that removes the PostgreSQL data directory. The
    default target is the scratch stack, so this asks for the published one by name and
    asserts that asking is still refused without the opt-in, before anything is touched.
    """
    env_file, environment, log, kept = _names_the_published_database(tmp_path)
    r = subprocess.run(
        ["bash", str(ROOT / "reset_db.sh"), "--before", "1", "--env-file", str(env_file)],
        capture_output=True, text=True, cwd=ROOT, timeout=120, env=environment)
    assert r.returncode != 0, "a full reset of the published database was not refused"
    assert f"{PUBLISHED} is the published database" in r.stderr
    asked = log.read_text().splitlines()
    assert asked in ([], ["compose config"]), f"docker was asked for more than the stack's name: {asked}"
    assert all(path.exists() for path in kept)


def test_destructive_entry_points_default_to_the_scratch_stack():
    """Both the reset and the pipeline write. Their default target must be the test
    stack, not the database that produced the manuscript."""
    assert 'ASD_ENV_FILE:-.env.test' in (ROOT / "reset_db.sh").read_text()
    assert '"ASD_ENV_FILE", ".env.test"' in (ROOT / "scripts" / "run_pipeline.py").read_text()


def test_pipeline_refuses_to_write_to_the_published_database(tmp_path):
    env_file, environment, log, kept = _names_the_published_database(tmp_path)
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--env-file", str(env_file)],
        capture_output=True, text=True, cwd=ROOT, timeout=180, env=environment)
    assert r.returncode != 0
    assert f"{PUBLISHED} is the published database" in (r.stderr + r.stdout)
    assert log.read_text() == "", "docker was asked for something before the refusal"
    assert all(path.exists() for path in kept)


def test_reset_wait_loop_survives_set_e():
    """`((i++))` returns the pre-increment value, so at i=0 it exits 1 and `set -e`
    kills the script. The container-start path died on its first iteration and had
    therefore never worked."""
    code = [l for l in (ROOT / "reset_db.sh").read_text().splitlines()
            if not l.lstrip().startswith("#")]
    offenders = [l for l in code if "((i++))" in l or "((j++))" in l]
    assert not offenders, f"post-increment in a set -e script aborts at 0: {offenders}"


def test_table_export_starts():
    """`export_tables.py` is the third script README.md names, and it was broken.

    It resolved the repository root with a single `.parent`, which is `scripts/`,
    so it looked for `scripts/.env`, did not find it, and raised at import. The
    script is the sole producer of TableS1-S3: three of the artifacts
    `verify_counts.py` checksums, and the source of every statistic decision 0004
    verifies. The artifacts on disk predate the move into `scripts/`, so their
    checksums kept matching while the code that writes them could not run.

    This is the same failure this module was created for, in the one entry point
    it did not cover.
    """
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "export_tables.py"), "--help"],
        capture_output=True, text=True, cwd=ROOT, timeout=180,
    )
    assert r.returncode == 0, f"entry point does not start:\n{r.stderr}"
    assert "--out-dir" in r.stdout


def test_count_verifier_starts():
    """`verify_counts.py` is the oracle. It must start without a database.

    `verify` mode reads the published database, so the only offline check is that
    every module-level import resolves and the argument parser builds.
    """
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "verify_counts.py"), "--help"],
        capture_output=True, text=True, cwd=ROOT, timeout=180,
    )
    assert r.returncode == 0, f"entry point does not start:\n{r.stderr}"
    assert "capture" in r.stdout and "verify" in r.stdout


def test_every_script_the_readme_names_is_covered_here():
    """A new documented entry point must arrive with a test that starts it.

    The gap above existed because the README gained a script and this file did
    not. Reading the README is what closes that loop.
    """
    row = [l for l in (ROOT / "README.md").read_text().splitlines()
           if "`scripts/`" in l]
    assert row, "README no longer describes scripts/; update this test"
    named = set(re.findall(r"(\w+\.py)", row[0]))
    covered = set(re.findall(r'"(\w+\.py)"', Path(__file__).read_text()))
    assert named <= covered, f"documented but never started here: {named - covered}"


def _off_host_env(tmp_path, **extra):
    """A minimal env file naming the scratch stack and a database host that is not this one."""
    lines = {"POSTGRES_DOCKER_CONTAINER": "asd_adar_postgres_test", "POSTGRES_DB": "scratch",
             "HASURA_DOCKER_CONTAINER": "asd_adar_hasura_test", "ASD_DB_HOST": "not-this-host", **extra}
    f = tmp_path / "off_host.env"
    f.write_text("".join(f"{k}={v}\n" for k, v in lines.items()))
    return f


def test_pipeline_refuses_off_the_database_host(tmp_path):
    """Phase 2 writes through `docker exec`, which only sees this machine's containers.

    Run on the wrong host it would fail, or find a second copy of the stack. The guard
    fires before any stage runs, so the minimal env file is enough to reach it.
    """
    r = _run("--env-file", str(_off_host_env(tmp_path)))
    assert r.returncode != 0
    assert "database runs on not-this-host" in (r.stderr + r.stdout)


def test_reset_refuses_off_the_database_host(tmp_path):
    """A reset runs `docker compose`; on the wrong host that starts a second stack."""
    r = subprocess.run(
        ["bash", str(ROOT / "reset_db.sh"), "--before", "3", "--env-file", str(_off_host_env(tmp_path))],
        capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert r.returncode != 0
    assert "database runs on not-this-host" in r.stderr


def test_compose_refuses_to_start_postgres_off_the_database_host():
    """The compose file itself must carry the guard, so a stray `docker compose up` on
    another host cannot open the shared data directory. Its behaviour was checked on
    both hosts with a throwaway stack (docs/decisions/0006); this pins that it is still
    there."""
    text = (ROOT / "docker-compose.yml").read_text()
    assert "/etc/hostname:/run/host_hostname:ro" in text
    assert "${ASD_DB_HOST:?" in text
    assert "exec docker-entrypoint.sh postgres" in text


def test_reset_kills_rather_than_stops_stale_containers():
    """A clean stop writes a checkpoint, which corrupts a directory another live server
    is using. SIGKILL discards that instance's buffers unwritten."""
    code = [l for l in (ROOT / "reset_db.sh").read_text().splitlines() if not l.lstrip().startswith("#")]
    assert not [l for l in code if "docker stop" in l], "reset_db.sh stops containers; it must kill them"
