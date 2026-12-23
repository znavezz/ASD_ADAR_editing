"""A run's working files go to WORK_DIR; OUTPUT_DIR holds only what the paper delivers.

`Output/` used to receive everything: the figures and supplementary tables, and beside them
the preprocessed input, the VEP output, BLAT scratch files, logs and every figure
intermediate. A reader could not tell which file went into the paper. The pipeline's three
stages now write only under WORK_DIR, and the figure tree sends its intermediates there too
(docs/decisions/0022).

Text only, apart from one test that asks R where the figure helpers point.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "scripts" / "run_pipeline.py"
STAGES = sorted((ROOT / "pipeline").glob("phase*.py")) + sorted((ROOT / "pipeline" / "neighbor_drill").glob("*_pipeline.py"))


def test_no_stage_writes_into_the_output_directory() -> None:
    """Phases 1 to 3 produce no deliverable: the tables come from export_tables.py and the
    figures from R."""
    assert len(STAGES) >= 5
    for path in STAGES:
        assert "OUTPUT_DIR" not in path.read_text(), f"{path.name} still writes under OUTPUT_DIR"


def test_the_runner_hands_every_stage_the_work_directory() -> None:
    text = RUNNER.read_text()
    assert re.search(r'^WORK_DIR\s*=\s*resolve\(os\.environ\["WORK_DIR"\]\)', text, re.MULTILINE)
    assert '"WORK_DIR": WORK_DIR' in text
    for name in ("plots", "blat_results", "logs", "VEP", "varicarta_standard_positive_clean_variants.vcf"):
        assert re.search(rf'WORK_DIR\s*/\s*"{re.escape(name)}"', text), f"the runner does not put {name} under WORK_DIR"
    assert not re.search(r'OUTPUT_DIR\s*/', text), "the runner still builds a path under OUTPUT_DIR"


def test_a_reset_removes_files_from_the_work_directory_only() -> None:
    text = (ROOT / "reset_db.sh").read_text()
    removals = [line for line in text.splitlines() if re.match(r"\s*rm\s+-", line)]
    assert len(removals) >= 8
    assert not [line for line in removals if "OUTPUT_DIR" in line]
    # An unset variable must stop the script, not turn "$WORK_DIR/VEP" into "/VEP".
    unguarded = [line for line in removals if "WORK_DIR" in line and "${WORK_DIR:?" not in line]
    assert not unguarded, unguarded


def test_the_environment_template_names_both_directories() -> None:
    keys = {line.split("=", 1)[0] for line in (ROOT / ".env.example").read_text().splitlines() if "=" in line and not line.startswith("#")}
    assert {"OUTPUT_DIR", "WORK_DIR"} <= keys


def test_a_verification_run_gets_its_own_work_directory() -> None:
    for script in ("new_run.sh", "rerun_phase3.sh"):
        assert "WORK_DIR=" in (ROOT / "scripts" / "verify" / script).read_text(), script


def test_the_oracle_pins_no_working_file_under_output() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import verify_counts
    pinned = [line.split(None, 2)[2] for line in (ROOT / "tests/golden/oracle/artifacts.sha256").read_text().splitlines()
              if line.strip() and not line.startswith("#")]
    assert pinned == verify_counts.GOLDEN_ARTIFACTS
    assert not [p for p in pinned if p.startswith("Output/Intermediate_tables")]
    assert "Work/Intermediate_tables/00_db_snapshot/df_cds.csv" in pinned


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="needs R to ask the figure helpers where they point")
def test_the_figure_helpers_split_deliverables_from_working_files(tmp_path: Path) -> None:
    code = (
        'source(file.path(Sys.getenv("ASD_PAPER_ROOT"), "figures", "_paths.R"));'
        'cat(asd_manuscript_dir(), asd_supp_tables_dir("panels"), asd_panels_dir(), asd_intermediate_dir(),'
        ' asd_db_snapshot("df_cds.csv"), asd_source("x"), sep = "\\n")'
    )
    env = {"ASD_PAPER_ROOT": str(ROOT), "ASD_PAPER_OUT": str(tmp_path / "out"), "ASD_PAPER_WORK": str(tmp_path / "work"),
           "PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    result = subprocess.run(["Rscript", "-e", code], capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 0, result.stderr
    manuscript, supp, panels, intermediate, snapshot, source = result.stdout.strip().splitlines()
    out, work = str(tmp_path / "out"), str(tmp_path / "work")
    assert manuscript == f"{out}/Figures"
    assert supp == f"{out}/Supp_Tables/panels"
    assert panels == f"{work}/Figures_build/panels"
    assert intermediate == f"{work}/Intermediate_tables/panels"
    assert snapshot == f"{work}/Intermediate_tables/00_db_snapshot/df_cds.csv"
    assert source == f"{out}/source/x"          # the recovered baseline stays where it is
