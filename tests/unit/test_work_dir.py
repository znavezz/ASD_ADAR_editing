"""A run's working files go to WORK_DIR; OUTPUT_DIR holds only what the paper delivers.

`Output/` used to receive everything: the figures and supplementary tables, and beside them
the preprocessed input, the VEP output, BLAT scratch files, logs and every figure
intermediate. A reader could not tell which file went into the paper. The pipeline's three
stages now write under WORK_DIR and never under OUTPUT_DIR (phase 2's two staging files stay
beside the database, under DB_DIR), and the figure tree sends its intermediates there too
(docs/decisions/0022).

The reset script and the runner are run for real, against environment files and
directories of the test's own and a stand-in for `docker` that only records what it is asked.
"""
import ast
import builtins
import os
import shutil
import socket
import subprocess
import symtable
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "scripts" / "run_pipeline.py"
THIS_HOST = socket.gethostname().split(".")[0]

# What says which stack a run acts on and where that stack is reached. Both scripts take these
# from the environment file itself, like the directories they write to (issue 63).
STACK = {
    "COMPOSE_PROJECT_NAME": "scratch", "POSTGRES_DOCKER_CONTAINER": "scratch_pg", "POSTGRES_DB": "scratch",
    "POSTGRES_USER": "u", "POSTGRES_PASSWORD": "p", "POSTGRES_PORT": "1", "HASURA_DOCKER_CONTAINER": "scratch_hasura",
    "GRAPHQL_PORT": "2", "HASURA_ADMIN_SECRET": "s", "SERVER_HOST": "127.0.0.1", "ASD_DB_HOST": THIS_HOST,
}
# The same keys as an earlier command for another stack would have left them exported.
ANOTHER_STACK = {
    "COMPOSE_PROJECT_NAME": "other", "POSTGRES_DOCKER_CONTAINER": "other_pg", "POSTGRES_DB": "other",
    "POSTGRES_USER": "other_u", "POSTGRES_PASSWORD": "other_p", "POSTGRES_PORT": "3", "HASURA_DOCKER_CONTAINER": "other_hasura",
    "GRAPHQL_PORT": "4", "HASURA_ADMIN_SECRET": "other_s", "SERVER_HOST": "127.0.0.1", "ASD_DB_HOST": THIS_HOST,
    "HASURA_URL": "http://127.0.0.1:4/v1/graphql",
}


def _left_out(keys: list[str]) -> list[tuple[str, str | None]]:
    """Each key missing from the file, and three of them present but empty: one check decides both."""
    return [(key, None) for key in keys] + [(key, "") for key in keys[:3]]
STAGES = sorted((ROOT / "pipeline").glob("phase*.py")) + sorted((ROOT / "pipeline" / "neighbor_drill").glob("*_pipeline.py"))


def test_no_stage_writes_into_the_output_directory() -> None:
    """Phases 1 to 3 produce no deliverable: the tables come from export_tables.py and the
    figures from R."""
    assert len(STAGES) >= 5
    for path in STAGES:
        assert "OUTPUT_DIR" not in path.read_text(), f"{path.name} still writes under OUTPUT_DIR"


def _handed_over() -> set[str]:
    """The names the runner hands a stage: the keys of `stage_globals`."""
    for node in ast.walk(ast.parse(RUNNER.read_text())):
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "stage_globals":
            assert isinstance(node.value, ast.Dict)
            return {key.value for key in node.value.keys if isinstance(key, ast.Constant)}
    raise AssertionError("the runner no longer defines stage_globals")


