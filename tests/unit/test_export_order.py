"""Supplementary tables list each variant's bystanders in a fixed order.

The export used to take database order, which follows bystander ids, and parallel inserts
do not fix ids: two rebuilds of the same data listed 6 to 17 variants' bystanders
differently, so TableS1 and TableS2 could not be reproduced byte for byte
(docs/decisions/0009). They are now listed 5' to 3' along the transcript, which is the
order the published tables already used everywhere but in those rows.

The functions are lifted from the script's source, as they had to be while it loaded `.env`
at import.
"""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "scripts" / "export_tables.py"


def _lift() -> dict:
    tree = ast.parse(SRC.read_text())
    wanted = {"_bystander_order", "_bystander_tuple", "_fmt", "_join_scalars"}
    names = {"NULL", "BYSTANDER_TUPLE_FIELDS"}
    keep = [n for n in tree.body
            if (isinstance(n, ast.FunctionDef) and n.name in wanted)
            or (isinstance(n, ast.Assign) and any(getattr(t, "id", None) in names for t in n.targets))]
    ns: dict = {}
    exec(compile(ast.Module(keep, []), str(SRC), "exec"), ns)
    return ns


ns = _lift()


def _b(gp: int | None, cp: int | None = None, csq: str = "Missense") -> dict:
    return {"consequence": csq, "genomic_position": gp, "sift_score": None, "sift_prediction": None,
            "cadd_phred": None, "ref_codon": None, "ref_aa": None, "alt_codon": None, "alt_aa": None,
            "cds_position": cp}


def test_plus_strand_bystanders_run_up_the_genome():
    bys = [_b(161576163), _b(161576149), _b(161576152)]
    bys.sort(key=lambda b: ns["_bystander_order"](b, False))
    assert [b["genomic_position"] for b in bys] == [161576149, 161576152, 161576163]


def test_minus_strand_bystanders_run_down_the_genome():
    bys = [_b(61021843), _b(61021859), _b(61021848)]
    bys.sort(key=lambda b: ns["_bystander_order"](b, True))
    assert [b["genomic_position"] for b in bys] == [61021859, 61021848, 61021843]


def test_the_order_is_total_so_input_order_never_shows_through():
    a, b, c = _b(5, csq="Intron"), _b(5, csq="Splice"), _b(None, cp=12)
    for perm in ([a, b, c], [c, b, a], [b, c, a]):
        assert sorted(perm, key=lambda x: ns["_bystander_order"](x, False)) == [a, b, c]


def test_extract_sorts_with_the_variants_strand():
    text = SRC.read_text()
    assert 'minus = gene.get("strand") == "-"' in text
    assert "bystanders.sort(key=lambda b: _bystander_order(b, minus))" in text
