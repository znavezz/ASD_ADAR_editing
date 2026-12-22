"""Variants that share a guide sequence each keep their own bystanders, once.

Guides are stored once per (sequence, type). Repeat elements can put the same 41 nt
around two different variants, so one stored guide serves both, yet each variant has its
own bystanders at positions computed from its own location. Both pipelines used to key
their guide objects by (sequence, type), which kept only the last variant per guide: the
others lost every bystander and the last one's were inserted once per sharing variant.
In the published database that touched 157 variant-guide links, five of them in
TableS1-S3 (docs/decisions/0010).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

import helpers  # noqa: E402


def _guide(variant_id: int, sequence: str, positions: list[int]) -> helpers.GuideRecord:
    return {"sequence": sequence, "type": "pre_mRNA", "variant_id": variant_id,
            "bystanders": [{"genomic_position": p} for p in positions]}


def test_every_variant_on_a_shared_guide_is_linked_once():
    alu = "AAAAATACAAAAAATTAGCCGGGCGTGGTGGCGGGCGCCTG"
    a = _guide(10129, alu, [38165439, 38165440])
    b = _guide(361011, alu, [90000001, 90000004])
    c = _guide(7, "C" * 41, [5])
    links = helpers.guide_links([a, b, c], {(alu, "pre_mRNA"): 11, ("C" * 41, "pre_mRNA"): 12})
    assert [(gid, g["variant_id"]) for gid, g in links] == [(11, 10129), (11, 361011), (12, 7)]
    bystanders = [(g["variant_id"], x["genomic_position"]) for _, g in links for x in g["bystanders"]]
    assert bystanders == [(10129, 38165439), (10129, 38165440), (361011, 90000001), (361011, 90000004), (7, 5)]


def test_a_guide_that_was_not_stored_is_skipped():
    assert helpers.guide_links([_guide(1, "A" * 41, [3])], {}) == []


def test_neither_pipeline_keys_guide_objects_by_sequence_again():
    """The defect was one line in each pipeline: a dict of guide objects keyed by sequence."""
    pattern = re.compile(r"\{\s*\(g\[\"sequence\"\],\s*g\[\"type\"\]\)\s*:\s*g\s+for")
    for rel in ("pipeline/phase3_guides.py", "pipeline/neighbor_drill/improve_guides_pipeline.py"):
        text = (ROOT / rel).read_text()
        assert not pattern.search(text), f"{rel} keys guide objects by sequence"
        assert "hp.guide_links(" in text, f"{rel} does not link bystanders through hp.guide_links"
