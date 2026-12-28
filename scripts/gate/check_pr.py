"""The paper gate's rule book: what a pull request to `main` may change, and on what evidence.

`main` must keep reproducing the manuscript. A change is judged by which paths it touches:

  REBUILD  code and inputs that decide what a pipeline run writes. Allowed only when the lab
           server has rebuilt the study from this exact commit and posted the commit status
           `paper-gate/rebuild` = success (scripts/verify/post_status.sh).
  VALUES   the committed record of what the manuscript reports. Frozen. Allowed only when ALL
           of these hold: the pull request carries the label `paper-values-change`; it adds a
           decision record whose Status is `accepted`; that record names every changed count
           with its new value (and with its operation, when other operations use the same
           alias) and every changed artifact; and the rebuild status is success,
           which means a rebuild from this commit produced exactly the new values.
  GATE     the checks themselves. Allowed only with the label `gate-change`.

Anything else (documentation, the TODO list) passes on the offline suite alone.

Run by .github/workflows/paper-gate-guard.yml from the base branch's copy, so a pull request
cannot relax the rules that judge it. The pull request's files are read with `git show`, never
executed. docs/decisions/0015 records why the rules are these.

Usage:
    check_pr.py check --base SHA --head SHA [--labels a,b] [--rebuild-status success]
    check_pr.py same-rebuild-inputs OLD_SHA NEW_SHA
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_counts import parse_queries  # noqa: E402  (standard library only at import time)

VALUES_LABEL = "paper-values-change"
GATE_LABEL = "gate-change"
REBUILD_CONTEXT = "paper-gate/rebuild"

K = TypeVar("K", str, tuple[str, str])

COUNTS_FILE = "tests/golden/oracle/counts.json"
ARTIFACTS_FILE = "tests/golden/oracle/artifacts.sha256"
QUERIES_FILE = "queries/queries.txt"

# A trailing slash means "everything under this directory".
VALUES_PATHS = (
    "tests/golden/oracle/",
    "tests/data/golden/",
    "queries/queries.txt",
    "Resources/manifest.tsv",
    "Resources/checksums/",
)
GATE_PATHS = (
    ".github/",
    "scripts/gate/",
    "scripts/verify/",
    "scripts/verify_counts.py",
    "tests/golden/",
    "tests/unit/test_paper_gate.py",
    "pytest.ini",
    "conftest.py",
    "Makefile",
)
REBUILD_PATHS = (
    "pipeline/",
    "scripts/",
    "queries/",
    "db/",
    "figures/",
    "Resources/",
    "docker-compose.yml",
    "environment.yml",
    "environment.lock.txt",
    "reset_db.sh",
)

_DECISION = re.compile(r"^docs/decisions/\d{4}-[^/]+\.md$")
_STATUS = re.compile(r"\*\*Status:\*\*\s*([^·\n]+)")


def _under(path: str, prefixes: tuple[str, ...]) -> bool:
    """True when the path equals one of `prefixes`, or lies under one that ends in a slash."""
    return any(path.startswith(p) if p.endswith("/") else path == p for p in prefixes)


def is_values(path: str) -> bool:
    """True when the path is part of the frozen record of what the manuscript reports."""
    return _under(path, VALUES_PATHS)


def is_gate(path: str) -> bool:
    """True when the path is one of the checks themselves.

    A path that is both under GATE_PATHS and a frozen value (the oracle files under
    tests/golden/) counts as a value, not as a check.
    """
    return _under(path, GATE_PATHS) and not is_values(path)


def needs_rebuild(path: str) -> bool:
    """True when the path can change what a run writes. The checks and prose cannot."""
    return _under(path, REBUILD_PATHS) and not is_gate(path) and not path.endswith(".md")


@dataclass(frozen=True)
class PullRequest:
    """Everything the rules need to know about one pull request."""

    changed: tuple[str, ...]
    labels: frozenset[str] = frozenset()
    rebuild_status: str | None = None
    counts_base: dict[tuple[str, str], int] = field(default_factory=dict)
    counts_head: dict[tuple[str, str], int] = field(default_factory=dict)
    artifacts_base: dict[str, str] = field(default_factory=dict)
    artifacts_head: dict[str, str] = field(default_factory=dict)
    queries_base: dict[str, str] = field(default_factory=dict)
    queries_head: dict[str, str] = field(default_factory=dict)
    decisions_added: dict[str, str] = field(default_factory=dict)


def parse_counts(text: str) -> dict[tuple[str, str], int]:
    """Flatten counts.json to {(operation, alias): value}.

    An alias alone does not name a value: the three allele-frequency operations each pin an
    `Absent` and a `Total`, and read by alias each would overwrite the one before it.
    """
    if not text.strip():
        return {}
    results = json.loads(text).get("results", {})
    return {(operation, alias): value
            for operation, r in results.items() for alias, value in r.get("counts", {}).items()}


def parse_artifacts(text: str) -> dict[str, str]:
    """Read artifacts.sha256 to {path: sha256}."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        sha, _lines, path = line.split(None, 2)
        out[path.strip()] = sha
    return out


