#!/usr/bin/env python
"""Capture and verify the published-number oracle.

The paper's headline numbers were produced by hand-running the GraphQL operations in
``queries.txt`` against Hasura. That file is inert text, so it can drift from the numbers
recorded in its own comments -- and it had: the off-target filter in
``NonG2A_StopGained_Pass_NoDeleteriousBystander`` was commented out, making the query return
404 instead of the 315 its comment claimed.

This tool makes the oracle executable:

* ``capture``  runs every named operation and writes ``tests/golden/oracle/counts.json``
  plus ``tests/golden/oracle/artifacts.sha256`` (checksums of the untracked Output/, Work/ and Archive/ CSVs).
* ``verify``   re-runs everything and fails if any count moved, or if any ``# expect:``
  annotation in queries.txt disagrees with the live result.

Annotate an expected value inside a query block with either form::

    # expect: 2421                 (when the query returns exactly one count)
    # expect TotalVariants: 329279 (when it returns several aliases)

Usage::

    python scripts/verify_counts.py capture
    python scripts/verify_counts.py verify
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import decimal
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
QUERIES_FILE = REPO_ROOT / "queries" / "queries.txt"
ORACLE_DIR = REPO_ROOT / "tests" / "golden" / "oracle"
COUNTS_FILE = ORACLE_DIR / "counts.json"
ARTIFACTS_FILE = ORACLE_DIR / "artifacts.sha256"

#: Artifacts that back published figures and supplementary tables: the tables under Output/,
#: the figures' snapshot and source data under Work/, and the May baseline under Archive/.
#: None of the three directories is tracked, so we commit checksums instead.
#:
#: The baseline's source-data files live under ``Archive/Figures_v1_2026-05-20/``, whose
#: directory names carry the figure numbers *as of that run* -- Figure2 there is the
#: CADD/rescue-SIFT scatter, which the 2026-08-16 split renumbered to Figure 3. The
#: directory is deliberately not renumbered: it is the frozen record of the tree that
#: produced the first published values, and renaming it to today's numbering would make a
#: checksum claim about a file that run never wrote. Today's figures are
#: ``Output/Figures/Figure_<n>.pdf`` and their source data is under
#: ``Work/Intermediate_tables/panels/``, so the two never collide.
GOLDEN_ARTIFACTS = [
    "Work/Intermediate_tables/00_db_snapshot/df_cds.csv",
    # Hashed over its content, not its bytes -- see hash_file().
    "Work/Intermediate_tables/00_db_snapshot/manifest.json",
    "Archive/Figures_v1_2026-05-20/Figure1/Source_data_Figure_1A_funnel.csv",
    "Archive/Figures_v1_2026-05-20/Figure1/Source_data_Figure_1B_mismatch.csv",
    "Archive/Figures_v1_2026-05-20/Figure1/Source_data_Figure_1C_clinvar_donut.csv",
    "Archive/Figures_v1_2026-05-20/Figure1/Source_data_Figure_1D_offtargets.csv",
    "Archive/Figures_v1_2026-05-20/Figure1/Totals_Figure_1B_mismatch.csv",
    "Archive/Figures_v1_2026-05-20/Figure2/Source_data_Figure_2B_cadd_sift.csv",
    "Archive/Figures_v1_2026-05-20/Figure2/Supp_Table_F2B_Figure_2B_cadd_sift_quadrants.csv",
    "Archive/Figures_v1_2026-05-20/Figure3/Source_data_Figure_3_brain_heatmap.csv",
    "Archive/Figures_v1_2026-05-20/Figure3/Source_data_Figure_3_treatability_bar.csv",
    "Archive/Figures_v1_2026-05-20/Figure3/Supp_Table_F3B_Figure_3_treatability_bar.csv",
    "Output/TableS1_Fixable_variants.csv",
    "Output/TableS2_Rescue_variants.csv",
    "Output/TableS3_Missense_optimization_variants.csv",
    "Work/Intermediate_tables/panels/MissenseOptimization_full_flat.csv",
]


# --------------------------------------------------------------------------------------
# Parsing queries.txt
# --------------------------------------------------------------------------------------

_QUERY_START = re.compile(r"^\s*(?:query|mutation)\s+(\w+)\s*[({]")
_EXPECT = re.compile(r"#\s*expect\s*(?:\s(\w+))?\s*:\s*([\d,_]+(?:\.\d+)?)\s*$")

# Aggregate operations that carry a number the manuscript might quote. `count` is handled
# separately because it names the node itself rather than a field under it.
_AGG_OPS = ("avg", "stddev", "stddev_pop", "stddev_samp", "variance", "sum", "max", "min")


def _decimals(value: float) -> int:
    """How many decimal places an expectation was written to.

    A mean in the manuscript is a claim at a stated precision: "5.08" asserts the value
    rounds to 5.08, not that it equals it. The annotation therefore carries its own
    tolerance, and a fixed epsilon would be an arbitrary second one.
    """
    exponent = decimal.Decimal(str(value)).as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


@dataclass
class Query:
    """One named GraphQL operation lifted out of queries.txt."""

    name: str
    text: str
    line: int
    expect: dict[str | None, int | float] = field(default_factory=dict)
    has_variables: bool = False

    def check(self, counts: dict[str, float]) -> list[str]:
        """Return a list of human-readable problems; empty means the query agrees with
        its own ``# expect:`` annotations."""
        problems: list[str] = []
        for alias, expected in self.expect.items():
            if alias is None:
                if len(counts) != 1:
                    problems.append(
                        f"{self.name} (queries.txt:{self.line}): bare '# expect: {expected}' is "
                        f"ambiguous -- the query returned {len(counts)} counts "
                        f"({', '.join(sorted(counts)) or 'none'}). Use '# expect <alias>: N'."
                    )
                    continue
                actual = next(iter(counts.values()))
                key = next(iter(counts))
            else:
                key = _resolve_alias(alias, counts)
                if key is None:
                    problems.append(
                        f"{self.name} (queries.txt:{self.line}): '# expect {alias}: {expected}' "
                        f"names an alias that is not in the result "
                        f"({', '.join(sorted(counts)) or 'none'})."
                    )
                    continue
                actual = counts[key]
            if isinstance(expected, float):
                agrees = round(float(actual), _decimals(expected)) == expected
            else:
                agrees = isinstance(actual, int) or float(actual).is_integer()
                agrees = agrees and actual == expected
            if not agrees:
                problems.append(
                    f"{self.name}.{key} (queries.txt:{self.line}): expected {expected:,}, "
                    f"got {actual:,}."
                )
        return problems


