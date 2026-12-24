"""Run the analysis pipeline: preprocess, load the database, design the guides.

Three stages, each a module under `pipeline/`, run in order and restartable with
`--start_from`:

    preprocess  VariCarta VCF -> reference-validated, VEP-annotated table   (~5 min)
    db          that table -> a populated PostgreSQL database               (~80 min)
    guides      guides, bystanders, off-targets, read-through scores

Stages receive their shared state through `runpy.run_path(init_globals=...)` rather than
importing it, so what crosses the boundary is the explicit `stage_globals` dict below and
nothing else. Each stage imports what it needs for itself.

This writes. `--env-file` names the database, defaults to the scratch stack, and refuses
the published one unless ASD_ALLOW_PUBLISHED_WRITE=yes:

    python scripts/run_pipeline.py                            # scratch stack
    python scripts/run_pipeline.py --start_from guides        # skip completed stages

See the README for what a full run needs and how long it takes.
"""

import sys
from pathlib import Path as _Path

# The stages live in pipeline/ and import each other by bare name (`helpers`,
# `neighbor_drill`). Put the repository root and pipeline/ on the path before those
# imports run, so this script works when invoked directly as documented rather than
# only under pytest, whose conftest.py does the same thing.
_ROOT = _Path(__file__).resolve().parent.parent
for _entry in (_ROOT, _ROOT / "pipeline"):
    if str(_entry) not in sys.path:
        sys.path.insert(0, str(_entry))

import argparse
import logging
import os
import helpers as hp
from pathlib import Path
from dotenv import dotenv_values, load_dotenv
import runpy


# ── Phase selection ──
# Phases are sequential: preprocess → db → guides
# Use --start_from to skip earlier phases that already completed.
# Command example: python scripts/run_pipeline.py --start_from db
PHASE_ORDER = ["preprocess", "db", "guides", "plots"]
parser = argparse.ArgumentParser(description="ADAR/ASD pipeline")
parser.add_argument(
    "--start_from",
    choices=PHASE_ORDER,
    default="preprocess",
    help="Phase to start from (default: preprocess). Runs this phase and all subsequent ones.",
)
parser.add_argument(
    "--env-file",
    dest="env_file",
    default=os.environ.get("ASD_ENV_FILE", ".env.test"),
    help="Environment file naming the database to write to (default: .env.test, or "
         "$ASD_ENV_FILE). This stage writes, so the scratch stack is the default and the "
         "published database must be asked for by name.",
)
args = parser.parse_args()
START_INDEX = PHASE_ORDER.index(args.start_from)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def resolve(p):
    """`p` as an absolute path: `~` is expanded, and a relative path is taken from the
    repository root, not from the directory the script is started in."""
    p = Path(p).expanduser()
    return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

# ── Load the environment ──
# The env file names the database this run writes to, so it is an explicit argument
# rather than a fixed path: a verification run must be able to target a scratch stack
# without editing this file.
env_path = resolve(args.env_file)
if not env_path.exists():
    raise RuntimeError(f"env file not found: {env_path}")
load_dotenv(env_path, override=True)

# This pipeline writes. The published database is the one that produced the manuscript,
# so pointing a run at it has to be deliberate. ASD_PUBLISHED_CONTAINER names the instance
# to protect; set it empty to disable the guard.
_published = os.environ.get("ASD_PUBLISHED_CONTAINER", "asd_adar_postgres")
if (
    _published
    and os.environ.get("POSTGRES_DOCKER_CONTAINER") == _published
    and os.environ.get("ASD_ALLOW_PUBLISHED_WRITE") != "yes"
):
    raise SystemExit(
        f"Refusing: {_published} is the published database, and this pipeline writes.\n"
        f"  Target a scratch stack:  python scripts/run_pipeline.py --env-file .env.test\n"
        f"  To proceed anyway:       ASD_ALLOW_PUBLISHED_WRITE=yes python scripts/run_pipeline.py "
        f"--env-file {args.env_file}"
    )

# Phase 2 reaches Postgres through `docker exec`, which only sees containers on this
# machine. Run anywhere else and it either fails or, worse, finds a second copy of the
# stack. See docs/decisions/0006.
import socket as _socket
_db_host = os.environ.get("ASD_DB_HOST")
if _db_host and _socket.gethostname().split(".")[0] != _db_host:
    raise SystemExit(
        f"Refusing: the database runs on {_db_host}, and this pipeline writes through "
        f"`docker exec`.\n  Run it there:  ssh {_db_host} 'cd {PROJECT_ROOT} && "
        f"python scripts/run_pipeline.py --env-file {args.env_file}'"
    )

