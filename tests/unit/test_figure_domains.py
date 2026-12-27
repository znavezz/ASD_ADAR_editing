"""The lollipop figures take the protein domains of the published genes from a tracked table.

They took them from the UniProt service: one script on every build, two through a cache that held
whatever the service had answered the day it was filled. A build elsewhere, or after the work
tree was cleared, could therefore draw other domains than the published figure, and when the
service failed for a gene Figure S1 was written without that gene's panel. The domains of the
twenty published genes are a tracked table now, and no request is made for them.

The list of genes is taken from the data, so it can change. A gene the table does not hold is
fetched from the service during the build, and the build says so: the author's decision of
2026-12-27, so that a changed list neither fails nor draws a gene without its domains.

The R code is run against stand-ins: the helper on the committed table, the check of Figure S1
on made-up panels, and the script that writes the table with a service that answers what the
committed table holds. No request is made.
"""
import csv
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "figures"
TABLE = FIGURES / "Figure_4" / "uniprot_domains.tsv"
FETCH = FIGURES / "Figure_4" / "00_fetch_uniprot_domains.R"
#: The genes of Figure S1 as published: the twenty SFARI genes with the most variants.
PUBLISHED_GENES = {"CHD8", "ANK2", "SCN2A", "KMT2C", "DSCAM", "ASH1L", "WDFY3", "TSC2", "ZNF292", "POGZ", "ASXL3",
                   "CHD2", "SHANK2", "RELN", "GRIN2B", "MED13L", "ADNP", "SHANK3", "ARID1B", "PTEN"}

#: Stands in for the UniProt service. A function defined in the global environment is found before
#: the one httr exports. It answers, in the shape of the UniProtKB search, what the table `known`
#: holds; for a gene that table does not have, one entry with one feature; for UNKNOWNGENE no
#: entry at all; and for NOFEATURE an entry without a feature. `asked` lists the genes asked for.
SERVICE = r"""
asked <- character()
Sys.sleep <- function(...) invisible(NULL)
GET <- function(url, ...) {
  gene  <- sub(".*gene_exact%3A([^%]+)%20.*", "\\1", url)
  asked <<- c(asked, gene)
  list(gene = gene)
}
stop_for_status <- function(x, ...) invisible(x)
feature <- function(type, name, start, end) {
  list(type = type, description = name, location = list(start = list(value = start), end = list(value = end)))
}
content <- function(response, ...) {
  if (response$gene == "UNKNOWNGENE") return('{"results": []}')
  rows <- known[known$gene == response$gene, , drop = FALSE]
  if (!nrow(rows)) rows <- data.frame(accession = "P00000", entry_version = 1L, protein_length = 100L,
                                      domain_name = "Stand-in", start = 10L, end = 20L)
  kept  <- lapply(seq_len(nrow(rows)), function(i) feature("Region", rows$domain_name[i], rows$start[i], rows$end[i]))
  if (response$gene == "NOFEATURE") kept <- list()
  entry <- list(primaryAccession = rows$accession[1], entryAudit = list(entryVersion = rows$entry_version[1]),
                sequence = list(length = rows$protein_length[1]),
                features = c(list(feature("Chain", "the whole protein", 1L, rows$protein_length[1])), kept))
  jsonlite::toJSON(list(results = list(entry)), auto_unbox = TRUE)
}
"""

