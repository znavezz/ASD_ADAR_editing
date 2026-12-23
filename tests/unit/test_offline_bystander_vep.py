"""Bystanders are annotated offline, with answers shaped like the Ensembl REST ones.

Phase 3 asked the Ensembl GRCh37 REST service about every bystander, by HGVS, with
pick=1, and those answers changed between builds (docs/decisions/0009). The offline
stand-in maps each HGVS to a genomic VCF record, runs the pinned VEP image once with
--flag_pick, and returns one REST-shaped answer per HGVS carrying the picked transcript,
so the code that reads the answers is unchanged (docs/decisions/0014).
"""
from neighbor_drill.offline_vep import hgvs_to_vcf_record, rest_shaped_entries

CDS = {
    "ENST1": {"strand": "+", "chrom": "chr13", "cds": [(100, 109), (200, 209)]},
    "ENST2": {"strand": "-", "chrom": "7", "cds": [(500, 509)]},
}


def test_genomic_hgvs_is_already_a_record():
    assert hgvs_to_vcf_record("13:g.32308666A>G", CDS) == ("13", 32308666, "A", "G")
    assert hgvs_to_vcf_record("X:g.1500T>C", CDS) == ("X", 1500, "T", "C")


def test_coding_hgvs_maps_across_exons_and_strands():
    # CDS position 12 is the 2nd base of the second CDS block on a plus-strand transcript
    assert hgvs_to_vcf_record("ENST1.4:c.12A>G", CDS) == ("13", 201, "A", "G")
    # on a minus-strand transcript CDS position 1 is the highest base, and A>G is T>C
    assert hgvs_to_vcf_record("ENST2.1:c.1A>G", CDS) == ("7", 509, "T", "C")


def test_unmappable_hgvs_gives_no_record():
    assert hgvs_to_vcf_record("ENST9:c.5A>G", CDS) is None        # transcript not loaded
    assert hgvs_to_vcf_record("ENST1:c.99A>G", CDS) is None       # past the end of the CDS
    assert hgvs_to_vcf_record("ENSP1:p.Arg5Trp", CDS) is None


def test_answers_carry_only_the_picked_transcript_in_rest_form():
    rows = {"13_201_A/G": [
        {"Feature": "ENST1.4", "Consequence": "missense_variant,splice_region_variant", "Codons": "Aca/Gca",
         "Extra": "SIFT=deleterious(0.01);am_pathogenicity=0.86;am_class=likely_pathogenic;PICK=1"},
        {"Feature": "ENST5.1", "Consequence": "intron_variant", "Codons": "-", "Extra": "SIFT=tolerated(0.5)"},
    ]}
    hgvs = ["ENST1.4:c.12A>G", "ENST9:c.5A>G"]
    out = rest_shaped_entries(hgvs, [("13", 201, "A", "G"), None], rows)
    assert out[1] is None
    assert out[0] == {
        "input": "ENST1.4:c.12A>G", "seq_region_name": "13", "start": 201, "allele_string": "A/G",
        "transcript_consequences": [{
            "transcript_id": "ENST1", "consequence_terms": ["missense_variant", "splice_region_variant"],
            "codons": "Aca/Gca", "sift_prediction": "deleterious", "sift_score": 0.01,
            "alphamissense": {"am_pathogenicity": 0.86, "am_class": "likely_pathogenic"}}],
    }


def test_a_row_without_a_transcript_or_codons_is_handled():
    rows = {"1_5_A/G": [{"Feature": "ENST7.2", "Consequence": "intron_variant", "Codons": "-", "Extra": "PICK=1"}]}
    tc = rest_shaped_entries(["1:g.5A>G"], [("1", 5, "A", "G")], rows)[0]["transcript_consequences"][0]
    assert tc == {"transcript_id": "ENST7", "consequence_terms": ["intron_variant"], "codons": None,
                  "sift_prediction": None, "sift_score": None}


def test_a_bystander_in_the_stop_codon_maps_once_the_stop_codon_is_loaded(tmp_path):
    """Ensembl's GTF keeps the stop codon out of CDS; coding numbering counts it."""
    import gzip
    from neighbor_drill.offline_vep import load_cds_intervals
    gtf = tmp_path / "t.gtf.gz"
    with gzip.open(gtf, "wt") as fh:
        fh.write('7\tensembl\tCDS\t100\t108\t.\t-\t0\ttranscript_id "ENST3";\n')
        fh.write('7\tensembl\tstop_codon\t97\t99\t.\t-\t0\ttranscript_id "ENST3";\n')
    plain = load_cds_intervals(gtf, {"ENST3"})
    with_stop = load_cds_intervals(gtf, {"ENST3"}, with_stop_codon=True)
    assert hgvs_to_vcf_record("ENST3:c.10A>G", plain) is None            # first base of the stop codon
    assert hgvs_to_vcf_record("ENST3:c.10A>G", with_stop) == ("7", 99, "T", "C")
    assert hgvs_to_vcf_record("ENST3:c.1A>G", plain) == hgvs_to_vcf_record("ENST3:c.1A>G", with_stop)


# ── Codon replacements: the read-through score and Improve's same-codon bystanders ──
# Both ask about a whole codon, as `c.START_ENDdelinsNNN` on the variant's transcript. The
# record needs the genome's own bases as its reference allele, so the genome is passed in.

