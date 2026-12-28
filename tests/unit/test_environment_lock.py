"""`make lock` rewrites `environment.lock.txt`, as `environment.yml` and the file itself say.

Both named a command the Makefile did not have. `scripts/lock_environment.py` is that command:
it reads the conda records and the installed distributions of the interpreter that runs it,
with no `conda` or `pip` on the path, and writes the file in the committed layout, so that
regenerating it in an unchanged environment changes nothing.
"""
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "environment.lock.txt"

_spec = importlib.util.spec_from_file_location("lock_environment", ROOT / "scripts" / "lock_environment.py")
assert _spec and _spec.loader
lock_environment = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lock_environment)


def _committed() -> tuple[list[str], list[tuple[str, str]]]:
    conda, pip = [], []
    for line in LOCK.read_text().splitlines():
        if line.startswith("# pip: "):
            name, version = line[len("# pip: "):].split("==")
            pip.append((name, version))
        elif line and not line.startswith("#"):
            conda.append(line)
    return conda, pip


def test_the_committed_lock_file_is_in_the_layout_the_script_writes() -> None:
    """Byte for byte: a regenerated file differs from the committed one only where a package does."""
    conda, pip = _committed()
    assert (len(conda), len(pip)) == (287, 14)
    assert lock_environment.render(conda, pip) == LOCK.read_text()


def test_the_conda_records_are_read_from_the_environment_itself(tmp_path: Path) -> None:
    meta = tmp_path / "conda-meta"
    meta.mkdir()
    (meta / "zlib-1.3-h1_0.json").write_text(json.dumps({"name": "zlib", "version": "1.3", "build": "h1_0"}))
    (meta / "_openmp_mutex-4.5-20_gnu.json").write_text(json.dumps({"name": "_openmp_mutex", "version": "4.5", "build": "20_gnu"}))
    (meta / "zlib-ng-2.3-h2_0.json").write_text(json.dumps({"name": "zlib-ng", "version": "2.3", "build": "h2_0"}))
    (meta / "history").write_text("not a record\n")
    assert lock_environment.conda_records(tmp_path) == [
        "_openmp_mutex=4.5=20_gnu", "zlib=1.3=h1_0", "zlib-ng=2.3=h2_0"], "by package name, as conda lists them"


def test_an_interpreter_outside_a_conda_environment_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="not a conda environment"):
        lock_environment.conda_records(tmp_path)


def test_a_distribution_is_pip_only_when_no_conda_package_has_its_name() -> None:
    """Names are compared lower-cased and otherwise as written, which is how the committed file was made.

    So a conda package under another spelling (importlib-metadata) does not cover the distribution
    it provides (importlib_metadata), and that distribution is listed too: installing it again
    with `--no-deps` changes nothing.
    """
    conda = ["importlib-metadata=8.8.0=pyhd8ed1ab_0", "pyyaml=6.0.3=py310h_0"]
    installed = [("pytest-cov", "7.1.0"), ("PyYAML", "6.0.3"), ("importlib_metadata", "8.8.0"), ("coverage", "7.15.2")]
    assert lock_environment.pip_only(conda, installed) == [
        ("coverage", "7.15.2"), ("importlib_metadata", "8.8.0"), ("pytest-cov", "7.1.0")]


def test_the_header_counts_what_follows() -> None:
    text = lock_environment.render(["pyyaml=6.0.3=py310h_0"], [("pytest", "9.1.1")])
    assert "# conda: 1  pip-only: 1\n" in text
    assert text.endswith("# pip: pytest==9.1.1\n")


def test_the_lock_is_written_where_it_is_told_to(tmp_path: Path) -> None:
    meta = tmp_path / "env" / "conda-meta"
    meta.mkdir(parents=True)
    (meta / "zlib-1.3-h1_0.json").write_text(json.dumps({"name": "zlib", "version": "1.3", "build": "h1_0"}))
    out = tmp_path / "lock.txt"
    assert lock_environment.main(["--prefix", str(tmp_path / "env"), "--output", str(out)]) == 0
    written = out.read_text()
    assert "\nzlib=1.3=h1_0\n" in written and "# conda: 1  pip-only: 0\n" in written


@pytest.mark.skipif(shutil.which("make") is None, reason="needs make")
def test_the_command_the_environment_files_name_exists() -> None:
    for name in ("environment.yml", "environment.lock.txt"):
        assert "make lock" in (ROOT / name).read_text(), f"{name} no longer names the command"
    dry = subprocess.run(["make", "-n", "lock", "PYTHON=the-interpreter"], capture_output=True, text=True, cwd=ROOT)
    assert dry.returncode == 0, dry.stderr
    # under `make test` the inner make also prints the directory it enters and leaves
    assert "the-interpreter scripts/lock_environment.py" in dry.stdout.splitlines()