#: Asks the helper for pinned genes, for all twenty, for one the table does not have, for one
#: with no feature and for one the service does not know, and reports what the service was asked.
HELPER = r"""
figures  <- commandArgs(trailingOnly = TRUE)[1]
known    <- read.delim(file.path(figures, "Figure_4", "uniprot_domains.tsv"), comment.char = "#", quote = "",
                       stringsAsFactors = FALSE)
""" + SERVICE + r"""
asd_code <- function(...) file.path(figures, ...)
source(asd_code("Figure_4", "_uniprot.R"))
read <- uniprot_domains(c("PTEN", "CHD8"))
all_published <- uniprot_domains(unique(known$gene))
asked_for_pinned <- asked
asked <- character()
said <- character()
mixed <- withCallingHandlers(uniprot_domains(c("CHD8", "NEWGENE", "NOFEATURE")),
                             message = function(m) { said <<- c(said, conditionMessage(m)); invokeRestart("muffleMessage") })
asked_for_new <- asked
unknown <- tryCatch({ uniprot_domains(c("CHD8", "UNKNOWNGENE")); "" }, error = function(e) conditionMessage(e))
classes <- function(entry) c(vapply(entry$domain_df, class, ""), p_length = class(entry$p_length))
cat("\n", jsonlite::toJSON(list(read = read, classes = as.list(classes(read$CHD8)), published = length(all_published),
                         asked_for_pinned = asked_for_pinned, asked_for_new = asked_for_new,
                         new = mixed$NEWGENE, new_classes = as.list(classes(mixed$NEWGENE)), same_chd8 = identical(mixed$CHD8, read$CHD8),
                         no_feature_rows = nrow(mixed$NOFEATURE$domain_df), no_feature_length = mixed$NOFEATURE$p_length,
                         said = paste(said, collapse = ""), unknown = unknown), auto_unbox = TRUE), "\n", sep = "")
"""

#: Lifts from the script of Figure S1 the check it makes once its panels are built, and runs it
#: on stand-ins: with a gene that gave no panel, and with a panel for every gene.
PANEL_CHECK = r"""
script   <- parse(commandArgs(trailingOnly = TRUE)[1], keep.source = FALSE)
calls    <- function(name) vapply(script, function(e) is.call(e) && identical(e[[1]], as.name(name)), logical(1))
is_check <- calls("if") & vapply(script, function(e) all(c("panels", "top_genes") %in% all.names(e)), logical(1))
said <- function(panels) {
  if (sum(is_check) != 1) return(NA_character_)
  tryCatch({ eval(script[[which(is_check)]], list(panels = panels, top_genes = c("GENE1", "GENE2", "GENE3"))); "" },
           error = function(e) conditionMessage(e))
}
cat(jsonlite::toJSON(list(checks = sum(is_check),
                          short = said(list(GENE1 = 1, GENE3 = 3)),
                          full = said(list(GENE1 = 1, GENE2 = 2, GENE3 = 3)),
                          before_the_figure_is_written = all(which(is_check) < min(which(calls("ggsave"))))),
                     auto_unbox = TRUE))
"""

#: Runs the fetch script as it stands, with the service replaced by the stand-in that answers what
#: the table given first holds. The last line printed lists the genes that were asked for.
FETCH_OFFLINE = r"""
args  <- commandArgs(trailingOnly = TRUE)
known <- read.delim(args[1], comment.char = "#", quote = "", stringsAsFactors = FALSE)
named <- args[-1]
commandArgs <- function(...) named
""" + SERVICE + r"""
source(file.path(Sys.getenv("ASD_PAPER_ROOT"), "figures", "Figure_4", "00_fetch_uniprot_domains.R"))
cat("\n", jsonlite::toJSON(asked), "\n", sep = "")
"""

#: A request that got past the stand-ins would go to a closed port of this machine, not to the service.
NO_NETWORK = dict.fromkeys(("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"), "http://127.0.0.1:9")


def _r_has(*packages: str) -> bool:
    """R is here and has these packages."""
    rscript = shutil.which("Rscript")
    if rscript is None:
        return False
    ask = "quit(status = !all(vapply(commandArgs(TRUE), requireNamespace, logical(1), quietly = TRUE)))"
    return subprocess.run([rscript, "-e", ask, *packages], capture_output=True, timeout=120).returncode == 0


needs_r = pytest.mark.skipif(not _r_has("jsonlite", "httr"), reason="needs R with jsonlite and httr to run a figure helper")


def _rows() -> list[dict[str, str]]:
    lines = [line for line in TABLE.read_text().splitlines() if not line.startswith("#")]
    return list(csv.DictReader(lines, delimiter="\t"))


