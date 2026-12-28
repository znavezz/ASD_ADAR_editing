"""The figure scripts outside the build write where their kind of file belongs.

`figures/run_all_figures.R` does not run these, so nothing exercised them when a run's working
files left `Output/` (docs/decisions/0022): the gnomAD figure read a table no script wrote and
put a supporting figure among the manuscript's, and the treatability table asked its input for
a category under a name the input does not use.

The literature search is the one exception, and on purpose: it is kept as it was run
(docs/decisions/0027), and the last test here holds its files to that.
"""
import csv
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "figures"
needs_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason="needs R to run a figure script")


def _run(script: str, tmp_path: Path) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ASD_")}
    env.update(ASD_PAPER_ROOT=str(ROOT), ASD_PAPER_OUT=str(tmp_path / "out"), ASD_PAPER_WORK=str(tmp_path / "work"),
               ASD_PAPER_ARCHIVE=str(tmp_path / "archive"))
    return subprocess.run([shutil.which("Rscript"), str(FIGURES / script)], capture_output=True, text=True,
                          env=env, timeout=300, cwd=tmp_path)


def _files(directory: Path) -> list[str]:
    return sorted(str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file()) if directory.exists() else []


@needs_r
def test_the_gnomad_figure_is_built_from_the_pinned_counts_alone(tmp_path: Path) -> None:
    """No database, no file kept by hand: an empty work tree is enough."""
    run = _run("Figure_gnomAD/00_af_distribution.R", tmp_path)
    assert run.returncode == 0, run.stderr
    assert _files(tmp_path / "work") == [] and _files(tmp_path / "archive") == []
    assert _files(tmp_path / "out") == [
        "Supporting_figures/Figure_gnomAD_AF_distribution.pdf", "Supporting_figures/Figure_gnomAD_AF_distribution.png",
        "Supporting_figures/Figure_gnomAD_AF_distribution_data.csv"], "it is a supporting figure, not a manuscript one"
    pinned = json.loads((ROOT / "tests" / "golden" / "oracle" / "counts.json").read_text())["results"]
    with (tmp_path / "out" / "Supporting_figures" / "Figure_gnomAD_AF_distribution_data.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    written = {(row["editing_class"], row["band"]): (int(row["n"]), int(row["total"])) for row in rows}
    for editing_class, operation in (("Direct Repair", "GnomadAF_DirectRepair"), ("Nonsense Rescue", "GnomadAF_NonsenseRescue"),
                                     ("Missense Optimization", "GnomadAF_MissenseOptimization")):
        counts = pinned[operation]["counts"]
        assert written[(editing_class, "Absent from gnomAD")] == (counts["Absent"], counts["Total"])
        assert written[(editing_class, "AF < 0.0001")] == (counts["AF_below_1e4"], counts["Total"])
        assert sum(n for (cls, _), (n, _) in written.items() if cls == editing_class) == counts["Total"]
        # the five bands as the file lists them, rarest first; the last holds the two highest of the oracle
        assert [int(row["n"]) for row in rows if row["editing_class"] == editing_class] == [
            counts["Absent"], counts["AF_below_1e4"], counts["AF_1e4_to_1e3"], counts["AF_1e3_to_1e2"],
            counts["AF_1e2_to_5e2"] + counts["AF_5e2_plus"]], "a band holds another band's count"
    assert len(written) == 15


@needs_r
def test_the_treatability_table_reads_the_categories_by_the_names_the_bar_chart_writes(tmp_path: Path) -> None:
    """It asked for "G>A Direct Repair"; `01_treatability_bar.R` writes "Direct Repair"."""
    panels = tmp_path / "work" / "Intermediate_tables" / "panels"
    panels.mkdir(parents=True)
    make = ('d <- expand.grid(gene_symbol = c("GENE1", "GENE2"), status = c("Direct Repair", "Nonsense Rescue", '
            '"SIFT Optimization", "Untreatable"), stringsAsFactors = FALSE); d$n <- seq_len(nrow(d)); '
            'd$total_variants <- ave(d$n, d$gene_symbol, FUN = sum); '
            f'saveRDS(d, "{panels}/Figure_3_treatability_bar_plotdata_ver2.rds")')
    subprocess.run([shutil.which("Rscript"), "-e", make], check=True, capture_output=True, timeout=120)
    run = _run("Figure_4/02_top20_treatability_table.R", tmp_path)
    assert run.returncode == 0, run.stderr
    written = _files(tmp_path / "work")
    assert "Intermediate_tables/panels/Top20_treatability_breakdown.csv" in written
    assert "Notes/Top20_treatability_breakdown.md" in written
    assert _files(tmp_path / "archive") == [] and _files(tmp_path / "out") == []


#: Lifts from the bar chart's script the line that reads REGEN and the block that pulls or
#: reuses the nonsense-rescue ids, and runs them with the database replaced: it answers three
#: ids and counts the requests. The cache, when there is one, holds a single other id.
REUSE = r"""
args <- commandArgs(trailingOnly = TRUE)
suppressPackageStartupMessages(library(jsonlite))
script <- parse(args[1], keep.source = FALSE)
reads_regen <- Filter(function(e) is.call(e) && identical(e[[1]], as.name("<-")) && identical(e[[2]], as.name("REGEN")), script)
pulls <- Filter(function(e) is.call(e) && identical(e[[1]], as.name("if")) && "nonsense_ids_rds" %in% all.names(e[[2]]), script)
stopifnot(length(reads_regen) == 1, length(pulls) == 1)
requests <- 0L
POST <- function(...) { requests <<- requests + 1L; list() }
content <- function(...) '{"data": {"variants": [{"id": 3}, {"id": 1}, {"id": 2}]}}'
add_headers <- content_type_json <- timeout <- function(...) NULL
asd_hasura_secret <- function() "stand-in"
asd_hasura_url <- function() "http://stand-in.invalid"
nonsense_ids_rds <- args[2]
if (args[3] == "cached") saveRDS(99L, nonsense_ids_rds)
eval(reads_regen[[1]])
eval(pulls[[1]])
cat("\n", toJSON(list(requests = requests, used = ids_nonsense, kept = readRDS(nonsense_ids_rds))), "\n", sep = "")
"""


@needs_r
@pytest.mark.parametrize("regen, cache, requests, used", [
    (None, "cached", 1, [3, 1, 2]),      # the default: pulled again, over the cache
    ("1", "cached", 1, [3, 1, 2]),
    ("0", "cached", 0, [99]),            # told to reuse, and there is something to reuse
    ("0", "none", 1, [3, 1, 2]),         # told to reuse, and there is nothing
])
def test_the_bar_chart_reuses_its_cached_ids_only_when_told_to(tmp_path: Path, regen: str | None, cache: str,
                                                              requests: int, used: list[int]) -> None:
    """The ids were reused whenever the file existed, so a regeneration over a populated work
    tree drew the bars from the ids of an earlier run."""
    program = tmp_path / "reuse.R"
    program.write_text(REUSE)
    env = {k: v for k, v in os.environ.items() if k != "REGEN"}
    if regen is not None:
        env["REGEN"] = regen
    run = subprocess.run([shutil.which("Rscript"), str(program), str(FIGURES / "Figure_4" / "01_treatability_bar.R"),
                          str(tmp_path / "ids.rds"), cache], capture_output=True, text=True, env=env, timeout=120, cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout.splitlines()[-1]) == {"requests": [requests], "used": used, "kept": used}


#: The scripts and the description of the literature search, as they were when it was run.
LITERATURE_SEARCH = {
    "01_build_lit_queue_top20.R": "2b4a10519e1008e430c6720522f71b61ccfdbd0c0691e4c841e42b22253a8122",
    "02_compare_ver1_coverage.R": "aa3e429af88fcaf3b92f55b15977f1bad845cc11638dbb74ead4158750fd52d6",
    "03_extract_variants_from_mode_b.R": "a4838929ec9522e1a1754b0aa63d33e73753728daa326e6d905cc5ac113c9d38",
    "04_mode_b_pubmed_search_ver2.py": "6528cfd0c0f0c53ee93bd7ddfaa1421fddd79013457764968f0aa8c5a08a6d5b",
    "05_mode_b_audit_generate_ver2.py": "ef7a3bbbd987da2e3fc672fb54785ac0d75e65a3e04a0d1acf9f96460d3b708e",
    "06_mode_b_audit_runner_ver2.sh": "7c0d1fbd90f630a43501c1a3a207e91c69dbe6de88781574d08647c07800d555",
    "README.md": "d3e20f65261237f54d60d77c319485b96860f218e89a78d1968d58d495d08daa",
}


def test_the_literature_search_is_kept_as_it_was_run() -> None:
    """It is the record of how the evidence behind Table 1 was produced, not code to run again
    or to improve: a change to it, a comment or a path included, is the author's to make."""
    folder = FIGURES / "Lit_Search"
    now = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in folder.iterdir() if path.is_file()}
    assert now == LITERATURE_SEARCH