# What says which stack this run fills, where that stack is reached and where the run writes
# is read from the env file itself, not from the process environment: a value left exported by
# an earlier command must not stand in for a missing line, and an empty one would resolve to
# the repository or to nothing. Loading the file over the environment makes a line that is
# there win, so demanding the line is enough. Phase 2 starts the stack with `docker compose
# up -d`, so the compose project and what the compose file reads belong to the list. A run's
# working files go under WORK_DIR (docs/decisions/0022), with one exception: phase 2 writes its
# two staging files beside the database, under DB_DIR. All of it is checked before anything is
# created.
_from_file = dotenv_values(env_path)
_must_be_lines = {
    "COMPOSE_PROJECT_NAME": "the compose project of the stack, which phase 2 starts",
    "POSTGRES_DOCKER_CONTAINER": "the Postgres container this run writes through",
    "POSTGRES_DB": "the database this run fills",
    "POSTGRES_USER": "the user it is filled as",
    "POSTGRES_PASSWORD": "that user's password",
    "POSTGRES_PORT": "the port the stack publishes Postgres on",
    "HASURA_DOCKER_CONTAINER": "the Hasura container of the stack",
    "GRAPHQL_PORT": "the port the stack publishes Hasura on",
    "HASURA_ADMIN_SECRET": "the admin secret of that Hasura",
    "HASURA_URL": "the address every GraphQL write of phases 2 and 3 goes to",
    "SERVER_HOST": "the interface the stack's ports are bound to",
    "ASD_DB_HOST": "the host the stack runs on",
    "OUTPUT_DIR": "the directory of the deliverables",
    "WORK_DIR": "the directory this run's working files go to",
    "DB_DIR": "the directory the staging files of phase 2 go to",
    "POSTGRES_DIR": "the data directory of the database this run fills",
}
_missing = [name for name in _must_be_lines if not _from_file.get(name)]
if _missing:
    raise SystemExit(
        f"Refusing: {env_path} does not name " + " or ".join(_missing) + ".\n"
        + "".join(f"  {name}: {_must_be_lines[name]}.\n" for name in _missing)
        + "  Each has to be a line of the environment file (see .env.example); a value exported in "
        "the shell is not used."
    )
# The compose file mounts DB_DIR/postgres as the data directory and never reads POSTGRES_DIR,
# which this runner creates and a reset empties. So the two have to be the same directory.
if resolve(_from_file["POSTGRES_DIR"]).resolve() != (resolve(_from_file["DB_DIR"]) / "postgres").resolve():
    raise SystemExit(
        f"Refusing: POSTGRES_DIR in {env_path} is not DB_DIR/postgres, the directory the compose "
        "file mounts as the data directory.\n  Write it as POSTGRES_DIR=${DB_DIR}/postgres."
    )
GENOME_REFERENCE_HG19     = resolve(os.environ["GENOME_REFERENCE_HG19"])
VARICARTA_PATH = resolve(os.environ["VARICARTA_PATH"])
WORK_DIR = resolve(_from_file["WORK_DIR"])
WORK_DIR.mkdir(parents=True, exist_ok=True)
os.environ["WORK_DIR"] = str(WORK_DIR)   # the neighbor_drill modules read it from the environment
# OUTPUT_DIR is the deliverables directory. No stage writes there: the supplementary tables
# come from export_tables.py and the figures from the figure tree. The runner only creates it.
OUTPUT_DIR     = resolve(_from_file["OUTPUT_DIR"])
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
PLOTS_DIR      = WORK_DIR / "plots"
PLOTS_DIR.mkdir(parents=True, exist_ok=True)
BLAT_RESULTS_DIR = WORK_DIR / "blat_results"
BLAT_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
VEP_CACHE      = resolve(os.environ["VEP_CACHE"])
DB_DIR         = resolve(_from_file["DB_DIR"])
POSTGRES_DIR = resolve(_from_file["POSTGRES_DIR"])
POSTGRES_DIR.mkdir(parents=True, exist_ok=True)
POSTGRES_DB = os.environ["POSTGRES_DB"]
POSTGRES_USER = os.environ["POSTGRES_USER"]
POSTGRES_PASSWORD = os.environ["POSTGRES_PASSWORD"]
POSTGRES_PORT = os.environ["POSTGRES_PORT"]
POSTGRES_DOCKER_CONTAINER = os.environ["POSTGRES_DOCKER_CONTAINER"]
HASURA_URL = os.environ["HASURA_URL"]
HASURA_ADMIN_SECRET = os.environ["HASURA_ADMIN_SECRET"]
HASURA_DOCKER_CONTAINER = os.environ["HASURA_DOCKER_CONTAINER"]