def _names_a_stage_expects(source: str) -> set[str]:
    """Every name the source looks up in its module namespace and never binds there, builtins aside.

    Scope by scope, so a parameter or a local of some function does not hide a read of the same
    name at module level. Not detected: a name read at module level before a later line binds it.
    """
    module = symtable.symtable(source, "<stage>", "exec")
    bound = {s.get_name() for s in module.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    read: set[str] = set()

    def collect(scope: symtable.SymbolTable, top: bool) -> None:
        for symbol in scope.get_symbols():
            if symbol.is_referenced() and (top or symbol.is_global()):
                read.add(symbol.get_name())
        for child in scope.get_children():
            collect(child, False)

    collect(module, True)
    return {name for name in read - bound if not hasattr(builtins, name)}


@pytest.mark.parametrize("source, expected", [
    ("import os\nhere = WORK_DIR / 'a'\ndef f(x):\n    return x, NOT_HANDED_OVER, len(here), os.sep\n", {"WORK_DIR", "NOT_HANDED_OVER"}),
    ("def plot(output_dir):\n    return output_dir\nhere = output_dir / 'plots'\n", {"output_dir"}),
    ("def g():\n    VEP_CACHE = 1\n    return VEP_CACHE\nuse = VEP_CACHE\n", {"VEP_CACHE"}),
    ("def outer():\n    v = 1\n    def inner():\n        return v + DEEP\n    return inner\n", {"DEEP"}),
    ("rows = [y * FACTOR for y in range(3)]\n", {"FACTOR"}),
])
def test_a_name_a_stage_reads_and_never_binds_is_found(source: str, expected: set[str]) -> None:
    assert _names_a_stage_expects(source) == expected


@pytest.mark.parametrize("stage", ["phase1_preprocess.py", "phase2_db.py", "phase3_guides.py"])
def test_the_runner_hands_a_stage_every_name_it_reads(stage: str) -> None:
    """A stage runs with `stage_globals` and nothing else, so a name missing there is a
    NameError when the stage reaches it, which can be hours into a run."""
    missing = _names_a_stage_expects((ROOT / "pipeline" / stage).read_text()) - _handed_over()
    assert not missing, f"{stage} reads {sorted(missing)}, which the runner does not hand over"


def test_the_stages_that_write_are_handed_the_work_directory() -> None:
    assert "WORK_DIR" in _handed_over() and "OUTPUT_DIR" not in _handed_over()
    for stage in ("phase1_preprocess.py", "phase3_guides.py"):
        assert "WORK_DIR" in _names_a_stage_expects((ROOT / "pipeline" / stage).read_text())


# ── the runner, with every stage skipped ──

def _runner_env(tmp_path: Path, **work) -> Path:
    """An environment file complete enough for the runner to set up its directories."""
    values = {
        "GENOME_REFERENCE_HG19": tmp_path / "genome.fa", "VARICARTA_PATH": tmp_path / "in.vcf",
        "VEP_CACHE": tmp_path / "vep", "DB_DIR": tmp_path / "db", "POSTGRES_DIR": tmp_path / "db" / "postgres",
        "OUTPUT_DIR": tmp_path / "out", **STACK, "HASURA_URL": "http://127.0.0.1:2/v1/graphql", **work,
    }
    f = tmp_path / "run.env"
    # a value of None leaves the line out of the file
    f.write_text("".join(f"{k}={v}\n" for k, v in values.items() if v is not None))
    return f


def _run_skipping_every_stage(env_file: Path, **environment) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in ("WORK_DIR", "OUTPUT_DIR", "ASD_DB_HOST")}
    return subprocess.run([sys.executable, str(RUNNER), "--start_from", "plots", "--env-file", str(env_file)],
                          capture_output=True, text=True, cwd=ROOT, timeout=180, env={**env, **environment})


def test_the_runner_writes_under_the_work_directory_and_nowhere_else(tmp_path: Path) -> None:
    r = _run_skipping_every_stage(_runner_env(tmp_path, WORK_DIR=tmp_path / "work"))
    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in (tmp_path / "work").iterdir()) == ["VEP", "blat_results", "logs", "plots"]
    assert (tmp_path / "work" / "logs" / "preprocess.log").exists()
    assert list((tmp_path / "out").iterdir()) == [], "the runner wrote into the output directory"


