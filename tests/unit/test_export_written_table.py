"""The table the export writes is the table the oracle's bystander statistics read.

Six numbers of the manuscript (the mean and spread of adenosines and of deleterious bystanders
per variant, and the 889 variants with none) are computed from Table S1 by
`verify_counts.bystander_stats`, which finds a bystander's CADD score by its place in the
record the export writes. The two ends were never run against each other: here the export's
own writer writes a small table and the statistics are taken from that file.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import verify_counts  # noqa: E402

_spec = importlib.util.spec_from_file_location("export_tables", ROOT / "scripts" / "export_tables.py")
assert _spec and _spec.loader
export_tables = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(export_tables)


def _bystander(position: int, cadd: float | None, consequence: str = "Missense") -> dict:
    return {"consequence": consequence, "genomic_position": position, "sift_score": 0.01 if cadd else None,
            "sift_prediction": "deleterious" if cadd else None, "cadd_phred": cadd, "ref_codon": "AAG", "ref_aa": "Lys",
            "alt_codon": "GAG", "alt_aa": "Glu", "cds_position": position - 900}


def _variant(number: int, bystanders: list[dict]) -> dict:
    return {"variant_id": number, "chr": "1", "pos": 1000 + number, "ref": "G", "alt": "A", "ref_codon": "CGG", "alt_codon": "CAG",
            "consequences": ["Missense"], "gene_ensg": "ENSG00000000001", "gene_symbol": "GENE", "strand": "+",
            "sfari_gene_score": 1, "sfari_syndromic": None, "sift": 0.0, "cadd": 31.0, "gnomade_af": None, "max_af": None,
            "max_af_pops": None, "off_targets": [0], "bystanders": bystanders}


VARIANTS = [
    _variant(1, [_bystander(995, 26.1), _bystander(1003, 24.9), _bystander(1007, None, "Synonymous")]),   # one at or above 25
    _variant(2, []),                                                                                      # none at all
    _variant(3, [_bystander(1001, 25.0), _bystander(1002, 31.0)]),                                        # 25 itself counts
    _variant(4, [_bystander(1004, 12.5)]),
]


@pytest.fixture()
def table(tmp_path: Path) -> Path:
    path = tmp_path / "TableS1_Fixable_variants.csv"
    export_tables.write_merged_csv(path, VARIANTS, None)
    return path


def test_the_statistics_read_what_the_export_wrote(table: Path) -> None:
    stats = verify_counts.bystander_stats(table)
    assert stats["variants"] == 4
    assert stats["adenosines_per_variant_mean"] == pytest.approx((3 + 0 + 2 + 1) / 4)
    assert stats["deleterious_per_variant_mean"] == pytest.approx((1 + 0 + 2 + 0) / 4)
    assert stats["variants_without_deleterious_bystander"] == 2
    assert stats["deleterious_per_variant_sd"] == pytest.approx(0.829, abs=0.001), "the population standard deviation"


def test_the_score_is_found_by_its_place_in_the_record(table: Path) -> None:
    """The fifth field. A bystander with no score writes NULL there, which is no number and so
    no deleterious bystander; the positions and the SIFT score before it are numbers too."""
    header, first = table.read_text().splitlines()[:2]
    assert header.endswith("bystanders(consequence; genomic_position (1-based); sift_score; sift_prediction; cadd_phred; "
                           "ref_codon; ref_aa; alt_codon; alt_aa)")
    assert first.endswith("(Missense;995;0.01;deleterious;26.1;AAG;Lys;GAG;Glu) | (Missense;1003;0.01;deleterious;24.9;AAG;Lys;GAG;Glu)"
                          " | (Synonymous;1007;NULL;NULL;NULL;AAG;Lys;GAG;Glu)")
    assert [float(found) for found in verify_counts._BYSTANDER_CADD.findall(first)] == [26.1, 24.9]


def test_a_variant_with_no_bystander_is_written_and_counted(table: Path) -> None:
    second = table.read_text().splitlines()[2]
    assert second.endswith(",0,NULL")
    assert verify_counts.bystander_stats(table)["variants"] == len(VARIANTS)
