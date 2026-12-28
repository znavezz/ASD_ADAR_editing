#!/usr/bin/env python3
"""Check the pinned files a figure build wrote against the checksums of the commit it was built from.

Usage: figure_pins.py CODE BUILT

CODE is a checkout of the commit under test, BUILT the directory a figure build of that
commit wrote to (its `Work/` is looked at). The checksums are that commit's own
(`tests/golden/oracle/artifacts.sha256`), and each file is hashed by that commit's own rule
(`hash_file` in its `scripts/verify_counts.py`): the rule belongs to the record, and one commit
may hash the snapshot's manifest differently from the next. A figure build writes the files
recorded under `Work/` and no other, so those are the ones compared.

Prints one line for each file and exits 1 when one is missing or differs. Used by
compare_run.sh; nothing here asks a database.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

RECORD = "tests/golden/oracle/artifacts.sha256"
WRITTEN_BY_THE_BUILD = "Work/"


def _oracle_of(code: Path) -> ModuleType:
    """The oracle of the checkout `code`, loaded from its file and under a name of its own."""
    spec = importlib.util.spec_from_file_location("verify_counts_of_the_commit", code / "scripts" / "verify_counts.py")
    if spec is None or spec.loader is None:
        raise SystemExit(f"{code} holds no scripts/verify_counts.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module   # its dataclasses look their module up while it loads
    spec.loader.exec_module(module)
    return module


def judge(code: Path, built: Path) -> list[tuple[str, str]]:
    """(recorded path, verdict) for every file the build should have written.

    The verdict is "identical", "differs" or "missing".
    """
    hash_file = _oracle_of(code).hash_file
    verdicts = []
    for line in (code / RECORD).read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        digest, _lines, rel = line.split(None, 2)
        rel = rel.strip()
        if not rel.startswith(WRITTEN_BY_THE_BUILD) or digest == "MISSING":
            continue
        path = built / rel
        verdicts.append((rel, "missing" if not path.exists() else "identical" if hash_file(path)[0] == digest else "differs"))
    return verdicts


def main(argv: list[str] | None = None) -> int:
    """Print the verdict for each file; 1 when any is not identical, or when none is recorded."""
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    verdicts = judge(Path(arguments[0]), Path(arguments[1]))
    for rel, verdict in verdicts:
        print(f"   {rel.rsplit('/', 1)[1]}: " + {"identical": "identical to the committed checksum",
                                                 "differs": "DIFFERS", "missing": "NOT WRITTEN by the build"}[verdict])
    if not verdicts:
        print(f"   no file under {WRITTEN_BY_THE_BUILD} is recorded in {RECORD}")
    return 0 if verdicts and all(verdict == "identical" for _, verdict in verdicts) else 1


if __name__ == "__main__":
    sys.exit(main())
