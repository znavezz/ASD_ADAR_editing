"""`scripts/verify/post_status.sh` re-runs the guard of the pull request it posted for.

After posting `paper-gate/rebuild` it asks GitHub to run the guard check again. It used to take
the first open pull request that contains the commit. When pull requests are stacked, several
contain it, and the first is not necessarily the one whose head it is: the status for the head
of one pull request re-ran the guard of the one stacked on it, and its own stayed red.

`gh` is a stand-in that records what it is asked and answers from a list of pull requests, so
nothing reaches GitHub.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "verify" / "post_status.sh"

GH = r"""#!/usr/bin/env bash
# A stand-in for gh: logs every call, answers the few the script makes.
printf '%s\n' "$*" >> "$GH_LOG"
case "$1 $2" in
  "repo view")  echo "owner/repository" ;;
  "api -X")     ;;                                   # the status is posted
  "api repos/"*) echo "success" ;;                   # the state of the earlier commit
  "pr list")    cat "$GH_PULLS" ;;
  "run list")   while [[ $# -gt 0 ]]; do [[ "$1" == --branch ]] && echo "run-of-$2"; shift; done ;;
  "run rerun")  ;;
  *) echo "unexpected gh call: $*" >&2; exit 64 ;;
esac
"""


def _post(tmp_path: Path, pulls: list[dict[str, str]]) -> tuple[subprocess.CompletedProcess, list[str]]:
    """Carry a status to HEAD with the stand-in answering `pulls`; return the run and the gh calls."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(GH)
    (bin_dir / "gh").chmod(0o755)
    (tmp_path / "pulls.json").write_text(json.dumps(pulls))
    log = tmp_path / "gh.log"
    log.write_text("")
    env = {"PATH": f"{bin_dir}:{os.path.dirname(shutil.which('git'))}:/usr/bin:/bin", "HOME": str(tmp_path),
           "GH_LOG": str(log), "GH_PULLS": str(tmp_path / "pulls.json"),
           "VERIFY_CONF": str(tmp_path / "none.env"), "VERIFY_ROOT": str(tmp_path / "runs"),
           "VERIFY_DB_LOCAL": str(tmp_path / "db"), "VERIFY_PYTHON": sys.executable}
    run = subprocess.run(["bash", str(SCRIPT), "--same-as", "HEAD", "HEAD"], capture_output=True, text=True,
                         env=env, cwd=ROOT, timeout=120)
    return run, log.read_text().splitlines()


@pytest.fixture(scope="module")
def head() -> str:
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()


def test_the_guard_of_the_pull_request_whose_head_it_is_gets_the_rerun(tmp_path: Path, head: str) -> None:
    """Two open pull requests contain the commit; GitHub lists the one stacked on it first."""
    run, calls = _post(tmp_path, [
        {"headRefName": "stacked-on-it", "headRefOid": "f" * 40},
        {"headRefName": "the-head", "headRefOid": head},
    ])
    assert run.returncode == 0, run.stderr
    assert any(call.startswith(f"api -X POST repos/owner/repository/statuses/{head}") for call in calls)
    assert [call for call in calls if call.startswith("run rerun")] == ["run rerun run-of-the-head"]
    assert "guard check re-run requested for the-head" in run.stdout
    assert "stacked-on-it" not in run.stdout


def test_no_guard_is_rerun_when_no_open_pull_request_has_the_commit_as_its_head(tmp_path: Path, head: str) -> None:
    run, calls = _post(tmp_path, [{"headRefName": "stacked-on-it", "headRefOid": "f" * 40}])
    assert run.returncode == 0, run.stderr
    assert any(call.startswith(f"api -X POST repos/owner/repository/statuses/{head}") for call in calls), "the status is still posted"
    assert not [call for call in calls if call.startswith("run ")]
    assert "no open pull request has" in run.stdout


def test_every_pull_request_at_that_head_gets_its_rerun(tmp_path: Path, head: str) -> None:
    """Two branches can point at one commit, each with its own pull request."""
    run, calls = _post(tmp_path, [
        {"headRefName": "one", "headRefOid": head}, {"headRefName": "two", "headRefOid": head}])
    assert run.returncode == 0, run.stderr
    assert [call for call in calls if call.startswith("run rerun")] == ["run rerun run-of-one", "run rerun run-of-two"]