def _genes() -> list[str]:
    """The genes of the table, in its order."""
    return list(dict.fromkeys(row["gene"] for row in _rows()))


def _r(program: str, tmp_path: Path, *arguments: str) -> dict:
    """Run an R program and read the JSON it prints on its last line."""
    script = tmp_path / "check.R"
    script.write_text(program)
    run = subprocess.run([shutil.which("Rscript"), str(script), *arguments], capture_output=True, text=True,
                         timeout=300, cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout.splitlines()[-1])


def _fetch(tmp_path: Path, *genes: str, table: bool = True) -> tuple[subprocess.CompletedProcess, Path]:
    """Run the fetch script, the genes given as its arguments, in a tree of its own that holds a
    copy of the committed table, or no table. Returns the run and the path of that tree's table."""
    figure_4 = tmp_path / "tree" / "figures" / "Figure_4"
    figure_4.mkdir(parents=True)
    shutil.copy(FIGURES / "_paths.R", figure_4.parent / "_paths.R")
    shutil.copy(FETCH, figure_4 / FETCH.name)
    shutil.copy(FIGURES / "Figure_4" / "_uniprot.R", figure_4 / "_uniprot.R")
    if table:
        shutil.copy(TABLE, figure_4 / TABLE.name)
    script = tmp_path / "fetch_offline.R"
    script.write_text(FETCH_OFFLINE)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ASD_")}
    env.update(NO_NETWORK, ASD_PAPER_ROOT=str(tmp_path / "tree"))
    run = subprocess.run([shutil.which("Rscript"), str(script), str(TABLE), *genes], capture_output=True, text=True,
                         env=env, timeout=300, cwd=tmp_path)
    return run, figure_4 / TABLE.name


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


def test_only_the_domain_helper_names_a_web_address() -> None:
    """The database is reached on this machine. Anything else would make a figure depend on what
    a service answers on the day. The one exception is the helper that fetches the domains of a
    gene the pinned table does not hold. The R scripts and the notebooks are scanned, which is
    everything a figure is built from: the literature search asks PubMed, from Python."""
    helper = FIGURES / "Figure_4" / "_uniprot.R"
    named: dict[str, list[str]] = {}
    for path in sorted(p for p in FIGURES.rglob("*") if p.suffix in (".R", ".rmd")):
        for line in path.read_text().splitlines():
            if not line.lstrip().startswith("#"):
                named.setdefault(str(path.relative_to(ROOT)), []).extend(re.findall(r"https?://(?!localhost|127\.0\.0\.1)[\w./-]+", line))
    named = {path: found for path, found in named.items() if found}
    assert named == {str(helper.relative_to(ROOT)): ["https://rest.uniprot.org/uniprotkb/search"]}


def test_the_three_lollipop_scripts_read_the_pinned_table() -> None:
    for name in ("04_CHD8_lollipop.R", "05_supp_all_lollipops.R", "06_individual_lollipops.R"):
        text = (FIGURES / "Figure_4" / name).read_text()
        assert "uniprot_domains(" in text and "uniprot_cache" not in text, name


@pytest.fixture(scope="module")
def helper(tmp_path_factory: pytest.TempPathFactory) -> dict:
    """What the helper returned, and what it asked the stand-in service, in one run of R."""
    return _r(HELPER, tmp_path_factory.mktemp("helper"), str(FIGURES))


@needs_r
def test_a_pinned_gene_comes_from_the_table_as_the_scripts_read_it(helper: dict) -> None:
    """One entry per gene asked for: `domain_df` with a name and two positions for each feature, in
    the table's order, and `p_length`."""
    assert list(helper["read"]) == ["PTEN", "CHD8"]
    for gene, entry in helper["read"].items():
        rows = [row for row in _rows() if row["gene"] == gene and row["domain_name"]]
        assert entry["domain_df"] == [{"domain_name": row["domain_name"], "start": int(row["start"]), "end": int(row["end"])}
                                      for row in rows]
        assert entry["p_length"] == int(rows[0]["protein_length"])
    assert helper["classes"] == {"domain_name": "character", "start": "numeric", "end": "numeric", "p_length": "integer"}