@pytest.mark.parametrize("work", [{}, {"WORK_DIR": ""}])
def test_the_runner_stops_when_the_environment_file_names_no_work_directory(tmp_path: Path, work: dict) -> None:
    """Missing or empty. An empty value used to resolve to the repository itself."""
    r = _run_skipping_every_stage(_runner_env(tmp_path, **work))
    assert r.returncode != 0
    assert "WORK_DIR" in (r.stderr + r.stdout)
    assert not (tmp_path / "out").exists() or list((tmp_path / "out").iterdir()) == []


def test_the_runner_takes_the_work_directory_from_the_file_not_from_the_shell(tmp_path: Path) -> None:
    """A WORK_DIR left exported by an earlier command must not stand in for a missing one:
    the run would write another run's working files."""
    elsewhere = tmp_path / "another_run"
    r = _run_skipping_every_stage(_runner_env(tmp_path), WORK_DIR=str(elsewhere))
    assert r.returncode != 0
    assert not elsewhere.exists()


@pytest.mark.parametrize("missing", ["WORK_DIR", "DB_DIR", "POSTGRES_DIR"])
@pytest.mark.parametrize("value", [None, ""])
def test_the_runner_takes_every_directory_it_writes_to_from_the_file(tmp_path: Path, missing: str, value: str | None) -> None:
    """With a line missing from the file (or empty) and a value left exported in the shell, the
    runner used the shell's value for the two database directories: it created the other
    stack's data directory, and phase 2 would have written its staging files there. Nothing
    may be created before the refusal, either."""
    other = tmp_path / "other_stack"
    lines = {"WORK_DIR": tmp_path / "work", missing: value}
    r = _run_skipping_every_stage(_runner_env(tmp_path, **lines), WORK_DIR=str(other / "work"),
                                  DB_DIR=str(other / "db"), POSTGRES_DIR=str(other / "db" / "postgres"))
    assert r.returncode != 0
    assert missing in (r.stderr + r.stdout)
    assert not other.exists(), "the runner created another stack's directory"
    created = [name for name in ("work", "db", "out") if (tmp_path / name).exists()]
    assert not created, f"the runner created {created} before it refused"


@pytest.mark.parametrize("missing,value", [("HASURA_URL", None), ("POSTGRES_DOCKER_CONTAINER", None),
                                           ("COMPOSE_PROJECT_NAME", None), ("HASURA_URL", "")])
def test_the_runner_takes_the_stack_it_fills_from_the_file(tmp_path: Path, missing: str, value: str | None) -> None:
    """The same hole as the directories', for the database itself. With a line missing from the
    file (or empty), the runner handed the stages whatever an earlier command had left exported:
    a file that named the scratch container and no address would have sent every write of
    phases 2 and 3 to the stack the shell named. One such line is enough to refuse."""
    other = tmp_path / "other_stack"
    r = _run_skipping_every_stage(_runner_env(tmp_path, **{"WORK_DIR": tmp_path / "work", missing: value}),
                                  **ANOTHER_STACK, OUTPUT_DIR=str(other / "out"))
    assert r.returncode != 0, f"the runner went on with the shell's {missing}"
    assert f"  {missing}: " in (r.stderr + r.stdout)
    created = [name for name in ("work", "db", "out", "other_stack") if (tmp_path / name).exists()]
    assert not created, f"the runner created {created} before it refused"


def test_the_runner_demands_every_key_that_names_the_stack_or_a_place_it_writes(tmp_path: Path) -> None:
    """One run with all of them left out: the refusal explains each missing key on a line of
    its own, so a key it does not explain is a key the runner would take from the shell."""
    demanded = ["HASURA_URL", *STACK, "OUTPUT_DIR", "WORK_DIR", "DB_DIR", "POSTGRES_DIR"]
    r = _run_skipping_every_stage(_runner_env(tmp_path, **dict.fromkeys(demanded)), **ANOTHER_STACK,
                                  OUTPUT_DIR=str(tmp_path / "other_stack" / "out"))
    assert r.returncode != 0
    assert not [key for key in demanded if f"  {key}: " not in r.stderr + r.stdout]
    created = [name for name in ("work", "db", "out", "other_stack") if (tmp_path / name).exists()]
    assert not created, f"the runner created {created} before it refused"


