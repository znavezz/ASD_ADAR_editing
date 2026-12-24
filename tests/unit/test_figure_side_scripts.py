"""The figure scripts outside the build write where their kind of file belongs.

`figures/run_all_figures.R` does not run these, so nothing exercised them when a run's working
files left `Output/` (docs/decisions/0022): the gnomAD figure read a table no script wrote and
put a supporting figure among the manuscript's, the treatability table asked its input for a
category under a name the input does not use, and the literature search wrote into the tree
that is now the archive.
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
        written = {(row["editing_class"], row["band"]): (int(row["n"]), int(row["total"])) for row in csv.DictReader(handle)}
    for editing_class, operation in (("Direct Repair", "GnomadAF_DirectRepair"), ("Nonsense Rescue", "GnomadAF_NonsenseRescue"),
                                     ("Missense Optimization", "GnomadAF_MissenseOptimization")):
        counts = pinned[operation]["counts"]
        assert written[(editing_class, "Absent from gnomAD")] == (counts["Absent"], counts["Total"])
        assert written[(editing_class, "AF < 0.0001")] == (counts["AF_below_1e4"], counts["Total"])
        assert sum(n for (cls, _), (n, _) in written.items() if cls == editing_class) == counts["Total"]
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


def test_the_literature_search_writes_to_the_work_tree_not_to_the_archive() -> None:
    """Its three scripts wrote under ASD_SOURCE, the recovered tree, which is read only."""
    search = (FIGURES / "Lit_Search" / "04_mode_b_pubmed_search_ver2.py").read_text()
    prompts = (FIGURES / "Lit_Search" / "05_mode_b_audit_generate_ver2.py").read_text()
    runner = (FIGURES / "Lit_Search" / "06_mode_b_audit_runner_ver2.sh").read_text()
    for text in (search, prompts, runner):
        assert "ASD_PAPER_WORK" in text
    assert "ASD_SOURCE" not in prompts.replace("# ASD_SOURCE", "") and "ASD_SOURCE" not in runner
    written = [line for line in search.splitlines() if re.match(r"(OUT_DIR|RAW_DIR)\s*=", line)]
    assert written and all("WORK /" in line for line in written), written
