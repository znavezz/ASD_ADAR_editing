"""The numbers the manuscript reports are asserted here, not only recorded.

`queries/queries.txt` carries the published counts as `# expect` annotations and
`tests/golden/oracle/counts.json` carries the captured baseline. Both were only
ever checked by running `scripts/verify_counts.py verify` by hand against a live
database, so a count could be edited in one file and not the other and no test
would notice. Everything here except the last test runs offline.

Decision 0004's bystander statistics are deliberately not asserted here: both
the decision and the verifier code that checks them live on the unmerged branch
`feature/verify-bystander-stats`. They belong in this file once that lands.

The orphan test below exists because `# expect: 4644` sat three lines above
`query DistinctSubjects_AnyEditingClass {` rather than inside it. The parser binds
annotations found within a query block, so that one was never bound and never
asserted. The count was right, which is why nothing surfaced it.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from verify_counts import parse_queries  # noqa: E402

QUERIES_FILE = REPO_ROOT / "queries" / "queries.txt"
COUNTS_FILE = REPO_ROOT / "tests" / "golden" / "oracle" / "counts.json"

# The headline numbers, as the manuscript states them. Keyed by the alias the
# query returns, so a renamed alias fails here rather than silently stopping
# being checked. Sources are marked [PUBLISHED] in queries.txt.
PUBLISHED = {
    "TotalVariants": 329_279,
    "SNVsVariants": 281_812,
    "ProteinCodingVariants": 190_709,
    "SFARIVariants": 34_292,
    "CDSVariants": 9_962,
    "G2AVariants": 2_650,
    "TreatableVariants": 2_421,
    "NonG2A_StopGained": 1_092,
    "TreatableSubjects": 3_166,
    "TreatableVariants_NoDeleteriousBystander": 889,
    "NonG2A_StopGained_Pass_Subjects": 1_417,
    "NonG2A_Missense": 4_879,
    "NonG2A_Missense_Editable": 1_963,
    "NonG2A_Missense_Improve": 158,
    "NonG2A_Missense_Improve_Simple": 360,
    "NonG2A_Missense_Improve_Subjects": 201,
    "DistinctSubjects_AnyEditingClass": 4_644,
}


@pytest.fixture(scope="module")
def queries():
    return parse_queries(QUERIES_FILE.read_text())


@pytest.fixture(scope="module")
def baseline():
    return json.loads(COUNTS_FILE.read_text())["results"]


def test_no_expect_annotation_is_orphaned(queries):
    """Every `# expect` line must sit inside a query block, or it is dead text."""
    present = len(re.findall(r"^\s*#\s*expect", QUERIES_FILE.read_text(), re.M))
    bound = sum(len(q.expect) for q in queries)
    assert bound == present, (
        f"{present - bound} `# expect` annotation(s) are outside any query block "
        "and are therefore never asserted"
    )


def test_annotations_and_baseline_agree(queries, baseline):
    """The two committed records of the published numbers must not disagree."""
    disagreements = []
    for q in queries:
        captured = baseline.get(q.name, {}).get("counts", {})
        for alias, expected in q.expect.items():
            key = alias if alias is not None else next(iter(captured), None)
            actual = captured.get(key)
            if actual != expected:
                disagreements.append(
                    f"{q.name}.{key}: queries.txt says {expected:,}, "
                    f"counts.json says {actual if actual is None else format(actual, ',')}"
                )
    assert not disagreements, "\n".join(disagreements)


def test_every_published_number_is_still_pinned(baseline):
    """Deleting an annotation must fail here, not pass quietly."""
    captured = {k: v for r in baseline.values() for k, v in r.get("counts", {}).items()}
    missing = sorted(set(PUBLISHED) - set(captured))
    assert not missing, f"published counts no longer captured by the oracle: {missing}"
    wrong = {
        name: (want, captured[name])
        for name, want in PUBLISHED.items() if captured[name] != want
    }
    assert not wrong, f"captured baseline disagrees with the manuscript: {wrong}"


@pytest.mark.integration
@pytest.mark.skipif(not (REPO_ROOT / ".env").exists(),
                    reason="no .env in this tree (not committed)")
def test_live_database_reproduces_every_published_count():
    """The oracle, end to end, against the published database. Read-only.

    Opt in with `-m integration`; needs Hasura up and `.env` present.
    """
    r = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "verify_counts.py"), "verify"],
        capture_output=True, text=True, cwd=REPO_ROOT, timeout=1800,
        env={**os.environ},
    )
    assert r.returncode == 0, f"oracle disagreed:\n{r.stdout}\n{r.stderr}"
    assert "All counts and annotations agree." in r.stdout
