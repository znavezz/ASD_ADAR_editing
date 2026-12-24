"""Bystanders are annotated offline, with answers shaped like the Ensembl REST ones.

Phase 3 asked the Ensembl GRCh37 REST service about every bystander, by HGVS, with
pick=1, and those answers changed between builds (docs/decisions/0009). The offline
stand-in maps each HGVS to a genomic VCF record, runs the pinned VEP image once with
--flag_pick, and returns one REST-shaped answer per HGVS carrying the picked transcript,
so the code that reads the answers is unchanged (docs/decisions/0014).
"""
from pathlib import Path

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
    """The record spans from one end of the codon to the other, intron included. VEP still
    reports the codon change and its SIFT for most such records (33 of the 38 in this data,
    seven of them rows of Table S2), so the placement of both ends matters."""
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
# VEP numbers such a sequence from a padded start, so that position 1 is the first base of a
# codon: one missing base is counted before a first CDS feature of phase 2, two before one of
# phase 1. The CDS sequence file is padded the same way, with N. Only the GTF's features start
# at the first base that exists. Every coding position the pipeline writes comes either from
# VEP's `CDS_position` or from counting along that file, so every one of them has the pad
# taken off before it is placed on the genome.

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


def test_every_coding_position_is_placed_after_removing_the_pad():
    from neighbor_drill.offline_vep import cds_to_genomic
    padded = {"ENST1": {"strand": "+", "chrom": "13", "cds": [(100, 109), (200, 209)], "pad": 1},
              "ENST2": {"strand": "-", "chrom": "7", "cds": [(500, 509)], "pad": 2}}
    # position 1 is the missing base; position 2 is the first base that exists
    assert cds_to_genomic(padded["ENST1"], 1) is None
    assert cds_to_genomic(padded["ENST1"], 2) == 100
    assert cds_to_genomic(padded["ENST2"], 3) == 509
    # VEP's positions 5-7 are the 4th to 6th bases that exist: 103-105
    assert hgvs_to_vcf_record("ENST1:c.5_7delinsTGG", padded, _span) == ("13", 103, "<13:103-105>", "TGG")
    assert hgvs_to_vcf_record("ENST1:c.1_3delinsTGG", padded, _span) is None      # reaches into the missing base
    # a single-base change is numbered the same way, and moves with it
    assert hgvs_to_vcf_record("ENST1:c.5A>G", padded) == ("13", 103, "A", "G")
    assert hgvs_to_vcf_record("ENST2:c.3A>G", padded) == ("7", 509, "T", "C")
    # a complete coding sequence has no pad, and a hand-written record without one means none
    assert cds_to_genomic({"strand": "+", "cds": [(100, 109)]}, 1) == 100


# ── The whole call, with VEP itself replaced by a canned answer ──

def _fasta(tmp_path, name: str, bases: str):
    path = tmp_path / "genome.fa"
    path.write_text(f">{name}\n{bases}\n")
    return path


def test_the_genome_is_read_whatever_its_chromosome_names_and_case(tmp_path):
    from neighbor_drill.offline_vep import genome_reader
    read = genome_reader(_fasta(tmp_path, "chr7", "acgtACGTnn"))
    assert read("7", 2, 4) == "CGT"          # a bare name finds chr7, soft-masked bases come back upper-case
    assert read("7", 1, 1) == "A"


def test_the_whole_call_writes_one_record_per_question_and_finds_each_answer(tmp_path, monkeypatch):
    """One single-base question, one whole codon on a transcript no single-base question names,
    and one codon split by an intron whose reference is too long to serve as an identifier."""
    from neighbor_drill import offline_vep as ov
    intron = "G" * 80
    #         1-based:  1..10 exon one, 11..90 intron, 91..100 exon two
    genome = _fasta(tmp_path, "7", "ACGTACGTAC" + intron + "TTTTTTTTTT")
    gtf = _gtf(tmp_path, ("CDS", 1, 10, "+", 0, "ENST11"), ("CDS", 91, 100, "+", 0, "ENST11"),
               ("CDS", 1, 10, "+", 0, "ENST22"))
    questions = ["ENST11.1:c.2C>T", "ENST22.3:c.4_6delinsTGG", "ENST11.1:c.10_12delinsTGG"]
    seen = {}

    def canned_vep(vcf, out, **kwargs):
        seen["vcf"], seen["out"], seen["args"] = Path(vcf).name, Path(out).name, kwargs["extra_args"]
        lines = [l.split("\t") for l in Path(vcf).read_text().splitlines() if not l.startswith("#")]
        seen["records"] = [(c[0], int(c[1]), c[2], c[3], c[4]) for c in lines]
        rows = ["#Uploaded_variation\tFeature\tConsequence\tCodons\tExtra"]
        for c in lines:
            transcript = "ENST22.3" if c[3] == "TAC" else "ENST11.1"
            rows.append(f"{c[2]}\t{transcript}\tmissense_variant\t{c[3][:3]}/{c[4]}\tSIFT=tolerated(0.5);PICK=1")
        Path(out).write_text("\n".join(rows) + "\n")

    monkeypatch.setattr(ov, "run_offline_vep", canned_vep)
    answers = ov.vep_hgvs_offline(questions, gtf_path=gtf, vep_cache=tmp_path, genome_fasta=genome,
                                  work_dir=tmp_path / "work", name="rescue_sift")
    assert (seen["vcf"], seen["out"]) == ("rescue_sift.vcf", "rescue_sift_vep.txt")
    assert "--flag_pick" in seen["args"]
    assert seen["records"] == [
        ("7", 2, "7_2_C/T", "C", "T"),
        ("7", 4, "7_4_TAC/TGG", "TAC", "TGG"),
        ("7", 10, "7_10_83bp/TGG", "C" + intron + "TT", "TGG"),     # the codon's three bases and the intron between
    ]
    assert [a["transcript_consequences"][0]["sift_score"] for a in answers] == [0.5, 0.5, 0.5]
    assert [a["transcript_consequences"][0]["transcript_id"] for a in answers] == ["ENST11", "ENST22", "ENST11"]
