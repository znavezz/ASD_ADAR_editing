"""Reading CADD from the published file instead of asking Ensembl for it.

The Methods says the scores were taken from whole_genome_SNVs.tsv.gz; the code fetched them
from grch37.rest.ensembl.org. Both give the same numbers - all 281,812 agreed exactly, and
the file's MD5 matches the one the manuscript cites - so this swaps the mechanism for the one
that was described, and drops 1h39m of network round-trips.

No file and no tabix here: the parsing and matching are pure, and the one function that
shells out takes its runner as an argument.
"""
import pytest

from pipeline.cadd_local import (
    index_cadd_rows,
    lookup_cadd,
    match_variants,
    normalise_chromosome,
    regions_for,
)

# chrom, pos, ref, alt, raw, phred - the file's five-then-two column layout.
ROWS = [
    "1\t69091\tA\tC\t0.089700\t3.454",
    "1\t69091\tA\tG\t0.114900\t3.964",
    "1\t69091\tA\tT\t0.089700\t3.454",
    "2\t10001\tG\tA\t4.512300\t25.700",
]


class TestChromosomeNames:
    @pytest.mark.parametrize("given,expected", [
        ("1", "1"), ("chr1", "1"), ("CHR1", "1"), ("X", "X"), ("chrX", "X"), ("MT", "MT"),
    ])
    def test_the_chr_prefix_is_dropped(self, given, expected):
        """The database stores bare names and so does the CADD file; a prefix from anywhere
        else would silently match nothing rather than fail."""
        assert normalise_chromosome(given) == expected


class TestIndexing:
    def test_the_alternate_allele_is_part_of_the_key(self):
        """One position carries a row per alternate base. Keying on position alone would
        attach whichever of the three happened to be read last."""
        index = index_cadd_rows(ROWS)
        assert index[("1", 69091, "A", "G")] == (0.1149, 3.964)
        assert index[("1", 69091, "A", "C")] == (0.0897, 3.454)
        assert len(index) == 4

    def test_a_malformed_line_is_skipped_rather_than_crashing_the_run(self):
        assert index_cadd_rows(["1\t69091\tA"]) == {}

    def test_a_header_comment_is_skipped(self):
        assert index_cadd_rows(["## CADD GRCh37-v1.7", "#Chrom\tPos\tRef\tAlt\tRawScore\tPHRED"]) == {}


class TestRegions:
    def test_a_region_is_the_half_open_interval_tabix_expects(self):
        assert regions_for([(7, "1", 69091, "A", "G")]) == [("1", 69090, 69091)]

    def test_one_position_with_several_alleles_is_queried_once(self):
        variants = [(1, "1", 69091, "A", "G"), (2, "1", 69091, "A", "C")]
        assert regions_for(variants) == [("1", 69090, 69091)]

    def test_regions_are_sorted_so_the_scan_is_sequential(self):
        variants = [(1, "2", 10001, "G", "A"), (2, "1", 69091, "A", "G")]
        assert regions_for(variants) == [("1", 69090, 69091), ("2", 10000, 10001)]


class TestMatching:
    def test_each_variant_gets_the_row_for_its_own_allele(self):
        index = index_cadd_rows(ROWS)
        found = match_variants([(11, "1", 69091, "A", "G"), (22, "2", 10001, "G", "A")], index)
        assert found == {
            11: {"cadd_raw": 0.1149, "cadd_phred": 3.964},
            22: {"cadd_raw": 4.5123, "cadd_phred": 25.7},
        }

    def test_a_variant_absent_from_the_file_yields_no_entry_rather_than_a_zero(self):
        """A missing score must stay missing. A zero would read as "not deleterious" and
        would sit below every CADD threshold in the analysis."""
        assert match_variants([(11, "1", 99999, "A", "G")], index_cadd_rows(ROWS)) == {}

    def test_an_indel_finds_nothing_because_the_file_holds_only_snvs(self):
        assert match_variants([(11, "1", 69091, "AT", "A")], index_cadd_rows(ROWS)) == {}

    def test_a_chr_prefixed_variant_still_matches(self):
        found = match_variants([(11, "chr1", 69091, "A", "G")], index_cadd_rows(ROWS))
        assert found[11]["cadd_phred"] == 3.964


class TestLookup:
    def test_the_file_is_scanned_once_for_the_whole_batch(self):
        """1,010 HTTP round-trips became one sequential pass; that is the whole point."""
        calls = []

        def runner(regions):
            calls.append(regions)
            return ROWS

        variants = [(1, "1", 69091, "A", "G"), (2, "2", 10001, "G", "A")]
        found = lookup_cadd(variants, runner)
        assert len(calls) == 1
        assert found[1]["cadd_phred"] == 3.964
        assert found[2]["cadd_phred"] == 25.7

    def test_an_empty_batch_does_not_touch_the_file(self):
        def runner(regions):
            raise AssertionError("tabix must not run for an empty batch")

        assert lookup_cadd([], runner) == {}


