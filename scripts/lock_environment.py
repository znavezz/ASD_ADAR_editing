#!/usr/bin/env python3
"""Write environment.lock.txt: the exact version of every package in the project's environment.

Usage: python scripts/lock_environment.py [--prefix ENV] [--output FILE]        (make lock)

Reads the environment of the interpreter that runs it, or the one at --prefix, straight from
disk: the conda packages from the records under conda-meta/, the rest from the metadata of
the installed distributions. Neither `conda` nor `pip` has to be on the path.

The file has two parts. First the conda packages, one `name=version=build` a line, which
`conda create --file` restores. Then the distributions that no conda package is named after,
as comment lines `# pip: name==version`, to be installed afterwards with `pip install
--no-deps`; the offline-tests check restores the environment exactly that way. Names are
compared lower-cased and otherwise as written. A distribution that a conda package provides
under another spelling (importlib_metadata, from importlib-metadata) is therefore listed as
well, and installing it again changes nothing.

The lock file is an input of every run, so a change to it lands like any other change to one
(docs/decisions/0015).
"""
from __future__ import annotations

import argparse
import json
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HEADER = """\
# Exact package versions in the adar_asd_project environment.
# Regenerate with: make lock
#
# conda packages -- restore with:
#   conda create -n adar_asd_project --override-channels -c conda-forge -c bioconda --file environment.lock.txt
# then install the pip-only packages listed at the end of this file.
# conda: {conda}  pip-only: {pip}
"""
PIP_SECTION = "# --- pip-only (not available as conda records in this env) ---"


def conda_records(prefix: Path) -> list[str]:
    """The conda packages of the environment at `prefix`, as `name=version=build`, by name."""
    records = [json.loads(path.read_text()) for path in sorted((prefix / "conda-meta").glob("*.json"))]
    if not records:
        raise SystemExit(f"{prefix} is not a conda environment: no package records under conda-meta/")
    return [f"{r['name']}={r['version']}={r['build']}" for r in sorted(records, key=lambda r: r["name"])]


def installed_distributions(prefix: Path) -> list[tuple[str, str]]:
    """Every Python distribution in the site-packages of `prefix`, as (name, version)."""
    site = [str(path) for path in sorted(prefix.glob("lib/python*/site-packages"))]
    found = {d.metadata["Name"]: d.version for d in metadata.distributions(path=site)} if site else {}
    return sorted(found.items())


def pip_only(conda: list[str], installed: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The distributions no conda package is named after, in the order `pip list` gives them."""
    names = {line.split("=")[0].lower() for line in conda}
    return sorted((d for d in installed if d[0].lower() not in names), key=lambda d: d[0].lower())


def render(conda: list[str], pip: list[tuple[str, str]]) -> str:
    """The text of the lock file for these conda lines and pip-only distributions."""
    lines = [HEADER.format(conda=len(conda), pip=len(pip)), *conda, "", PIP_SECTION]
    lines += [f"# pip: {name}=={version}" for name, version in pip]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Lock the environment at --prefix into --output and say how much was written."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prefix", type=Path, default=Path(sys.prefix),
                        help="the environment to lock (default: the one this interpreter runs in)")
    parser.add_argument("--output", type=Path, default=ROOT / "environment.lock.txt",
                        help="where to write (default: environment.lock.txt in this checkout)")
    args = parser.parse_args(argv)
    conda = conda_records(args.prefix)
    pip = pip_only(conda, installed_distributions(args.prefix))
    args.output.write_text(render(conda, pip))
    print(f"wrote {args.output}: {len(conda)} conda packages, {len(pip)} pip-only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
