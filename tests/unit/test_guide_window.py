"""Window and bystander behaviour on both strands in the shared implementation."""
import pytest
from Bio.Seq import Seq

from guide_building import extract_guide as extract, find_bystanders as bystanders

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
