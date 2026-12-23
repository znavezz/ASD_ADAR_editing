"""The figure build stops at the first step that fails.

`figures/run_all_figures.R` used to carry on. A notebook chunk that raised was written into
a temporary file and the next chunk ran; an R step that died printed its error and the driver
went to the next step. The run ended with "Done." and exit status 0, and the composites were
drawn from whatever panel files an earlier run had left, with new dates.

The real driver is run here against a scratch tree that holds the real path helpers and
stand-ins for the first steps of the build.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "figures" / "run_all_figures.R"

NOTEBOOK = """---
title: stand-in
params:
  regenerate: false
---

```{{r first}}
{first_chunk}
```

```{{r second}}
writeLines("x", file.path(Sys.getenv("ASD_PAPER_WORK"), "second_chunk_ran"))
```
"""


def _build(tmp_path: Path, first_chunk: str, first_script: str) -> subprocess.CompletedProcess:
    """Run the driver on a tree whose first notebook and first R step are the given stand-ins."""
    figures = tmp_path / "root" / "figures"
    (figures / "prep").mkdir(parents=True)
    (figures / "Figure_3").mkdir()
    shutil.copy(ROOT / "figures" / "_paths.R", figures / "_paths.R")
    (figures / "prep" / "00_prep_data.rmd").write_text(NOTEBOOK.format(first_chunk=first_chunk))
    (figures / "Figure_3" / "00_test_queries.R").write_text(first_script + "\n")
    (figures / "Figure_3" / "00b_test_missense_full.R").write_text(
        'writeLines("x", file.path(Sys.getenv("ASD_PAPER_WORK"), "next_step_ran"))\n')
    (tmp_path / "work").mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("ASD_")}
    env.update(ASD_PAPER_ROOT=str(tmp_path / "root"), ASD_PAPER_OUT=str(tmp_path / "out"),
               ASD_PAPER_WORK=str(tmp_path / "work"))
    return subprocess.run([shutil.which("Rscript"), str(DRIVER)], capture_output=True, text=True,
                          env=env, timeout=300, cwd=tmp_path)


needs_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason="needs R to run the figure driver")


@needs_r
def test_a_notebook_chunk_that_fails_stops_the_build(tmp_path: Path) -> None:
    result = _build(tmp_path, first_chunk='stop("the database did not answer")', first_script="invisible(1)")
    assert result.returncode != 0, result.stdout + result.stderr
    assert "the database did not answer" in result.stderr
    assert not (tmp_path / "work" / "second_chunk_ran").exists(), "the chunk after the failed one ran"
    assert not (tmp_path / "work" / "next_step_ran").exists(), "the step after the failed notebook ran"
    assert "Done." not in result.stderr + result.stdout


@needs_r
def test_an_r_step_that_fails_stops_the_build(tmp_path: Path) -> None:
    result = _build(tmp_path, first_chunk="invisible(1)", first_script='stop("no rows came back")')
    assert result.returncode != 0, result.stdout + result.stderr
    assert (tmp_path / "work" / "second_chunk_ran").exists()   # the notebook before it did run
    assert "00_test_queries.R" in result.stderr
    assert not (tmp_path / "work" / "next_step_ran").exists(), "the step after the failed one ran"
    assert "Done." not in result.stderr + result.stdout
