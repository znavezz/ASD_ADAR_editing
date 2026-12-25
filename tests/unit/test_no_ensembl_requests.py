"""No stage of the pipeline asks a web service.

Phase 3 asked the Ensembl GRCh37 REST service for the read-through SIFT of every nonsense
variant, and the Improve pipeline asked it about every bystander. The service's answers
changed under the pipeline once already (docs/decisions/0009, 0014), so both now use the
pinned VEP image and the local CADD file (docs/decisions/0021). Phase 2 kept one request
that stored nothing: it asked the service about the missense variants without a SIFT score
and logged the answer, and a run stopped when the service could not be reached. That one
is gone too. These tests fail if a request to the service comes back.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PHASE3 = ROOT / "pipeline" / "phase3_guides.py"
IMPROVE = ROOT / "pipeline" / "neighbor_drill" / "improve_guides_pipeline.py"
#: Every module a pipeline run executes: the three stages and what they import from here.
PIPELINE = sorted((ROOT / "pipeline").glob("*.py")) + sorted((ROOT / "pipeline" / "neighbor_drill").glob("*.py"))


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    return names | {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}


#: The HTTP client modules the scan looks for, each by its whole name.
HTTP_CLIENTS = {"requests", "urllib", "urllib.request", "urllib3", "http", "http.client", "httpx", "aiohttp"}


def test_neither_pipeline_can_make_an_http_request_of_its_own() -> None:
    for path in (PHASE3, IMPROVE):
        found = _imports(path) & HTTP_CLIENTS
        assert not found, f"{path.name} imports an HTTP client again: {sorted(found)}"


def test_neither_pipeline_reads_the_address_of_the_ensembl_service() -> None:
    for path in (PHASE3, IMPROVE):
        assert "VEP_SERVER" not in path.read_text(), f"{path.name} reads an Ensembl server address"


def test_no_module_of_the_pipeline_but_helpers_imports_an_http_client() -> None:
    """`helpers.py` holds the client of the local Hasura endpoint (`helpers.gql`). The scan reads
    import statements and knows a client by its whole module name: it does not see a submodule
    imported on its own (`requests.adapters`), nor a `curl` started as a subprocess, which is
    how phase 2 posts Hasura's metadata to the local endpoint."""
    assert len(PIPELINE) >= 12
    offenders = {path.name: sorted(_imports(path) & HTTP_CLIENTS) for path in PIPELINE
                 if path.name != "helpers.py" and _imports(path) & HTTP_CLIENTS}
    assert not offenders, f"these modules import an HTTP client: {offenders}"


def test_no_module_of_the_pipeline_names_an_ensembl_server() -> None:
    offenders = [path.name for path in PIPELINE if "VEP_SERVER" in path.read_text()]
    assert not offenders, f"these modules read an Ensembl server address: {offenders}"


def test_the_environment_template_names_no_ensembl_server() -> None:
    template = (ROOT / ".env.example").read_text()
    assert "VEP_SERVER" not in template and "rest.ensembl.org" not in template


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


def _calls(tree: ast.AST, dotted: str) -> list[ast.Call]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) == dotted]


def test_a_failed_annotation_stops_the_run() -> None:
    """The request this replaced sat in a try that logged the failure, and the run went on
    with every read-through score blank. No offline annotation may sit in a try."""
    for path, dotted in ((PHASE3, "ov.vep_hgvs_offline"), (IMPROVE, "ov.vep_hgvs_offline"), (IMPROVE, "_annotate_offline")):
        tree = ast.parse(path.read_text())
        calls = _calls(tree, dotted)
        assert calls, f"{path.name} no longer calls {dotted}"
        guarded = [t for t in ast.walk(tree) if isinstance(t, ast.Try) for n in ast.walk(t) if n in calls]
        assert not guarded, f"{path.name} wraps {dotted} in a try again"


def test_improve_takes_cadd_from_the_local_file_and_only_for_the_variants_own_transcript() -> None:
    """The service's CADD arrived inside the annotation of the picked transcript, so a bystander
    whose answer was for another transcript had none. The local file knows no transcript, and
    the same rule is kept by asking for a score only where that annotation was found."""
    import cadd_local
    tree = ast.parse(IMPROVE.read_text())
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_cadd_allele"]
    assert keep, "improve_guides_pipeline.py no longer defines _cadd_allele"
    namespace: dict = {"cadd_local": cadd_local}
    exec(compile(ast.Module(keep, []), str(IMPROVE), "exec"), namespace)
    answer = {"seq_region_name": "7", "start": 509, "allele_string": "T/C"}
    assert namespace["_cadd_allele"](answer, {"transcript_id": "ENST1"}) == ("7", 509, "T", "C")
    assert namespace["_cadd_allele"](answer, {}) is None          # answered for another transcript
    assert namespace["_cadd_allele"](None, {}) is None
    assert _calls(tree, "cadd_local.score_from_file"), "the scores no longer come from the local file"
