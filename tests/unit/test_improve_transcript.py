"""The Improve pipeline never scores a bystander with another transcript's annotation."""
import pytest

from guide_building import Annotation, VepAnswer
from neighbor_drill import improve_guides_pipeline as improve


def test_another_transcript_is_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(improve, "TRANSCRIPT_MISSES", 0)
    entry: VepAnswer = {"transcript_consequences": [{"transcript_id": "ENST1", "sift_score": 0.01}]}
    assert improve._pick_tc(entry, "ENST9") == {}
    assert improve.TRANSCRIPT_MISSES == 1


def test_the_requested_transcript_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(improve, "TRANSCRIPT_MISSES", 0)
    tc: Annotation = {"transcript_id": "ENST1", "sift_score": 0.01}
    assert improve._pick_tc({"transcript_consequences": [tc]}, "ENST1") == tc
    assert improve.TRANSCRIPT_MISSES == 0


def test_without_a_transcript_the_first_answer_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(improve, "TRANSCRIPT_MISSES", 0)
    tc: Annotation = {"transcript_id": "ENST1"}
    assert improve._pick_tc({"transcript_consequences": [tc]}) == tc
    assert improve._pick_tc(None, "ENST1") == {}


def test_neighbor_edits_are_never_scored_with_another_transcript(monkeypatch: pytest.MonkeyPatch) -> None:
    """The neighbor-edit scorer used to fall back to any row with a SIFT score."""
    from neighbor_drill import offline_vep as ov
    rows = [{"Feature": "ENST5.1", "Extra": "SIFT=tolerated(0.5)"}, {"Feature": "ENST6.1", "Extra": ""}]
    before = ov.TRANSCRIPT_MISSES
    monkeypatch.setattr(ov, "TRANSCRIPT_MISSES", before)
    assert ov.row_for_transcript(rows, "ENST9.2") == {}
    assert ov.TRANSCRIPT_MISSES == before + 1
    assert ov.row_for_transcript(rows, "ENST5.3") == rows[0]      # version ignored
    assert ov.row_for_transcript([], "ENST5") == {}
