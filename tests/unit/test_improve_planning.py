"""The coding change the Improve path asks VEP about for a bystander in the therapy codon.

A bystander adenosine inside the codon the guide already edits changes that codon again.
`_codon_delins` writes the combined change, the therapy codon with that adenosine edited as
well, as the coding HGVS that offline VEP scores. It ran in no test.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMPROVE = ROOT / "pipeline" / "neighbor_drill" / "improve_guides_pipeline.py"

_functions = [node for node in ast.parse(IMPROVE.read_text()).body if isinstance(node, ast.FunctionDef) and node.name == "_codon_delins"]
assert len(_functions) == 1, "the Improve path no longer defines _codon_delins"
_namespace: dict = {}
exec(compile(ast.Module(_functions, []), str(IMPROVE), "exec"), _namespace)
codon_delins = _namespace["_codon_delins"]

GUIDE = {"post_dna": "GAT", "codon_cds_start": 100, "tid_ver": "ENST00000378536.4"}


def test_the_bystander_is_edited_in_the_codon_the_therapy_leaves() -> None:
    assert codon_delins(GUIDE, 1) == "ENST00000378536.4:c.100_102delinsGGT"
    assert codon_delins({**GUIDE, "post_dna": "AAA"}, 0) == "ENST00000378536.4:c.100_102delinsGAA"
    assert codon_delins({**GUIDE, "post_dna": "AAA"}, 2) == "ENST00000378536.4:c.100_102delinsAAG"


def test_a_position_that_holds_no_adenosine_after_the_therapy_gives_no_change() -> None:
    """The therapy may have edited that adenosine already, or it was never one."""
    assert codon_delins(GUIDE, 0) is None and codon_delins(GUIDE, 2) is None


def test_a_bystander_outside_the_codon_or_a_guide_with_no_therapy_codon_gives_no_change() -> None:
    assert codon_delins(GUIDE, None) is None
    assert codon_delins({**GUIDE, "post_dna": None}, 1) is None