def _resolve_alias(alias: str, counts: dict[str, int]) -> str | None:
    """The key of `counts` an annotation's alias names: the alias itself, else the first
    path under it (`Alias.avg.field`). None when nothing matches."""
    if alias in counts:
        return alias
    for key in counts:
        if key.split(".")[0] == alias:
            return key
    return None


def _strip_noise(line: str) -> str:
    """Blank out string literals and the comment tail so brace counting is accurate.

    Both matter in practice: queries.txt filters contain braces inside `_eq: "..."`
    values, and a commented-out filter line carries unbalanced braces.
    """
    out: list[str] = []
    in_string = False
    escaped = False
    for ch in line:
        if in_string:
            out.append(" ")
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            out.append(" ")
            continue
        if ch == "#":
            break
        out.append(ch)
    return "".join(out)


def parse_queries(text: str) -> list[Query]:
    """Split a GraphQL document into its named operations.

    Brace depth is tracked with string literals and comments blanked out, so neither a
    ``"a{b"`` value nor a commented-out filter line can end a block early.
    """
    lines = text.split("\n")
    queries: list[Query] = []
    i = 0
    while i < len(lines):
        match = _QUERY_START.match(lines[i])
        if not match:
            i += 1
            continue

        start = i
        depth = 0
        opened = False
        block: list[str] = []
        while i < len(lines):
            raw = lines[i]
            block.append(raw)
            clean = _strip_noise(raw)
            depth += clean.count("{") - clean.count("}")
            if "{" in clean:
                opened = True
            i += 1
            if opened and depth <= 0:
                break

        body = "\n".join(block)
        expect: dict[str | None, int | float] = {}
        for raw in block:
            found = _EXPECT.search(raw)
            if found:
                alias, value = found.groups()
                literal = value.replace(",", "").replace("_", "")
                expect[alias] = float(literal) if "." in literal else int(literal)

        queries.append(
            Query(
                name=match.group(1),
                text=body,
                line=start + 1,
                expect=expect,
                has_variables="(" in lines[start].split(match.group(1), 1)[1].split("{")[0],
            )
        )
    return queries


