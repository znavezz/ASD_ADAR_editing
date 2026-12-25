"""What the ingestion makes of fifteen real VEP records.

`tests/data/fixtures/` holds fifteen variants of the paper's run with their real VEP output,
each chosen by a criterion (its README lists them), and no test read them. Phase 2 turns such
records into the rows every count of the funnel is taken from: a consequence becomes a region,
a predictor's `label(value)` a verdict and a number, a variant class the stored spelling, and
the frequency fields one row of `allele_frequencies` for a variant that has any.

Phase 2 is a script that fills the database at import, so its parsers are lifted out of the
source and executed alone rather than imported. `helpers` and `allele_freq_common` import.
"""
import ast
import re
from pathlib import Path
from typing import Optional, Tuple

import allele_freq_common
import helpers

ROOT = Path(__file__).resolve().parents[2]
PHASE2 = ROOT / "pipeline" / "phase2_db.py"


def _records() -> dict[str, dict[str, str]]:
    """The fixture's records by variant, the keys of the Extra column beside the fixed columns."""
    lines = [line.rstrip("\n").split("\t") for line in (ROOT / "tests/data/fixtures/vep_slice.txt").read_text().splitlines()
             if not line.startswith("##")]
    header = [name.lstrip("#") for name in lines[0]]
    records = {}
    for fields in lines[1:]:
        record = dict(zip(header, fields))
        record.update(pair.split("=", 1) for pair in record.pop("Extra").split(";") if "=" in pair)
        records[record["Uploaded_variation"]] = record
    return records


def _lift(*names: str) -> dict:
    """The named functions and constants of phase 2, without the rest of the script."""
    wanted = [node for node in ast.parse(PHASE2.read_text()).body
              if (isinstance(node, ast.FunctionDef) and node.name in names)
              or (isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in names)]
    assert {getattr(node, "name", None) or node.targets[0].id for node in wanted} == set(names), "phase 2 no longer defines these"
    namespace: dict = {"re": re, "Optional": Optional, "Tuple": Tuple}
    exec(compile(ast.Module(wanted, []), str(PHASE2), "exec"), namespace)
    return namespace


RECORDS = _records()
phase2 = _lift("_SCORE_RE", "parse_qualitative_quantitative", "VARIANT_CLASS_MAP", "normalize_variant_class", "split_id_version")


def test_the_fixture_holds_its_fifteen_variants_one_record_each() -> None:
    assert len(RECORDS) == 15
    assert {"11:4566422:T:C", "1:8418724:C:T", "X:601587:G:A"} <= set(RECORDS)


def test_a_consequence_becomes_the_region_the_counts_are_taken_by() -> None:
    regions = {variant: helpers.consequence_terms_to_regions(record["Consequence"].split(",")) for variant, record in RECORDS.items()}
    assert regions["11:4566422:T:C"] == ["StartLost"]
    assert regions["1:10725142:G:C"] == ["StopGained", "Splice"], "two terms, two regions, in VEP's order"
    assert regions["1:878759:T:G"] == ["Splice"]
    assert regions["1:865654:C:T"] == ["Synonymous"]
    assert regions["1:103616:CTTTTTTTT:CTTTT"] == ["Intron", "Other"], "a term this project has no region for is Other"
    assert sorted({region for found in regions.values() for region in found}) == [
        "Intron", "Missense", "Other", "Splice", "StartLost", "StopGained", "Synonymous"]


def test_terms_of_one_region_give_that_region_once() -> None:
    assert helpers.consequence_terms_to_regions(["splice_donor_variant", "splice_region_variant", None, "missense_variant"]) == ["Splice", "Missense"]
    assert helpers.consequence_terms_to_regions(None) == []


def test_a_predictors_answer_is_split_into_its_verdict_and_its_number() -> None:
    split = phase2["parse_qualitative_quantitative"]
    assert split(RECORDS["11:4566422:T:C"]["SIFT"]) == ("deleterious_low_confidence", 0.0)
    assert split(RECORDS["11:4566422:T:C"]["PolyPhen"]) == ("benign", 0.212)
    assert split(RECORDS["1:8418724:C:T"]["SIFT"]) == ("tolerated_low_confidence", 0.23)
    assert split(RECORDS["1:46658987:C:T"]["PolyPhen"]) == ("probably_damaging", 1.0)
    assert split(RECORDS["1:46658987:C:T"].get("SIFT")) == (None, None), "a missense variant with no SIFT must give nothing, not fail"
    assert split("benign") == ("benign", None)
    sift = [split(record["SIFT"]) for record in RECORDS.values() if "SIFT" in record]
    assert len(sift) == 6 and all(0 <= value <= 1 for _, value in sift)
    assert {label for label, _ in sift} == {"deleterious", "deleterious_low_confidence", "tolerated_low_confidence"}


def test_a_variant_class_is_stored_in_one_spelling() -> None:
    stored = {variant: phase2["normalize_variant_class"](record["VARIANT_CLASS"]) for variant, record in RECORDS.items()}
    assert stored["1:103616:CTTTTTTTT:CTTTT"] == "Deletion" and stored["1:840685:G:GT"] == "Insertion"
    assert sorted(set(stored.values())) == ["Deletion", "Insertion", "SNV"]
    assert phase2["normalize_variant_class"]("something_else") is None and phase2["normalize_variant_class"](None) is None


def test_a_transcript_is_split_from_its_version() -> None:
    assert phase2["split_id_version"](RECORDS["11:4566422:T:C"]["Feature"]) == ("ENST00000360213", 1)
    assert phase2["split_id_version"]("ENST00000360213") == ("ENST00000360213", 0)
    assert phase2["split_id_version"]("") == (None, 0)


def test_a_variant_with_no_frequency_gets_no_row() -> None:
    """Blanks are not zeros: a variant gnomAD does not hold is absent, not at frequency 0."""
    assert allele_freq_common.extract_frequencies(RECORDS["1:2237536:G:T"]) is None
    assert allele_freq_common.extract_frequencies({"gnomADe_AF": "-", "MAX_AF": "", "MAX_AF_POPS": "."}) is None
    found = allele_freq_common.extract_frequencies(RECORDS["1:865654:C:T"])
    assert found["gnomade_af"] == 0.0 and found["max_af"] == 0.0, "a frequency of 0 is a value and keeps its row"
    found = allele_freq_common.extract_frequencies(RECORDS["11:4566422:T:C"])
    assert (found["gnomade_af"], found["max_af"], found["max_af_pops"]) == (3.674e-05, 0.001178, "gnomADe_ASJ")
    assert found["gnomadg_af"] is None, "the GRCh37 cache carries no genome frequencies"


def test_each_variant_gets_at_most_one_frequency_row() -> None:
    lookup = {allele_freq_common.variant_key_from_uploaded(variant): number for number, variant in enumerate(RECORDS, start=1)}
    del lookup[("X", 601587, "G", "A")]                      # a record whose variant is not in the database
    records = [*RECORDS.values(), RECORDS["11:4566422:T:C"], {"Uploaded_variation": "not a variant"}]
    objects, stats = allele_freq_common.build_objects(records, lookup)
    with_a_frequency = [variant for variant, record in RECORDS.items() if allele_freq_common.extract_frequencies(record)]
    assert len(with_a_frequency) == 6
    assert [row["variant_id"] for row in objects] == sorted(lookup[allele_freq_common.variant_key_from_uploaded(variant)]
                                                           for variant in with_a_frequency if not variant.startswith("X"))
    assert len({row["variant_id"] for row in objects}) == len(objects) == 5
    assert stats == {"matched": 5, "no_variant_match": 1, "no_frequency_data": 9}
