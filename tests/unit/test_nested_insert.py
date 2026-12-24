"""nested_insert must perform the single-row upserts Hasura performed, in Hasura's order.

These tests pin the order and the SQL shape offline. That the result is the same database is
shown by a rebuild compared with the published one (docs/decisions/0017).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

import nested_insert as ni  # noqa: E402
from nested_insert import Catalog, Relationship, flatten, render  # noqa: E402

CATALOG = Catalog.load(REPO_ROOT / "db" / "hasura_metadata.json", REPO_ROOT / "db" / "schema.sql")
UPSERT = {"constraint": "k", "update_columns": ["x"]}


def order(plan: ni.Plan) -> list[tuple[int, str]]:
    """Every attempt of a plan as (sequence number, table), in the order the attempts run."""
    return sorted((a.seq, t) for t, attempts in plan.attempts.items() for a in attempts)


def test_catalog_reads_the_relationships_phase_2_uses() -> None:
    rels = CATALOG.relationships
    assert rels["variants"]["coordinate"] == Relationship("object", "coordinates", "coordinate_id", "id")
    assert rels["variants"]["gene"] == Relationship("object", "genes", "gene_ensg", "ensg")
    assert rels["genes"]["transcripts"] == Relationship("array", "transcripts", "ensg", "gene_ensg")
    assert rels["transcripts"]["protein"] == Relationship("object", "proteins", "protein_ensp", "ensp")
    assert rels["variants"]["variants_sources"].remote_column == "variant_id"
    # allele_frequency holds the key on the other side; phase 2 never inserts through it
    assert "allele_frequency" not in rels["variants"]


def test_parents_come_before_the_row_and_children_after() -> None:
    plan = flatten(CATALOG, "variants", [{
        "ref": "A", "alt": "G",
        "variants_sources": {"data": [{"source_id": 3}], "on_conflict": UPSERT},
        "coordinate": {"data": {"chr": "1", "start": 5}, "on_conflict": UPSERT},
    }], UPSERT)
    assert order(plan) == [(1, "coordinates"), (2, "variants"), (3, "variants_sources")]
    variant = plan.attempts["variants"][0]
    assert variant.scalars == {"ref": "A", "alt": "G"}
    assert variant.references["coordinate_id"] == ni.Reference("coordinates", 1, "id")
    assert plan.attempts["variants_sources"][0].references["variant_id"] == ni.Reference("variants", 2, "id")


def test_the_reference_codon_is_inserted_before_the_alternate() -> None:
    """Published codon 1 is ACC and codon 2 is ACT for `acC/acT`, though alt_codon is given first."""
    codon = lambda nt3: {"data": {"nt1": "A", "nt2": "C", "nt3": nt3, "is_stop": False,
                                  "amino_acid": {"data": {"full_name": "Threonine"}, "on_conflict": UPSERT}},
                         "on_conflict": UPSERT}
    plan = flatten(CATALOG, "variants", [{"ref": "C", "alt": "T", "alt_codon": codon("T"), "ref_codon": codon("C")}], UPSERT)
    assert [a.scalars["nt3"] for a in plan.attempts["codons"]] == ["C", "T"]
    assert order(plan) == [(1, "amino_acids"), (2, "codons"), (3, "amino_acids"), (4, "codons"), (5, "variants")]


def test_an_unpinned_pair_of_relationships_to_one_table_is_refused() -> None:
    catalog = Catalog({"t": {"a": Relationship("object", "u", "a_id", "id"),
                             "b": Relationship("object", "u", "b_id", "id")}})
    with pytest.raises(ValueError, match="Pin it"):
        flatten(catalog, "t", [{"a": {"data": {"n": 1}}, "b": {"data": {"n": 2}}}], None)


def test_a_null_relationship_inserts_nothing_and_a_single_object_is_a_list_of_one() -> None:
    plan = flatten(CATALOG, "variants", [{
        "ref": "A", "alt": "G", "gene": None, "exon": None,
        "variants_features": {"data": {"feature": {"data": {"type": "Transcript", "identifier": "ENST1"}, "on_conflict": UPSERT}},
                              "on_conflict": UPSERT},
    }], UPSERT)
    assert order(plan) == [(1, "variants"), (2, "features"), (3, "variants_features")]
    assert plan.attempts["variants"][0].scalars == {"ref": "A", "alt": "G", "exon": None}
    assert set(plan.attempts["variants_features"][0].references) == {"variant_id", "feature_id"}


def test_children_nested_two_levels_take_their_keys_from_the_right_rows() -> None:
    plan = flatten(CATALOG, "variants", [{
        "ref": "A", "alt": "G",
        "gene": {"data": {"ensg": "ENSG1", "strand": "+", "transcripts": {"data": [{
            "enst": "ENST1",
            "protein": {"data": {"ensp": "ENSP1"}, "on_conflict": UPSERT},
        }], "on_conflict": UPSERT}}, "on_conflict": UPSERT},
    }], UPSERT)
    assert order(plan) == [(1, "genes"), (2, "proteins"), (3, "transcripts"), (4, "variants")]
    transcript = plan.attempts["transcripts"][0]
    assert transcript.references == {"gene_ensg": ni.Reference("genes", 1, "ensg"),
                                     "protein_ensp": ni.Reference("proteins", 2, "ensp")}


@pytest.mark.parametrize("value, text", [
    (None, "\\N"), ("", ""), (True, "t"), (False, "f"), (7, "7"), (0.3, "0.3"), (1e-05, "1e-05"),
    ("a\tb\\c\nd", "a\\tb\\\\c\\nd"), ("\\.", "\\\\."),
])
def test_copy_text(value: ni.Scalar, text: str) -> None:
    assert ni.copy_text(value) == text


def test_render_replays_parents_first_and_keeps_each_shape_of_insert() -> None:
    plan = flatten(CATALOG, "proteins", [{
        "ensp": "ENSP1",
        "proteins_annotations": {"data": [
            {"source_id": 1, "identifier": "ENSP1", "version_number": 4},
            {"source_id": 5, "identifier": "UPI1"},          # version_number left to its DEFAULT
        ], "on_conflict": {"constraint": "pa_key", "update_columns": ["identifier", "version_number"]}},
    }], {"constraint": "proteins_pkey", "update_columns": ["ensp"]})
    sql = render(plan)
    assert sql.startswith("BEGIN;") and sql.rstrip().endswith("COMMIT;")
    assert sql.index('INSERT INTO public."proteins" ') < sql.index('INSERT INTO public."proteins_annotations" ')
    assert 'ON CONFLICT ON CONSTRAINT "proteins_pkey" DO UPDATE SET "ensp" = EXCLUDED."ensp" RETURNING "ensp" INTO STRICT v_0' in sql
    # two shapes: with and without version_number, so the DEFAULT applies where it was left out
    assert 'INSERT INTO public."proteins_annotations" ("identifier", "protein_ensp", "source_id", "version_number")' in sql
    assert 'INSERT INTO public."proteins_annotations" ("identifier", "protein_ensp", "source_id") VALUES' in sql
    assert '"version_number" = EXCLUDED."version_number"' in sql
    # the child's key is resolved from the parent attempt, in attempt order
    assert 'LEFT JOIN "_ni_proteins_ret" p0 ON p0._seq = a."_p_protein_ensp"' in sql
    assert "ORDER BY a._seq" in sql
    data = sql.split('FROM STDIN;\n')[2].split("\n\\.")[0].split("\n")
    assert data == ["ENSP1\t1\t4\t2\t1\t1", "UPI1\t5\t\\N\t3\t2\t1"]


def test_render_refuses_two_conflict_rules_for_one_table() -> None:
    plan = ni.Plan()
    plan.add("t", {"a": 1}, {}, ni.Conflict("k1", ("a",)))
    plan.add("t", {"a": 2}, {}, ni.Conflict("k2", ("a",)))
    with pytest.raises(ValueError, match="different conflict rules"):
        render(plan)