# --------------------------------------------------------------------------------------
# Result reduction
# --------------------------------------------------------------------------------------


def extract_counts(data: object, prefix: str = "") -> dict[str, float]:
    """Reduce a GraphQL response to ``{path: count}``.

    An ``{"aggregate": {"count": N}}`` node contributes its parent path; ``avg``,
    ``stddev``, ``max`` and the other aggregate operations contribute one entry each, keyed
    ``<path>.<op>.<field>``, so a published mean or protein length can be pinned like any
    count. A list contributes its length. Everything else is walked through.
    """
    counts: dict[str, float] = {}
    if isinstance(data, dict):
        agg = data.get("aggregate")
        if isinstance(agg, dict):
            found = False
            if isinstance(agg.get("count"), int):
                counts[prefix] = agg["count"]
                found = True
            for op in _AGG_OPS:
                fields = agg.get(op)
                if not isinstance(fields, dict):
                    continue
                for field_name, value in fields.items():
                    # A null is an empty result set, not a zero. Recording it as 0.0 would
                    # let "# expect: 0" pass against a query that matched nothing.
                    if isinstance(value, bool) or not isinstance(value, (int, float)):
                        continue
                    counts[f"{prefix}.{op}.{field_name}"] = value
                    found = True
            if found:
                return counts
        for key, value in data.items():
            path = f"{prefix}.{key}" if prefix else key
            counts.update(extract_counts(value, path))
    elif isinstance(data, list):
        if prefix:
            counts[prefix] = len(data)
    return counts


# --------------------------------------------------------------------------------------
# Hasura
# --------------------------------------------------------------------------------------


def load_env(env_file: Path) -> dict[str, str]:
    """Read the KEY=VALUE lines of an env file into a dict; a missing file gives an empty one.

    Blank lines and comment lines are skipped, and surrounding spaces and quotes are stripped
    from each value.
    """
    env: dict[str, str] = {}
    if not env_file.exists():
        return env
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