def _strip_comment(line: str) -> str:
    """Cut a GraphQL `#` comment, leaving `#` inside a string literal alone."""
    in_string = False
    for i, ch in enumerate(line):
        if ch == '"' and (i == 0 or line[i - 1] != "\\"):
            in_string = not in_string
        elif ch == "#" and not in_string:
            return line[:i]
    return line


def parse_query_file(text: str) -> dict[str, str]:
    """Reduce queries.txt to {operation: what it asks and what it expects}.

    Comments other than `# expect` annotations are dropped, so rewording a comment is not a
    change of values, while editing a filter, an alias or an expected number is.
    """
    out: dict[str, str] = {}
    for q in parse_queries(text):
        body = " ".join(" ".join(_strip_comment(line) for line in q.text.split("\n")).split())
        expects = sorted(f"{alias}={value}" for alias, value in q.expect.items())
        out[q.name] = f"{body} || {expects}"
    return out


def _changed_keys(base: Mapping[K, object], head: Mapping[K, object]) -> list[K]:
    """Keys whose value differs between the two dicts, sorted; added and removed keys count."""
    return sorted(k for k in set(base) | set(head) if base.get(k) != head.get(k))


def _digits(text: str) -> str:
    """Drop thousands separators, so 2,421 and 2421 and 2_421 read the same."""
    return re.sub(r"(?<=\d)[,_](?=\d)", "", text)


def _accepted(decision: str) -> bool:
    """True when the decision record's `**Status:**` field begins with "accepted"."""
    m = _STATUS.search(decision)
    return bool(m) and m.group(1).strip().lower().startswith("accepted")


def evaluate(pr: PullRequest) -> list[str]:
    """Return every reason the pull request may not merge. Empty means it may."""
    failures: list[str] = []
    queries_moved = _changed_keys(pr.queries_base, pr.queries_head)
    # queries.txt with only its comments reworded asks and expects exactly what it did.
    inert = {QUERIES_FILE} if QUERIES_FILE in pr.changed and not queries_moved else set()
    values = sorted(p for p in pr.changed if is_values(p) and p not in inert)
    gate = sorted(p for p in pr.changed if is_gate(p))
    rebuild = sorted(p for p in pr.changed if needs_rebuild(p) and p not in inert)
    rebuilt = pr.rebuild_status == "success"

    if gate and GATE_LABEL not in pr.labels:
        failures.append(
            f"changes the checks themselves ({', '.join(gate)}) without the label `{GATE_LABEL}`"
        )

    if (rebuild or values) and not rebuilt:
        what = "frozen values" if values and not rebuild else "code or inputs a run depends on"
        failures.append(
            f"changes {what} ({', '.join((rebuild or values)[:6])}"
            f"{', ...' if len(rebuild or values) > 6 else ''}) and this commit has no successful "
            f"`{REBUILD_CONTEXT}` status (found: {pr.rebuild_status or 'none'}). Rebuild it on the "
            "lab server: make verify-rebuild, then make verify-post"
        )

    if values:
        if VALUES_LABEL not in pr.labels:
            failures.append(
                f"changes the frozen record of the manuscript's values ({', '.join(values)}) "
                f"without the label `{VALUES_LABEL}`"
            )
        accepted = {p: t for p, t in pr.decisions_added.items() if _accepted(t)}
        if not accepted:
            failures.append(
                "changes frozen values without adding a decision record under docs/decisions/ "
                "whose Status is `accepted`"
            )
        else:
            text = _digits("\n".join(accepted.values()))
            for name in queries_moved:
                if name not in text:
                    failures.append(
                        f"query `{name}` in {QUERIES_FILE} changes what it asks or expects, and "
                        "the accepted decision record does not name it"
                    )
            aliases = [alias for _, alias in set(pr.counts_base) | set(pr.counts_head)]
            for operation, alias in _changed_keys(pr.counts_base, pr.counts_head):
                new = pr.counts_head.get((operation, alias))
                shared = aliases.count(alias) > 1  # then the alias alone does not say which value
                if new is None:
                    failures.append(
                        f"count `{alias}` of `{operation}` is removed. A published count can be "
                        "corrected, never dropped"
                    )
                elif alias not in text or str(new) not in text or (shared and operation not in text):
                    failures.append(
                        f"count `{alias}` of `{operation}` changes from "
                        f"{pr.counts_base.get((operation, alias))} to {new}, and the accepted decision "
                        "record does not name it together with its new value"
                        + (" and its operation, which it needs because other operations use the same alias"
                           if shared else "")
                    )
            for path in _changed_keys(pr.artifacts_base, pr.artifacts_head):
                if path.rsplit("/", 1)[-1] not in text:
                    failures.append(
                        f"artifact `{path}` changes, and the accepted decision record does not name it"
                    )
    return failures