# ── Logging Setup ──
LOG_DIR = WORK_DIR / "logs"
os.makedirs(LOG_DIR, exist_ok=True)
PREPROCESS_LOG_FILE = LOG_DIR / "preprocess.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(PREPROCESS_LOG_FILE, mode="w", encoding="utf-8"),
    ],
)

def switch_log_file(log_path):
    """Replace the FileHandler on the root logger to write to a new file."""
    logger = logging.getLogger()
    for handler in logger.handlers[:]:
        if isinstance(handler, logging.FileHandler):
            handler.close()
            logger.removeHandler(handler)
    new_handler = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    new_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
    logger.addHandler(new_handler)
    logging.info(f"Logging to: {log_path}")

logging.info(f"Loaded .env from: {env_path}")

HASURA_URL = str(os.environ.get("HASURA_URL"))
HASURA_ADMIN_SECRET = str(os.environ.get("HASURA_ADMIN_SECRET"))

HEADERS = {
    "x-hasura-admin-secret": HASURA_ADMIN_SECRET
}

gql = hp.gql

logging.info(f"Pipeline starting from phase: {args.start_from}")

# ── Shared paths (needed by multiple phases) ──
path_varicarta_standard_positive = WORK_DIR / "varicarta_standard_positive_clean_variants.vcf"
vep_output_file_name = "varicarta_vepped"
vep_output_dir = WORK_DIR / "VEP"
vep_output_dir.mkdir(parents=True, exist_ok=True)

# --- the contract between the runner and a stage -----------------------------
# Stages used to be exec()'d, which handed each one this module's entire scope:
# whatever a stage happened to use, it silently got. What it actually needed was
# invisible, so no stage could be read or run on its own.
#
# runpy.run_path with explicit init_globals inverts that. The names below are the
# whole interface -- derived by static analysis of what each stage reads and never
# defines -- and anything a stage needs beyond them now fails with a NameError
# naming the missing value, instead of quietly resolving to whatever the runner
# happened to have in scope.
stage_globals = {
    "hp": hp,
    "gql": gql,
    "PROJECT_ROOT": PROJECT_ROOT,
    "WORK_DIR": WORK_DIR,
    "DB_DIR": DB_DIR,
    "BLAT_RESULTS_DIR": BLAT_RESULTS_DIR,
    "VARICARTA_PATH": VARICARTA_PATH,
    "GENOME_REFERENCE_HG19": GENOME_REFERENCE_HG19,
    "VEP_CACHE": VEP_CACHE,
    "HASURA_URL": HASURA_URL,
    "HASURA_ADMIN_SECRET": HASURA_ADMIN_SECRET,
    "POSTGRES_DB": POSTGRES_DB,
    "POSTGRES_USER": POSTGRES_USER,
    "POSTGRES_DOCKER_CONTAINER": POSTGRES_DOCKER_CONTAINER,
    "resolve": resolve,
    "path_varicarta_standard_positive": path_varicarta_standard_positive,
    "vep_output_dir": vep_output_dir,
    "vep_output_file_name": vep_output_file_name,
}


def run_stage(filename, label, log_file=None):
    """Run one pipeline stage with exactly the shared state it declares."""
    if log_file is not None:
        switch_log_file(log_file)
    logging.info(f"=== Running {label} ===")
    runpy.run_path(str(PROJECT_ROOT / "pipeline" / filename), init_globals=dict(stage_globals))


if START_INDEX <= 0:
    run_stage("phase1_preprocess.py", "Phase 1: Preprocess")
else:
    logging.info("Skipping Phase 1: Preprocess")

if START_INDEX <= 1:
    run_stage("phase2_db.py", "Phase 2: DB Insertion", LOG_DIR / "db_insertion.log")
else:
    logging.info("Skipping Phase 2: DB Insertion")

if START_INDEX <= 2:
    run_stage("phase3_guides.py", "Phase 3: Guides", LOG_DIR / "guides.log")
else:
    logging.info("Skipping Phase 3: Guides")


logging.info("Pipeline finished.")
