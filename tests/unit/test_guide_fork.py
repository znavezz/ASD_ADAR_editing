"""Both study paths share the guide builder and retain distinct annotation policies."""
import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

import guide_building as guides

ROOT = Path(__file__).resolve().parents[2]
PHASE3 = ROOT / "pipeline" / "phase3_guides.py"
IMPROVE = ROOT / "pipeline" / "neighbor_drill" / "improve_guides_pipeline.py"


def test_both_paths_use_the_shared_builder() -> None:
    for path in (PHASE3, IMPROVE):
        tree = ast.parse(path.read_text())
        calls = {ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
        assert {"guides.build_guide", "guides.count_hits", "guides.prepare_guide"} <= calls, path


def test_out_of_range_variant_index_is_rejected() -> None:
    with pytest.raises(ValueError, match="out of bounds"):
        guides.find_bystanders("ACGTACGT", 99, 100)


@pytest.mark.parametrize("kind", ["pre_mRNA", "mature_mRNA"])
@pytest.mark.parametrize("edit_type", ["Fix", "Rescue", "Improve"])
def test_guide_insert_keeps_the_variant_link_and_all_counts(kind: str, edit_type: str) -> None:
    score = 0.07 if edit_type == "Rescue" else None
    guide, positions = guides.build_guide({"1": "ACGTA"}, "1", 3, "+", kind, 17, edit_type)
    assert [b["position"] for b in positions] == [1, 5]
    assert guide["rescue_sift"] is None
    guide["rescue_sift"] = score
    guide.update({"hits_85": 4, "hits_90": 3, "hits_95": 2, "hits_100": 1})
    assert guides.prepare_guide(guide) == {
        "sequence": "ACGTA", "type": kind,
        "hits_85": 4, "hits_90": 3, "hits_95": 2, "hits_100": 1,
        "variants_guides": {
            "data": [{"variant_id": 17, "variant_idx": 3, "edit_type": edit_type, "rescue_sift": score}],
            "on_conflict": {
                "constraint": "variants_guides_pkey",
                "update_columns": ["variant_idx", "edit_type", "rescue_sift"],
            },
        },
    }


def test_alignment_parameters_and_cleanup(tmp_path: Path) -> None:
    config = guides.Blat("blat", tmp_path, 1, "study", ThreadPoolExecutor)
    with patch("guide_building.subprocess.run", side_effect=RuntimeError("failed")) as run:
        with pytest.raises(RuntimeError, match="failed"):
            guides.run_blat_chunk([], "reference", 0, "test", config)
    assert run.call_args.args[0][4:] == [
        "-out=psl", "-stepSize=5", "-repMatch=2253", "-minScore=20", "-minIdentity=0",
    ]
    assert guides.IDENTITY_THRESHOLDS == [100, 95, 90, 85]
    assert not list(tmp_path.iterdir())


def test_improve_scores_bystanders_without_alphamissense() -> None:
    assert "am_pathogenicity" not in IMPROVE.read_text()
    assert "am_pathogenicity" in PHASE3.read_text()