def test_the_runner_refuses_a_data_directory_the_stack_does_not_mount(tmp_path: Path) -> None:
    """The compose file mounts DB_DIR/postgres and never reads POSTGRES_DIR, which the runner
    creates and a reset empties. They agreed only because every file wrote the one from the other."""
    r = _run_skipping_every_stage(_runner_env(tmp_path, WORK_DIR=tmp_path / "work", POSTGRES_DIR=tmp_path / "another" / "postgres"))
    assert r.returncode != 0
    assert "POSTGRES_DIR" in (r.stderr + r.stdout)
    created = [name for name in ("work", "db", "out", "another") if (tmp_path / name).exists()]
    assert not created, f"the runner created {created} before it refused"


# ── the reset script, with a stand-in for docker ──

def _fake_docker(tmp_path: Path, running: bool = True) -> tuple[Path, Path]:
    """A `docker` that records its arguments, reports the scratch container as running (or as
    stopped) and its schema as present, and does nothing."""
    bin_dir, log = tmp_path / "bin", tmp_path / "docker.log"
    bin_dir.mkdir()
    listed = "echo scratch_pg" if running else ":"
    (bin_dir / "docker").write_text(
        f'#!/bin/bash\necho "$*" >> "{log}"\n'
        f'case "$1" in ps) {listed} ;; exec) [[ "$*" == *to_regclass* ]] && echo t ;; esac\nexit 0\n')
    (bin_dir / "docker").chmod(0o755)
    log.write_text("")
    return bin_dir, log


