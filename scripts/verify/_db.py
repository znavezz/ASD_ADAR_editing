"""The two databases a verification run compares, and how the tools here ask them.

Shared by natural_diff.py, column_diff.py and the probes. The published database is always
queried with default_transaction_read_only enforced at the server; a run's throwaway database
is not, because nothing depends on it. Paths come from verify.local.env in the main checkout
(template: verify.local.env.example) or from the environment, never from this file.
"""
from __future__ import annotations

import csv
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

SUPPLEMENTARY_TABLES = (
    "TableS1_Fixable_variants",
    "TableS2_Rescue_variants",
    "TableS3_Missense_optimization_variants",
)


@dataclass(frozen=True)
class Database:
    container: str
    user: str
    name: str
    read_only: bool


def load_env(path: Path) -> dict[str, str]:
    lines = path.read_text().splitlines()
    return dict(l.split("=", 1) for l in lines if "=" in l and not l.startswith("#"))


def main_checkout() -> Path:
    """The checkout that holds .env, Resources/ and Output/, whichever worktree this runs from."""
    common = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=Path(__file__).parent, capture_output=True, text=True, check=True,
    ).stdout.strip()
    return Path(common).parent


def config() -> dict[str, str]:
    conf = Path(os.environ.get("VERIFY_CONF", main_checkout() / "verify.local.env"))
    values = load_env(conf) if conf.exists() else {}
    values.update({k: v for k, v in os.environ.items() if k.startswith("VERIFY_")})
    return values


def run_dir(name: str) -> Path:
    return Path(config()["VERIFY_ROOT"]) / name


def published() -> Database:
    env = load_env(main_checkout() / ".env")
    return Database(env["POSTGRES_DOCKER_CONTAINER"], env["POSTGRES_USER"], env["POSTGRES_DB"], True)


def run_database(name: str) -> Database:
    env = load_env(run_dir(name) / "verify.env")
    return Database(env["POSTGRES_DOCKER_CONTAINER"], env["POSTGRES_USER"], env["POSTGRES_DB"], False)


def databases(name: str) -> dict[str, Database]:
    return {"published": published(), "run": run_database(name)}


def query_text(db: Database, sql: str, sep: str = "\t") -> str:
    cmd = ["docker", "exec"]
    if db.read_only:
        cmd += ["-e", "PGOPTIONS=-c default_transaction_read_only=on"]
    cmd += [db.container, "psql", "-U", db.user, "-d", db.name, "-At", "-F", sep, "-c", sql]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def query(db: Database, sql: str) -> list[list[str]]:
    return [line.split("\t") for line in query_text(db, sql).splitlines()]


def published_table_variants() -> dict[str, set[str]]:
    """Variant ids in each published supplementary table, from the main checkout's Output/."""
    out: dict[str, set[str]] = {}
    for table in SUPPLEMENTARY_TABLES:
        with open(main_checkout() / "Output" / f"{table}.csv", newline="") as f:
            out[table] = {row["variant_id"] for row in csv.DictReader(f)}
    return out