class Hasura:
    """A Hasura GraphQL endpoint, with the admin secret that opens it."""

    def __init__(self, url: str, secret: str, timeout: int = 300):
        self.url = url
        self.secret = secret
        self.timeout = timeout

    def run(self, query: str, variables: dict | None = None) -> dict:
        """Run one operation and return its `data`.

        Raises on an HTTP error status, and RuntimeError when the reply carries GraphQL errors.
        """
        import requests

        response = requests.post(
            self.url,
            headers={"x-hasura-admin-secret": self.secret, "Content-Type": "application/json"},
            json={"query": query, "variables": variables or {}},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if "errors" in payload:
            raise RuntimeError(f"GraphQL error: {json.dumps(payload['errors'])[:500]}")
        return payload.get("data") or {}


def connect(env_file: Path) -> Hasura:
    """The Hasura endpoint an env file names.

    GRAPHQL_PORT, SERVER_HOST and HASURA_ADMIN_SECRET are taken from the file. The process
    environment supplies only what the file does not name: a value left exported by an earlier
    command must not turn the check towards another stack than the one the file names. The
    port defaults to 8789 and the host to 127.0.0.1. Exits when no admin secret is found.
    """
    env = load_env(env_file)
    port = env.get("GRAPHQL_PORT") or os.environ.get("GRAPHQL_PORT") or "8789"
    host = env.get("SERVER_HOST") or os.environ.get("SERVER_HOST") or "127.0.0.1"
    secret = env.get("HASURA_ADMIN_SECRET") or os.environ.get("HASURA_ADMIN_SECRET") or ""
    if not secret:
        raise SystemExit(f"No HASURA_ADMIN_SECRET found in {env_file} or the environment.")
    return Hasura(f"http://{host}:{port}/v1/graphql", secret)


# --------------------------------------------------------------------------------------
# Artifacts
# --------------------------------------------------------------------------------------


#: Manifest keys that describe *this run* rather than the snapshot: a wall-clock
#: timestamp, the endpoint it happened to be pulled from, and the byte size of the
#: compressed raw answer. That size follows the order in which the database returns the
#: lists inside a row, which differs from one rebuild of the database to the next while
#: the rows stay the same (docs/decisions/0023). Hashing any of them would make an honest
#: re-run look like a regression; dropping the manifest from the pinned set entirely would
#: stop the facts it *does* carry -- row counts, the consequence breakdown, the query's
#: own sha1 -- from being checked at all. So the checksum covers the content and skips
#: the circumstances.
_MANIFEST_RUN_CONTEXT = ("pulled_at", "hasura_url", "raw_rds_bytes")


def hash_file(path: Path) -> tuple[str, int]:
    """Return (sha256, line_count) for a file, streamed.

    ``manifest.json`` is hashed over a canonical projection of its content rather
    than its bytes, so the digest states what the snapshot contains instead of
    when it was taken.
    """
    if path.name == "manifest.json":
        raw = path.read_text()
        content = {
            k: v for k, v in json.loads(raw).items()
            if k not in _MANIFEST_RUN_CONTEXT
        }
        payload = json.dumps(content, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(payload).hexdigest(), raw.count("\n")

    digest = hashlib.sha256()
    lines = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
            lines += chunk.count(b"\n")
    return digest.hexdigest(), lines


def capture_artifacts() -> list[str]:
    """The lines of artifacts.sha256: a comment header, then one row per golden artifact.

    A row is `sha256  lines  path`. An artifact that is not on disk is written as a `MISSING`
    row, which `verify` passes over.
    """
    rows = [
        "# sha256  lines  path",
        "# Checksums of the Output/, Work/ and Archive/ artifacts that back the published figures and tables.",
        "# None is tracked, so these checksums are the committed record.",
        "# Regenerate with: python scripts/verify_counts.py capture",
    ]
    for rel in GOLDEN_ARTIFACTS:
        path = REPO_ROOT / rel
        if not path.exists():
            rows.append(f"MISSING  -  {rel}")
            continue
        digest, lines = hash_file(path)
        rows.append(f"{digest}  {lines}  {rel}")
    return rows


# --------------------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------------------


def run_all(hasura: Hasura, queries: list[Query]) -> tuple[dict, list[str]]:
    """Run every operation and return (results by query name, problems).

    A result records the counts, the query's own `# expect:` annotations, its line and a sha1
    of its text. A query that takes variables is recorded as skipped. One that fails is
    recorded with its error and reported as a problem, and the remaining queries still run.
    Prints one line per query.
    """
    results: dict[str, dict] = {}
    problems: list[str] = []
    for query in queries:
        if query.has_variables:
            results[query.name] = {
                "skipped": "requires variables",
                "line": query.line,
                "query_sha1": hashlib.sha1(query.text.encode()).hexdigest(),
            }
            print(f"  {query.name:<48} skipped (requires variables)")
            continue
        try:
            data = hasura.run(query.text)
        except Exception as exc:  # noqa: BLE001 - report and continue over all queries
            results[query.name] = {"error": str(exc)[:300], "line": query.line}
            problems.append(f"{query.name} (queries.txt:{query.line}): {exc}")
            print(f"  {query.name:<48} ERROR")
            continue

        counts = extract_counts(data)
        results[query.name] = {
            "line": query.line,
            "query_sha1": hashlib.sha1(query.text.encode()).hexdigest(),
            "counts": counts,
            "expect": {str(k): v for k, v in query.expect.items()},
        }
        problems.extend(query.check(counts))
        rendered = ", ".join(f"{k}={v:,}" for k, v in counts.items())
        print(f"  {query.name:<48} {rendered}")
    return results, problems


def main(argv: list[str] | None = None) -> int:
    """Run `capture` or `verify` and return the exit status: 0 when nothing is wrong, 1 otherwise.

    Both modes run every operation and check it against its own annotations. `capture` then
    writes counts.json and artifacts.sha256. `verify` writes nothing: it compares the counts
    with the committed baseline, recomputes the derived statistics and checks the artifact
    checksums. `--skip-artifacts` leaves the artifact file, or its check, out.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("mode", choices=["capture", "verify"])
    # Read-only, so it defaults to the primary database: verifying the published
    # numbers is the point. $ASD_ENV_FILE redirects it, matching the other scripts.
    parser.add_argument(
        "--env-file", type=Path,
        default=Path(os.environ.get("ASD_ENV_FILE", REPO_ROOT / ".env")))
    parser.add_argument(
        "--skip-artifacts", action="store_true", help="Only handle query counts."
    )
    args = parser.parse_args(argv)

    queries = parse_queries(QUERIES_FILE.read_text())
    print(f"Parsed {len(queries)} operations from {QUERIES_FILE.name}\n")

    hasura = connect(args.env_file)
    print(f"Asking {hasura.url} ({args.env_file})\n")
    results, problems = run_all(hasura, queries)

    payload = {
        "hasura_url": hasura.url,
        "queries_sha256": hashlib.sha256(QUERIES_FILE.read_bytes()).hexdigest(),
        "results": results,
    }

    if args.mode == "capture":
        ORACLE_DIR.mkdir(parents=True, exist_ok=True)
        COUNTS_FILE.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        print(f"\nWrote {COUNTS_FILE.relative_to(REPO_ROOT)}")
        if not args.skip_artifacts:
            ARTIFACTS_FILE.write_text("\n".join(capture_artifacts()) + "\n")
            print(f"Wrote {ARTIFACTS_FILE.relative_to(REPO_ROOT)}")
    else:
        problems.extend(_verify_against_baseline(results))
        problems.extend(_verify_derived())
        if not args.skip_artifacts:
            problems.extend(_verify_artifacts())

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    print("\nAll counts and annotations agree.")
    return 0


def _verify_against_baseline(results: dict) -> list[str]:
    """Problems for every count that differs from the committed baseline.

    Compared per query that ran here: each count the baseline holds must come back with the
    same value. Not reported: a count or a query the baseline does not hold, a query the
    baseline holds that is no longer in queries.txt, and a query skipped or failed on either
    side. A missing baseline file is one problem.
    """
    if not COUNTS_FILE.exists():
        return [f"No baseline at {COUNTS_FILE.relative_to(REPO_ROOT)}; run `capture` first."]
    baseline = json.loads(COUNTS_FILE.read_text())["results"]
    problems = []
    for name, current in results.items():
        want = baseline.get(name, {}).get("counts")
        got = current.get("counts")
        if want is None or got is None:
            continue
        for key, expected in want.items():
            actual = got.get(key)
            if actual != expected:
                problems.append(
                    f"{name}.{key}: baseline {expected:,}, now "
                    f"{'missing' if actual is None else format(actual, ',')}."
                )
    return problems


# --------------------------------------------------------------------------------------
# Statistics derived from a golden artifact
# --------------------------------------------------------------------------------------

#: Numbers the manuscript quotes that are computed from a CSV rather than returned by a
#: query. Pinning the file's checksum (GOLDEN_ARTIFACTS, above) catches the file changing;
#: this catches a statistic being mis-transcribed into the text, which a checksum cannot.
#:
#: The bystander column packs one record per adenosine as
#: ``(consequence; position; sift; sift_prediction; cadd_phred; ...)``, so the CADD value
#: is the fifth semicolon-separated field of each record.
BYSTANDER_TABLE = "Output/TableS1_Fixable_variants.csv"
BYSTANDER_COLUMN_PREFIX = "bystanders("
DELETERIOUS_CADD = 25.0
_BYSTANDER_CADD = re.compile(r";[^;()]*;[^;()]*;[^;()]*;\s*([0-9.]+)\s*;")

#: name -> (expected value, tolerance). Tolerance covers rounding in the text only.
DERIVED_STATS = {
    "variants": (2421, 0),
    "adenosines_per_variant_mean": (5.08, 0.005),
    "adenosines_per_variant_sd": (2.29, 0.005),
    "deleterious_per_variant_mean": (1.35, 0.005),
    "deleterious_per_variant_sd": (1.46, 0.005),
    "variants_without_deleterious_bystander": (889, 0),
}


def bystander_stats(path: Path) -> dict[str, float]:
    """Per-variant adenosine and deleterious-bystander statistics from TableS1.

    Population standard deviation, matching how the values are quoted.
    """
    import csv
    import statistics

    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"{path} has no rows")
    column = next(c for c in rows[0] if c.startswith(BYSTANDER_COLUMN_PREFIX))

    totals, deleterious = [], []
    for row in rows:
        totals.append(int(row["bystanders_count"] or 0))
        cadds = [float(v) for v in _BYSTANDER_CADD.findall(row[column] or "")]
        deleterious.append(sum(1 for c in cadds if c >= DELETERIOUS_CADD))

    return {
        "variants": len(rows),
        "adenosines_per_variant_mean": statistics.mean(totals),
        "adenosines_per_variant_sd": statistics.pstdev(totals),
        "deleterious_per_variant_mean": statistics.mean(deleterious),
        "deleterious_per_variant_sd": statistics.pstdev(deleterious),
        "variants_without_deleterious_bystander": sum(1 for d in deleterious if d == 0),
    }


def _verify_derived() -> list[str]:
    """Problems for every statistic in DERIVED_STATS that TableS1 does not reproduce within
    its tolerance, or one problem when the table is missing."""
    path = REPO_ROOT / BYSTANDER_TABLE
    if not path.exists():
        return [f"{BYSTANDER_TABLE}: needed for derived statistics but missing."]
    actual = bystander_stats(path)
    problems = []
    for name, (expected, tolerance) in DERIVED_STATS.items():
        got = actual[name]
        if abs(got - expected) > tolerance:
            problems.append(f"{name}: expected {expected}, computed {got:.4f}.")
    return problems


def _verify_artifacts() -> list[str]:
    """Problems for every recorded artifact that is gone or whose sha256 changed.

    An artifact recorded as MISSING is passed over, and so is the whole check when
    artifacts.sha256 does not exist.
    """
    if not ARTIFACTS_FILE.exists():
        return []
    problems = []
    for line in ARTIFACTS_FILE.read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        digest, lines, rel = line.split(None, 2)
        path = REPO_ROOT / rel
        if digest == "MISSING":
            continue
        if not path.exists():
            problems.append(f"{rel}: recorded but now missing.")
            continue
        actual_digest, actual_lines = hash_file(path)
        if actual_digest != digest:
            problems.append(
                f"{rel}: sha256 changed ({lines} -> {actual_lines} lines)."
            )
    return problems


if __name__ == "__main__":
    sys.exit(main())