class TestTheFileIsTheRightFile:
    """docs/provenance.md records a truncated decoy with the same filename one directory up:
    1.37 GB, no `.tbi`, stops mid-record at chr1:46,933,893. Tabix against a truncated file
    returns NO ROWS rather than failing, so pointing at it produces a complete-looking run
    whose scores vanish past that point, biased by genomic position. Both checks below are
    free, and either one catches that file.
    """

    def test_a_missing_tabix_index_is_refused(self, tmp_path):
        from pipeline.cadd_local import verify_cadd_file
        decoy = tmp_path / "whole_genome_SNVs.tsv.gz"
        decoy.write_bytes(b"x" * 10)
        with pytest.raises(RuntimeError, match=r"\.tbi"):
            verify_cadd_file(str(decoy), expected_bytes=10)

    def test_a_file_of_the_wrong_size_is_refused(self, tmp_path):
        from pipeline.cadd_local import verify_cadd_file
        path = tmp_path / "whole_genome_SNVs.tsv.gz"
        path.write_bytes(b"x" * 10)
        (tmp_path / "whole_genome_SNVs.tsv.gz.tbi").write_bytes(b"i")
        with pytest.raises(RuntimeError, match="truncated|size"):
            verify_cadd_file(str(path), expected_bytes=85_228_947_819)

    def test_a_missing_file_says_so_plainly(self, tmp_path):
        from pipeline.cadd_local import verify_cadd_file
        with pytest.raises(RuntimeError, match="missing"):
            verify_cadd_file(str(tmp_path / "absent.tsv.gz"))

    def test_the_expected_file_passes(self, tmp_path):
        from pipeline.cadd_local import verify_cadd_file
        path = tmp_path / "whole_genome_SNVs.tsv.gz"
        path.write_bytes(b"x" * 10)
        (tmp_path / "whole_genome_SNVs.tsv.gz.tbi").write_bytes(b"i")
        verify_cadd_file(str(path), expected_bytes=10)

    def test_the_size_check_can_be_waived_for_a_different_release(self, tmp_path):
        """A later CADD release is a legitimate choice; it just must be deliberate."""
        from pipeline.cadd_local import verify_cadd_file
        path = tmp_path / "whole_genome_SNVs.tsv.gz"
        path.write_bytes(b"x" * 10)
        (tmp_path / "whole_genome_SNVs.tsv.gz.tbi").write_bytes(b"i")
        verify_cadd_file(str(path), expected_bytes=None)


# --- Bystanders: the allele from the Ensembl response, scored from the file ---------------

from pipeline.cadd_local import score_from_file, vep_snv  # noqa: E402


def test_the_allele_comes_from_the_ensembl_response_for_either_notation():
    # a pre-mRNA bystander, queried as genomic HGVS
    assert vep_snv({"seq_region_name": "13", "start": 32308666, "allele_string": "A/G"}) == ("13", 32308666, "A", "G")
    assert vep_snv({"seq_region_name": "chrX", "start": 1500, "allele_string": "T/C"}) == ("X", 1500, "T", "C")


def test_a_minus_strand_coding_answer_is_turned_onto_the_forward_strand():
    """Ensembl answers coding HGVS on a minus-strand transcript in transcript orientation.
    Checked on 2026-12-10: ENST00000399982:c.1A>G (CHD8) returns strand -1, allele_string
    "A/G", start 21899802; the genome there reads T, and the CADD file is keyed T>C."""
    answer = {"seq_region_name": "14", "start": 21899802, "strand": -1, "allele_string": "A/G"}
    assert vep_snv(answer) == ("14", 21899802, "T", "C")
    assert vep_snv({**answer, "strand": 1}) == ("14", 21899802, "A", "G")


def test_anything_but_a_single_base_substitution_has_no_allele():
    assert vep_snv(None) is None
    assert vep_snv({"seq_region_name": "1", "start": 5, "allele_string": "AT/GC"}) is None   # same-codon delins
    assert vep_snv({"seq_region_name": "1", "start": 5, "allele_string": "A/-"}) is None
    assert vep_snv({"seq_region_name": "1", "start": 5}) is None


def test_records_are_scored_from_the_file_and_left_blank_without_a_row():
    rows = ["13\t32308666\tA\tG\t1.230000\t10.02", "13\t32308667\tA\tG\t1.400000\t10.25"]
    records = [{"cadd_phred": 99.0}, {"cadd_phred": 99.0}, {"cadd_phred": 99.0}]
    alleles = [("13", 32308666, "A", "G"), None, ("13", 32308667, "A", "C")]
    assert score_from_file(records, alleles, lambda regions: rows) == 1
    assert records[0] == {"cadd_raw": 1.23, "cadd_phred": 10.02}
    assert records[1] == {"cadd_raw": None, "cadd_phred": None}    # no allele: blank, not stale
    assert records[2] == {"cadd_raw": None, "cadd_phred": None}    # wrong alternate base: no row


def test_records_and_alleles_must_line_up():
    with pytest.raises(ValueError):
        score_from_file([{}], [], lambda regions: [])
