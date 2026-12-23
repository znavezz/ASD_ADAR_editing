"""Phase 3 and the Improve pipeline annotate offline: neither asks a web service.

Phase 3 asked the Ensembl GRCh37 REST service for the read-through SIFT of every nonsense
variant, and the Improve pipeline asked it about every bystander. The service's answers
changed under the pipeline once already (docs/decisions/0009, 0014), so both now use the
pinned VEP image and the local CADD file (docs/decisions/0021). These tests fail if a request
to the service comes back.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PHASE3 = ROOT / "pipeline" / "phase3_guides.py"
IMPROVE = ROOT / "pipeline" / "neighbor_drill" / "improve_guides_pipeline.py"


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    return names | {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}


def test_neither_pipeline_can_make_an_http_request_of_its_own() -> None:
    for path in (PHASE3, IMPROVE):
        assert "requests" not in _imports(path), f"{path.name} imports requests again"


def test_neither_pipeline_reads_the_address_of_the_ensembl_service() -> None:
    for path in (PHASE3, IMPROVE):
        assert "VEP_SERVER" not in path.read_text(), f"{path.name} reads an Ensembl server address"


def test_every_read_through_query_is_one_the_offline_annotator_can_place() -> None:
    """Phase 3 writes the question as a single-base change when one base of the codon differs
    from TGG, and as a replacement of the whole codon otherwise. Both must map to the genome."""
    from neighbor_drill.offline_vep import hgvs_to_vcf_record
    source = ast.parse(PHASE3.read_text())
    build = [n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "_build_rescue_sift_query"]
    namespace: dict = {"TGG": "TGG"}
    exec(compile(ast.Module(build, []), str(PHASE3), "exec"), namespace)
    cds = {"ENST1": {"strand": "+", "chrom": "13", "cds": [(100, 109), (200, 209)]}}

    def variant(codon: str) -> dict:
        return {"id": 1, "cds_position": "5", "position_in_codon": 2,
                "ref_codon": dict(zip(("nt1", "nt2", "nt3"), codon)),
                "variants_features": [{"feature": {"identifier": "ENST1", "version_number": 4}}]}

    def genome(chrom: str, start: int, end: int) -> str:
        return "N" * (end - start + 1)

    _, one_base, _ = namespace["_build_rescue_sift_query"](variant("TGC"))
    _, whole_codon, _ = namespace["_build_rescue_sift_query"](variant("CGA"))
    assert hgvs_to_vcf_record(one_base, cds, genome) == ("13", 105, "C", "G")
    assert hgvs_to_vcf_record(whole_codon, cds, genome) == ("13", 103, "NNN", "TGG")


def test_improve_reads_bystander_cadd_from_the_local_file() -> None:
    assert "cadd_local.score_from_file" in IMPROVE.read_text()