def _reset(tmp_path: Path, before: str, lines: dict, running: bool = True, **environment) -> tuple[subprocess.CompletedProcess, str]:
    bin_dir, log = _fake_docker(tmp_path, running)
    env_file = tmp_path / "reset.env"
    base = {**STACK, "DB_DIR": tmp_path / "db", "POSTGRES_DIR": tmp_path / "db" / "postgres",
            "OUTPUT_DIR": tmp_path / "out"}
    # a value of None leaves the line out of the file
    env_file.write_text("".join(f"{k}={v}\n" for k, v in {**base, **lines}.items() if v is not None))
    r = subprocess.run(["bash", str(ROOT / "reset_db.sh"), "--before", before, "--env-file", str(env_file)],
                       capture_output=True, text=True, cwd=ROOT, timeout=120,
                       env={"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), **environment})
    return r, log.read_text()


@pytest.mark.parametrize("before", ["3", "2", "1"])
@pytest.mark.parametrize("lines", [{}, {"WORK_DIR": ""}])
def test_a_reset_without_a_work_directory_stops_before_it_touches_the_database(tmp_path: Path, before: str, lines: dict) -> None:
    """The check used to sit on the first `rm`, after the guide tables had been emptied.
    The container is reported as stopped, so a check that came late would start the stack first."""
    r, asked = _reset(tmp_path, before, lines, running=False)
    assert r.returncode != 0
    assert "WORK_DIR" in r.stderr
    assert not [word for word in ("TRUNCATE", "exec", "down", "up -d") if word in asked], asked


def test_a_reset_takes_the_work_directory_from_the_file_not_from_the_shell(tmp_path: Path) -> None:
    elsewhere = tmp_path / "another_run"
    (elsewhere / "VEP").mkdir(parents=True)
    (elsewhere / "VEP" / "kept.txt").write_text("x")
    r, asked = _reset(tmp_path, "1", {}, WORK_DIR=str(elsewhere))
    assert r.returncode != 0
    assert (elsewhere / "VEP" / "kept.txt").exists()
    assert "TRUNCATE" not in asked


@pytest.mark.parametrize("before", ["3", "2", "1"])
@pytest.mark.parametrize("missing", ["POSTGRES_DIR", "DB_DIR"])
@pytest.mark.parametrize("value", [None, ""])
def test_a_reset_takes_the_database_directories_from_the_file_not_from_the_shell(tmp_path: Path, before: str, missing: str, value: str | None) -> None:
    """The same hole as the work directory's. With the line missing from the file (or empty)
    and a value left exported in the shell, a level 2 reset emptied the other stack's data
    directory."""
    other = tmp_path / "other_stack" / "db"
    (other / "postgres" / "base").mkdir(parents=True)
    kept = [other / "postgres" / "base" / "PG_VERSION", other / "staging_vep_annotations_raw.csv"]
    for path in kept:
        path.write_text("x")
    work = tmp_path / "work"
    work.mkdir()
    r, asked = _reset(tmp_path, before, {"WORK_DIR": work, missing: value}, running=False,
                      POSTGRES_DIR=str(other / "postgres"), DB_DIR=str(other))
    assert r.returncode != 0
    assert missing in r.stderr
    assert not [word for word in ("TRUNCATE", "exec", "down", "up -d") if word in asked], asked
    assert all(path.exists() for path in kept), "the reset removed another stack's files"


@pytest.mark.parametrize("missing,value", _left_out(list(STACK)))
def test_a_reset_takes_the_stack_it_acts_on_from_the_file(tmp_path: Path, missing: str, value: str | None) -> None:
    """With the container, the database or the compose project missing from the file, a reset
    emptied the guide tables of whichever stack an earlier command had left exported. The
    refusal comes before the level of the reset is looked at, so the deepest one is asked for."""
    work = tmp_path / "work"
    work.mkdir()
    r, asked = _reset(tmp_path, "1", {"WORK_DIR": work, missing: value}, **ANOTHER_STACK)
    assert r.returncode != 0, f"the reset went on with the shell's {missing}"
    assert missing in r.stderr
    assert not [word for word in ("TRUNCATE", "exec", "down", "up -d", "kill") if word in asked], asked


@pytest.mark.parametrize("before", ["3", "2", "1"])
def test_a_reset_refuses_a_data_directory_the_stack_does_not_mount(tmp_path: Path, before: str) -> None:
    another = tmp_path / "another" / "postgres"
    (another / "base").mkdir(parents=True)
    (another / "base" / "PG_VERSION").write_text("x")
    work = tmp_path / "work"
    work.mkdir()
    r, asked = _reset(tmp_path, before, {"WORK_DIR": work, "POSTGRES_DIR": another})
    assert r.returncode != 0
    assert "POSTGRES_DIR" in r.stderr
    assert not [word for word in ("TRUNCATE", "exec", "down", "up -d", "kill") if word in asked], asked
    assert (another / "base" / "PG_VERSION").exists()


def test_a_phase_3_reset_removes_working_files_and_leaves_the_output_directory_alone(tmp_path: Path) -> None:
    work, out = tmp_path / "work", tmp_path / "out"
    for rel in ("blat_results/a.psl", "plots/a.svg", "logs/guides.log", "logs/preprocess.log", "VEP/a.txt"):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text("x")
    for rel in ("Figures/Figure_1.pdf", "TableS1_Fixable_variants.csv", "plots/a.svg", "logs/guides.log"):
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text("x")
    r, asked = _reset(tmp_path, "3", {"WORK_DIR": work})
    assert r.returncode == 0, r.stderr
    assert "TRUNCATE guides CASCADE" in asked
    gone = [rel for rel in ("blat_results/a.psl", "plots/a.svg", "logs/guides.log") if (work / rel).exists()]
    assert not gone, f"a phase 3 reset left {gone}"
    assert (work / "VEP" / "a.txt").exists() and (work / "logs" / "preprocess.log").exists()   # phase 1's, kept at --before 3
    assert sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()) == [
        "Figures/Figure_1.pdf", "TableS1_Fixable_variants.csv", "logs/guides.log", "plots/a.svg"]


def test_the_refusal_for_the_published_database_is_printed_in_full_without_a_data_directory(tmp_path: Path) -> None:
    """The line that names the data directory used to stop the script when the file had no
    POSTGRES_DIR, so the two lines that say what to do instead never appeared."""
    r, asked = _reset(tmp_path, "1", {"WORK_DIR": tmp_path / "work", "POSTGRES_DOCKER_CONTAINER": "asd_adar_postgres",
                                      "POSTGRES_DIR": None})
    assert r.returncode != 0
    assert "is the published database" in r.stderr
    assert "To reset a scratch stack instead" in r.stderr and "To proceed anyway" in r.stderr
    assert not [word for word in ("TRUNCATE", "exec", "down", "up -d") if word in asked], asked


@pytest.mark.parametrize("before, phase_1_files_left", [("2", True), ("1", False)])
def test_a_deeper_reset_empties_the_data_directory_and_leaves_the_output_directory_alone(tmp_path: Path, before: str, phase_1_files_left: bool) -> None:
    work, out, db = tmp_path / "work", tmp_path / "out", tmp_path / "db"
    phase_1 = ["varicarta_standard_positive_clean_variants.vcf", "VEP/a.txt", "logs/preprocess.log"]
    for rel in ["blat_results/a.psl", "plots/a.svg", "logs/guides.log", "logs/db_insertion.log", *phase_1]:
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text("x")
    for rel in ("postgres/base/PG_VERSION", "staging_varicarta_variants_raw.csv", "staging_vep_annotations_raw.csv"):
        (db / rel).parent.mkdir(parents=True, exist_ok=True)
        (db / rel).write_text("x")
    for rel in ("Figures/Figure_1.pdf", "TableS1_Fixable_variants.csv"):
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text("x")
    r, asked = _reset(tmp_path, before, {"WORK_DIR": work})
    assert r.returncode == 0, r.stderr
    assert "TRUNCATE guides CASCADE" in asked and "compose down" in asked
    assert list((db / "postgres").iterdir()) == [], "the data directory was not emptied"
    assert sorted(p.name for p in db.iterdir()) == ["postgres"], "a staging file was left"
    assert not (work / "logs" / "db_insertion.log").exists()
    assert [(work / rel).exists() for rel in phase_1] == [phase_1_files_left] * 3
    assert sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()) == [
        "Figures/Figure_1.pdf", "TableS1_Fixable_variants.csv"]