def _span(chrom: str, start: int, end: int) -> str:
    """Stands in for the genome: names the span it was asked for instead of returning bases."""
    return f"<{chrom}:{start}-{end}>"


def test_a_codon_replacement_maps_to_its_genomic_span():
    # CDS positions 4-6 are bases 103-105 of the first block on a plus-strand transcript
    assert hgvs_to_vcf_record("ENST1.4:c.4_6delinsTGG", CDS, _span) == ("13", 103, "<13:103-105>", "TGG")
    # on a minus strand CDS 1-3 are bases 509, 508, 507, and the codon is reverse-complemented
    assert hgvs_to_vcf_record("ENST2.1:c.1_3delinsTGG", CDS, _span) == ("7", 507, "<7:507-509>", "CCA")


def test_a_codon_split_by_an_intron_is_replaced_together_with_the_intron():
    """What the Ensembl service did with such a codon: it replaced everything between the two
    ends, intron included, and so reported no missense change and no SIFT."""
    assert hgvs_to_vcf_record("ENST1:c.9_11delinsTGG", CDS, _span) == ("13", 108, "<13:108-200>", "TGG")


def test_a_codon_replacement_needs_the_genome_and_a_known_transcript():
    assert hgvs_to_vcf_record("ENST1:c.4_6delinsTGG", CDS) is None           # no genome to read the reference from
    assert hgvs_to_vcf_record("ENST9:c.4_6delinsTGG", CDS, _span) is None    # transcript not loaded
    assert hgvs_to_vcf_record("ENST1:c.19_21delinsTGG", CDS, _span) is None  # ends past the CDS


def test_a_long_reference_allele_gets_a_short_identifier():
    from neighbor_drill.offline_vep import record_id
    assert record_id(("13", 201, "A", "G")) == "13_201_A/G"                  # unchanged for a single base
    assert record_id(("13", 103, "CGA", "TGG")) == "13_103_CGA/TGG"
    assert record_id(("13", 108, "A" * 93, "TGG")) == "13_108_93bp/TGG"


def test_the_answer_for_a_codon_replacement_is_found_by_its_record():
    record = ("13", 103, "CGA", "TGG")
    rows = {"13_103_CGA/TGG": [{"Feature": "ENST1.4", "Consequence": "missense_variant", "Codons": "CGA/TGG",
                                "Extra": "SIFT=deleterious(0.02);PICK=1"}]}
    entry = rest_shaped_entries(["ENST1.4:c.4_6delinsTGG"], [record], rows)[0]
    assert entry["allele_string"] == "CGA/TGG" and entry["start"] == 103
    assert entry["transcript_consequences"] == [{
        "transcript_id": "ENST1", "consequence_terms": ["missense_variant"], "codons": "CGA/TGG",
        "sift_prediction": "deleterious", "sift_score": 0.02}]


# ── A coding sequence annotated without its start ──
# Ensembl numbers such a sequence from a padded start, so that position 1 is the first base
# of a codon: one missing base is counted before a first CDS feature of phase 2, two before
# one of phase 1. The GTF's features, and the CDS sequence file, start at the first base that
# exists. A codon replacement is written in Ensembl's numbering (it comes from VEP's
# `CDS_position`), so the pad comes off before it is placed. A single-base bystander is
# written by counting along the sequence file, and is placed as it stands.

def _gtf(tmp_path, *features):
    import gzip
    path = tmp_path / "t.gtf.gz"
    with gzip.open(path, "wt") as fh:
        for kind, start, end, strand, phase, transcript in features:
            fh.write(f'7\tensembl\t{kind}\t{start}\t{end}\t.\t{strand}\t{phase}\ttranscript_id "{transcript}";\n')
    return path


def test_the_pad_of_an_incomplete_first_codon_is_read_from_the_first_cds_feature(tmp_path):
    from neighbor_drill.offline_vep import load_cds_intervals
    gtf = _gtf(tmp_path,
               ("CDS", 100, 109, "+", 2, "PLUS"), ("CDS", 200, 209, "+", 1, "PLUS"),
               ("CDS", 500, 509, "-", 0, "MINUS"), ("CDS", 600, 609, "-", 1, "MINUS"),
               ("CDS", 800, 809, "+", 0, "WHOLE"), ("CDS", 900, 909, "+", 2, "WHOLE"))
    cds = load_cds_intervals(gtf, {"PLUS", "MINUS", "WHOLE"})
    assert cds["PLUS"]["pad"] == 1      # first feature on a plus strand is the lowest: phase 2
    assert cds["MINUS"]["pad"] == 2     # on a minus strand it is the highest: phase 1
    assert cds["WHOLE"]["pad"] == 0     # a later feature's phase is not a missing start


def test_a_codon_replacement_is_placed_after_removing_the_pad():
    padded = {"ENST1": {"strand": "+", "chrom": "13", "cds": [(100, 109), (200, 209)], "pad": 1}}
    # Ensembl's positions 5-7 are the 4th to 6th bases that exist: 103-105
    assert hgvs_to_vcf_record("ENST1:c.5_7delinsTGG", padded, _span) == ("13", 103, "<13:103-105>", "TGG")
    assert hgvs_to_vcf_record("ENST1:c.1_3delinsTGG", padded, _span) is None      # reaches into the missing base
    # a single-base bystander counts along the sequence that exists, and is not shifted
    assert hgvs_to_vcf_record("ENST1:c.4A>G", padded) == ("13", 103, "A", "G")
