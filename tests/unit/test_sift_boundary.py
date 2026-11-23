"""The SIFT boundary is one number, written in several languages. They must agree.

`figures/_theme.R` defines `SIFT_CUT` and routes every R comparison through
`sift_tolerated()` and every R GraphQL filter through `sift_gql_deleterious()`, so
the R figures honour `SIFT_TOLERATED_STRICT`. The oracle queries, the table export
and the neighbor-edit scorer keep the published convention as literals instead.
This fails if any of those literals stops matching `SIFT_CUT`, which is how a
figure would come to disagree with the tables (decision 0002, docs/decisions/0005).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _sift_cut():
    m = re.search(r"^SIFT_CUT <- ([0-9.]+)\s*$", (ROOT / "figures" / "_theme.R").read_text(), re.M)
    assert m, "SIFT_CUT is no longer defined in figures/_theme.R"
    return float(m.group(1))


def _literals():
    found = []
    gql = re.compile(r'name: \{_eq: "SIFT"\}, value: \{_(?:lt|lte|gt|gte): ([0-9.]+)\}')
    for rel in ("queries/queries.txt", "scripts/export_tables.py"):
        for v in gql.findall((ROOT / rel).read_text()):
            found.append((rel, float(v)))
    core = (ROOT / "pipeline" / "neighbor_drill" / "core.py").read_text()
    for v in re.findall(r"benign_cutoff: float = ([0-9.]+)", core):
        found.append(("pipeline/neighbor_drill/core.py", float(v)))
    return found


def test_every_sift_literal_matches_sift_cut():
    cut = _sift_cut()
    found = _literals()
    assert len(found) >= 5, f"expected the oracle, export and scorer thresholds, found {found}"
    wrong = [(f, v) for f, v in found if v != cut]
    assert not wrong, f"SIFT thresholds that disagree with SIFT_CUT={cut}: {wrong}"


def test_r_figures_carry_no_bare_sift_threshold():
    """In R, a bare 0.05 next to a SIFT column bypasses SIFT_TOLERATED_STRICT."""
    bare = re.compile(r"sift\w*\s*(?:<|>|<=|>=)\s*0\.05|0\.05\s*(?:<|>|<=|>=)\s*\w*sift|_lt: 0\.05", re.I)
    offenders = []
    for f in (ROOT / "figures").rglob("*"):
        if f.suffix.lower() not in (".r", ".rmd") or f.name == "_theme.R":
            continue
        for i, line in enumerate(f.read_text().splitlines(), 1):
            code = line.split("#", 1)[0]
            if bare.search(code):
                offenders.append(f"{f.relative_to(ROOT)}:{i}: {line.strip()}")
    assert not offenders, "\n".join(offenders)


def test_one_hasura_endpoint_and_one_secret_reader():
    """The endpoint and the secret reader live in figures/_paths.R. The prep/ notebooks
    keep a `hasura_url` param default on purpose (00_prep_data.rmd says why)."""
    copies, endpoints = [], []
    for f in (ROOT / "figures").rglob("*"):
        if f.suffix.lower() not in (".r", ".rmd"):
            continue
        text = f.read_text()
        rel = str(f.relative_to(ROOT))
        if ".load_hasura_secret" in text or 'grep("^HASURA_ADMIN_SECRET=' in text:
            copies.append(rel)
        for i, line in enumerate(text.splitlines(), 1):
            if "8789" in line and rel != "figures/_paths.R" and not line.lstrip().startswith("hasura_url:"):
                endpoints.append(f"{rel}:{i}")
    assert not copies, f"copies of the secret reader outside _paths.R: {copies}"
    assert not endpoints, f"hardcoded endpoints outside _paths.R: {endpoints}"
