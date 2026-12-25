"""The off-target counts of the manuscript (1,923 and 681 guides with none) rest on two steps.

BLAT's alignments are given a percent identity by the formula of the UCSC web tool
(`helpers.calculate_psl_percent_identity`), and `_blat_all_guides` of phase 3 counts, for each
guide and each threshold, the alignments at or above it and takes one off for the guide's own
locus. Neither step ran in a test: both are exercised here with BLAT's own run replaced by
rows of its output format, so no genome is searched.

Phase 3 is a script that queries the database at import, so its function is lifted out of
the source and executed alone rather than imported.
"""
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import pytest

import helpers

ROOT = Path(__file__).resolve().parents[2]
PHASE3 = ROOT / "pipeline" / "phase3_guides.py"


def _row(query: str, matches: int, mismatches: int = 0, target_span: int | None = None, **more: int) -> dict:
    """One alignment of a 41-nt guide as a row of BLAT's PSL output."""
    aligned = matches + mismatches
    row = {"matches": matches, "misMatches": mismatches, "repMatches": 0, "qNumInsert": 0, "tNumInsert": 0,
           "qName": query, "qStart": 0, "qEnd": aligned, "tStart": 1000, "tEnd": 1000 + (target_span or aligned)}
    return {**row, **more}


def _identity(row: dict) -> float:
    return helpers.calculate_psl_percent_identity(*(row[key] for key in (
        "matches", "misMatches", "repMatches", "qNumInsert", "tNumInsert", "qStart", "qEnd", "tStart", "tEnd")))


def test_six_mismatches_in_41_are_an_off_target_and_seven_are_not() -> None:
    """The two alignments either side of the 85% line: 35 of 41 and 34 of 41."""
    assert _identity(_row("g", 35, 6)) == pytest.approx(85.366, abs=0.001)
    assert _identity(_row("g", 34, 7)) == pytest.approx(82.927, abs=0.001)
    assert _identity(_row("g", 41)) == 100.0


def test_a_gap_and_a_difference_in_length_count_against_the_identity() -> None:
    """As in the UCSC formula: each insert is one bad base, and a difference between the
    aligned lengths of guide and target costs three times the logarithm of one more than it."""
    assert _identity(_row("g", 41, qNumInsert=1)) == pytest.approx(100 - 100 * 1 / 41, abs=0.001)
    assert _identity(_row("g", 41, target_span=44)) == pytest.approx(100 - 100 * 4 / 41, abs=0.001)   # 3 * ln(4) rounds to 4
    assert _identity(_row("g", 0)) == 0.0, "an empty alignment is no match at all"


def _count(rows: list[dict], guides: list[str]) -> dict[str, dict]:
    """Run phase 3's `_blat_all_guides` on these guides with BLAT's answer set to `rows`."""
    source = ast.parse(PHASE3.read_text())
    wanted = [node for node in source.body
              if (isinstance(node, ast.FunctionDef) and node.name == "_blat_all_guides")
              or (isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in ("IDENTITY_THRESHOLDS", "BLAT_CHUNK_SIZE"))]
    assert len(wanted) == 3, "phase 3 no longer defines the counter, its thresholds and its chunk size"
    columns = ["matches", "misMatches", "repMatches", "qNumInsert", "tNumInsert", "qName", "qStart", "qEnd", "tStart", "tEnd"]
    namespace = {
        "pd": pd, "hp": helpers, "as_completed": as_completed, "ProcessPoolExecutor": ThreadPoolExecutor,
        "BLAT_WORKERS": 2,
        # every chunk gets the alignments of its own guides, as BLAT would return them
        "_run_blat_chunk": lambda chunk, reference, index, kind: pd.DataFrame(
            [row for row in rows if row["qName"] in {str(guide["variant_id"]) for guide in chunk}], columns=columns),
    }
    exec(compile(ast.Module(wanted, []), str(PHASE3), "exec"), namespace)
    return namespace["_blat_all_guides"]([{"variant_id": int(guide), "sequence": "A" * 41} for guide in guides], "genome", "pre_mRNA")


def test_a_guide_that_aligns_only_to_its_own_locus_has_no_off_target() -> None:
    counts = _count([_row("7", 41)], ["7"])
    assert counts == {"7": {"hits_100": 0, "hits_95": 0, "hits_90": 0, "hits_85": 0}}, "keyed on the variant id as text"


def test_each_threshold_counts_the_alignments_at_or_above_it_less_one() -> None:
    """Its own locus, a second perfect copy, one alignment at 87.8% and one at 82.9%."""
    counts = _count([_row("8", 41), _row("8", 41), _row("8", 36, 5), _row("8", 34, 7)], ["8"])
    assert counts["8"] == {"hits_100": 1, "hits_95": 1, "hits_90": 1, "hits_85": 2}


def test_the_count_does_not_look_at_where_an_alignment_lies() -> None:
    """One is taken off whatever the alignments are. A guide whose own locus BLAT did not
    return, with one alignment elsewhere, is therefore counted as having no off-target."""
    assert _count([_row("9", 36, 5)], ["9"])["9"]["hits_85"] == 0


def test_a_guide_with_no_alignment_at_all_is_left_out() -> None:
    """The caller gives such a guide no count, which is how the published tables show it."""
    assert _count([_row("7", 41)], ["7", "10"]).keys() == {"7"}


def test_guides_are_counted_apart_and_across_chunks() -> None:
    guides = [str(number) for number in range(1, 1202)]            # three chunks of at most 500
    rows = [_row(guide, 41) for guide in guides] + [_row("600", 37, 4), _row("1201", 41)]
    counts = _count(rows, guides)
    assert len(counts) == 1201
    assert counts["600"]["hits_85"] == 1 and counts["600"]["hits_95"] == 0
    assert counts["1201"]["hits_100"] == 1 and counts["1"] == {"hits_100": 0, "hits_95": 0, "hits_90": 0, "hits_85": 0}
