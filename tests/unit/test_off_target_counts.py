"""Study alignment counts from synthetic PSL rows, without searching a genome."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Sequence, TypedDict
from unittest.mock import patch

import pandas as pd
import pytest

import guide_building as shared
import helpers


class Row(TypedDict):
    matches: int
    misMatches: int
    repMatches: int
    qNumInsert: int
    tNumInsert: int
    qName: str
    qStart: int
    qEnd: int
    tStart: int
    tEnd: int


def _row(query: str, matches: int, mismatches: int = 0, target_span: int | None = None, qNumInsert: int = 0) -> Row:
    aligned = matches + mismatches
    return {"matches": matches, "misMatches": mismatches, "repMatches": 0, "qNumInsert": qNumInsert, "tNumInsert": 0,
            "qName": query, "qStart": 0, "qEnd": aligned, "tStart": 1000, "tEnd": 1000 + (target_span or aligned)}


def _identity(row: Row) -> float:
    return helpers.calculate_psl_percent_identity(
        row["matches"], row["misMatches"], row["repMatches"], row["qNumInsert"], row["tNumInsert"],
        row["qStart"], row["qEnd"], row["tStart"], row["tEnd"],
    )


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


def _count(rows: list[Row], guides: list[str]) -> dict[str, dict[str, int]]:
    def align(chunk: Sequence[shared.Guide], *args: object) -> pd.DataFrame:
        ids = {str(guide["variant_id"]) for guide in chunk}
        return pd.DataFrame([row for row in rows if row["qName"] in ids])

    config = shared.Blat("blat", Path("."), 2, "test", ThreadPoolExecutor)
    records = [shared.build_guide({"1": "A" * 41}, "1", 21, "+", "pre_mRNA", int(g), "Fix")[0] for g in guides]
    with patch.object(shared, "run_blat_chunk", side_effect=align):
        return shared.count_hits(records, "genome", "pre_mRNA", config)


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
