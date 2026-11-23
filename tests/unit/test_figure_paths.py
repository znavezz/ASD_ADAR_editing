"""Every script the figure driver runs, and every file a figure script sources, must exist.

The figure tree is R and is not executed by this suite, so a renamed directory or
script breaks `run_all_figures.R` only when someone next runs it end to end. This
reads the paths out of the code instead. It guards the 2026-11-23 rename of
`figures/ver1/` to `figures/prep/` and the removal of the `_ver2` suffixes.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "figures"


def test_every_script_the_driver_runs_exists():
    driver = (FIGURES / "run_all_figures.R").read_text()
    paths = re.findall(r'run_(?:r|rmd)\("([^"]+)"\)', driver)
    assert len(paths) >= 15, "driver no longer lists its steps the way this test reads them"
    missing = [p for p in paths if not (FIGURES / p).exists()]
    assert not missing, f"run_all_figures.R runs files that do not exist: {missing}"


def test_every_asd_code_path_exists():
    missing = []
    for f in FIGURES.rglob("*"):
        if f.suffix.lower() not in (".r", ".rmd"):
            continue
        for args in re.findall(r'asd_code\(([^()]*)\)', f.read_text()):
            parts = re.findall(r'"([^"]+)"', args)
            if parts and not (FIGURES.joinpath(*parts)).exists():
                missing.append(f"{f.relative_to(ROOT)}: asd_code({args})")
    assert not missing, "\n".join(missing)