# ── git: read a pull request without running anything from it ──────────────────────────────────


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def _show(sha: str, path: str) -> str:
    """The content of a file at a commit, or an empty string when the commit has no such file."""
    r = subprocess.run(["git", "show", f"{sha}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def _name_status(spec: str) -> list[tuple[str, list[str]]]:
    """The rows of `git diff --name-status -M` as (status, paths). A rename carries two
    paths, the old one and the new one."""
    rows = []
    for line in _git("diff", "--name-status", "-M", spec).splitlines():
        status, *paths = line.split("\t")
        rows.append((status, paths))
    return rows


def load(base: str, head: str, labels: frozenset[str], rebuild_status: str | None) -> PullRequest:
    """Build a PullRequest from two commits: what `head` changes relative to where it left `base`."""
    rows = _name_status(f"{base}...{head}")
    changed = sorted({p for _, paths in rows for p in paths})  # a rename counts on both sides
    added = [paths[-1] for status, paths in rows if status.startswith("A")]
    merge_base = _git("merge-base", base, head).strip()
    return PullRequest(
        changed=tuple(changed),
        labels=labels,
        rebuild_status=rebuild_status,
        counts_base=parse_counts(_show(merge_base, COUNTS_FILE)),
        counts_head=parse_counts(_show(head, COUNTS_FILE)),
        artifacts_base=parse_artifacts(_show(merge_base, ARTIFACTS_FILE)),
        artifacts_head=parse_artifacts(_show(head, ARTIFACTS_FILE)),
        queries_base=parse_query_file(_show(merge_base, QUERIES_FILE)),
        queries_head=parse_query_file(_show(head, QUERIES_FILE)),
        decisions_added={p: _show(head, p) for p in added if _DECISION.match(p)},
    )


def same_rebuild_inputs(old: str, new: str) -> list[str]:
    """Paths that differ between two commits and that a rebuild's verdict depends on."""
    paths = {p for _, ps in _name_status(f"{old}..{new}") for p in ps}
    return sorted(p for p in paths if needs_rebuild(p) or is_values(p))


def main(argv: list[str] | None = None) -> int:
    """Run one of the two commands and return the exit status.

    `check` prints every reason the pull request is rejected and returns 0 when there is none.
    `same-rebuild-inputs` prints every path that differs between the two commits and that a
    rebuild's verdict depends on, and returns 0 when there is none.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    check = sub.add_parser("check", help="judge a pull request")
    check.add_argument("--base", required=True)
    check.add_argument("--head", required=True)
    check.add_argument("--labels", default="", help="comma-separated labels on the pull request")
    check.add_argument("--rebuild-status", default="", help=f"latest `{REBUILD_CONTEXT}` state on head")
    same = sub.add_parser("same-rebuild-inputs", help="exit 0 when a rebuild of OLD also covers NEW")
    same.add_argument("old")
    same.add_argument("new")
    args = parser.parse_args(argv)

    if args.mode == "same-rebuild-inputs":
        differing = same_rebuild_inputs(args.old, args.new)
        for p in differing:
            print(f"differs: {p}")
        return 1 if differing else 0

    labels = frozenset(x.strip() for x in args.labels.split(",") if x.strip())
    pr = load(args.base, args.head, labels, args.rebuild_status.strip() or None)
    failures = evaluate(pr)
    print(f"{len(pr.changed)} path(s) changed; labels: {', '.join(sorted(labels)) or 'none'}; "
          f"{REBUILD_CONTEXT}: {pr.rebuild_status or 'none'}")
    for f in failures:
        print(f"REJECTED: {f}")
    if not failures:
        print("Accepted: nothing here can move a published value without the evidence required.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
