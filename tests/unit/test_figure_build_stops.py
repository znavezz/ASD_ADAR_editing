"""The figure build stops at the first step that fails.

`figures/run_all_figures.R` used to carry on. A notebook chunk that raised was written into
a temporary file and the next chunk ran; an R step that died printed its error and the driver
went to the next step. The run ended with "Done." and exit status 0, and the composites were
drawn from whatever panel files an earlier run had left, with new dates.

The real driver is run here against a scratch tree that holds the real path helpers and a
stand-in for every step the driver names, so that its exit status and its "Done." mean what
they mean in a real build. Each stand-in writes its name to a log, and one of them fails.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "figures" / "run_all_figures.R"

#: The steps of the build, in the driver's own order: ("rmd" or "r", path under figures/).
#: Found anywhere on a line of code, so that a step wrapped in something that swallows its
#: failure is still a step here, and is caught by the tests below.
STEPS = [step for line in DRIVER.read_text().splitlines() if not line.lstrip().startswith("#")
         for step in re.findall(r'\brun_(rmd|r)\("([^"]+)"\)', line)]

LOG = 'cat("{line}\\n", file = file.path(Sys.getenv("ASD_PAPER_WORK"), "ran.log"), append = TRUE)'
NOTEBOOK = """---
title: stand-in
params:
  regenerate: false
---

```{{r first}}
{first}
{failure}
```

```{{r second}}
{second}
```
"""
FAILURES = {
    None: "",
    "error": 'stop("boom from {rel}")',
    "signal": "tools::pskill(Sys.getpid(), 9L); Sys.sleep(30)",
}


def _r_can_knit() -> bool:
    """R is here and has the two packages the driver knits with."""
    rscript = shutil.which("Rscript")
    if rscript is None:
        return False
    ask = 'quit(status = !(requireNamespace("knitr", quietly = TRUE) && requireNamespace("rmarkdown", quietly = TRUE)))'
    return subprocess.run([rscript, "-e", ask], capture_output=True, timeout=120).returncode == 0


needs_r = pytest.mark.skipif(not _r_can_knit(), reason="needs R with knitr and rmarkdown to run the figure driver")


def _build(tmp_path: Path, failing: int | None = None, how: str = "error",
           root_in_the_environment: bool = True) -> tuple[subprocess.CompletedProcess, list[str]]:
    """Run the driver on a tree of stand-ins. Returns the run and the lines the stand-ins logged.

    The tree's root is given in ASD_PAPER_ROOT, or else a copy of the driver is run from inside
    the tree, where it has to find the root from its own location.
    """
    # A space in the checkout's path: every R step used to fail on it, its path unquoted.
    root = tmp_path / "check out"
    figures = root / "figures"
    figures.mkdir(parents=True)
    shutil.copy(ROOT / "figures" / "_paths.R", figures / "_paths.R")
    for index, (kind, rel) in enumerate(STEPS):
        failure = FAILURES[how if index == failing else None].format(rel=rel)
        path = figures / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if kind == "rmd":
            path.write_text(NOTEBOOK.format(first=LOG.format(line=rel), failure=failure,
                                            second=LOG.format(line=f"{rel} second chunk")))
        else:
            path.write_text(LOG.format(line=rel) + "\n" + failure + "\n")
    (tmp_path / "work").mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("ASD_")}
    env.update(ASD_PAPER_OUT=str(tmp_path / "out"), ASD_PAPER_WORK=str(tmp_path / "work"))
    driver = DRIVER
    if root_in_the_environment:
        env.update(ASD_PAPER_ROOT=str(root))
    else:
        driver = Path(shutil.copy(DRIVER, figures / DRIVER.name))
    run = subprocess.run([shutil.which("Rscript"), str(driver)], capture_output=True, text=True,
                         env=env, timeout=600, cwd=tmp_path)
    log = tmp_path / "work" / "ran.log"
    return run, log.read_text().splitlines() if log.exists() else []


def _steps_run(logged: list[str]) -> list[str]:
    return [line for line in logged if not line.endswith(" second chunk")]


def _index(kind: str, which: int) -> int:
    """The position among all steps of the `which`-th step of one kind (negative counts from the end)."""
    return [i for i, (k, _) in enumerate(STEPS) if k == kind][which]


def test_the_driver_names_its_steps_where_this_test_can_read_them() -> None:
    assert len(STEPS) >= 15 and {kind for kind, _ in STEPS} == {"rmd", "r"}
    assert all((ROOT / "figures" / rel).is_file() for _, rel in STEPS)


def test_no_notebook_switches_the_stop_off() -> None:
    """A chunk header with `error=TRUE`, or `opts_chunk$set(error = TRUE)` in a notebook, wins
    over the driver's setting: that notebook would carry on after a failed chunk again."""
    offenders = [f"{path.relative_to(ROOT)}:{number}"
                 for path in sorted((ROOT / "figures").rglob("*.rmd"))
                 for number, line in enumerate(path.read_text().splitlines(), start=1)
                 if re.search(r"\berror\s*=\s*T(RUE)?\b", line)]
    assert not offenders, f"these lines let a notebook carry on after an error: {offenders}"


@needs_r
def test_a_build_in_which_nothing_fails_runs_every_step_and_says_done(tmp_path: Path) -> None:
    run, logged = _build(tmp_path)
    assert run.returncode == 0, run.stderr
    assert _steps_run(logged) == [rel for _, rel in STEPS]
    assert "Done." in run.stderr


@needs_r
def test_the_driver_finds_its_own_root_in_a_checkout_whose_path_holds_a_space(tmp_path: Path) -> None:
    """Rscript hands the script's path to `commandArgs()` with each space written as `~+~`. The
    driver took that text for its path, so with ASD_PAPER_ROOT unset it stopped before the first step."""
    run, logged = _build(tmp_path, root_in_the_environment=False)
    assert run.returncode == 0, run.stderr
    assert f"ASD_PAPER_ROOT : {(tmp_path / 'check out').resolve()}\n" in run.stderr
    assert _steps_run(logged) == [rel for _, rel in STEPS]
    assert "Done." in run.stderr


@needs_r
@pytest.mark.parametrize("failing, how", [
    (0, "error"),                       # the first notebook, which every later step reads
    (_index("rmd", -1), "error"),       # a later notebook
    (_index("r", 0), "signal"),         # an R step killed from outside
    (next(i for i, (_, rel) in enumerate(STEPS) if "99_compose" in rel), "error"),   # the first composite
    (len(STEPS) - 1, "error"),          # the last step
])
def test_a_step_that_fails_stops_the_build(tmp_path: Path, failing: int, how: str) -> None:
    kind, rel = STEPS[failing]
    run, logged = _build(tmp_path, failing, how)
    assert run.returncode != 0, run.stdout + run.stderr
    assert "Done." not in run.stderr + run.stdout
    assert _steps_run(logged) == [r for _, r in STEPS[:failing + 1]], "a step after the failed one ran"
    if kind == "rmd":
        assert f"{rel} second chunk" not in logged, "the chunk after the failed one ran"
        assert f"boom from {rel}" in run.stderr
    else:
        assert f"{rel} failed (exit status" in run.stderr
