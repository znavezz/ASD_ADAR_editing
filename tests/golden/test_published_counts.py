"""The numbers the manuscript reports are asserted here, not only recorded.

`queries/queries.txt` carries the published counts as `# expect` annotations and
`tests/golden/oracle/counts.json` carries the captured baseline. Both were only
ever checked by running `scripts/verify_counts.py verify` by hand against a live
database, so a count could be edited in one file and not the other and no test
would notice. Everything here except the last test runs offline.

Decision 0004's bystander statistics are derived from TableS1 rather than queried,
so they live in `verify_counts.DERIVED_STATS`; the last two tests pin those values and
recompute them when the table is present.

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

# The numbers the manuscript states, each under the operation and the alias that return it.
# An alias alone does not name a value (`NonG2A_StopGained_Pass` is 894 in one operation and
# 681 in another), and a renamed alias fails here rather than silently stopping being checked.
# Sources are marked [PUBLISHED] in queries.txt.
PUBLISHED = {
    ("VariantsAnalysis", "TotalVariants"): 329_279,
    ("VariantsAnalysis", "SNVsVariants"): 281_812,
    ("VariantsAnalysis", "ProteinCodingVariants"): 190_709,
    ("VariantsAnalysis", "SFARIVariants"): 34_292,
    ("VariantsAnalysis", "CDSVariants"): 9_962,
    ("VariantsAnalysis", "G2AVariants"): 2_650,
    ("VariantsAnalysis", "TreatableVariants"): 2_421,
    ("VariantsAnalysis", "NonG2A_StopGained"): 1_092,
    ("TreatableSubjects", "TreatableSubjects"): 3_166,
    ("TreatableVariants_NoDeleteriousBystander", "TreatableVariants_NoDeleteriousBystander"): 889,
    ("TreatableVariants_NoOffTarget", "TreatableVariants_NoOffTarget"): 1_923,
    ("NonG2A_StopGained_Pass", "NonG2A_StopGained_Pass"): 894,
    ("NonG2A_StopGained_0offTarget_Pass", "NonG2A_StopGained_Pass"): 681,
    ("NonG2A_StopGained_Pass_NoDeleteriousBystander", "NonG2A_StopGained_Pass_NoDeleteriousBystander"): 403,
    ("NonG2A_StopGained_Pass_Subjects", "NonG2A_StopGained_Pass_Subjects"): 1_417,
    ("ImproveAnalysis", "NonG2A_Missense"): 4_879,
    ("ImproveAnalysis", "NonG2A_Missense_Editable"): 1_963,
    ("ImproveAnalysis", "NonG2A_Missense_Improve"): 158,
    ("ImproveAnalysis", "NonG2A_Missense_Improve_Simple"): 360,
    ("ImproveSubjects", "NonG2A_Missense_Improve_Subjects"): 201,
    ("DistinctSubjects_AnyEditingClass", "DistinctSubjects_AnyEditingClass"): 4_644,
    ("ClinVar_Pathogenic_SFARI1", "Pathogenic_SFARI1"): 606,
    ("ClinVar_Pathogenic_SFARI1", "Pathogenic_SFARI1_G2A"): 138,
    ("CHD8_Breakdown", "CHD8_Variants"): 156,
    ("CHD8_Breakdown", "CHD8_G2A"): 35,
    ("CHD8_Breakdown", "CHD8_NonG2A_StopGained"): 40,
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
    captured = {(operation, alias): value for operation, r in baseline.items()
                for alias, value in r.get("counts", {}).items()}
    missing = sorted(set(PUBLISHED) - set(captured))
    assert not missing, f"published counts no longer captured by the oracle: {missing}"
    wrong = {
        name: (want, captured[name])
        for name, want in PUBLISHED.items() if captured[name] != want
    }
    assert not wrong, f"captured baseline disagrees with the manuscript: {wrong}"


def test_bystander_statistics_of_decision_0004_are_pinned():
    """The accepted values: the published ones, with the three the shared-guide fix
    corrected (docs/decisions/0010: spreads 2.30 to 2.29 and 1.47 to 1.46, 891 to 889).
    Editing DERIVED_STATS to agree with a changed table must fail here (see the
    report-disagreeing-numbers rule in docs/decisions/0004)."""
    from verify_counts import DERIVED_STATS
    assert {k: v[0] for k, v in DERIVED_STATS.items()} == {
        "variants": 2421,
        "adenosines_per_variant_mean": 5.08,
        "adenosines_per_variant_sd": 2.29,
        "deleterious_per_variant_mean": 1.35,
        "deleterious_per_variant_sd": 1.46,
        "variants_without_deleterious_bystander": 889,
    }


@pytest.mark.skipif(not (REPO_ROOT / "Output" / "TableS1_Fixable_variants.csv").exists(),
                    reason="Output/ is not committed; needs a tree that has TableS1")
def test_tables1_reproduces_the_bystander_statistics():
    from verify_counts import DERIVED_STATS, bystander_stats
    got = bystander_stats(REPO_ROOT / "Output" / "TableS1_Fixable_variants.csv")
    off = {k: (want, round(got[k], 4)) for k, (want, tol) in DERIVED_STATS.items()
           if abs(got[k] - want) > tol}
    assert not off, f"TableS1 no longer gives the published statistics: {off}"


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
