"""The helpers the figure scripts carry do what the scripts rely on.

Six scripts and notebooks that ask the database carry their own copy of `gql_read`. Each copy
must refuse anything that is not a read before it sends it, and must wait out a gateway
error: one copy had no read check and one did not retry a 502, 503 or 504. (Two scripts post
their one fixed query directly and have no copy.) The flat missense
table took its SIFT column by matching the word "sift" against the field that holds SIFT's
verdict, so the column was empty on every row.

The definitions are lifted out of their files and run against stand-ins: no database is asked.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "figures"


def _r_has(*packages: str) -> bool:
    """R is here and has these packages."""
    rscript = shutil.which("Rscript")
    if rscript is None:
        return False
    ask = "quit(status = !all(vapply(commandArgs(TRUE), requireNamespace, logical(1), quietly = TRUE)))"
    return subprocess.run([rscript, "-e", ask, *packages], capture_output=True, timeout=120).returncode == 0


needs_r = pytest.mark.skipif(not _r_has("jsonlite", "httr", "knitr"),
                             reason="needs R with jsonlite, httr and knitr to run a figure helper")

GQL_READ_COPIES = (
    "Figure_3/00_test_queries.R",
    "Figure_3/00b_test_missense_full.R",
    "prep/00_prep_data.rmd",
    "prep/Figure_1/00_panel_A_funnel.rmd",
    "prep/Figure_1/03_panel_D_offtargets.rmd",
    "prep/Figure_3/00_panel_brain_heatmap.rmd",
)

# Defines, from the file given first, the top-level functions named second, and nothing else.
LIFT = r"""
args <- commandArgs(trailingOnly = TRUE)
path <- args[1]
wanted <- strsplit(args[2], ",")[[1]]
suppressPackageStartupMessages({ library(jsonlite); library(httr) })
if (grepl("\\.rmd$", path, ignore.case = TRUE)) {
  code <- tempfile(fileext = ".R")
  knitr::purl(path, output = code, quiet = TRUE, documentation = 0)
  path <- code
}
for (e in parse(path, keep.source = FALSE)) {
  if (is.call(e) && identical(e[[1]], as.name("<-")) && is.name(e[[2]]) && as.character(e[[2]]) %in% wanted)
    eval(e, envir = globalenv())
}
stopifnot(all(vapply(wanted, exists, logical(1))))
"""

# Stand-ins for the network: the helper is defined in the global environment, so it finds these.
ASK = LIFT + r"""
calls <- 0L
statuses <- 200L
POST <- function(...) { calls <<- calls + 1L; list(status = statuses[min(calls, length(statuses))]) }
status_code <- function(x) x$status
content <- function(x, ...) if (x$status == 200L) '{"data": {"result": [{"id": 1}]}}' else "<html>gateway</html>"
Sys.sleep <- function(...) invisible(NULL)
HASURA_URL <- "http://stand-in.invalid"
HASURA_SECRET <- "stand-in"

writes <- c("mutation { delete_variants(where: {}) { affected_rows } }",
            "query { insert_variants(objects: []) { affected_rows } }",
            "{ update_variants(where: {}, _set: {}) { affected_rows } }",
            "query { delete_variants(where: {}) { affected_rows } }")
refused <- vapply(writes, function(w) {
  calls <<- 0L
  said <- tryCatch({ gql_read(w); "" }, error = function(e) conditionMessage(e))
  startsWith(said, "gql_read:") && calls == 0L
}, logical(1))

calls <- 0L
statuses <- c(502L, 503L, 504L, 200L)
answer <- tryCatch(gql_read("query { result: variants(limit: 1) { id } }"), error = function(e) conditionMessage(e))
cat(toJSON(list(refused = unname(refused), answered = !is.character(answer), calls = calls), auto_unbox = TRUE))
"""

SCORE = LIFT + r"""
scores <- data.frame(source = c("CADD_phred", "SIFT"), value = c(31, 0.01),
                     label = c(NA, "deleterious"), stringsAsFactors = FALSE)