def test_the_environment_template_names_both_directories() -> None:
    keys = {line.split("=", 1)[0] for line in (ROOT / ".env.example").read_text().splitlines() if "=" in line and not line.startswith("#")}
    assert {"OUTPUT_DIR", "WORK_DIR"} <= keys


def test_the_environment_template_names_every_key_the_scripts_demand() -> None:
    """A file made from the template has to get past both refusals."""
    keys = {line.split("=", 1)[0] for line in (ROOT / ".env.example").read_text().splitlines() if "=" in line and not line.startswith("#")}
    assert {*STACK, "HASURA_URL", "OUTPUT_DIR", "WORK_DIR", "DB_DIR", "POSTGRES_DIR"} <= keys


def test_a_verification_run_gets_its_own_work_directory() -> None:
    for script in ("new_run.sh", "rerun_phase3.sh"):
        assert "WORK_DIR=" in (ROOT / "scripts" / "verify" / script).read_text(), script


def test_the_oracle_pins_no_working_file_under_output() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import verify_counts
    pinned = [line.split(None, 2)[2] for line in (ROOT / "tests/golden/oracle/artifacts.sha256").read_text().splitlines()
              if line.strip() and not line.startswith("#")]
    assert pinned == verify_counts.GOLDEN_ARTIFACTS
    assert "Work/Intermediate_tables/00_db_snapshot/df_cds.csv" in pinned
    # under Output/ only the three supplementary tables are pinned; the May baseline is archived
    assert sorted(p for p in pinned if p.startswith("Output/")) == [
        "Output/TableS1_Fixable_variants.csv", "Output/TableS2_Rescue_variants.csv",
        "Output/TableS3_Missense_optimization_variants.csv"]
    assert len([p for p in pinned if p.startswith("Archive/Figures_v1_2026-05-20/")]) == 10


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="needs R to ask the figure helpers where they point")
def test_the_figure_helpers_split_deliverables_from_working_files(tmp_path: Path) -> None:
    code = (
        'source(file.path(Sys.getenv("ASD_PAPER_ROOT"), "figures", "_paths.R"));'
        'cat(asd_manuscript_dir(), asd_supp_tables_dir("panels"), asd_panels_dir(), asd_intermediate_dir(),'
        ' asd_db_snapshot("df_cds.csv"), asd_source("x"), sep = "\\n")'
    )
    env = {**os.environ, "ASD_PAPER_ROOT": str(ROOT), "ASD_PAPER_OUT": str(tmp_path / "out"),
           "ASD_PAPER_WORK": str(tmp_path / "work"), "ASD_PAPER_ARCHIVE": str(tmp_path / "archive")}
    result = subprocess.run([shutil.which("Rscript"), "-e", code], capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 0, result.stderr
    manuscript, supp, panels, intermediate, snapshot, source = result.stdout.strip().splitlines()
    out, work = str(tmp_path / "out"), str(tmp_path / "work")
    assert manuscript == f"{out}/Figures"
    assert supp == f"{out}/Supp_Tables/panels"
    assert panels == f"{work}/Figures_build/panels"
    assert intermediate == f"{work}/Intermediate_tables/panels"
    assert snapshot == f"{work}/Intermediate_tables/00_db_snapshot/df_cds.csv"
    assert source == f"{tmp_path / 'archive'}/source/x"   # the recovered baseline is an input, kept apart


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="needs R to source the figure helpers")
def test_a_figure_build_sent_elsewhere_must_say_where_its_working_files_go(tmp_path: Path) -> None:
    """Redirecting the output alone used to keep a whole build in one place. With two trees it
    would write the snapshot and the caches into the checkout's own work tree, over the files
    the oracle pins."""
    code = 'source(file.path(Sys.getenv("ASD_PAPER_ROOT"), "figures", "_paths.R")); cat(ASD_WORK)'
    env = {k: v for k, v in os.environ.items() if not k.startswith("ASD_PAPER_")}
    env.update(ASD_PAPER_ROOT=str(ROOT), ASD_PAPER_OUT=str(tmp_path / "out"))
    result = subprocess.run([shutil.which("Rscript"), "-e", code], capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode != 0
    assert "ASD_PAPER_OUT is set and ASD_PAPER_WORK is not" in result.stderr
    # the other way round, the figures and tables would land in the checkout's own Output/
    env.pop("ASD_PAPER_OUT")
    env.update(ASD_PAPER_WORK=str(tmp_path / "work"))
    result = subprocess.run([shutil.which("Rscript"), "-e", code], capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode != 0
    assert "ASD_PAPER_WORK is set and ASD_PAPER_OUT is not" in result.stderr
    # with neither set, both default to the checkout
    env.pop("ASD_PAPER_WORK")
    result = subprocess.run([shutil.which("Rscript"), "-e", code], capture_output=True, text=True, env=env, timeout=120)
    assert result.returncode == 0 and result.stdout.strip() == str(ROOT / "Work")
    # a relative value is refused: the notebooks and the scripts of one build run from
    # different directories, so it would name two places
    env.update(ASD_PAPER_OUT=str(tmp_path / "out"), ASD_PAPER_WORK="rel_work")
    result = subprocess.run([shutil.which("Rscript"), "-e", code], capture_output=True, text=True, env=env, timeout=120, cwd=tmp_path)
    assert result.returncode != 0 and "ASD_PAPER_WORK must be an absolute path" in result.stderr