@needs_r
def test_the_published_genes_are_served_without_a_request(helper: dict) -> None:
    """The published figures must rebuild the same with no service to ask."""
    assert helper["published"] == 20 and helper["asked_for_pinned"] == []


@needs_r
def test_a_gene_the_table_does_not_hold_is_fetched_during_the_build_and_the_build_says_so(helper: dict) -> None:
    """The list of genes comes from the data. When it changes, the build neither stops nor draws
    the new gene without its domains: it asks for that gene alone, and names it."""
    assert helper["asked_for_new"] == ["NEWGENE", "NOFEATURE"], "a pinned gene was asked for, or a new one was not"
    assert helper["same_chd8"], "a pinned gene came out differently beside a fetched one"
    assert helper["new"] == {"domain_df": [{"domain_name": "Stand-in", "start": 10, "end": 20}], "p_length": 100}
    assert helper["new_classes"] == helper["classes"], "a fetched entry has other types than a pinned one"
    assert "NEWGENE (P00000, entry version 1)" in helper["said"] and "not in the pinned table" in helper["said"]
    assert f"{FETCH.name} NEWGENE NOFEATURE" in helper["said"], "the message no longer gives the command that pins the genes"


@needs_r
def test_a_gene_without_a_feature_gets_its_length_and_no_domain(helper: dict) -> None:
    assert (helper["no_feature_rows"], helper["no_feature_length"]) == (0, 100)


@needs_r
def test_a_gene_the_service_does_not_know_stops_the_build(helper: dict) -> None:
    """Never a figure with a gene silently left without its domains."""
    assert "UNKNOWNGENE: 0 reviewed human entries" in helper["unknown"]


@needs_r
def test_figure_s1_stops_when_a_gene_gave_no_panel(tmp_path: Path) -> None:
    """A gene whose panel could not be built left the figure one panel short, and nothing said so."""
    result = _r(PANEL_CHECK, tmp_path, str(FIGURES / "Figure_4" / "05_supp_all_lollipops.R"))
    assert result["checks"] == 1, "the script no longer checks that every gene has its panel"
    assert "GENE2" in result["short"] and "GENE1" not in result["short"] and "GENE3" not in result["short"]
    assert result["full"] == "", "it stops although every gene has its panel"
    assert result["before_the_figure_is_written"]


@needs_r
def test_naming_a_gene_adds_it_after_the_genes_the_table_already_holds(tmp_path: Path) -> None:
    """The script wrote a table of the named genes alone. The helper's message for a missing gene
    and the README give that command to add a gene, and it removed the twenty published ones."""
    run, table = _fetch(tmp_path, "NEWGENE")
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout.splitlines()[-1]) == [*_genes(), "NEWGENE"]
    committed, written = TABLE.read_bytes(), table.read_bytes()
    assert written.startswith(committed), "a line of a gene the table already held has changed"
    assert written[len(committed):] == b"NEWGENE\tP00000\t1\t100\tStand-in\t10\t20\n"


@needs_r
def test_a_refresh_that_finds_nothing_new_writes_the_table_as_it_is_committed(tmp_path: Path) -> None:
    """With no gene named the genes of the table are asked again. The comment lines, the columns,
    the order of the genes and of their features, and the line ends are the committed ones."""
    run, table = _fetch(tmp_path)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout.splitlines()[-1]) == _genes()
    assert table.read_bytes() == TABLE.read_bytes()


@needs_r
def test_with_no_table_and_no_gene_named_the_fetch_script_stops(tmp_path: Path) -> None:
    run, table = _fetch(tmp_path, table=False)
    assert run.returncode != 0 and "No table yet: name the genes on the command line." in run.stderr
    assert not table.exists()