best <- data.frame(id = 7L)
best$neighbor_edit_scores <- list(scores)
unscored <- data.frame(id = 8L)
unscored$neighbor_edit_scores <- list(scores[0, ])
# Every use of the helper in its own script, direct or through vapply, with the names of the
# arguments it is given there. A name the helper does not have stops the build at that line.
uses <- list()
walk <- function(e) {
  if (is.call(e)) {
    direct  <- identical(e[[1]], as.name("extract_neighbor_score"))
    applied <- identical(e[[1]], as.name("vapply")) && length(e) >= 3 && identical(e[[3]], as.name("extract_neighbor_score"))
    if (direct || applied) uses[[length(uses) + 1]] <<- as.character(setdiff(names(e), c("", "X", "FUN", "FUN.VALUE", "USE.NAMES")))
    for (i in seq_along(e)) if (is.call(e[[i]])) walk(e[[i]])   # an empty argument, as in x[, 1], is no call
  }
}
for (e in parse(args[1], keep.source = FALSE)) if (!(is.call(e) && identical(e[[1]], as.name("<-")) && identical(e[[2]], as.name("extract_neighbor_score")))) walk(e)
unknown <- setdiff(unlist(uses), names(formals(extract_neighbor_score)))
cat(toJSON(list(uses = length(uses), by_name = sum(lengths(uses) > 0), unknown = as.list(unknown),
                first = extract_neighbor_score(best),
                sift = extract_neighbor_score(best, source_re = "sift"),
                other = is.na(extract_neighbor_score(best, source_re = "polyphen")),
                unscored = is.na(extract_neighbor_score(unscored, source_re = "sift")),
                none = is.na(extract_neighbor_score(NULL, source_re = "sift"))), auto_unbox = TRUE))
"""


def _r(program: str, tmp_path: Path, source: str, names: str) -> dict:
    script = tmp_path / "check.R"
    script.write_text(program)
    run = subprocess.run([shutil.which("Rscript"), str(script), str(FIGURES / source), names],
                         capture_output=True, text=True, timeout=300, cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout[run.stdout.rindex("{"):])


def test_every_copy_of_the_query_helper_is_on_the_list() -> None:
    """A new copy has to be added above, or it is not checked."""
    found = sorted(str(p.relative_to(FIGURES)) for p in FIGURES.rglob("*")
                   if p.suffix.lower() in (".r", ".rmd") and "gql_read <- function" in p.read_text())
    assert found == sorted(GQL_READ_COPIES)


@needs_r
@pytest.mark.parametrize("source", GQL_READ_COPIES)
def test_the_query_helper_refuses_a_write_before_sending_it(source: str, tmp_path: Path) -> None:
    result = _r(ASK, tmp_path, source, "gql_read")
    assert result["refused"] == [True, True, True, True], "a write was sent, or refused by something else"


@needs_r
@pytest.mark.parametrize("source", GQL_READ_COPIES)
def test_the_query_helper_waits_out_a_gateway_error(source: str, tmp_path: Path) -> None:
    """A 502, a 503 and a 504 carry a page, not an answer: the fourth reply is the one to read."""
    result = _r(ASK, tmp_path, source, "gql_read")
    assert result["answered"] and result["calls"] == 4


@needs_r
def test_the_sift_score_of_the_best_edit_is_found_by_the_name_of_the_predictor(tmp_path: Path) -> None:
    """`source` names the predictor; `label` holds its verdict and never says "sift"."""
    result = _r(SCORE, tmp_path, "Figure_3/00_test_queries.R", "pick_best_edit_row,extract_neighbor_score")
    assert {key: result[key] for key in ("first", "sift", "other", "unscored", "none")} == {
        "first": 31, "sift": 0.01, "other": True, "unscored": True, "none": True}
    assert result["uses"] == 2 and result["by_name"] == 1, "the scan no longer finds where the script uses the helper"
    assert result["unknown"] == [], "the script passes the helper an argument it does not have"
