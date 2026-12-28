"""The guide of a variant and the adenosines beside it, on both strands.

`_extract_guide` cuts the 41 nucleotides around a variant out of the genome and, for a gene
on the minus strand, turns them into the transcript's sense. `_find_bystanders` then lists the
adenosines within ten nucleotides of the variant and gives each its position. Every bystander
count of the manuscript passes through both. `_extract_guide` ran in no test, and
`_find_bystanders` was only compared with its twin in the Improve path.

Phase 3 is a script that queries the database at import, so its functions are lifted out of
the source and executed alone rather than imported.
"""
import ast
from pathlib import Path

import pytest
from Bio.Seq import Seq

ROOT = Path(__file__).resolve().parents[2]
PHASE3 = ROOT / "pipeline" / "phase3_guides.py"


def _lift(*names: str) -> dict:
    functions = [node for node in ast.parse(PHASE3.read_text()).body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {function.name for function in functions} == set(names), f"phase 3 no longer defines {names}"
    namespace: dict = {"Tuple": tuple, "Fasta": dict, "Seq": Seq}
    exec(compile(ast.Module(functions, []), str(PHASE3), "exec"), namespace)
    return namespace


phase3 = _lift("_extract_guide", "_find_bystanders")
extract, bystanders = phase3["_extract_guide"], phase3["_find_bystanders"]

# 100 nucleotides in which every position can be told from its neighbours' pattern.
CHROMOSOME = "".join("ACGT"[(index * 7 + index // 4) % 4] for index in range(100))
GENOME = {"chr1": CHROMOSOME}


def test_the_guide_is_the_twenty_nucleotides_either_side_of_the_variant() -> None:
    guide, index = extract(GENOME, "chr1", 50)            # positions are 1-based
    assert (guide, index) == (CHROMOSOME[29:70], 20)
    assert guide[index] == CHROMOSOME[49]


def test_on_the_minus_strand_the_guide_is_the_reverse_complement_and_the_variant_stays_in_the_middle() -> None:
    guide, index = extract(GENOME, "chr1", 50, strand="-")
    assert guide == str(Seq(CHROMOSOME[29:70]).reverse_complement())
    assert index == 20 and guide[index] == str(Seq(CHROMOSOME[49]).complement())


def test_near_an_end_of_the_sequence_the_guide_is_cut_short_and_the_index_follows() -> None:
    guide, index = extract(GENOME, "chr1", 5)
    assert (guide, index) == (CHROMOSOME[0:25], 4)
    mirrored, mirrored_index = extract(GENOME, "chr1", 5, strand="-")
    assert mirrored_index == 20 and mirrored[mirrored_index] == str(Seq(CHROMOSOME[4]).complement())
    guide, index = extract(GENOME, "chr1", 98)
    assert (guide, index) == (CHROMOSOME[77:100], 20)


def test_lower_case_sequence_is_read_as_upper_case() -> None:
    assert extract({"chr1": CHROMOSOME.lower()}, "chr1", 50) == (CHROMOSOME[29:70], 20)


@pytest.mark.parametrize("position", [0, 101, -3])
def test_a_position_outside_the_sequence_is_refused(position: int) -> None:
    with pytest.raises(ValueError, match="out of bounds"):
        extract(GENOME, "chr1", position)


#           index:  0         10        20
GUIDE = "CCACCTCCCCGCCACCCTACCACCGCCCCCACC".replace(" ", "")
#        A at 2, 13, 18, 21 and 30; the variant sits at index 10 (the G)


def test_on_the_plus_strand_a_bystander_to_the_right_has_a_higher_position() -> None:
    found = bystanders(GUIDE, 10, 1000, "+")
    assert [b["position"] for b in found] == [992, 1003, 1008]      # offsets -8, +3, +8
    assert [(b["has_u_before"], b["has_u_after"]) for b in found] == [(False, False), (False, False), (True, False)]


def test_on_the_minus_strand_a_bystander_to_the_right_has_a_lower_genomic_position() -> None:
    """The guide is already in the transcript's sense, so moving along it moves down the genome."""
    found = bystanders(GUIDE, 10, 1000, "-")
    assert [b["position"] for b in found] == [1008, 997, 992]
    assert [b["position"] for b in found] == sorted((b["position"] for b in found), reverse=True)


def test_only_adenosines_within_ten_nucleotides_count_and_the_variant_itself_never_does() -> None:
    assert len(bystanders(GUIDE, 10, 1000)) == 3, "the A at index 21 is eleven away, the one at 30 twenty"
    assert [b["position"] for b in bystanders(GUIDE, 13, 1000)] == [1005, 1008], "the A under the variant is skipped, the one at index 2 is eleven away"
    assert bystanders("CCCCGCCCC", 4, 1000) == []


def test_a_thymine_beside_the_adenosine_is_reported_as_a_uridine() -> None:
    found = bystanders("CTATCGC", 5, 100)
    assert found == [{"has_u_before": True, "has_u_after": True, "position": 97}]


def test_a_position_that_is_no_number_is_refused() -> None:
    with pytest.raises(ValueError, match="Invalid position"):
        bystanders(GUIDE, 10, "p.Arg12")
