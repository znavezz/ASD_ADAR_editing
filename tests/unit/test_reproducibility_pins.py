"""Inputs that are not data, pinned like data.

BLAT, the R packages behind the figures, and phase 1's ability to re-run into its own
output directory. Each was open in TODO.md as a reason a rebuild could differ from, or
fail to repeat, the published run.
"""
import csv
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _manifest():
    with (ROOT / "Resources" / "manifest.tsv").open(newline="") as handle:
        return {r["input"]: r for r in csv.DictReader(handle, delimiter="\t")}


def test_blat_is_pinned_by_checksum():
    row = _manifest()["BLAT"]
    assert re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
    assert "36x2" in row["release"], "the Methods state BLAT 36x2"


def test_a_different_blat_is_refused(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "pipeline"))
    import helpers
    fake = tmp_path / "blat"
    fake.write_bytes(b"#!/bin/sh\nexit 0\n")   # what a broken binary looks like: success, no output
    monkeypatch.delenv("ASD_ALLOW_UNPINNED_BLAT", raising=False)
    with pytest.raises(SystemExit, match="not the pinned BLAT"):
        helpers.check_pinned_binary(fake, "BLAT")
    monkeypatch.setenv("ASD_ALLOW_UNPINNED_BLAT", "yes")
    helpers.check_pinned_binary(fake, "BLAT")


def test_both_blat_callers_check_the_pin():
    for rel in ("pipeline/phase3_guides.py", "pipeline/neighbor_drill/improve_guides_pipeline.py"):
        assert 'check_pinned_binary(BLAT_PATH, "BLAT")' in (ROOT / rel).read_text(), rel


def test_phase1_vep_can_rerun_into_its_own_output():
    """VEP exits 2 ("already exists") when its output or stats file is present, so a
    second phase 1 run on a populated tree failed. Checked against the pinned image."""
    text = (ROOT / "pipeline" / "phase1_preprocess.py").read_text()
    assert '"--force_overwrite"' in text


def test_every_r_package_the_figures_load_is_locked():
    lock = (ROOT / "figures" / "R-packages.lock").read_text()
    locked = {l.split("\t")[0] for l in lock.splitlines() if l and not l.startswith(("#", "package\t"))}
    used = set()
    for f in (ROOT / "figures").rglob("*"):
        if f.suffix.lower() not in (".r", ".rmd") or f.name == "lock_r_packages.R":   # its remotes:: is the restore tool
            continue
        text = f.read_text()
        used |= set(re.findall(r'(?:library|require|requireNamespace)\("?([A-Za-z][A-Za-z0-9.]+)"?', text))
        used |= set(re.findall(r"\b([A-Za-z][A-Za-z0-9.]+)::", text))
    used -= {"grid", "tools", "utils", "stats", "grDevices", "graphics", "methods"}   # ship with R
    missing = sorted(used - locked)
    assert not missing, f"figure code loads packages R-packages.lock does not pin: {missing}"
    assert re.search(r"^# R \d+\.\d+\.\d+$", lock, re.M), "the lock must record the R version"
