"""The Improve pipeline never scores a bystander with another transcript's annotation.

Ensembl's REST call uses pick=1 and answers with one transcript, usually the one asked
about. When it is not, phase 3 leaves the bystander's codon, SIFT and consequence blank,
and Improve used to take whatever transcript came back. Both now leave it blank
(docs/decisions/0013). The function is lifted from the source because the module needs a
database to import.
"""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "pipeline" / "neighbor_drill" / "improve_guides_pipeline.py"


def _lift():
    tree = ast.parse(SRC.read_text())
    keep = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "_pick_tc")
            or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "TRANSCRIPT_MISSES")]
    ns: dict = {}
    exec(compile(ast.Module(keep, []), str(SRC), "exec"), ns)
    return ns


def test_another_transcript_is_not_used():
    ns = _lift()
    entry = {"transcript_consequences": [{"transcript_id": "ENST1", "sift_score": 0.01}]}
    assert ns["_pick_tc"](entry, "ENST9") == {}
    assert ns["TRANSCRIPT_MISSES"] == 1


def test_the_requested_transcript_is_used():
    ns = _lift()
    tc = {"transcript_id": "ENST1", "sift_score": 0.01}
    assert ns["_pick_tc"]({"transcript_consequences": [tc]}, "ENST1") == tc
    assert ns["TRANSCRIPT_MISSES"] == 0


def test_without_a_transcript_the_first_answer_is_used():
    ns = _lift()
    tc = {"transcript_id": "ENST1"}
    assert ns["_pick_tc"]({"transcript_consequences": [tc]}) == tc
    assert ns["_pick_tc"](None, "ENST1") == {}
