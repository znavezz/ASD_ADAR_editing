"""Guide building exists twice, on purpose. This pins where the copies agree and where not.

`pipeline/phase3_guides.py` builds the Fix and Rescue guides; the Improve path in
`pipeline/neighbor_drill/improve_guides_pipeline.py` carries its own condensed copy of
the same steps. They were left forked (docs/decisions/0007) because merging them would
change how Improve bystanders are scored, which is a decision about the analysis, not a
refactor. These tests make either copy drifting from the recorded state fail loudly.

Phase 3 is a script that queries the database at import, so its functions are lifted out
of the source and executed alone rather than imported.
"""
import ast
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PHASE3 = ROOT / "pipeline" / "phase3_guides.py"
IMPROVE = ROOT / "pipeline" / "neighbor_drill" / "improve_guides_pipeline.py"


def _lift(path, *names):
    src = path.read_text()
    fns = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert {f.name for f in fns} == set(names), f"{path.name} no longer defines {names}"
    ns = {"Tuple": tuple}
    exec(compile(ast.Module(fns, []), str(path), "exec"), ns)
    return ns


p3 = _lift(PHASE3, "_find_bystanders", "_make_guide_obj", "_pick_tc")
ig = _lift(IMPROVE, "find_bystanders", "make_guide_obj", "_pick_tc")


def test_bystander_finders_agree_on_every_valid_input():
    rng = random.Random(1234)
    for _ in range(20000):
        guide = "".join(rng.choice("ACGTacgtN") for _ in range(rng.randint(1, 41)))
        idx = rng.randrange(len(guide))
        args = (guide, idx, rng.randint(1, 10**8), rng.choice("+-"), rng.choice([0, 1, 5, 10, 20]))
        assert ig["find_bystanders"](*args) == p3["_find_bystanders"](*args), args


def test_only_phase3_rejects_an_out_of_range_variant_index():
    """Known difference: Improve returns a wrong answer for an index phase 3 refuses."""
    with pytest.raises(ValueError):
        p3["_find_bystanders"]("ACGTACGT", 99, 100)
    assert ig["find_bystanders"]("ACGTACGT", 99, 100) == []


def test_guide_objects_agree_when_there_is_no_rescue_score():
    args = ("pre_mRNA", 7, "ACGTA", 2, "Improve")
    assert ig["make_guide_obj"](*args) == p3["_make_guide_obj"](*args)


def test_neither_copy_falls_back_to_another_transcript():
    """Asked for a transcript the Ensembl response does not contain, both copies return
    nothing. Improve used to return the first transcript it was given, which is another
    transcript's annotation; docs/decisions/0007 recorded that difference and
    docs/decisions/0013 removed it."""
    entry = {"transcript_consequences": [{"transcript_id": "ENST1", "sift_score": 0.01}]}
    ig["TRANSCRIPT_MISSES"] = 0   # the lifted function counts its misses in a module global
    assert p3["_pick_tc"](entry, "ENST9") == {}
    assert ig["_pick_tc"](entry, "ENST9") == {}
    assert ig["TRANSCRIPT_MISSES"] == 1
    assert p3["_pick_tc"](entry, "ENST1") == ig["_pick_tc"](entry, "ENST1")


def test_both_copies_run_blat_with_the_same_parameters():
    flags = ["-out=psl", "-stepSize=5", "-repMatch=2253", "-minScore=20", "-minIdentity=0"]
    for path in (PHASE3, IMPROVE):
        text = path.read_text()
        assert all(f"'{f}'" in text or f'"{f}"' in text for f in flags), path.name
        assert "IDENTITY_THRESHOLDS = [100, 95, 90, 85]" in text, path.name


def test_improve_scores_bystanders_without_alphamissense():
    """Known difference, deliberate ("per spec" in the source): Improve stores no
    AlphaMissense for its bystanders. The offline annotation both copies now share computes
    it, and only phase 3 reads it."""
    assert "am_pathogenicity" not in IMPROVE.read_text()
    assert "am_pathogenicity" in PHASE3.read_text()
