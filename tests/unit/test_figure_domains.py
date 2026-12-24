"""The lollipop figures draw protein domains from a pinned table, and ask no web service.

Figure 4B asked the UniProt service on every build, and Figure S1 through a cache that held
whatever the service had answered the day it was filled. A build elsewhere, or after the work
tree was cleared, could therefore draw other domains than the published figure, and when the
service failed for a gene Figure S1 was written without that gene's panel. The domains are a
tracked table now.
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "figures"
TABLE = FIGURES / "Figure_4" / "uniprot_domains.tsv"
FETCH = FIGURES / "Figure_4" / "00_fetch_uniprot_domains.R"
#: The genes of Figure S1 as published: the twenty SFARI genes with the most variants.
PUBLISHED_GENES = {"CHD8", "ANK2", "SCN2A", "KMT2C", "DSCAM", "ASH1L", "WDFY3", "TSC2", "ZNF292", "POGZ", "ASXL3",
                   "CHD2", "SHANK2", "RELN", "GRIN2B", "MED13L", "ADNP", "SHANK3", "ARID1B", "PTEN"}


def _rows() -> list[dict[str, str]]:
    lines = [line for line in TABLE.read_text().splitlines() if not line.startswith("#")]
    return list(csv.DictReader(lines, delimiter="\t"))


def test_the_table_holds_every_gene_of_the_published_figures() -> None:
    assert PUBLISHED_GENES <= {row["gene"] for row in _rows()}


def test_every_row_of_the_table_is_a_feature_inside_its_protein() -> None:
    rows = _rows()
    assert len(rows) > 300
    per_gene: dict[str, set[tuple[str, str]]] = {}
    for row in rows:
        per_gene.setdefault(row["gene"], set()).add((row["accession"], row["protein_length"]))
        assert re.fullmatch(r"[A-Z0-9]{6,10}", row["accession"]), row
        if row["domain_name"]:
            assert 1 <= int(row["start"]) <= int(row["end"]) <= int(row["protein_length"]), row
    mixed = {gene: found for gene, found in per_gene.items() if len(found) != 1}
    assert not mixed, f"a gene has more than one accession or length: {mixed}"


def test_no_script_of_the_figure_tree_but_the_fetch_script_names_a_web_service() -> None:
    """The database is reached on this machine. Anything else would make a figure depend on
    what a service answers on the day."""
    offenders = []
    for path in sorted(p for p in FIGURES.rglob("*") if p.suffix in (".R", ".rmd") and p != FETCH):
        for number, line in enumerate(path.read_text().splitlines(), start=1):
            if line.lstrip().startswith("#"):
                continue
            if re.search(r"https?://(?!localhost|127\.0\.0\.1)", line):
                offenders.append(f"{path.relative_to(ROOT)}:{number}")
    assert not offenders, f"these lines name a web address: {offenders}"


def test_the_three_lollipop_scripts_read_the_pinned_table() -> None:
    for name in ("04_CHD8_lollipop.R", "05_supp_all_lollipops.R", "06_individual_lollipops.R"):
        text = (FIGURES / "Figure_4" / name).read_text()
        assert "uniprot_domains(" in text and "uniprot_cache" not in text, name
