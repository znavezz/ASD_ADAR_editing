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
